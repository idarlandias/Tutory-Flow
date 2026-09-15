"""Tela de apostas: o que a banca deve cobrar em 29/11.

Fecha o circuito da analise das provas anteriores. Ate aqui a medicao virava
hora de estudo e sumia de vista; aqui ela vira previsao explicita, com nome,
numero e nivel de confianca — que da pra conferir depois da prova.
"""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.routers.deps import plano_ativo, templates
from app.services import apostas as motor

router = APIRouter(tags=["apostas"])


@router.get("/apostas", response_class=HTMLResponse)
def pagina(request: Request, db: Session = Depends(get_db)):
    plano = plano_ativo(db)
    if not plano:
        return RedirectResponse("/plano/novo", status_code=303)

    edital = plano.edital
    todas = motor.apostas_do_edital(edital)
    cheias = [a for a in todas if a.questoes >= motor.CORTE_APOSTA]
    restantes = [a for a in todas if a.questoes < motor.CORTE_APOSTA and a.assunto.provas]

    dias = (edital.data_prova - date.today()).days if edital.data_prova else None

    return templates.TemplateResponse(
        request,
        "apostas.html",
        {
            "plano": plano,
            "edital": edital,
            "cartao": motor.cartao(edital),
            "apostas": cheias,
            "restantes": restantes,
            "disciplinas": motor.por_disciplina(edital),
            "dias": dias,
        },
    )
