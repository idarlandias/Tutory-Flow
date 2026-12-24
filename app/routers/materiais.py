"""Cadastro dos links de material de cada assunto.

O modelo sempre teve `material_url` e `questoes_url`, e a meta do dia ja mostra
os botoes "Aula / PDF" e "Questoes" quando eles existem — mas nao havia por
onde preencher sem editar YAML na mao. Esta tela e esse "por onde".
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Assunto, Disciplina, Meta
from app.routers.deps import plano_ativo, templates

router = APIRouter(tags=["materiais"])

ESQUEMAS_ACEITOS = ("http://", "https://")


@router.get("/materiais", response_class=HTMLResponse)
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

    total = sum(len(d.assuntos) for d in disciplinas)
    com_aula = sum(1 for d in disciplinas for a in d.assuntos if a.material_url)
    com_questoes = sum(1 for d in disciplinas for a in d.assuntos if a.questoes_url)

    return templates.TemplateResponse(
        request,
        "materiais.html",
        {
            "plano": plano,
            "disciplinas": disciplinas,
            "total": total,
            "com_aula": com_aula,
            "com_questoes": com_questoes,
        },
    )


@router.post("/assuntos/{assunto_id}/links", response_class=HTMLResponse)
def salvar(
    assunto_id: int,
    request: Request,
    material_url: str = Form(""),
    questoes_url: str = Form(""),
    db: Session = Depends(get_db),
):
    """Grava os dois links de um assunto e devolve a linha atualizada."""
    assunto = db.get(Assunto, assunto_id)
    if not assunto:
        raise HTTPException(404, "Assunto não encontrado")

    material_url = material_url.strip()
    questoes_url = questoes_url.strip()

    for valor in (material_url, questoes_url):
        if valor and not valor.startswith(ESQUEMAS_ACEITOS):
            raise HTTPException(400, "O link precisa começar com http:// ou https://")

    assunto.material_url = material_url
    assunto.questoes_url = questoes_url
    db.commit()
    db.refresh(assunto)

    # quantas metas passam a ter link a partir de agora
    metas = db.scalar(
        select(func.count(Meta.id)).where(Meta.assunto_id == assunto.id)
    )

    return templates.TemplateResponse(
        request,
        "partials/assunto_links.html",
        {"a": assunto, "salvo": True, "metas": metas or 0},
    )
