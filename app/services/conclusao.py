"""Concluir uma meta: o que a tela e o bot do Telegram fazem igual.

Uma funcao so, de proposito: se cada porta tivesse a sua, o estudo registrado
pelo bot deixaria de agendar revisao ou de contar tempo quando a regra mudasse
so de um lado.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import Meta, MetaSimulado, Plano, Sessao, StatusMeta
from app.services.revisao import agendar_revisoes


def concluir(
    db: Session, meta: Meta, minutos: int = 0, acertos: int = 0, total_questoes: int = 0,
    nota: str = "",
) -> list[Meta]:
    """Marca, registra o tempo e agenda as revisoes. Devolve as revisoes criadas."""
    meta.status = StatusMeta.CONCLUIDA
    meta.concluida_em = datetime.now()
    db.add(
        Sessao(
            meta_id=meta.id,
            minutos=minutos or meta.minutos,
            acertos=acertos,
            total_questoes=total_questoes,
            nota=nota,
        )
    )
    db.flush()
    db.refresh(meta)
    revisoes = agendar_revisoes(db, meta)
    db.commit()
    db.refresh(meta)
    return revisoes


def dar_baixa_no_simulado(db: Session, plano: Plano | None, chave: str, minutos: int) -> Meta | None:
    """Entregou o simulado: a meta dele no plano fecha sozinha.

    So a da vez (ate uma semana adiante): fazer em janeiro a prova marcada para
    marco e treino, e nao dispensa a de marco. Os acertos ficam no simulado, que
    tem a regra de pontos da propria prova.
    """
    if plano is None:
        return None
    meta = db.scalar(
        select(Meta)
        .join(MetaSimulado)
        .where(
            Meta.plano_id == plano.id,
            Meta.status == StatusMeta.PENDENTE,
            Meta.data <= date.today() + timedelta(days=7),
            MetaSimulado.chave == chave,
        )
        .order_by(Meta.data, Meta.id)
        .limit(1)
    )
    if meta is not None:
        meta.status = StatusMeta.CONCLUIDA
        meta.concluida_em = datetime.now()
        db.add(Sessao(meta_id=meta.id, minutos=max(1, minutos)))
        db.flush()
    return meta


def pode_pelo_bot(meta: Meta | None, plano_id: int | None, hoje: date) -> bool:
    """So o plano ativo e so o que ja era para ter sido feito: a chave do bot
    nao adianta o futuro nem mexe em plano arquivado."""
    return bool(meta and meta.plano_id == plano_id and meta.data <= hoje)


def concluir_uma_vez(db: Session, meta: Meta, minutos: int = 0) -> list[Meta] | None:
    """Como `concluir`, mas so se ainda estiver pendente; None se ja nao estava.

    Quem decide e o UPDATE, nao uma leitura antes dele: dois toques seguidos no
    botao, ou o bot repetindo depois de um timeout, contariam o tempo dobrado.
    """
    mudou = db.execute(
        update(Meta)
        .where(Meta.id == meta.id, Meta.status == StatusMeta.PENDENTE)
        .values(status=StatusMeta.CONCLUIDA)
        .execution_options(synchronize_session=False)
    ).rowcount
    if not mudou:
        db.rollback()
        db.refresh(meta)
        return None
    return concluir(db, meta, minutos)
