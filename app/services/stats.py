"""Painel de desempenho: taxas de acerto, cobertura do edital e evolucao."""
from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import Date, func, select
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.sql.functions import FunctionElement
from sqlalchemy.orm import Session

from app.models import (
    Assunto,
    Disciplina,
    Meta,
    Plano,
    Registro,
    RegistroItem,
    Sessao,
    StatusMeta,
    TipoMeta,
)


def _como_data(valor) -> date | None:
    """Aceita date (Postgres) ou string ISO (SQLite) e devolve sempre date."""
    if valor is None or isinstance(valor, date):
        return valor
    return date.fromisoformat(str(valor))


class _DiaDe(FunctionElement):
    """Trunca um timestamp para data, compilando diferente em cada banco.

    Nao da para usar um so: `func.date()` nao existe no Postgres, e
    `CAST(x AS DATE)` nao serve no SQLite, que nao tem tipo DATE — a afinidade
    cai em NUMERIC e `CAST('2026-09-14 20:00' AS DATE)` devolve **2026**, o
    numero do ano. Cada dialeto recebe a forma que entende.
    """

    type = Date()
    inherit_cache = True
    name = "dia_de"


@compiles(_DiaDe)
def _dia_padrao(elemento, compilador, **kw):
    alvo = compilador.process(list(elemento.clauses)[0], **kw)
    return f"CAST({alvo} AS DATE)"


@compiles(_DiaDe, "sqlite")
def _dia_sqlite(elemento, compilador, **kw):
    alvo = compilador.process(list(elemento.clauses)[0], **kw)
    return f"date({alvo})"


def _dia(coluna):
    return _DiaDe(coluna)


def _taxas_por_disciplina(db: Session, plano_id: int) -> dict[int, tuple[int, int]]:
    """(acertos, total_questoes) por disciplina, de TODAS as fontes.

    Soma o que veio das metas do plano com o que foi registrado fora delas
    (simulados e listas avulsas). Contar so as metas deixava de fora justamente
    o simulado, que e a medida mais parecida com a prova.
    """
    totais: dict[int, tuple[int, int]] = {}

    def acumula(disciplina_id: int, acertos: int, questoes: int) -> None:
        a, q = totais.get(disciplina_id, (0, 0))
        totais[disciplina_id] = (a + acertos, q + questoes)

    das_metas = db.execute(
        select(
            Disciplina.id,
            func.coalesce(func.sum(Sessao.acertos), 0),
            func.coalesce(func.sum(Sessao.total_questoes), 0),
        )
        .join(Assunto, Assunto.disciplina_id == Disciplina.id)
        .join(Meta, Meta.assunto_id == Assunto.id)
        .join(Sessao, Sessao.meta_id == Meta.id)
        .where(Meta.plano_id == plano_id)
        .group_by(Disciplina.id)
    ).all()
    for did, acertos, questoes in das_metas:
        acumula(did, int(acertos), int(questoes))

    dos_registros = db.execute(
        select(
            RegistroItem.disciplina_id,
            func.coalesce(func.sum(RegistroItem.acertos), 0),
            func.coalesce(func.sum(RegistroItem.total_questoes), 0),
        )
        .join(Registro, Registro.id == RegistroItem.registro_id)
        .where(Registro.plano_id == plano_id)
        .group_by(RegistroItem.disciplina_id)
    ).all()
    for did, acertos, questoes in dos_registros:
        acumula(did, int(acertos), int(questoes))

    return totais


def _minutos_por_disciplina(db: Session, plano_id: int) -> dict[int, int]:
    linhas = db.execute(
        select(Disciplina.id, func.coalesce(func.sum(Sessao.minutos), 0))
        .join(Assunto, Assunto.disciplina_id == Disciplina.id)
        .join(Meta, Meta.assunto_id == Assunto.id)
        .join(Sessao, Sessao.meta_id == Meta.id)
        .where(Meta.plano_id == plano_id)
        .group_by(Disciplina.id)
    ).all()
    return {row[0]: int(row[1]) for row in linhas}


