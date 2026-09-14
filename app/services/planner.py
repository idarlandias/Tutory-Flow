"""Geracao do plano de estudos.

Transforma o edital (disciplinas > assuntos, com peso) numa fila de blocos
intercalados e distribui esses blocos no calendario respeitando os minutos
disponiveis em cada dia da semana.

As funcoes aqui sao puras o suficiente para serem testadas sem subir o app:
recebem objetos de dominio e devolvem metas ainda nao persistidas.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from app.models import Assunto, Disciplina, Meta, Plano, StatusMeta, TipoMeta

BLOCO_MAX_MIN = 60  # nenhum bloco de teoria passa de 1h
BLOCO_MIN_MIN = 25  # sobra menor que isso vira apendice do bloco anterior
BLOCO_EXERCICIO_MIN = 45
HORIZONTE_MAX_DIAS = 400  # trava de seguranca contra loop infinito
HORIZONTE_PADRAO_DIAS = 180  # usado quando o edital nao tem data de prova futura


@dataclass
class Bloco:
    """Unidade de estudo antes de ganhar uma data."""

    assunto: Assunto
    tipo: TipoMeta
    minutos: int
    titulo: str = ""


def blocos_do_assunto(assunto: Assunto) -> list[Bloco]:
    """Quebra um assunto em blocos de teoria (<= 1h) + 1 bloco de exercicio."""
    total = int(round(assunto.horas_teoria * 60))
    blocos: list[Bloco] = []
    restante = total

    while restante > 0:
        if restante <= BLOCO_MAX_MIN + BLOCO_MIN_MIN:
            # evita deixar um rabicho de 10 min: o ultimo bloco absorve a sobra
            blocos.append(Bloco(assunto, TipoMeta.TEORIA, restante))
            restante = 0
        else:
            blocos.append(Bloco(assunto, TipoMeta.TEORIA, BLOCO_MAX_MIN))
            restante -= BLOCO_MAX_MIN

    blocos.append(Bloco(assunto, TipoMeta.EXERCICIO, BLOCO_EXERCICIO_MIN))
    return blocos


def fila_ponderada(disciplinas: list[Disciplina]) -> list[Bloco]:
    """Intercala as disciplinas proporcionalmente ao peso do edital.

    Usa a regra do menor custo acumulado (consumo/peso): a cada rodada entra a
    disciplina que está mais "barata" em relação ao seu peso. Disciplina peso 2
    aparece com o dobro da frequencia de uma peso 1, sem blocao de 20 aulas
    seguidas da mesma materia.
    """
    pendentes: dict[int, list[Bloco]] = {}
    consumo: dict[int, float] = {}
    pesos: dict[int, float] = {}

    for idx, disc in enumerate(disciplinas):
        blocos: list[Bloco] = []
        for assunto in disc.assuntos:
            blocos.extend(blocos_do_assunto(assunto))
        if not blocos:
            continue
        pendentes[idx] = blocos
        consumo[idx] = 0.0
        pesos[idx] = max(disc.peso, 1)

    fila: list[Bloco] = []
    while pendentes:
        idx = min(pendentes, key=lambda i: (consumo[i] / pesos[i], i))
        bloco = pendentes[idx].pop(0)
        fila.append(bloco)
        consumo[idx] += 1
        if not pendentes[idx]:
            del pendentes[idx]

    return fila


def distribuir(
    blocos: list[Bloco],
    plano: Plano,
    inicio: date,
    ocupacao: dict[date, int] | None = None,
    limite: date | None = None,
    reserva: int = 0,
) -> tuple[list[Meta], list[Bloco]]:
    """Encaixa blocos no calendario a partir de `inicio`.

    `ocupacao` permite considerar minutos ja comprometidos em cada dia (usado
    no replanejamento e ao inserir revisoes). `reserva` tira um naco fixo de
    todo dia de estudo (a leitura de lei seca). Devolve as metas geradas e os
    blocos que nao couberam ate `limite`.
    """
    ocupacao = dict(ocupacao or {})
    capacidade = plano.capacidade
    metas: list[Meta] = []
    fila = list(blocos)
    dia = inicio
    dias_percorridos = 0

    while fila and dias_percorridos < HORIZONTE_MAX_DIAS:
        if limite and dia > limite:
            break

        bruto = capacidade[dia.weekday()]
        disponivel = (bruto - reserva if bruto > 0 else 0) - ocupacao.get(dia, 0)
        ordem = _proxima_ordem(metas, dia, ocupacao)

        while fila and disponivel >= min(fila[0].minutos, BLOCO_MIN_MIN):
            bloco = fila[0]
            if bloco.minutos > disponivel:
                # nao fatiamos bloco de exercicio; teoria pode ser partida
                if bloco.tipo != TipoMeta.TEORIA or disponivel < BLOCO_MIN_MIN:
                    break
                bloco.minutos -= disponivel
                metas.append(_meta(plano, bloco, dia, disponivel, ordem))
                ocupacao[dia] = ocupacao.get(dia, 0) + disponivel
                disponivel = 0
                ordem += 1
                break

            fila.pop(0)
            metas.append(_meta(plano, bloco, dia, bloco.minutos, ordem))
            ocupacao[dia] = ocupacao.get(dia, 0) + bloco.minutos
            disponivel -= bloco.minutos
            ordem += 1

        dia += timedelta(days=1)
        dias_percorridos += 1

    return metas, fila


def _proxima_ordem(metas: list[Meta], dia: date, ocupacao: dict[date, int]) -> int:
    """Ordem sequencial do bloco dentro do dia."""
    ja_no_dia = sum(1 for m in metas if m.data == dia)
    # se o dia ja tinha ocupacao previa, empurra a ordem para o fim
    return ja_no_dia + (10 if ocupacao.get(dia) else 0)


def _meta(plano: Plano, bloco: Bloco, dia: date, minutos: int, ordem: int) -> Meta:
    return Meta(
        plano_id=plano.id,
        plano=plano,
        assunto=bloco.assunto,
        assunto_id=bloco.assunto.id if bloco.assunto else None,
        titulo=bloco.titulo,
        tipo=bloco.tipo,
        status=StatusMeta.PENDENTE,
        data=dia,
        minutos=minutos,
        ordem=ordem,
    )


def minutos_lei_seca(plano: Plano) -> int:
    """Minutos reservados todo dia para a leitura da letra da lei."""
    textos = plano.edital.leis_secas if plano.edital else []
    if not plano.incluir_lei_seca or not textos:
        return 0
    return textos[0].minutos


def metas_lei_seca(plano: Plano, inicio: date, fim: date) -> list[Meta]:
    """Um lembrete curto de leitura da letra da lei por dia de estudo."""
    textos = plano.edital.leis_secas if plano.edital else []
    if not plano.incluir_lei_seca or not textos:
        return []

    capacidade = plano.capacidade
    metas: list[Meta] = []
    dia = inicio
    i = 0
    while dia <= fim:
        if capacidade[dia.weekday()] > 0:
            texto = textos[i % len(textos)]
            metas.append(
                Meta(
                    plano_id=plano.id,
                    plano=plano,
                    assunto=None,
                    titulo=f"Lei seca: {texto.texto}",
                    tipo=TipoMeta.LEI_SECA,
                    status=StatusMeta.PENDENTE,
                    data=dia,
                    minutos=texto.minutos,
                    ordem=99,
                )
            )
            i += 1
        dia += timedelta(days=1)
    return metas


def horizonte(plano: Plano) -> date:
    """Ultimo dia que o plano pode ocupar.

    Normalmente e a data da prova. Se o edital nao tem data ou ela ja passou
    (edital do ciclo anterior ainda nao atualizado), caimos num horizonte
    padrao a partir do inicio do plano — melhor que gerar um plano vazio.
    """
    prova = plano.edital.data_prova if plano.edital else None
    if prova and prova > plano.data_inicio:
        return prova
    return plano.data_inicio + timedelta(days=HORIZONTE_PADRAO_DIAS)


def gerar_plano(plano: Plano, limite: date | None = None) -> tuple[list[Meta], list[Bloco]]:
    """Ponto de entrada: gera todas as metas iniciais do plano."""
    disciplinas = plano.edital.disciplinas if plano.edital else []
    fila = fila_ponderada(disciplinas)
    limite = limite or horizonte(plano)
    reserva = minutos_lei_seca(plano)

    metas, sobra = distribuir(fila, plano, plano.data_inicio, limite=limite, reserva=reserva)

    if metas:
        fim = max(m.data for m in metas)
        metas.extend(metas_lei_seca(plano, plano.data_inicio, fim))

    return metas, sobra
