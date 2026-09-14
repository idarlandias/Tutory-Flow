"""Simulados e listas de questoes resolvidas fora do plano."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Disciplina, Registro, RegistroItem, TipoRegistro
from app.routers.deps import plano_ativo, templates

router = APIRouter(tags=["registros"])


def _historico(db: Session, plano_id: int) -> list[Registro]:
    return list(
        db.scalars(
            select(Registro)
            .where(Registro.plano_id == plano_id)
            .order_by(Registro.data.desc(), Registro.id.desc())
        )
    )


@router.get("/simulados", response_class=HTMLResponse)
def pagina(request: Request, db: Session = Depends(get_db)):
    plano = plano_ativo(db)
    if not plano:
        return RedirectResponse("/plano/novo", status_code=303)

    disciplinas = list(
        db.scalars(
            select(Disciplina)
            .where(Disciplina.edital_id == plano.edital_id)
            .order_by(Disciplina.ordem)
        )
    )
    registros = _historico(db, plano.id)
    simulados = [r for r in registros if r.tipo == TipoRegistro.SIMULADO]

    # evolucao entre simulados: compara cada um com o anterior
    evolucao = []
    for atual, anterior in zip(simulados, simulados[1:]):
        if atual.taxa is not None and anterior.taxa is not None:
            evolucao.append(
                {"registro": atual, "variacao": (atual.taxa - anterior.taxa) * 100}
            )

    return templates.TemplateResponse(
        request,
        "simulados.html",
        {
            "plano": plano,
            "disciplinas": disciplinas,
            "registros": registros,
            "simulados": simulados,
            "variacoes": {e["registro"].id: e["variacao"] for e in evolucao},
            "hoje": date.today(),
            "nota_minima": plano.edital.nota_minima if plano.edital else 0,
            "total_pontos": plano.edital.total_pontos if plano.edital else 0,
        },
    )


@router.post("/registros/avulso")
async def criar_avulso(request: Request, db: Session = Depends(get_db)):
    """Lista rapida: uma disciplina, quantas acertou de quantas."""
    plano = plano_ativo(db)
    if not plano:
        raise HTTPException(400, "Nenhum plano ativo")

    form = await request.form()
    disciplina_id = int(form.get("disciplina_id") or 0)
    acertos = int(form.get("acertos") or 0)
    total = int(form.get("total_questoes") or 0)
    minutos = int(form.get("minutos") or 0)

    if total <= 0:
        raise HTTPException(400, "Informe quantas questoes foram resolvidas")
    if acertos > total:
        raise HTTPException(400, "Acertos nao podem superar o total de questoes")
    if not db.get(Disciplina, disciplina_id):
        raise HTTPException(400, "Disciplina invalida")

    registro = Registro(
        plano_id=plano.id,
        tipo=TipoRegistro.AVULSO,
        nome=str(form.get("nome") or "").strip(),
        data=date.fromisoformat(str(form.get("data") or date.today().isoformat())),
        minutos=minutos,
        observacao=str(form.get("observacao") or "").strip(),
    )
    registro.itens.append(
        RegistroItem(
            disciplina_id=disciplina_id, acertos=acertos, total_questoes=total
        )
    )
    db.add(registro)
    db.commit()

    return RedirectResponse("/simulados", status_code=303)


@router.post("/registros/simulado")
async def criar_simulado(request: Request, db: Session = Depends(get_db)):
    """Prova completa: um par acertos/total por disciplina.

    Disciplinas deixadas em branco simplesmente nao entram — da para registrar
    um simulado parcial sem sujar o resultado com zeros que nao aconteceram.
    """
    plano = plano_ativo(db)
    if not plano:
        raise HTTPException(400, "Nenhum plano ativo")

    form = await request.form()
    registro = Registro(
        plano_id=plano.id,
        tipo=TipoRegistro.SIMULADO,
        nome=str(form.get("nome") or "").strip(),
        data=date.fromisoformat(str(form.get("data") or date.today().isoformat())),
        minutos=int(form.get("minutos") or 0),
        observacao=str(form.get("observacao") or "").strip(),
    )

    disciplinas = db.scalars(
        select(Disciplina).where(Disciplina.edital_id == plano.edital_id)
    )
    for disc in disciplinas:
        total = int(form.get(f"total_{disc.id}") or 0)
        if total <= 0:
            continue
        acertos = int(form.get(f"acertos_{disc.id}") or 0)
        if acertos > total:
            raise HTTPException(
                400, f"{disc.nome}: acertos nao podem superar o total de questoes"
            )
        registro.itens.append(
            RegistroItem(
                disciplina_id=disc.id, acertos=acertos, total_questoes=total
            )
        )

    if not registro.itens:
        raise HTTPException(400, "Preencha ao menos uma disciplina")

    db.add(registro)
    db.commit()

    return RedirectResponse("/simulados", status_code=303)


@router.post("/registros/{registro_id}/excluir")
def excluir(registro_id: int, db: Session = Depends(get_db)):
    registro = db.get(Registro, registro_id)
    if not registro:
        raise HTTPException(404, "Registro nao encontrado")
    db.delete(registro)
    db.commit()
    return RedirectResponse("/simulados", status_code=303)
