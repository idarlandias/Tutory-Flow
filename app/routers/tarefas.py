"""O que outros programas chamam: o Cloud Scheduler, para cobrar, e o bot do
Telegram, para ler o dia e registrar a meta feita.

Fica fora do HTTP Basic (o Cloud Scheduler nao fala Basic) e e protegido pelo
segredo do cabecalho X-Tutory-Cron. Sem TUTORY_CRON_TOKEN configurado o
endpoint responde 404: melhor nao existir do que existir aberto.
"""
from __future__ import annotations

import logging
import secrets

from fastapi import APIRouter, Depends, Header, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import Meta, StatusMeta
from app.routers.deps import metas_atrasadas, metas_do_dia, plano_ativo
from app.services import cobranca as servico
from app.services import conclusao, para_bot

log = logging.getLogger("tutory")

router = APIRouter(prefix="/tarefas", tags=["tarefas"])


def _confere_token(recebido: str | None, esperado: str, recusa: int = 403) -> None:
    if not esperado:
        # 404 e proposital: nao conta para quem sonda que a rota existe
        raise HTTPException(status_code=404, detail="Não encontrado")
    # em bytes: compare_digest estoura com texto fora do ASCII
    if not recebido or not secrets.compare_digest(recebido.encode(), esperado.encode()):
        raise HTTPException(status_code=recusa, detail="Token invalido")


@router.post("/cobranca")
def cobrar(
    x_tutory_cron: str | None = Header(default=None),
    forcar: bool = False,
    db: Session = Depends(get_db),
):
    _confere_token(x_tutory_cron, settings.cron_token)
    resultado = servico.enviar(db, forcar=forcar)
    # a mensagem inteira nao volta na resposta: ela vai para o log do Cloud Run,
    # e resposta de cron nao e lugar de despejar conteudo
    return {k: v for k, v in resultado.items() if k != "mensagem"}


@router.get("/estudo")
def estudo_para_o_bot(
    resposta: Response,
    x_tutory_token: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    """O que estudar e o que esta atrasado, para o bot do Telegram. So leitura."""
    _confere_token(x_tutory_token, settings.bot_token, recusa=401)
    resposta.headers["Cache-Control"] = "no-store"
    hoje = para_bot.dia_local()
    try:
        plano = plano_ativo(db)
        metas = metas_do_dia(db, plano, hoje) if plano else []
        atrasadas = metas_atrasadas(db, plano, hoje) if plano else []
        return para_bot.montar(db, plano, metas, atrasadas, hoje)
    except SQLAlchemyError:
        # nunca responder 200 vazio aqui: o bot diria "nada atrasado" por engano
        log.exception("banco falhou na leitura do bot")
        raise HTTPException(status_code=503, detail="Banco indisponível") from None


class Feito(BaseModel):
    id: int = Field(ge=1, le=2**31 - 1)
    minutos: int | None = Field(default=None, ge=1, le=600)


def _so_o_bot(x_tutory_token: str | None = Header(default=None)) -> None:
    """Como dependencia, e nao no corpo da rota: assim a chave e conferida
    antes dos dados, e quem nao tem chave nao descobre nem o formato."""
    _confere_token(x_tutory_token, settings.bot_token, recusa=401)


@router.post("/concluir", dependencies=[Depends(_so_o_bot)])
def concluir_pelo_bot(feito: Feito, db: Session = Depends(get_db)):
    """A unica escrita que a chave do bot alcanca: concluir meta de hoje ou
    atrasada do plano ativo. Repetir a chamada nao registra duas vezes."""
    try:
        plano = plano_ativo(db)
        meta = db.get(Meta, feito.id)
        if not conclusao.pode_pelo_bot(meta, plano.id if plano else None, para_bot.dia_local()):
            raise HTTPException(status_code=404, detail="Meta não encontrada")
        revisoes = conclusao.concluir_uma_vez(db, meta, feito.minutos or 0)
        if revisoes is None and meta.status != StatusMeta.CONCLUIDA:
            raise HTTPException(status_code=409, detail="Meta pulada")
        return {
            "situacao": "ja_concluida" if revisoes is None else "concluida",
            "assunto": para_bot.nome_da_meta(meta),
            "minutos": sum(s.minutos for s in meta.sessoes),
            "revisoes": len(revisoes or []),
        }
    except SQLAlchemyError:
        db.rollback()
        log.exception("banco falhou no registro do bot")
        raise HTTPException(status_code=503, detail="Banco indisponível") from None
