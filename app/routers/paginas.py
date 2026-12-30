"""Paginas HTML: hoje, agenda da semana e criacao de plano."""
from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Edital, Meta, Plano, StatusMeta
from app.services import concursos, estudo, metodo, quiz, stats
from app.services.planner import so_revisao
from app.services import hoje as painel_hoje
from app.services.planner import cota_semanal, eh_minimo
from app.routers.deps import (
    metas_atrasadas,
    metas_do_dia,
    plano_ativo,
    semana_de,
    templates,
)

router = APIRouter()


def _como_data(valor) -> date | None:
    """min()/max() do SQLite pode voltar date ou string, dependendo do driver."""
    if valor is None or isinstance(valor, date):
        return valor
    return date.fromisoformat(str(valor))


@router.get("/", response_class=HTMLResponse)
def hoje(
    request: Request,
    dia: str | None = None,
    plano_criado: int = 0,
    sobra: int = 0,
    herdadas: int = 0,
    sem_par: int = 0,
    db: Session = Depends(get_db),
):
    plano = plano_ativo(db)
    if not plano:
        return RedirectResponse("/plano/novo", status_code=303)

    alvo = date.fromisoformat(dia) if dia else date.today()
    metas = metas_do_dia(db, plano, alvo)
    atrasadas = metas_atrasadas(db, plano, alvo)

    total = sum(m.minutos for m in metas)
    feito = sum(m.minutos for m in metas if m.status == StatusMeta.CONCLUIDA)

    # confirmacao do plano recem-criado: sem isso a tela fica identica e
    # parece que a criacao nao funcionou
    criado = None
    if plano_criado == plano.id:
        linha = db.execute(
            select(func.count(Meta.id), func.min(Meta.data), func.max(Meta.data)).where(
                Meta.plano_id == plano.id
            )
        ).one()
        criado = {
            "metas": linha[0],
            "inicio": _como_data(linha[1]),
            "fim": _como_data(linha[2]),
            "sobra": sobra,
            "herdadas": herdadas,
            "sem_par": sem_par,
        }

    # meta semanal = soma dos minutos configurados para os 7 dias da semana
    meta_semanal = sum(plano.capacidade)

    return templates.TemplateResponse(
        request,
        "dashboard.html",
        {
            "plano": plano,
            "criado": criado,
            "resumo": stats.resumo(db, plano),
            "proximos": stats.proximos_dias(db, plano),
            "risco": stats.pontos_em_risco(db, plano),
            "meta_semanal": meta_semanal,
            "dia": alvo,
            "ontem": alvo - timedelta(days=1),
            "amanha": alvo + timedelta(days=1),
            "hoje": date.today(),
            "metas": metas,
            "atrasadas": atrasadas,
            "minutos_total": total,
            "minutos_feito": feito,
            "progresso": (feito / total * 100) if total else 0,
            "dias_para_prova": (plano.edital.data_prova - date.today()).days
            if plano.edital.data_prova
            else None,
            "semana": painel_hoje.semana(db, plano, semana_de(alvo), date.today()),
            "disciplinas": _andamento(db, plano),
            **_agora(db, plano, alvo, metas, atrasadas),
        },
    )


def _agora(db: Session, plano: Plano, alvo: date, metas, atrasadas) -> dict:
    """O bloco do topo: o que estudar agora, o anel do dia e o atraso."""
    total = sum(m.minutos for m in metas)
    feito = sum(m.minutos for m in metas if m.status == StatusMeta.CONCLUIDA)
    agora = painel_hoje.estudar_agora(db, metas, atrasadas)
    sessao = metodo.para_hoje(db, plano) if alvo == date.today() else None
    # A sessao traz aula nova. Na reta final e em dia de simulado quem manda e
    # o plano; a sessao ja aberta continua onde estava.
    if sessao and not sessao["aberta"] and (
        so_revisao(plano, alvo) or (agora and agora["meta"].simulado_chave)
    ):
        sessao = None
    return {
        "plano": plano,
        "dia": alvo,
        "hoje": date.today(),
        "agora": agora,
        "sessao": sessao,
        # com a sessao aberta, o quiz pela metade e o dela: um lugar so para continuar
        "quiz": None if sessao and sessao["aberta"] else quiz.do_inicio(db, plano, metas),
        "passos": painel_hoje.passos_do_dia(metas, agora["meta"] if agora else None),
        "atraso": painel_hoje.atraso(atrasadas, alvo),
        "cartoes_hoje": estudo.cartoes_para_hoje(db),
        # a contagem das provas e a sequencia moram no cartao do anel, que o
        # HTMX recarrega a cada meta concluida
        "contagem": painel_hoje.contagem(concursos.painel(db)),
        "sequencia": stats.sequencia(db, plano),
        "anel": {
            "minutos": total,
            "feito": feito,
            "progresso": (feito / total * 100) if total else 0,
            "metas": len(metas),
            "concluidas": sum(1 for m in metas if m.status == StatusMeta.CONCLUIDA),
        },
    }


def _andamento(db: Session, plano: Plano) -> list[dict]:
    """Avanco por disciplina, na ordem do edital, marcando a etapa da vez."""
    minimas = {d.id for d in plano.edital.disciplinas if cota_semanal(d, plano.regras)}
    linhas = stats.por_disciplina(db, plano)
    marcada = False
    for linha in linhas:
        linha["minimo"] = linha["id"] in minimas
        linha["atual"] = False
        if not marcada and not linha["minimo"] and linha["cobertura"] < 1:
            linha["atual"] = True
            marcada = True
    return linhas


