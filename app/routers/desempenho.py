"""Painel de desempenho (pagina) e endpoints JSON para os graficos."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.routers.deps import plano_ativo, templates
from app.services import simulado as provas
from app.services import stats

router = APIRouter(tags=["desempenho"])


@router.get("/desempenho", response_class=HTMLResponse)
def pagina(request: Request, db: Session = Depends(get_db)):
    plano = plano_ativo(db)
    if not plano:
        return RedirectResponse("/plano/novo", status_code=303)

    return templates.TemplateResponse(
        request,
        "desempenho.html",
        {
            "plano": plano,
            "resumo": stats.resumo(db, plano),
            "disciplinas": stats.por_disciplina(db, plano),
            "piores": stats.por_assunto(db, plano),
            "tipos": stats.por_tipo(db, plano),
            "simulados": provas.historico(db),
        },
    )


@router.get("/api/desempenho")
def json_desempenho(db: Session = Depends(get_db)):
    """Consumido pelos graficos — e pronto pro bot do Telegram puxar depois."""
    plano = plano_ativo(db)
    if not plano:
        raise HTTPException(404, "Nenhum plano ativo")
    return {
        "resumo": stats.resumo(db, plano),
        "disciplinas": stats.por_disciplina(db, plano),
        "serie": stats.serie_diaria(db, plano),
        "tipos": stats.por_tipo(db, plano),
        "simulados": provas.historico(db),
    }
