"""Conclusao de metas: cronometro, registro de acertos e ciclos de revisao."""
from __future__ import annotations

from datetime import date, datetime

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Meta, Sessao, StatusMeta, TipoMeta
from app.routers.deps import templates
from app.services.planner import REVISAO_ENXUTA
from app.services.revisao import agendar_revisoes, modo_de_revisao

router = APIRouter(prefix="/metas", tags=["metas"])

# O painel de KPIs escuta este evento para se recarregar. Vai no cabecalho da
# resposta de proposito: um `hx-on` no formulario morreria junto com ele no
# swap, e o refresh so acontecia as vezes.
GATILHO = {"HX-Trigger": "metaConcluida"}


@router.post("/{meta_id}/concluir", response_class=HTMLResponse)
def concluir(
    meta_id: int,
    request: Request,
    minutos: int = Form(0),
    acertos: int = Form(0),
    total_questoes: int = Form(0),
    nota: str = Form(""),
    db: Session = Depends(get_db),
):
    meta = db.get(Meta, meta_id)
    if not meta:
        raise HTTPException(404, "Meta não encontrada")
    if acertos > total_questoes:
        raise HTTPException(400, "Acertos não podem superar o total de questões")

    meta.status = StatusMeta.CONCLUIDA
    meta.concluida_em = datetime.now()
    db.add(
        Sessao(
            meta_id=meta.id,
            minutos=minutos or meta.minutos,
            acertos=acertos,
            total_questoes=total_questoes,
            nota=nota,
        )
    )
    db.flush()
    db.refresh(meta)

    revisoes = agendar_revisoes(db, meta)
    db.commit()
    db.refresh(meta)

    return templates.TemplateResponse(
        request,
        "partials/meta_item.html",
        {
            "meta": meta,
            "revisoes_criadas": len(revisoes),
            # na revisao enxuta a teoria nao agenda nada: avisa para nao
            # parecer que a revisao se perdeu
            "revisao_adiada": not revisoes
            and meta.tipo == TipoMeta.TEORIA
            and modo_de_revisao(meta.plano) == REVISAO_ENXUTA,
        },
        headers=GATILHO,
    )


@router.post("/{meta_id}/mover", response_class=HTMLResponse)
def mover(
    meta_id: int,
    request: Request,
    data: str = Form(...),
    ordem: int = Form(0),
    db: Session = Depends(get_db),
):
    """Move uma meta para outro dia e/ou posicao (arrastar-e-soltar na agenda).

    Nao verifica capacidade de proposito: se voce arrastou para la, e porque
    quis. O dia que passar do limite fica marcado em ambar na agenda, e o
    Replanejar continua disponivel para arrumar tudo de uma vez.
    """
    meta = db.get(Meta, meta_id)
    if not meta:
        raise HTTPException(404, "Meta não encontrada")
    if meta.status != StatusMeta.PENDENTE:
        raise HTTPException(400, "Metas já concluídas ou puladas não podem ser movidas")

    try:
        destino = date.fromisoformat(data)
    except ValueError:
        raise HTTPException(400, "Data invalida") from None

    origem = meta.data
    meta.data = destino
    db.flush()

    _reordenar(db, meta, destino, ordem)
    if origem != destino:
        _reordenar(db, None, origem, None)
    db.commit()

    return _fragmento_agenda(request, db, meta.plano, destino)


def _reordenar(db: Session, meta: Meta | None, dia: date, posicao: int | None) -> None:
    """Renumera `ordem` das metas de um dia, opcionalmente encaixando `meta`."""
    plano_id = meta.plano_id if meta else None
    if plano_id is None:
        alguma = db.scalar(select(Meta).where(Meta.data == dia))
        if not alguma:
            return
        plano_id = alguma.plano_id

    irmas = list(
        db.scalars(
            select(Meta)
            .where(Meta.plano_id == plano_id, Meta.data == dia)
            .order_by(Meta.ordem, Meta.id)
        )
    )

    if meta is not None:
        irmas = [m for m in irmas if m.id != meta.id]
        limite = max(0, min(posicao or 0, len(irmas)))
        irmas.insert(limite, meta)

    for indice, m in enumerate(irmas):
        m.ordem = indice


def _fragmento_agenda(request: Request, db: Session, plano, dia: date) -> HTMLResponse:
    """Redesenha a semana que contem `dia` com cargas e contadores atualizados."""
    from app.routers.deps import semana_de

    dias = semana_de(dia)
    metas = db.scalars(
        select(Meta)
        .where(Meta.plano_id == plano.id, Meta.data.between(dias[0], dias[-1]))
        .order_by(Meta.data, Meta.ordem)
    )

    por_dia: dict[date, list[Meta]] = {d: [] for d in dias}
    for m in metas:
        por_dia[m.data].append(m)

    return templates.TemplateResponse(
        request,
        "partials/agenda_dias.html",
        {"plano": plano, "dias": dias, "por_dia": por_dia, "hoje": date.today()},
    )


@router.post("/{meta_id}/reabrir", response_class=HTMLResponse)
def reabrir(meta_id: int, request: Request, db: Session = Depends(get_db)):
    meta = db.get(Meta, meta_id)
    if not meta:
        raise HTTPException(404, "Meta não encontrada")

    meta.status = StatusMeta.PENDENTE
    meta.concluida_em = None
    for sessao in list(meta.sessoes):
        db.delete(sessao)
    db.commit()
    db.refresh(meta)

    return templates.TemplateResponse(
        request,
        "partials/meta_item.html",
        {"meta": meta, "revisoes_criadas": 0},
        headers=GATILHO,
    )


@router.post("/{meta_id}/pular", response_class=HTMLResponse)
def pular(meta_id: int, request: Request, db: Session = Depends(get_db)):
    meta = db.get(Meta, meta_id)
    if not meta:
        raise HTTPException(404, "Meta não encontrada")
    meta.status = StatusMeta.PULADA
    db.commit()
    db.refresh(meta)
    return templates.TemplateResponse(
        request,
        "partials/meta_item.html",
        {"meta": meta, "revisoes_criadas": 0},
        headers=GATILHO,
    )