def _cobertura(db: Session, plano_id: int) -> dict[int, tuple[int, int]]:
    """(assuntos com teoria concluida, total de assuntos) por disciplina."""
    totais = dict(
        db.execute(
            select(Disciplina.id, func.count(Assunto.id))
            .join(Assunto, Assunto.disciplina_id == Disciplina.id)
            .group_by(Disciplina.id)
        ).all()
    )
    feitos = dict(
        db.execute(
            select(Disciplina.id, func.count(func.distinct(Assunto.id)))
            .join(Assunto, Assunto.disciplina_id == Disciplina.id)
            .join(Meta, Meta.assunto_id == Assunto.id)
            .where(
                Meta.plano_id == plano_id,
                Meta.tipo == TipoMeta.TEORIA,
                Meta.status == StatusMeta.CONCLUIDA,
            )
            .group_by(Disciplina.id)
        ).all()
    )
    return {did: (int(feitos.get(did, 0)), int(total)) for did, total in totais.items()}


# Abaixo disso a taxa de acerto e ruido: 3 questoes nao dizem nada sobre uma
# disciplina de 20. A projecao so conta pontos quando ha amostra suficiente.
MINIMO_QUESTOES = 20


def projecao_disciplina(pontos: int, acertos: int, questoes: int) -> dict:
    """Pontos que o desempenho atual sustenta, com honestidade sobre a amostra.

    Com poucas questoes respondidas a taxa oscila demais para virar previsao —
    acertar 1 de 1 em Legislacao de Transito nao vale 20 pontos. Ate atingir
    MINIMO_QUESTOES a disciplina entra como "sem base", nao como zero nem como
    a taxa cheia.

    A margem e o erro padrao da proporcao (sqrt(p(1-p)/n)) em 2 desvios,
    convertido em pontos: da a faixa provavel em vez de um numero seco.
    """
    if questoes <= 0:
        return {"pontos": 0.0, "margem": 0.0, "confiavel": False, "taxa": None}

    taxa = acertos / questoes
    confiavel = questoes >= MINIMO_QUESTOES

    erro_padrao = (taxa * (1 - taxa) / questoes) ** 0.5
    margem = round(2 * erro_padrao * pontos, 1)

    return {
        "pontos": round(pontos * taxa, 1) if confiavel else 0.0,
        "margem": margem if confiavel else 0.0,
        "confiavel": confiavel,
        "taxa": taxa,
        "faltam": max(0, MINIMO_QUESTOES - questoes),
    }


def por_disciplina(db: Session, plano: Plano) -> list[dict]:
    taxas = _taxas_por_disciplina(db, plano.id)
    minutos = _minutos_por_disciplina(db, plano.id)
    cobertura = _cobertura(db, plano.id)

    resultado = []
    for disc in plano.edital.disciplinas:
        acertos, total = taxas.get(disc.id, (0, 0))
        feitos, qtd_assuntos = cobertura.get(disc.id, (0, 0))
        taxa = acertos / total if total else None
        pct_cobertura = feitos / qtd_assuntos if qtd_assuntos else 0.0
        proj = projecao_disciplina(disc.pontos, acertos, total)
        resultado.append(
            {
                "id": disc.id,
                "nome": disc.nome,
                "peso": disc.peso,
                "pontos": disc.pontos,
                "cor": disc.cor,
                "acertos": acertos,
                "questoes": total,
                "taxa": taxa,
                "minutos": minutos.get(disc.id, 0),
                "assuntos_feitos": feitos,
                "assuntos_total": qtd_assuntos,
                "cobertura": pct_cobertura,
                # projecao so entra com amostra suficiente (ver MINIMO_QUESTOES)
                "pontos_projetados": proj["pontos"],
                "margem": proj["margem"],
                "projecao_confiavel": proj["confiavel"],
                "questoes_faltando": proj.get("faltam", MINIMO_QUESTOES),
            }
        )
    return resultado


