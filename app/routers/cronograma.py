"""Aba de cronograma: as datas do concurso sem abrir o PDF do edital."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.routers.deps import plano_ativo, templates
from app.services import cronograma as motor

router = APIRouter(tags=["cronograma"])


@router.get("/cronograma", response_class=HTMLResponse)
def pagina(request: Request, db: Session = Depends(get_db)):
    plano = plano_ativo(db)
    if not plano:
        return RedirectResponse("/plano/novo", status_code=303)

    edital = plano.edital
    return templates.TemplateResponse(
        request,
        "cronograma.html",
        {
            "plano": plano,
            "edital": edital,
            "agenda": motor.agenda(edital),
        },
    )
