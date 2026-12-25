"""Criacao de plano e replanejamento automatico."""
from __future__ import annotations

import re
from datetime import date

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Edital, OpcoesPlano, Plano, RegrasPlano
from app.routers.deps import plano_ativo, templates
from app.services.migracao import levar_historico
from app.services.planner import (
    MODO_RODIZIO,
    MODO_TRILHA,
    REVISAO_COMPLETA,
    REVISAO_ENXUTA,
    gerar_plano,
)
from app.services.scheduler import replanejar

router = APIRouter(prefix="/planos", tags=["planos"])


def _regras(
    data_inicio: str, data_fim: str, meia_teoria: bool, foco_desde: str, foco_siglas: str
) -> RegrasPlano | None:
    """Regras opcionais do formulario; None quando nenhuma foi preenchida."""
    siglas = foco_siglas.upper().replace(" ", "").replace(",", "+")
    if not (data_fim or meia_teoria or foco_desde or siglas):
        return None
    try:
        inicio = date.fromisoformat(data_inicio)
        fim = date.fromisoformat(data_fim) if data_fim else None
        foco = date.fromisoformat(foco_desde) if foco_desde else None
    except ValueError:
        raise HTTPException(422, "Data inválida") from None
    if fim and fim <= inicio:
        raise HTTPException(422, "O último dia precisa ser depois do início")
    if bool(foco) != bool(siglas):
        raise HTTPException(422, "Na reta final, preencha a data e as letras das provas")
    if siglas and not re.fullmatch(r"[A-Z](\+[A-Z])*", siglas):
        raise HTTPException(422, "Letras das provas: use o formato T+G")
    return RegrasPlano(
        data_fim=fim,
        fator_teoria=0.5 if meia_teoria else 1.0,
        foco_desde=foco,
        foco_siglas=siglas,
    )


@router.post("")
def criar(
    edital_id: int = Form(...),
    nome: str = Form(""),
    data_inicio: str = Form(...),
    minutos_seg: int = Form(120),
    minutos_ter: int = Form(120),
    minutos_qua: int = Form(120),
    minutos_qui: int = Form(120),
    minutos_sex: int = Form(120),
    minutos_sab: int = Form(180),
    minutos_dom: int = Form(0),
    incluir_lei_seca: bool = Form(False),
    ordem: str = Form(MODO_RODIZIO),
    minimo_semanal: bool = Form(False),
    trazer_progresso: bool = Form(False),
    revisao: str = Form(REVISAO_COMPLETA),
    data_fim: str = Form(""),
    meia_teoria: bool = Form(False),
    foco_desde: str = Form(""),
    foco_siglas: str = Form(""),
    paralela_id: str = Form(""),
    paralela_horas: int = Form(1, ge=1, le=10),
    db: Session = Depends(get_db),
):
    edital = db.get(Edital, edital_id)
    if not edital:
        raise HTTPException(404, "Edital não encontrado")
    if ordem not in (MODO_RODIZIO, MODO_TRILHA):
        raise HTTPException(422, f"Ordem invalida: {ordem}")
    if revisao not in (REVISAO_COMPLETA, REVISAO_ENXUTA):
        raise HTTPException(422, f"Revisão invalida: {revisao}")

    regras = _regras(data_inicio, data_fim, meia_teoria, foco_desde, foco_siglas)
    if paralela_id:
        if paralela_id not in {str(d.id) for d in edital.disciplinas}:
            raise HTTPException(422, "A disciplina da cota semanal não é deste edital")
        if ordem != MODO_TRILHA or not minimo_semanal:
            raise HTTPException(422, "A cota semanal pede a ordem Trilha com a cota das paralelas marcada")
        regras = regras or RegrasPlano(fator_teoria=1.0, foco_siglas="")
        regras.paralela_id = int(paralela_id)
        regras.paralela_horas = paralela_horas

    # lido ANTES de arquivar: e do plano ativo que o estudo ja feito vem
    anterior = plano_ativo(db) if trazer_progresso else None

    # so um plano ativo por vez: o anterior fica arquivado com o historico intacto
    db.execute(update(Plano).values(ativo=False))

    plano = Plano(
        edital_id=edital.id,
        edital=edital,
        nome=nome or edital.nome,
        data_inicio=date.fromisoformat(data_inicio),
        ativo=True,
        minutos_seg=minutos_seg,
        minutos_ter=minutos_ter,
        minutos_qua=minutos_qua,
        minutos_qui=minutos_qui,
        minutos_sex=minutos_sex,
        minutos_sab=minutos_sab,
        minutos_dom=minutos_dom,
        incluir_lei_seca=incluir_lei_seca,
    )
    db.add(plano)
    # guardado porque vale depois da criacao: a revisao enxuta e decidida a
    # cada meta concluida, nao so na hora de gerar o plano
    plano.opcoes = OpcoesPlano(ordem=ordem, minimo_semanal=minimo_semanal, revisao=revisao)
    plano.regras = regras
    db.flush()

    # O estudo ja feito vem como copia: o plano antigo nao perde nada, e o
    # novo nao recomeca do zero o que tem o mesmo nome nos dois editais.
    herdado = levar_historico(db, anterior, plano) if anterior else None

    metas, sobra = gerar_plano(
        plano,
        modo=ordem,
        minimo_semanal=minimo_semanal,
        feito=herdado.feito if herdado else None,
        ocupacao=herdado.ocupacao if herdado else None,
        revisao=revisao,
    )
    for meta in metas:
        meta.plano_id = plano.id
        db.add(meta)
    db.commit()

    # o redirect leva o resultado para a tela Hoje confirmar o que foi gerado
    destino = f"/?plano_criado={plano.id}"
    if sobra:
        destino += f"&sobra={len(sobra)}"
    if herdado:
        destino += f"&herdadas={herdado.metas}&sem_par={len(herdado.sem_par)}"
    return RedirectResponse(destino, status_code=303)