@router.get("/fragmentos/agora", response_class=HTMLResponse)
def fragmento_agora(request: Request, dia: str | None = None, db: Session = Depends(get_db)):
    """Fragmento HTMX: o topo da tela Hoje, recarregado a cada meta concluida.

    Sem isto o cartao "estude agora" continuaria mostrando a meta que voce
    acabou de fechar ate recarregar a pagina.
    """
    plano = plano_ativo(db)
    if not plano:
        return HTMLResponse("")
    alvo = date.fromisoformat(dia) if dia else date.today()
    return templates.TemplateResponse(
        request,
        "partials/agora.html",
        _agora(db, plano, alvo, metas_do_dia(db, plano, alvo), metas_atrasadas(db, plano, alvo)),
    )


@router.get("/fragmentos/resumo-dia", response_class=HTMLResponse)
def resumo_dia(request: Request, dia: str | None = None, db: Session = Depends(get_db)):
    """Fragmento HTMX: a faixa de KPIs, recarregada a cada meta concluida."""
    plano = plano_ativo(db)
    if not plano:
        return HTMLResponse("")

    alvo = date.fromisoformat(dia) if dia else date.today()
    metas = metas_do_dia(db, plano, alvo)

    total = sum(m.minutos for m in metas)
    feito = sum(m.minutos for m in metas if m.status == StatusMeta.CONCLUIDA)
    prova = plano.edital.data_prova if plano.edital else None

    return templates.TemplateResponse(
        request,
        "partials/kpis.html",
        {
            "plano": plano,
            "resumo": stats.resumo(db, plano),
            "meta_semanal": sum(plano.capacidade),
            "minutos_total": total,
            "minutos_feito": feito,
            "progresso": (feito / total * 100) if total else 0,
            "dias_para_prova": (prova - date.today()).days if prova else None,
        },
    )


@router.get("/agenda", response_class=HTMLResponse)
def agenda(request: Request, dia: str | None = None, db: Session = Depends(get_db)):
    plano = plano_ativo(db)
    if not plano:
        return RedirectResponse("/plano/novo", status_code=303)

    alvo = date.fromisoformat(dia) if dia else date.today()
    dias = semana_de(alvo)
    metas = list(
        db.scalars(
            select(Meta)
            .where(Meta.plano_id == plano.id, Meta.data.between(dias[0], dias[-1]))
            .order_by(Meta.data, Meta.ordem)
        )
    )
    por_dia: dict[date, list[Meta]] = {d: [] for d in dias}
    for meta in metas:
        por_dia[meta.data].append(meta)

    # distribuicao da semana por disciplina: mostra se o rodizio esta mesmo
    # dando mais espaco ao que tem peso maior no edital
    disciplinas: dict[int, dict] = {}
    minutos_tipo: dict[str, int] = {}
    total = 0
    concluido = 0

    for meta in metas:
        total += meta.minutos
        if meta.status == StatusMeta.CONCLUIDA:
            concluido += meta.minutos

        minutos_tipo[meta.tipo.value] = minutos_tipo.get(meta.tipo.value, 0) + meta.minutos

        disc = meta.assunto.disciplina if meta.assunto else None
        chave = disc.id if disc else 0
        if chave not in disciplinas:
            disciplinas[chave] = {
                "nome": disc.nome if disc else "Lei seca",
                "cor": disc.cor if disc else "#64748b",
                "minutos": 0,
            }
        disciplinas[chave]["minutos"] += meta.minutos

    ordenadas = sorted(disciplinas.values(), key=lambda d: d["minutos"], reverse=True)
    maior = ordenadas[0]["minutos"] if ordenadas else 0
    for d in ordenadas:
        d["proporcao"] = (d["minutos"] / maior * 100) if maior else 0

    return templates.TemplateResponse(
        request,
        "agenda.html",
        {
            "plano": plano,
            "hoje": date.today(),
            "dias": dias,
            "por_dia": por_dia,
            "disciplinas": ordenadas,
            "minutos_tipo": minutos_tipo,
            "minutos_total": total,
            "minutos_feito": concluido,
            "progresso": (concluido / total * 100) if total else 0,
            "qtd_metas": len(metas),
            "semana_anterior": (dias[0] - timedelta(days=7)).isoformat(),
            "semana_seguinte": (dias[0] + timedelta(days=7)).isoformat(),
        },
    )


@router.get("/plano/novo", response_class=HTMLResponse)
def plano_novo(request: Request, db: Session = Depends(get_db)):
    # concurso com prova ja feita e sem plano nenhum so atrapalha a escolha (foi
    # o caso do PPRN). Sai da lista, nao do banco: com plano, continua aparecendo.
    com_plano = set(db.scalars(select(Plano.edital_id)))
    editais = [
        e for e in db.scalars(select(Edital).order_by(Edital.nome))
        if e.data_prova is None or e.data_prova >= date.today() or e.id in com_plano
    ]
    ativo = plano_ativo(db)

    # contagem de metas por plano, para a lista mostrar o tamanho de cada um
    contagens = dict(
        db.execute(select(Meta.plano_id, func.count(Meta.id)).group_by(Meta.plano_id)).all()
    )
    planos = [
        {
            "obj": p,
            "metas": contagens.get(p.id, 0),
            "ativo": bool(ativo and ativo.id == p.id),
        }
        for p in db.scalars(select(Plano).order_by(Plano.criado_em.desc()))
    ]

    return templates.TemplateResponse(
        request,
        "plano_novo.html",
        {
            "editais": editais,
            "hoje": date.today(),
            "plano": ativo,
            "planos": planos,
            # edital feito para ser estudado em trilha: o formulario ja
            # sugere a ordem certa em vez de deixar o rodizio por engano
            "trilhas": {
                e.id for e in editais if any(eh_minimo(d) for d in e.disciplinas)
            },
        },
    )
