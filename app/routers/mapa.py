"""Mapa das provas: datas, minimos e como cada banca cobra."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.routers.deps import plano_ativo, templates
from app.services import mapa as motor

router = APIRouter(tags=["mapa"])


@router.get("/mapa", response_class=HTMLResponse)
def pagina(request: Request, db: Session = Depends(get_db)):
    # A tela nao depende de plano (os dados vem de arquivo): abre mesmo antes
    # de existir um. O plano so entra para o nome aparecer no cabecalho.
    dados = motor.carregar()
    return templates.TemplateResponse(
        request,
        "mapa.html",
        {
            "plano": plano_ativo(db),
            "hoje": date.today(),
            "grupos": motor.linha_do_tempo(),
            "provas": dados["provas"],
            "bancas": dados["bancas"],
        },
    )
