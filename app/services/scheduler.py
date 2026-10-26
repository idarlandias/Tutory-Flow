"""Replanejamento automatico.

Atrasou? Em vez de empurrar o atraso pra frente pra sempre, redistribuimos
todas as metas pendentes (atrasadas + futuras) a partir de hoje, preservando a
ordem pedagogica original e respeitando a capacidade de cada dia.

Regra firme: depois de reorganizar, NENHUMA meta pendente fica com data no
passado. O que nao cabe ate a prova e empilhado nos dias seguintes a ela e
contado em `nao_couberam` — fica visivel como fora de alcance, em vez de
voltar como atraso que o usuario nao tem como quitar.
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
    # ultimo dia ocupado DEPOIS da prova, quando a fila nao cabeu no horizonte
    fim_excedente: date | None = None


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

    # Maior janela que um dia qualquer da semana oferece. Meta maior que isso
    # nao cabe em dia nenhum — sem este teto o laco abaixo giraria pra sempre
    # procurando um dia que nunca vem.
    teto = (max(capacidade) - reserva) if capacidade else 0

    movidas = 0
    nao_couberam = 0
    dia = hoje
    ultimo_dia: date | None = None
    fim_excedente: date | None = None
    indice = 0

    while indice < len(fila):
        bruto = capacidade[dia.weekday()]
        disponivel = (bruto - reserva if bruto > 0 else 0) - ocupacao.get(dia, 0)
        ordem = 0
        colocou = False

        while indice < len(fila) and disponivel >= fila[indice].minutos:
            meta = fila[indice]
            if meta.data != dia:
                meta.data = dia
                movidas += 1
            meta.ordem = ordem
            disponivel -= meta.minutos
            ocupacao[dia] = ocupacao.get(dia, 0) + meta.minutos
            if limite and dia > limite:
                nao_couberam += 1
                fim_excedente = dia
            else:
                ultimo_dia = dia
            colocou = True
            ordem += 1
            indice += 1

        # Bloco maior que qualquer dia do plano: vai sozinho neste dia, mesmo
        # estourando a capacidade. Deixar no passado seria pior — o atraso
        # ficaria na tela sem nada que o usuario pudesse fazer.
        if not colocou and indice < len(fila) and fila[indice].minutos > teto:
            meta = fila[indice]
            if meta.data != dia:
                meta.data = dia
                movidas += 1
            meta.ordem = 0
            ocupacao[dia] = ocupacao.get(dia, 0) + meta.minutos
            if limite and dia > limite:
                nao_couberam += 1
                fim_excedente = dia
            else:
                ultimo_dia = dia
            indice += 1

        dia += timedelta(days=1)

    # A lei seca acompanha o plano ate a prova; depois dela nao faz sentido.
    _reemitir_lei_seca(db, plano, hoje, ultimo_dia)
    db.flush()

    return ResultadoReplanejamento(
        movidas=movidas,
        atrasadas=atrasadas,
        nao_couberam=nao_couberam,
        novo_fim=ultimo_dia,
        fim_excedente=fim_excedente,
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
