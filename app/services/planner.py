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

MODO_RODIZIO = "rodizio"  # intercala as disciplinas pelo peso (o padrao de sempre)
MODO_TRILHA = "trilha"  # uma disciplina por vez, na ordem em que estao no edital
MINUTOS_MINIMO_SEMANA = 60  # o que cada disciplina de minimo recebe por semana
TETO_DO_MINIMO = 0.3  # somadas, as de minimo nunca passam de 30% da semana
SOBRA_DESPREZIVEL_MIN = 15  # resto de bloco menor que isto conta como feito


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


def eh_minimo(disciplina: Disciplina) -> bool:
    """Disciplina de manutencao: entra pouco toda semana, fora da fila principal.

    A marca e o nome comecar com "Minimo" (ver seeds/trilha-*.yaml). E
    convencao de seed, e nao coluna, porque o app nao tem migracao: coluna
    nova em `disciplinas` pediria ALTER manual no banco da nuvem.
    """
    return disciplina.nome.strip().lower().startswith("minimo")


def _blocos_da_disciplina(disciplina: Disciplina) -> list[Bloco]:
    blocos: list[Bloco] = []
    for assunto in disciplina.assuntos:
        blocos.extend(blocos_do_assunto(assunto))
    return blocos


def fila_em_trilha(
    disciplinas: list[Disciplina],
    minutos_semana: int,
    minimo_semanal: bool = True,
    feito: dict[tuple[int, TipoMeta], int] | None = None,
) -> list[Bloco]:
    """Uma disciplina por vez, na ordem do edital: fecha a 1 antes de abrir a 2.

    E o contrario do rodizio. Serve a quem tem menos tempo do que materia: o
    que ficar de fora e o FIM da lista, nao um pedaco de cada disciplina.

    As disciplinas de minimo (ver `eh_minimo`) nao entram nessa fila. Com
    `minimo_semanal`, cada uma ganha cerca de 1h por semana, espalhada entre
    os blocos principais — e o que segura a nota de corte por disciplina em
    prova que elimina quem zera uma delas. Sem ele, ficam todas para o fim.
    """
    principais = [d for d in disciplinas if not eh_minimo(d)]
    filas_minimo = [_blocos_da_disciplina(d) for d in disciplinas if eh_minimo(d)]
    filas_minimo = [f for f in filas_minimo if f]

    fila: list[Bloco] = []
    for disc in principais:
        fila.extend(_blocos_da_disciplina(disc))

    # as de minimo se revezam entre si, um bloco de cada por vez
    reserva: list[Bloco] = []
    while any(filas_minimo):
        for blocos in filas_minimo:
            if blocos:
                reserva.append(blocos.pop(0))

    # O que ja foi estudado sai ANTES de misturar as duas filas. Descontar
    # depois deixaria o ritmo do minimo torto: os blocos principais do comeco
    # somem e o primeiro bloco de minimo cairia logo no primeiro dia.
    if feito:
        fila = descontar_feito(fila, feito)
        reserva = descontar_feito(reserva, feito)

    if not reserva:
        return fila
    if not minimo_semanal or minutos_semana <= 0 or not fila:
        return fila + reserva

    por_semana = min(
        MINUTOS_MINIMO_SEMANA * len(filas_minimo), TETO_DO_MINIMO * minutos_semana
    )
    blocos_por_semana = max(1, round(por_semana / BLOCO_MAX_MIN))
    # minutos de trilha principal entre um bloco de minimo e o seguinte
    intervalo = max(BLOCO_MAX_MIN, (minutos_semana - por_semana) / blocos_por_semana)

    saida: list[Bloco] = []
    acumulado = 0.0
    for bloco in fila:
        saida.append(bloco)
        acumulado += bloco.minutos
        if acumulado >= intervalo and reserva:
            saida.append(reserva.pop(0))
            acumulado = 0.0
    saida.extend(reserva)
    return saida


def descontar_feito(
    fila: list[Bloco], feito: dict[tuple[int, TipoMeta], int]
) -> list[Bloco]:
    """Tira da fila o que ja foi estudado em outro plano.

    `feito` traz os minutos concluidos por (assunto, tipo). A conta e em
    minutos, e nao em blocos, porque a distribuicao parte bloco de teoria
    quando o dia acaba: dois blocos concluidos de 30 valem um de 60.
    """
    saldo = dict(feito)
    restante: list[Bloco] = []
    for bloco in fila:
        chave = (bloco.assunto.id, bloco.tipo)
        tem = saldo.get(chave, 0)
        if tem <= 0:
            restante.append(bloco)
            continue
        falta = bloco.minutos - tem
        if falta < SOBRA_DESPREZIVEL_MIN:
            saldo[chave] = max(0, tem - bloco.minutos)
            continue
        saldo[chave] = 0
        if bloco.tipo == TipoMeta.TEORIA:
            bloco.minutos = falta
        restante.append(bloco)
    return restante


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


def gerar_plano(
    plano: Plano,
    limite: date | None = None,
    modo: str = MODO_RODIZIO,
    minimo_semanal: bool = True,
    feito: dict[tuple[int, TipoMeta], int] | None = None,
    ocupacao: dict[date, int] | None = None,
) -> tuple[list[Meta], list[Bloco]]:
    """Ponto de entrada: gera todas as metas iniciais do plano.

    `modo` escolhe a ordem (rodizio por peso ou trilha). `feito` e `ocupacao`
    vem de `migracao.levar_historico`, quando o plano novo herda o estudo de
    outro: o que ja foi feito sai da fila, e o dia que ja tem estudo
    registrado nao recebe carga cheia de novo.
    """
    disciplinas = plano.edital.disciplinas if plano.edital else []
    limite = limite or horizonte(plano)
    reserva = minutos_lei_seca(plano)

    if modo == MODO_TRILHA:
        dias_de_estudo = sum(1 for m in plano.capacidade if m > 0)
        liquido = sum(plano.capacidade) - reserva * dias_de_estudo
        fila = fila_em_trilha(disciplinas, liquido, minimo_semanal, feito)
    else:
        fila = fila_ponderada(disciplinas)
        if feito:
            fila = descontar_feito(fila, feito)

    metas, sobra = distribuir(
        fila, plano, plano.data_inicio, ocupacao=ocupacao, limite=limite, reserva=reserva
    )

    if metas:
        fim = max(m.data for m in metas)
        metas.extend(metas_lei_seca(plano, plano.data_inicio, fim))

    return metas, sobra
