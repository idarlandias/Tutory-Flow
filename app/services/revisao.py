"""Ciclos de revisao (repeticao espacada).

Quando uma meta de teoria ou exercicio e concluida, agendamos ate tres
revisoes futuras. O intervalo se adapta ao desempenho registrado: errou muito,
a revisao vem antes; acertou quase tudo, ela espera mais.
"""
from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Assunto, Meta, Plano, StatusMeta, TipoMeta
from app.services.planner import (
    FRACAO_DA_REVISAO,
    INTERVALOS_PADRAO,  # sem registro de questoes ou 60-85%
    JANELA_BUSCA_DIAS,
    MINUTOS_MINIMO_REVISAO,
    REVISAO_COMPLETA,
    REVISAO_ENXUTA,
    dia_aceita,
    gera_revisao,
    horizonte,
    minutos_da_revisao,
    quantas_revisoes,
    revisao_do_plano,
)

INTERVALOS_FRACO = (1, 4, 12)  # taxa de acerto < 60%
INTERVALOS_FORTE = (2, 10, 40)  # taxa de acerto >= 85%

# nomes antigos, mantidos para quem ja importava daqui
MINUTOS_REVISAO = FRACAO_DA_REVISAO  # fracao do bloco original por ciclo
MINUTOS_MINIMO = MINUTOS_MINIMO_REVISAO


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
    db: Session, plano: Plano, alvo: date, minutos: int, assunto: Assunto | None = None
) -> date:
    """Procura a partir de `alvo` um dia que ainda comporte a revisao.

    Se nenhum dia da janela tiver folga, devolve o alvo mesmo assim — o
    replanejamento resolve o excesso depois.
    """
    capacidade = plano.capacidade
    for offset in range(JANELA_BUSCA_DIAS + 1):
        dia = alvo + timedelta(days=offset)
        if not dia_aceita(plano, assunto, dia):
            continue
        livre = capacidade[dia.weekday()] - minutos_ocupados(db, plano.id, dia)
        if livre >= minutos:
            return dia
    return alvo


def modo_de_revisao(plano: Plano) -> str:
    """Completa (o padrao de sempre) ou enxuta, conforme escolhido no plano."""
    if revisao_do_plano(plano) == REVISAO_ENXUTA:
        return REVISAO_ENXUTA
    return REVISAO_COMPLETA


def agendar_revisoes(db: Session, meta: Meta, hoje: date | None = None) -> list[Meta]:
    """Cria as revisoes de uma meta recem-concluida.

    Idempotente: se a meta ja tem revisoes agendadas, nao duplica.
    Revisoes que cairiam depois da prova sao descartadas.

    No plano de revisao enxuta, so o bloco de EXERCICIO gera revisao. Como
    cada assunto tem um exercicio depois da teoria, isso da tres revisoes
    por assunto em vez de tres por bloco — a carga de revisao cai de cerca
    de metade do tempo de estudo para perto de um quarto.
    """
    if meta.simulado_chave or not gera_revisao(meta.tipo, modo_de_revisao(meta.plano)):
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
    for ciclo, dias in enumerate(intervalos[: quantas_revisoes(plano)], start=1):
        minutos = minutos_da_revisao(meta.minutos, ciclo)
        alvo = hoje + timedelta(days=dias)
        if limite and alvo > limite:
            break
        dia = primeiro_dia_com_espaco(db, plano, alvo, minutos, meta.assunto)
        if limite and dia > limite:
            break
        if not dia_aceita(plano, meta.assunto, dia):
            continue  # dia de prova, ou reta final que nao e deste assunto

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
