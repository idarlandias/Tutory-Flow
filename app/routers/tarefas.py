"""Endpoint que o Cloud Scheduler chama para acordar o app e cobrar.

Fica fora do HTTP Basic (o Cloud Scheduler nao fala Basic) e e protegido pelo
segredo do cabecalho X-Tutory-Cron. Sem TUTORY_CRON_TOKEN configurado o
endpoint responde 404: melhor nao existir do que existir aberto.
"""
from __future__ import annotations

import secrets

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.services import cobranca as servico

router = APIRouter(prefix="/tarefas", tags=["tarefas"])


def _confere_token(recebido: str | None) -> None:
    if not settings.cron_token:
        # 404 e proposital: nao conta para quem sonda que a rota existe
        raise HTTPException(status_code=404, detail="Não encontrado")
    if not recebido or not secrets.compare_digest(recebido, settings.cron_token):
        raise HTTPException(status_code=403, detail="Token invalido")


@router.post("/cobranca")
def cobrar(
    x_tutory_cron: str | None = Header(default=None),
    forcar: bool = False,
    db: Session = Depends(get_db),
):
    _confere_token(x_tutory_cron)
    resultado = servico.enviar(db, forcar=forcar)
    # a mensagem inteira nao volta na resposta: ela vai para o log do Cloud Run,
    # e resposta de cron nao e lugar de despejar conteudo
    return {k: v for k, v in resultado.items() if k != "mensagem"}
