"""Trilha (onde voce esta na materia) e Concursos (as provas lado a lado)."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.routers.deps import plano_ativo, templates
from app.services import concursos
from app.services import trilha as motor

router = APIRouter(tags=["trilha"])


@router.get("/trilha", response_class=HTMLResponse)
def pagina_trilha(request: Request, db: Session = Depends(get_db)):
    plano = plano_ativo(db)
    if not plano:
        return RedirectResponse("/plano/novo", status_code=303)
    return templates.TemplateResponse(
        request,
        "trilha.html",
        {"plano": plano, "hoje": date.today(), "t": motor.panorama(db, plano)},
    )


@router.get("/concursos", response_class=HTMLResponse)
def pagina_concursos(request: Request, db: Session = Depends(get_db)):
    """Nao exige plano ativo: e a tela para decidir o que estudar, e pode ser
    aberta antes de existir plano."""
    plano = plano_ativo(db)
    return templates.TemplateResponse(
        request,
        "concursos.html",
        {
            "plano": plano,
            "hoje": date.today(),
            "cartoes": concursos.painel(db),
            "prazos": concursos.proximos_prazos(db),
            "comparativo": concursos.comparativo(db, plano.edital if plano else None),
        },
    )