def por_assunto(db: Session, plano: Plano, limite: int = 10) -> list[dict]:
    """Assuntos com pior taxa de acerto — a fila de socorro."""
    linhas = db.execute(
        select(
            Assunto.nome,
            Disciplina.nome,
            func.sum(Sessao.acertos),
            func.sum(Sessao.total_questoes),
        )
        .join(Disciplina, Disciplina.id == Assunto.disciplina_id)
        .join(Meta, Meta.assunto_id == Assunto.id)
        .join(Sessao, Sessao.meta_id == Meta.id)
        .where(Meta.plano_id == plano.id, Sessao.total_questoes > 0)
        .group_by(Assunto.id, Assunto.nome, Disciplina.nome)
        .having(func.sum(Sessao.total_questoes) > 0)
    ).all()

    dados = [
        {
            "assunto": nome,
            "disciplina": disc,
            "acertos": int(ac),
            "questoes": int(tot),
            "taxa": int(ac) / int(tot),
        }
        for nome, disc, ac, tot in linhas
    ]
    dados.sort(key=lambda d: d["taxa"])
    return dados[:limite]


def por_tipo(db: Session, plano: Plano) -> dict[str, int]:
    linhas = db.execute(
        select(Meta.tipo, func.coalesce(func.sum(Sessao.minutos), 0))
        .join(Sessao, Sessao.meta_id == Meta.id)
        .where(Meta.plano_id == plano.id)
        .group_by(Meta.tipo)
    ).all()
    return {tipo.value: int(minutos) for tipo, minutos in linhas}


def serie_diaria(db: Session, plano: Plano, dias: int = 30) -> list[dict]:
    inicio = date.today() - timedelta(days=dias - 1)
    bruto = db.execute(
        select(_dia(Sessao.registrada_em), func.sum(Sessao.minutos))
        .join(Meta, Meta.id == Sessao.meta_id)
        .where(Meta.plano_id == plano.id, _dia(Sessao.registrada_em) >= inicio)
        .group_by(_dia(Sessao.registrada_em))
    ).all()

    # a chave vem como date no Postgres e pode vir como string no SQLite:
    # normaliza antes de indexar, senao a serie fica toda zerada
    linhas = {_como_data(d): int(minutos) for d, minutos in bruto if d is not None}

    serie = []
    for i in range(dias):
        dia = inicio + timedelta(days=i)
        serie.append({"dia": dia.isoformat(), "minutos": linhas.get(dia, 0)})
    return serie


def sequencia(db: Session, plano: Plano, hoje: date | None = None) -> int:
    """Dias seguidos com pelo menos uma meta concluida.

    Conta para tras a partir de hoje. Nao ter estudado ainda HOJE nao quebra a
    sequencia — o dia ainda nao acabou —, mas ontem sem nada quebra.
    """
    hoje = hoje or date.today()
    dias = {
        _como_data(d)
        for (d,) in db.execute(
            select(func.distinct(_dia(Sessao.registrada_em)))
            .join(Meta, Meta.id == Sessao.meta_id)
            .where(Meta.plano_id == plano.id)
        ).all()
        if d
    }
    if not dias:
        return 0

    total = 0
    cursor = hoje if hoje in dias else hoje - timedelta(days=1)
    while cursor in dias:
        total += 1
        cursor -= timedelta(days=1)
    return total


def minutos_ultimos_dias(
    db: Session, plano: Plano, dias: int = 7, hoje: date | None = None
) -> int:
    inicio = (hoje or date.today()) - timedelta(days=dias - 1)
    total = db.scalar(
        select(func.coalesce(func.sum(Sessao.minutos), 0))
        .join(Meta, Meta.id == Sessao.meta_id)
        .where(Meta.plano_id == plano.id, _dia(Sessao.registrada_em) >= inicio)
    )
    return int(total or 0)


def proximos_dias(db: Session, plano: Plano, quantos: int = 4) -> list[dict]:
    """Carga dos proximos dias com meta agendada — o que vem pela frente."""
    amanha = date.today() + timedelta(days=1)
    linhas = db.execute(
        select(Meta.data, func.count(Meta.id), func.coalesce(func.sum(Meta.minutos), 0))
        .where(
            Meta.plano_id == plano.id,
            Meta.data >= amanha,
            Meta.status == StatusMeta.PENDENTE,
        )
        .group_by(Meta.data)
        .order_by(Meta.data)
        .limit(quantos)
    ).all()

    return [
        {
            "dia": d if isinstance(d, date) else date.fromisoformat(str(d)),
            "metas": int(qtd),
            "minutos": int(mins),
        }
        for d, qtd, mins in linhas
    ]


