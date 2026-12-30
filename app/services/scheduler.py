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
from functools import partial

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Meta, Plano, StatusMeta, TipoMeta
from app.services.planner import (
    dia_aceita,
    dia_da_meta,
    guardar_lugar_das_revisoes,
    horizonte,
    minutos_lei_seca,
    proximo_da_fila,
    quantas_revisoes,
    revisao_do_plano,
)


@dataclass
class ResultadoReplanejamento:
    movidas: int
    atrasadas: int
    nao_couberam: int
    novo_fim: date | None
    # ultimo dia ocupado DEPOIS da prova, quando a fila nao cabeu no horizonte
    fim_excedente: date | None = None
    # plano com ultimo dia escolhido: o que nao coube sai do plano
    dispensadas: int = 0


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
    if plano.opcoes and plano.opcoes.ordem == "metodo":
        from app.services import metodo

        return metodo.replanejar(db, plano, hoje)
    limite = horizonte(plano)
    capacidade = plano.capacidade
    reserva = minutos_lei_seca(plano)
    # Plano novo guarda no calendario o tempo das revisoes que ainda vao
    # nascer (ver planner.guardar_lugar_das_revisoes). Sem repetir isso aqui,
    # o primeiro replanejamento encheria todo dia de novo e a folga sumia.
    revisao = revisao_do_plano(plano)
    guardado: dict[date, int] = {}

    pendentes = metas_pendentes(db, plano.id)
    # lei seca e um lembrete diario fixo: nao entra no rodizio
    fila = [m for m in pendentes if m.tipo != TipoMeta.LEI_SECA and not m.simulado_chave]
    simulados = [m for m in pendentes if m.simulado_chave]
    # conta TODA pendente atrasada, lei seca inclusive. Contar so a fila fazia
    # o aviso dizer "0 estavam atrasadas" com 25 atrasos na tela de Hoje.
    atrasadas = sum(1 for m in pendentes if m.data < hoje)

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

    # Simulado tem dia marcado: o estudo e que se arruma em volta dele.
    movidas = _acomodar_simulados(plano, simulados, hoje, limite)
    dispensadas = nao_couberam = sum(1 for m in simulados if m.status == StatusMeta.PULADA)
    for meta in simulados:
        if meta.status == StatusMeta.PENDENTE:
            ocupacao[meta.data] = ocupacao.get(meta.data, 0) + meta.minutos

    # Maior janela que um dia qualquer da semana oferece. Meta maior que isso
    # nao cabe em dia nenhum — sem este teto o laco abaixo giraria pra sempre
    # procurando um dia que nunca vem.
    teto = (max(capacidade) - reserva) if capacidade else 0

    dia = hoje
    ultimo_dia: date | None = None
    fim_excedente: date | None = None
    com_regras = plano.regras is not None

    while fila:
        if com_regras and dia > limite:
            # Ultimo dia e ultimo dia: em vez de empilhar depois dele, a meta
            # vira "pulada". Continua no historico, sem virar atraso.
            for meta in fila:
                meta.status = StatusMeta.PULADA
            dispensadas += len(fila)
            nao_couberam += len(fila)
            break
        bruto = capacidade[dia.weekday()]
        disponivel = (
            (bruto - reserva if bruto > 0 else 0) - ocupacao.get(dia, 0) - guardado.get(dia, 0)
        )
        ordem = 0
        colocou = False

        while True:
            i = proximo_da_fila(plano, [m.assunto for m in fila], dia,
                                lambda k: _cabe(plano, fila, k, dia, disponivel, teto))
            if i is None or disponivel < fila[i].minutos:
                break
            meta = fila.pop(i)
            if meta.data != dia:
                meta.data = dia
                movidas += 1
            meta.ordem = ordem
            disponivel -= meta.minutos
            ocupacao[dia] = ocupacao.get(dia, 0) + meta.minutos
            guardar_lugar_das_revisoes(
                guardado, dia, meta.minutos, meta.tipo, revisao, capacidade, limite,
                partial(dia_aceita, plano, meta.assunto), quantas_revisoes(plano),
            )
            if limite and dia > limite:
                nao_couberam += 1
                fim_excedente = dia
            else:
                ultimo_dia = dia
            colocou = True
            ordem += 1

        # Bloco maior que qualquer dia do plano: vai sozinho neste dia, mesmo
        # estourando a capacidade. Deixar no passado seria pior — o atraso
        # ficaria na tela sem nada que o usuario pudesse fazer.
        if not colocou and i is not None and fila[i].minutos > teto:
            meta = fila.pop(i)
            if meta.data != dia:
                meta.data = dia
                movidas += 1
            meta.ordem = 0
            ocupacao[dia] = ocupacao.get(dia, 0) + meta.minutos
            guardar_lugar_das_revisoes(
                guardado, dia, meta.minutos, meta.tipo, revisao, capacidade, limite,
                partial(dia_aceita, plano, meta.assunto), quantas_revisoes(plano),
            )
            if limite and dia > limite:
                nao_couberam += 1
                fim_excedente = dia
            else:
                ultimo_dia = dia

        dia += timedelta(days=1)

    # A lei seca acompanha o plano ate a prova; depois dela nao faz sentido.
    _reemitir_lei_seca(db, plano, hoje, limite if com_regras else ultimo_dia)
    db.flush()

    return ResultadoReplanejamento(
        movidas=movidas,
        atrasadas=atrasadas,
        nao_couberam=nao_couberam,
        novo_fim=ultimo_dia,
        fim_excedente=fim_excedente,
        dispensadas=dispensadas,
    )


