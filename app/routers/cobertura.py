"""Aba de cobertura: quanto do edital ja foi estudado e o que falta."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.routers.deps import plano_ativo, templates
from app.services import cobertura as motor

router = APIRouter(tags=["cobertura"])


@router.get("/cobertura", response_class=HTMLResponse)
def pagina(request: Request, db: Session = Depends(get_db)):
    plano = plano_ativo(db)
    if not plano:
        return RedirectResponse("/plano/novo", status_code=303)

    return templates.TemplateResponse(
        request,
        "cobertura.html",
        {
            "plano": plano,
            "edital": plano.edital,
            "p": motor.panorama(db, plano),
        },
    )
