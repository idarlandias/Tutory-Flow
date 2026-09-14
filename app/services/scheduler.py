"""Replanejamento automatico.

Atrasou? Em vez de empurrar o atraso pra frente pra sempre, redistribuimos
todas as metas pendentes (atrasadas + futuras) a partir de hoje, preservando a
ordem pedagogica original e respeitando a capacidade de cada dia.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Meta, Plano, StatusMeta, TipoMeta
from app.services.planner import horizonte, minutos_lei_seca


@dataclass
class ResultadoReplanejamento:
    movidas: int
    atrasadas: int
    nao_couberam: int
    novo_fim: date | None


def metas_pendentes(db: Session, plano_id: int) -> list[Meta]:
    return list(
        db.scalars(
            select(Meta)
            .where(Meta.plano_id == plano_id, Meta.status == StatusMeta.PENDENTE)
            .order_by(Meta.data, Meta.ordem, Meta.id)
        )
    )


def replanejar(
    db: Session, plano: Plano, hoje: date | None = None
) -> ResultadoReplanejamento:
    """Redistribui as metas pendentes do plano a partir de hoje."""
    hoje = hoje or date.today()
    limite = horizonte(plano)
    capacidade = plano.capacidade
    reserva = minutos_lei_seca(plano)

    pendentes = metas_pendentes(db, plano.id)
    # lei seca e um lembrete diario fixo: nao entra no rodizio
    fila = [m for m in pendentes if m.tipo != TipoMeta.LEI_SECA]
    atrasadas = sum(1 for m in fila if m.data < hoje)

    # minutos ja comprometidos por metas concluidas (historico nao se mexe)
    ocupacao: dict[date, int] = {}
    concluidas = db.scalars(
        select(Meta).where(
            Meta.plano_id == plano.id,
            Meta.status == StatusMeta.CONCLUIDA,
            Meta.data >= hoje,
        )
    )
    for meta in concluidas:
        ocupacao[meta.data] = ocupacao.get(meta.data, 0) + meta.minutos

    movidas = 0
    nao_couberam = 0
    dia = hoje
    ultimo_dia: date | None = None
    indice = 0

    while indice < len(fila):
        if limite and dia > limite:
            nao_couberam = len(fila) - indice
            break

        bruto = capacidade[dia.weekday()]
        disponivel = (bruto - reserva if bruto > 0 else 0) - ocupacao.get(dia, 0)
        ordem = 0

        while indice < len(fila) and disponivel >= fila[indice].minutos:
            meta = fila[indice]
            if meta.data != dia:
                meta.data = dia
                movidas += 1
            meta.ordem = ordem
            disponivel -= meta.minutos
            ocupacao[dia] = ocupacao.get(dia, 0) + meta.minutos
            ultimo_dia = dia
            ordem += 1
            indice += 1

        dia += timedelta(days=1)

    _reemitir_lei_seca(db, plano, hoje, ultimo_dia)
    db.flush()

    return ResultadoReplanejamento(
        movidas=movidas,
        atrasadas=atrasadas,
        nao_couberam=nao_couberam,
        novo_fim=ultimo_dia,
    )


def _reemitir_lei_seca(
    db: Session, plano: Plano, hoje: date, ate: date | None
) -> None:
    """Realinha os lembretes de lei seca ao novo intervalo do plano."""
    if not plano.incluir_lei_seca or not ate:
        return

    antigas = list(
        db.scalars(
            select(Meta).where(
                Meta.plano_id == plano.id,
                Meta.tipo == TipoMeta.LEI_SECA,
                Meta.status == StatusMeta.PENDENTE,
                Meta.data >= hoje,
            )
        )
    )
    for meta in antigas:
        db.delete(meta)
    db.flush()

    from app.services.planner import metas_lei_seca

    for meta in metas_lei_seca(plano, hoje, ate):
        db.add(meta)
