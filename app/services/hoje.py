"""O que a tela Hoje precisa saber alem das metas do dia: o que estudar
agora, o tamanho do atraso e como a semana esta andando.
"""
from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Meta, Plano, StatusMeta, TipoMeta
from app.services import concursos


def _etiquetas(meta: Meta, siglas: dict) -> list:
    if meta.assunto is None:
        return []
    return [
        siglas[s] for s in concursos.etiquetas(meta.assunto.material_nota) if s in siglas
    ]


def estudar_agora(
    db: Session, metas: list[Meta], atrasadas: list[Meta]
) -> dict | None:
    """A proxima meta a fazer.

    Atraso vem antes: a fila tem ordem pedagogica, e o bloco mais antigo
    pendente e o que destrava os seguintes. Lei seca so vira "agora" quando
    nao sobrou mais nada no dia — e lembrete, nao a sessao principal.
    """
    pendentes = [m for m in metas if m.status == StatusMeta.PENDENTE]
    candidatas = [m for m in atrasadas if m.tipo != TipoMeta.LEI_SECA]
    candidatas += [m for m in pendentes if m.tipo != TipoMeta.LEI_SECA]
    candidatas += [m for m in pendentes if m.tipo == TipoMeta.LEI_SECA]
    if not candidatas:
        return None
    meta = candidatas[0]
    siglas = {f.sigla: f for f in concursos.fichas(db) if f.sigla}
    return {
        "meta": meta,
        "atrasada": meta in atrasadas,
        "fichas": _etiquetas(meta, siglas),
        "nota": concursos.nota_sem_etiqueta(
            meta.assunto.material_nota if meta.assunto else ""
        ),
        "depois": len(candidatas) - 1,
    }


def passos_do_dia(metas: list[Meta], atual: Meta | None) -> list[dict]:
    """O dia em ordem, para o quadro "Faca agora": o que ja foi feito, o
    passo da vez e o que vem depois. Meta pulada sai da lista: nao e passo."""
    return [
        {
            "meta": m,
            "feito": m.status == StatusMeta.CONCLUIDA,
            "atual": atual is not None and m.id == atual.id,
        }
        for m in metas
        if m.status in (StatusMeta.PENDENTE, StatusMeta.CONCLUIDA)
    ]


def contagem(provas: list[dict]) -> list[dict]:
    """As provas agrupadas por data, da mais proxima para a mais distante.

    Duas provas no mesmo dia (Itaitinga: transito de manha, guarda a tarde)
    viram uma linha so: na tela Hoje o que importa e quantos dias faltam.
    Prova sem data vai para o fim.
    """
    grupos: dict[date | None, dict] = {}
    for cartao in provas:
        dia = cartao["edital"].data_prova
        grupo = grupos.setdefault(dia, {"data": dia, "dias": cartao["dias"], "fichas": []})
        grupo["fichas"].append(cartao["ficha"])
    return sorted(grupos.values(), key=lambda g: (g["data"] is None, g["data"] or date.max))


def atraso(atrasadas: list[Meta], hoje: date) -> dict | None:
    """Tamanho do atraso e onde ele esta, por disciplina."""
    if not atrasadas:
        return None
    por_disciplina: dict[str, dict] = {}
    for meta in atrasadas:
        disc = meta.assunto.disciplina if meta.assunto else None
        nome = disc.nome if disc else ("Simulado" if meta.simulado_chave else "Lei seca")
        item = por_disciplina.setdefault(
            nome, {"nome": nome, "cor": disc.cor if disc else "#64748b", "minutos": 0, "metas": 0}
        )
        item["minutos"] += meta.minutos
        item["metas"] += 1
    total = sum(m.minutos for m in atrasadas)
    fatias = sorted(por_disciplina.values(), key=lambda d: -d["minutos"])
    for fatia in fatias:
        fatia["fatia"] = fatia["minutos"] / total * 100 if total else 0
    desde = min(m.data for m in atrasadas)
    return {
        "metas": len(atrasadas),
        "minutos": total,
        "desde": desde,
        "dias": (hoje - desde).days,
        "disciplinas": fatias,
    }


def semana(db: Session, plano: Plano, dias: list[date], hoje: date) -> dict:
    """Planejado x feito em cada dia da semana, e o que ficou pendente atras."""
    metas = db.scalars(
        select(Meta).where(
            Meta.plano_id == plano.id,
            Meta.data.between(dias[0], dias[-1]),
            Meta.status != StatusMeta.PULADA,
        )
    ).all()
    colunas = [
        {"dia": d, "planejado": 0, "feito": 0, "pendentes": 0, "hoje": d == hoje}
        for d in dias
    ]
    indice = {c["dia"]: c for c in colunas}
    for meta in metas:
        coluna = indice[meta.data]
        coluna["planejado"] += meta.minutos
        if meta.status == StatusMeta.CONCLUIDA:
            coluna["feito"] += meta.minutos
        elif meta.data < hoje:
            coluna["pendentes"] += 1
    teto = max((c["planejado"] for c in colunas), default=0)
    for coluna in colunas:
        coluna["altura"] = (coluna["planejado"] / teto * 100) if teto else 0
        coluna["altura_feito"] = (coluna["feito"] / teto * 100) if teto else 0
    planejado = sum(c["planejado"] for c in colunas)
    feito = sum(c["feito"] for c in colunas)
    return {
        "colunas": colunas,
        "planejado": planejado,
        "feito": feito,
        "progresso": (feito / planejado * 100) if planejado else 0,
    }