def pontos_em_risco(db: Session, plano: Plano, quantos: int = 4) -> list[dict]:
    """Disciplinas onde ha mais pontos ainda nao convertidos.

    Prioriza pelo que a prova paga (pontos x quanto falta cobrir), nao pela
    taxa de acerto: uma disciplina de 40 pontos zerada importa mais que uma
    de 5 pontos com desempenho ruim.
    """
    dados = []
    for disc in por_disciplina(db, plano):
        risco = disc["pontos"] * (1 - disc["cobertura"])
        if risco <= 0:
            continue
        dados.append({**disc, "risco": round(risco, 1)})

    dados.sort(key=lambda d: d["risco"], reverse=True)
    return dados[:quantos]


def resumo(db: Session, plano: Plano) -> dict:
    minutos_totais = int(
        db.scalar(
            select(func.coalesce(func.sum(Sessao.minutos), 0))
            .join(Meta, Meta.id == Sessao.meta_id)
            .where(Meta.plano_id == plano.id)
        )
        or 0
    ) + int(
        db.scalar(
            select(func.coalesce(func.sum(Registro.minutos), 0)).where(
                Registro.plano_id == plano.id
            )
        )
        or 0
    )
    # acertos e questoes vem das metas E dos registros avulsos/simulados
    totais = _taxas_por_disciplina(db, plano.id)
    acertos = sum(a for a, _ in totais.values())
    questoes = sum(q for _, q in totais.values())
    concluidas = int(
        db.scalar(
            select(func.count(Meta.id)).where(
                Meta.plano_id == plano.id, Meta.status == StatusMeta.CONCLUIDA
            )
        )
        or 0
    )
    pendentes = int(
        db.scalar(
            select(func.count(Meta.id)).where(
                Meta.plano_id == plano.id, Meta.status == StatusMeta.PENDENTE
            )
        )
        or 0
    )
    atrasadas = int(
        db.scalar(
            select(func.count(Meta.id)).where(
                Meta.plano_id == plano.id,
                Meta.status == StatusMeta.PENDENTE,
                Meta.data < date.today(),
            )
        )
        or 0
    )

    discs = por_disciplina(db, plano)
    projecao = round(sum(d["pontos_projetados"] for d in discs), 1)
    margem_total = round(sum(d["margem"] for d in discs), 1)
    # disciplinas que ainda nao tem questoes suficientes para entrar na conta
    sem_base = [d for d in discs if not d["projecao_confiavel"] and d["pontos"] > 0]
    pontos_sem_base = sum(d["pontos"] for d in sem_base)
    prova = plano.edital.data_prova if plano.edital else None

    # cobertura geral ponderada pelos pontos: cobrir uma disciplina de 40
    # pontos vale mais que cobrir uma de 5
    pontos_totais = sum(d["pontos"] for d in discs)
    cobertura_geral = (
        sum(d["pontos"] * d["cobertura"] for d in discs) / pontos_totais
        if pontos_totais
        else 0.0
    )

    return {
        "cobertura_geral": cobertura_geral,
        "sequencia": sequencia(db, plano),
        "minutos_semana": minutos_ultimos_dias(db, plano, 7),
        "horas": round(minutos_totais / 60, 1),
        "acertos": acertos,
        "questoes": questoes,
        "taxa_geral": acertos / questoes if questoes else None,
        "concluidas": concluidas,
        "pendentes": pendentes,
        "atrasadas": atrasadas,
        "dias_para_prova": (prova - date.today()).days if prova else None,
        "projecao_pontos": projecao,
        "projecao_margem": margem_total,
        "disciplinas_sem_base": len(sem_base),
        "pontos_sem_base": pontos_sem_base,
        "minimo_questoes": MINIMO_QUESTOES,
        "nota_minima": plano.edital.nota_minima if plano.edital else 0,
        "total_pontos": plano.edital.total_pontos if plano.edital else 0,
    }
