"""Aba de cronograma: as datas do concurso sem abrir o PDF do edital."""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import ItemChecklist
from app.routers.deps import plano_ativo, templates
from app.services import concursos
from app.services import cronograma as motor

router = APIRouter(tags=["cronograma"])


@router.get("/cronograma", response_class=HTMLResponse)
def pagina(request: Request, db: Session = Depends(get_db)):
    plano = plano_ativo(db)
    if not plano:
        return RedirectResponse("/plano/novo", status_code=303)

    edital = plano.edital
    agenda = motor.agenda(edital)
    prova = agenda.get("prova")
    inicio = prova.evento.inicio if prova else None
    dia = inicio.date() if hasattr(inicio, "date") else inicio
    return templates.TemplateResponse(
        request,
        "cronograma.html",
        {
            "plano": plano,
            "edital": edital,
            "agenda": agenda,
            "horarios": concursos.horarios_da_prova(db, edital, dia),
        },
    )


@router.post("/cronograma/item/{item_id}", response_class=HTMLResponse)
def alternar(item_id: int, request: Request, db: Session = Depends(get_db)):
    """Marca ou desmarca uma providencia.

    Devolve a linha trocada no lugar e, fora de banda, o contador de pendencias
    e o "x/y" do cartao. Um clique atualiza os tres pontos sem recarregar.
    """
    item = db.get(ItemChecklist, item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Providencia não encontrada")

    item.feito = not item.feito
    item.feito_em = datetime.now() if item.feito else None
    db.commit()
    db.refresh(item)

    plano = plano_ativo(db)
    return templates.TemplateResponse(
        request,
        "partials/checklist_resposta.html",
        {
            "item": item,
            "agenda": motor.agenda(plano.edital) if plano else {},
        },
    )

