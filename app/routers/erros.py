"""Caderno de erros: registrar, revisar e ver onde a conta dói mais."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Assunto, Disciplina, Erro, MotivoErro
from app.routers.deps import plano_ativo, templates
from app.services import erros as motor

router = APIRouter(tags=["erros"])


def _assuntos_do_plano(db: Session, plano) -> list[Assunto]:
    return list(
        db.scalars(
            select(Assunto)
            .join(Disciplina, Disciplina.id == Assunto.disciplina_id)
            .where(Disciplina.edital_id == plano.edital_id)
            .order_by(Disciplina.ordem, Assunto.ordem)
        )
    )


@router.get("/erros", response_class=HTMLResponse)
def pagina(request: Request, db: Session = Depends(get_db)):
    plano = plano_ativo(db)
    if not plano:
        return RedirectResponse("/plano/novo", status_code=303)

    return templates.TemplateResponse(
        request,
        "erros.html",
        {
            "plano": plano,
            "edital": plano.edital,
            "p": motor.panorama(db, plano),
            "assuntos": _assuntos_do_plano(db, plano),
            "motivos": list(MotivoErro),
        },
    )


@router.post("/erros")
def criar(
    assunto_id: int = Form(...),
    motivo: str = Form(...),
    questao: str = Form(""),
    anotacao: str = Form(""),
    data_erro: str = Form(""),
    db: Session = Depends(get_db),
):
    plano = plano_ativo(db)
    if not plano:
        raise HTTPException(status_code=400, detail="Sem plano ativo")
    if db.get(Assunto, assunto_id) is None:
        raise HTTPException(status_code=404, detail="Assunto nao encontrado")
    try:
        escolhido = MotivoErro(motivo)
    except ValueError:
        raise HTTPException(status_code=422, detail=f"Motivo invalido: {motivo}")

    db.add(
        Erro(
            plano_id=plano.id,
            assunto_id=assunto_id,
            motivo=escolhido,
            questao=questao.strip()[:300],
            anotacao=anotacao.strip(),
            data=date.fromisoformat(data_erro) if data_erro else date.today(),
        )
    )
    db.commit()
    return RedirectResponse("/erros", status_code=303)


@router.post("/erros/{erro_id}/revisado")
def revisar(erro_id: int, db: Session = Depends(get_db)):
    erro = db.get(Erro, erro_id)
    if erro is None:
        raise HTTPException(status_code=404, detail="Erro nao encontrado")
    motor.marcar_revisado(db, erro)
    return RedirectResponse("/erros", status_code=303)


@router.post("/erros/{erro_id}/excluir")
def excluir(erro_id: int, db: Session = Depends(get_db)):
    erro = db.get(Erro, erro_id)
    if erro is None:
        raise HTTPException(status_code=404, detail="Erro nao encontrado")
    db.delete(erro)
    db.commit()
    return RedirectResponse("/erros", status_code=303)
