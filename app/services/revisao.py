"""Ciclos de revisao (repeticao espacada).

Quando uma meta de teoria ou exercicio e concluida, agendamos ate tres
revisoes futuras. O intervalo se adapta ao desempenho registrado: errou muito,
a revisao vem antes; acertou quase tudo, ela espera mais.
"""
from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Meta, Plano, StatusMeta, TipoMeta
from app.services.planner import horizonte

INTERVALOS_FRACO = (1, 4, 12)  # taxa de acerto < 60%
INTERVALOS_PADRAO = (1, 7, 30)  # sem registro de questoes ou 60-85%
INTERVALOS_FORTE = (2, 10, 40)  # taxa de acerto >= 85%

MINUTOS_REVISAO = (0.4, 0.3, 0.25)  # fracao do bloco original por ciclo
MINUTOS_MINIMO = 20
JANELA_BUSCA_DIAS = 7


def intervalos_por_desempenho(taxa: float | None) -> tuple[int, int, int]:
    if taxa is None:
        return INTERVALOS_PADRAO
    if taxa < 0.60:
        return INTERVALOS_FRACO
    if taxa >= 0.85:
        return INTERVALOS_FORTE
    return INTERVALOS_PADRAO


def taxa_da_meta(meta: Meta) -> float | None:
    """Taxa de acerto consolidada das sessoes da meta."""
    acertos = sum(s.acertos for s in meta.sessoes)
    total = sum(s.total_questoes for s in meta.sessoes)
    return acertos / total if total else None


def minutos_ocupados(db: Session, plano_id: int, dia: date) -> int:
    total = db.scalar(
        select(func.coalesce(func.sum(Meta.minutos), 0)).where(
            Meta.plano_id == plano_id,
            Meta.data == dia,
            Meta.status != StatusMeta.PULADA,
        )
    )
    return int(total or 0)


def primeiro_dia_com_espaco(
    db: Session, plano: Plano, alvo: date, minutos: int
) -> date:
    """Procura a partir de `alvo` um dia que ainda comporte a revisao.

    Se nenhum dia da janela tiver folga, devolve o alvo mesmo assim — o
    replanejamento resolve o excesso depois.
    """
    capacidade = plano.capacidade
    for offset in range(JANELA_BUSCA_DIAS + 1):
        dia = alvo + timedelta(days=offset)
        livre = capacidade[dia.weekday()] - minutos_ocupados(db, plano.id, dia)
        if livre >= minutos:
            return dia
    return alvo


def agendar_revisoes(db: Session, meta: Meta, hoje: date | None = None) -> list[Meta]:
    """Cria as revisoes de uma meta recem-concluida.

    Idempotente: se a meta ja tem revisoes agendadas, nao duplica.
    Revisoes que cairiam depois da prova sao descartadas.
    """
    if meta.tipo in (TipoMeta.REVISAO, TipoMeta.LEI_SECA):
        return []

    ja_existem = db.scalar(
        select(func.count(Meta.id)).where(Meta.origem_id == meta.id)
    )
    if ja_existem:
        return []

    hoje = hoje or date.today()
    plano = meta.plano
    limite = horizonte(plano)
    intervalos = intervalos_por_desempenho(taxa_da_meta(meta))

    criadas: list[Meta] = []
    for ciclo, (dias, fracao) in enumerate(zip(intervalos, MINUTOS_REVISAO), start=1):
        minutos = max(MINUTOS_MINIMO, int(meta.minutos * fracao))
        alvo = hoje + timedelta(days=dias)
        if limite and alvo > limite:
            break
        dia = primeiro_dia_com_espaco(db, plano, alvo, minutos)
        if limite and dia > limite:
            break

        revisao = Meta(
            plano_id=plano.id,
            assunto_id=meta.assunto_id,
            titulo=f"Revisao {ciclo} - {meta.rotulo}",
            tipo=TipoMeta.REVISAO,
            status=StatusMeta.PENDENTE,
            data=dia,
            minutos=minutos,
            ordem=50 + ciclo,
            origem_id=meta.id,
            ciclo=ciclo,
        )
        db.add(revisao)
        criadas.append(revisao)

    db.flush()
    return criadas
