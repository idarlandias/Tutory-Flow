"""Importacao de editais a partir de arquivos YAML em seeds/."""
from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

import yaml
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    Assunto,
    Disciplina,
    Edital,
    EventoCronograma,
    ItemChecklist,
    LeiSecaTexto,
)

# paleta usada pra colorir a agenda por disciplina
CORES = [
    "#ef4444",
    "#f97316",
    "#eab308",
    "#22c55e",
    "#14b8a6",
    "#3b82f6",
    "#8b5cf6",
    "#ec4899",
    "#64748b",
]


def _data(valor) -> date | None:
    if not valor:
        return None
    if isinstance(valor, date):
        return valor
    return datetime.strptime(str(valor), "%Y-%m-%d").date()


def importar_edital(db: Session, caminho: Path, sobrescrever: bool = False) -> Edital:
    """Le um YAML de edital e grava (ou devolve) o Edital correspondente."""
    dados = yaml.safe_load(caminho.read_text(encoding="utf-8"))
    cabecalho = dados["edital"]

    existente = db.scalar(select(Edital).where(Edital.nome == cabecalho["nome"]))
    if existente and not sobrescrever:
        return existente

    # O checklist e a unica coisa aqui que guarda PROGRESSO do usuario, e nao
    # dado derivado do edital. Apagar o edital cascateia ate ele e levaria
    # junto a lembranca de que a certidao ja foi pedida. Entao o que esta
    # marcado e salvo antes e reaplicado depois de recriar.
    #
    # A chave e (item do cronograma, TITULO) e nao a ordem: inserir uma
    # providencia nova no meio da lista empurra a ordem de todas as seguintes,
    # e o progresso iria parar no item errado — silenciosamente, que e o pior
    # jeito de errar aqui.
    marcados: dict[tuple[int, str], datetime | None] = {}
    if existente:
        for evento in existente.cronograma:
            for item in evento.checklist:
                if item.feito:
                    marcados[(evento.item, item.titulo)] = item.feito_em
        db.delete(existente)
        db.flush()

    edital = Edital(
        nome=cabecalho["nome"],
        banca=cabecalho.get("banca", ""),
        data_prova=_data(cabecalho.get("data_prova")),
        total_questoes=cabecalho.get("total_questoes", 0),
        total_pontos=cabecalho.get("total_pontos", 0),
        nota_minima=cabecalho.get("nota_minima", 0),
    )
    db.add(edital)

    for i, item in enumerate(dados.get("disciplinas", [])):
        disciplina = Disciplina(
            edital=edital,
            nome=item["nome"],
            peso=item.get("peso", 1),
            questoes=item.get("questoes", 0),
            pontos=item.get("pontos", 0),
            ordem=i,
            cor=CORES[i % len(CORES)],
        )
        db.add(disciplina)
        for j, assunto in enumerate(item.get("assuntos", [])):
            db.add(
                Assunto(
                    disciplina=disciplina,
                    nome=assunto["nome"],
                    ordem=j,
                    horas_teoria=float(assunto.get("horas", 2)),
                    material_url=assunto.get("material_url", ""),
                    questoes_url=assunto.get("questoes_url", ""),
                    incidencia=float(assunto.get("incidencia", 0)),
                    provas=str(assunto.get("provas", "")),
                    tendencia=assunto.get("tendencia", ""),
                )
            )

    for k, evento in enumerate(dados.get("cronograma") or []):
        numero = evento.get("item", k + 1)
        registro = EventoCronograma(
            edital=edital,
            item=numero,
            titulo=evento["titulo"],
            descricao=evento.get("descricao", ""),
            inicio=_data(evento["inicio"]),
            fim=_data(evento.get("fim")),
            acao=bool(evento.get("acao", False)),
            ordem=k,
        )
        db.add(registro)
        for j, item in enumerate(evento.get("checklist") or []):
            chave = (numero, item["titulo"])
            estava_feito = chave in marcados
            db.add(
                ItemChecklist(
                    evento=registro,
                    titulo=item["titulo"],
                    detalhe=item.get("detalhe", ""),
                    condicional=item.get("condicional", ""),
                    ordem=j,
                    feito=estava_feito,
                    feito_em=marcados.get(chave),
                )
            )

    lei_seca = dados.get("lei_seca") or {}
    minutos = lei_seca.get("minutos", 15)
    for k, texto in enumerate(lei_seca.get("textos", [])):
        db.add(LeiSecaTexto(edital=edital, texto=texto, minutos=minutos, ordem=k))

    db.commit()
    db.refresh(edital)
    return edital


def importar_pasta(db: Session, pasta: Path) -> list[Edital]:
    """Importa todo seed da pasta, menos os que comecam com "_".

    O prefixo "_" marca arquivo que NAO e edital de verdade — hoje so o
    _MODELO.yaml, que existe para ser copiado. Sem esta regra, o modelo viraria
    um concurso fantasma no banco no primeiro boot, com disciplinas chamadas
    "Disciplina de maior peso" e data de prova "AAAA-MM-DD".
    """
    return [
        importar_edital(db, arquivo)
        for arquivo in sorted(pasta.glob("*.yaml"))
        if not arquivo.name.startswith("_")
    ]