def _cabe(plano: Plano, fila: list[Meta], k: int, dia: date, livre: int, teto: int) -> bool:
    """Se a meta `k` da fila pode ir para `dia`.

    Com reta final a materia tem dia para acabar, entao a sobra do dia nao se
    perde: se o bloco da vez nao cabe, entra o proximo que couber. So nao se
    fura a ordem dentro do assunto (o exercicio continua depois da teoria).
    """
    meta = fila[k]
    if not dia_da_meta(plano, meta, dia):
        return False
    if not plano.reta or meta.minutos > teto:
        return True
    return meta.minutos <= livre and (meta.tipo == TipoMeta.REVISAO or not any(
        m.assunto_id == meta.assunto_id for m in fila[:k] if m.tipo != TipoMeta.REVISAO
    ))


def _acomodar_simulados(
    plano: Plano, simulados: list[Meta], hoje: date, limite: date | None
) -> int:
    """Simulado que ficou para tras vai para o mesmo dia da semana seguinte.

    Prova inteira so cabe no dia em que ele tem horas: jogar o de sabado para a
    segunda estouraria a noite. Sem dia livre ate o fim do plano, vira pulada.
    """
    ocupados = {m.data for m in simulados if m.data >= hoje}
    movidos = 0
    for meta in simulados:
        if meta.data >= hoje:
            continue
        dia = meta.data
        while dia < hoje or dia in ocupados:
            dia += timedelta(days=7)
        if (limite and dia > limite) or not dia_aceita(plano, None, dia):
            meta.status = StatusMeta.PULADA
            continue
        meta.data = dia
        ocupados.add(dia)
        movidos += 1
    return movidos


def _reemitir_lei_seca(
    db: Session, plano: Plano, hoje: date, ate: date | None
) -> None:
    """Realinha os lembretes de lei seca ao novo intervalo do plano.

    Lembrete diario nao se acumula: nao ha o que "quitar" numa lei seca de
    tres semanas atras. Por isso TODA pendente e descartada — inclusive a
    ATRASADA, que antes ficava para tras (o filtro era `data >= hoje`) e
    mantinha o contador de atraso aceso depois de cada reorganizar. A serie
    renasce de hoje ate o fim do plano. Concluida nao se toca: e historico.
    """
    antigas = list(
        db.scalars(
            select(Meta).where(
                Meta.plano_id == plano.id,
                Meta.tipo == TipoMeta.LEI_SECA,
                Meta.status == StatusMeta.PENDENTE,
            )
        )
    )
    for meta in antigas:
        db.delete(meta)
    db.flush()

    # Sem lei seca ligada (ou sem plano que caiba), o que havia de pendente
    # ja foi apagado acima — e e exatamente isso que se quer: nada atrasado.
    if not plano.incluir_lei_seca or not ate:
        return

    from app.services.planner import metas_lei_seca

    for meta in metas_lei_seca(plano, hoje, ate):
        db.add(meta)
