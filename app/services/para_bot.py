"""O que o bot do Telegram precisa saber para cobrar: o que estudar agora, as
metas de hoje e o que esta atrasado, com nome de assunto.

So leitura, de proposito: o bot conversa, o app decide. A regra do "agora" e a
mesma da tela Hoje (hoje.estudar_agora), para o bot nunca mandar estudar uma
coisa enquanto o app mostra outra.
"""
from __future__ import annotations

import re
from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Meta, Plano, Sessao, StatusMeta, TipoMeta
from app.services import concursos, conteudo, stats, temas
from app.services import hoje as painel_hoje
from app.services.acentos import acentuar

# mensagem de Telegram com mais que isto ninguem le; o total vai sempre inteiro
LIMITE = 10

# muda quando um campo sai ou troca de sentido; campo novo nao muda a versao
VERSAO = 1


def dia_local(agora: datetime | None = None) -> date:
    """O dia no fuso do aluno. O servidor roda em UTC: com date.today(), das
    21h em diante o bot ja cobraria as metas de amanha."""
    return (agora or datetime.now(ZoneInfo(settings.tz))).astimezone(ZoneInfo(settings.tz)).date()


def _link(meta: Meta) -> str:
    """Caminho dentro do app; o bot junta com o endereco que ele conhece."""
    if meta.tipo == TipoMeta.LEI_SECA:
        return "/lei-seca"
    material = conteudo.por_assunto(meta.assunto.nome) if meta.assunto else None
    return f"/estudo/{material.chave}" if material else "/"


def _horas(horario: str) -> dict:
    """Inicio, fim e fechamento dos portoes, tirados do horario da ficha.

    "9h as 12h (portoes fecham 08h40)" -> 09:00, 12:00, 08:40. O que nao esta
    escrito vai como None: hora de prova nao se adivinha.
    """
    def acha(padrao: str) -> str | None:
        achado = re.search(padrao, horario or "")
        return f"{int(achado[1]):02d}:{achado[2] or '00'}" if achado else None

    hora = r"(\d{1,2})[h:](\d{2})?"
    return {
        "inicio": acha(rf"^\s*{hora}"),
        "fim": acha(rf"^[^(]*?\b[aà]s\s+{hora}"),
        "portoes_fecham": acha(rf"fecham\s+{hora}"),
    }


def _nome(ficha) -> str:
    return str(acentuar(ficha.apelido or ficha.edital.nome))


def _prazos(db: Session, hoje: date) -> list[dict]:
    """O que exige acao dele no cronograma oficial; divulgacao fica no app.
    A prova em si ja vai em "provas"."""
    return [
        {
            "titulo": str(acentuar(p["titulo"])),
            "concursos": [_nome(f) for f in p["fichas"]],
            "inicio": p["inicio"].isoformat(),
            "fim": (p["fim"] or p["inicio"]).isoformat(),
            "aberto": p["aberto"],
            "faltam_dias": p["dias_fim"],
        }
        for p in concursos.proximos_prazos(db, hoje, quantos=1000)
        if p["acao"] and all(p["inicio"] != f.edital.data_prova for f in p["fichas"])
    ][:LIMITE]


def _item(meta: Meta) -> dict:
    disciplina = meta.assunto.disciplina.nome if meta.assunto else ""
    return {
        "assunto": str(acentuar(meta.assunto.nome if meta.assunto else meta.rotulo)),
        # sem o "1. " da trilha: o numero muda quando a ordem do plano muda
        "disciplina": str(temas.sem_ordem(acentuar(disciplina))),
        "tipo": meta.tipo.value,
        "minutos": meta.minutos,
        "link": _link(meta),
    }


def montar(
    db: Session, plano: Plano | None, metas: list[Meta], atrasadas: list[Meta], hoje: date
) -> dict:
    cabecalho = {
        "versao": VERSAO,
        "gerado_em": datetime.now(ZoneInfo(settings.tz)).isoformat(timespec="seconds"),
        "data": hoje.isoformat(),
    }
    if plano is None:
        return {**cabecalho, "plano": None}

    # lei seca e lembrete diario, nao divida: fora do atraso, como na cobranca
    devendo = [m for m in atrasadas if m.tipo != TipoMeta.LEI_SECA]
    do_dia = [m for m in metas if m.status != StatusMeta.PULADA]
    feitas = [m for m in do_dia if m.status == StatusMeta.CONCLUIDA]
    agora = painel_hoje.estudar_agora(db, metas, atrasadas)
    ultimo = db.scalar(
        select(func.max(Sessao.registrada_em)).join(Meta).where(Meta.plano_id == plano.id)
    )
    return {
        **cabecalho,
        "plano": str(acentuar(plano.nome)),
        "provas": [
            {
                "nome": str(acentuar(c["ficha"].apelido or c["edital"].nome)),
                "data": c["edital"].data_prova.isoformat(),
                "faltam_dias": c["dias"],
                **_horas(c["ficha"].horario),
            }
            for c in concursos.painel(db, hoje)
            if c["dias"] is not None and c["dias"] >= 0
        ],
        "prazos": _prazos(db, hoje),
        "agora": {**_item(agora["meta"]), "atrasada": agora["atrasada"]} if agora else None,
        "hoje": {
            "metas": len(do_dia),
            "feitas": len(feitas),
            "minutos": sum(m.minutos for m in do_dia),
            "minutos_feitos": sum(m.minutos for m in feitas),
            "itens": [
                {**_item(m), "feita": m.status == StatusMeta.CONCLUIDA} for m in do_dia[:LIMITE]
            ],
        },
        "atrasadas": {
            "total": len(devendo),
            "minutos": sum(m.minutos for m in devendo),
            "itens": [
                {**_item(m), "desde": m.data.isoformat(), "dias": (hoje - m.data).days}
                for m in devendo[:LIMITE]
            ],
        },
        # tempo registrado de verdade, seja a meta de hoje ou atrasada; o
        # "minutos_feitos" de cima so olha as metas marcadas para hoje
        "estudo": {
            "minutos_hoje": stats.minutos_ultimos_dias(db, plano, 1, hoje),
            "minutos_7_dias": stats.minutos_ultimos_dias(db, plano, 7, hoje),
            "sequencia": stats.sequencia(db, plano, hoje),
        },
        "ultimo_estudo": ultimo.date().isoformat() if ultimo else None,
    }