@router.post("/{plano_id}/replanejar", response_class=HTMLResponse)
def replanejar_plano(plano_id: int, request: Request, db: Session = Depends(get_db)):
    plano = db.get(Plano, plano_id)
    if not plano:
        raise HTTPException(404, "Plano não encontrado")

    resultado = replanejar(db, plano)
    db.commit()

    return templates.TemplateResponse(
        request,
        "partials/aviso_replanejamento.html",
        {"r": resultado},
    )


@router.post("/{plano_id}/ativar")
def ativar(plano_id: int, db: Session = Depends(get_db)):
    """Retoma um plano arquivado sem perder o historico do atual."""
    plano = db.get(Plano, plano_id)
    if not plano:
        raise HTTPException(404, "Plano não encontrado")
    db.execute(update(Plano).values(ativo=False))
    plano.ativo = True
    db.commit()
    return RedirectResponse("/", status_code=303)


@router.post("/{plano_id}/excluir")
def excluir(plano_id: int, db: Session = Depends(get_db)):
    """Apaga um plano arquivado e todo o historico dele (cascade nas metas).

    O plano ativo nunca e apagado por aqui — ative outro antes.
    """
    plano = db.get(Plano, plano_id)
    if not plano:
        raise HTTPException(404, "Plano não encontrado")
    if plano.ativo:
        raise HTTPException(400, "Ative outro plano antes de excluir o atual")

    db.delete(plano)
    db.commit()
    return RedirectResponse("/plano/novo", status_code=303)


@router.get("/lista")
def listar(db: Session = Depends(get_db)):
    planos = db.scalars(select(Plano).order_by(Plano.criado_em.desc()))
    ativo = plano_ativo(db)
    return [
        {
            "id": p.id,
            "nome": p.nome,
            "data_inicio": p.data_inicio.isoformat(),
            "ativo": bool(ativo and ativo.id == p.id),
        }
        for p in planos
    ]
