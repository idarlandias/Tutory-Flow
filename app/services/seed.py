"""Importacao de editais a partir de arquivos YAML em seeds/."""
from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path

import yaml
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    Assunto,
    Disciplina,
    Edital,
    EventoCronograma,
    FichaConcurso,
    ItemChecklist,
    LeiSecaTexto,
    Meta,
    Plano,
    Sessao,
    StatusMeta,
)


class ProgressoEmRisco(RuntimeError):
    """Reimportar apagaria estudo ja feito.

    Existe porque a perda aqui e silenciosa: `Plano.edital_id` tem
    `ondelete=CASCADE`, entao apagar o Edital para recria-lo leva junto o
    plano e todas as metas concluidas. O erro estoura ANTES do delete.
    """


def snapshot_progresso(db: Session, edital: Edital) -> list[dict]:
    """Fotografa o que ja foi estudado, num formato que sobrevive ao delete.

    A chave e o NOME do assunto, nunca o id: o id e recriado a cada
    importacao, e guardar id devolveria progresso para o assunto errado.
    Guarda tambem acertos e questoes — sem isso o painel de desempenho
    voltaria zerado e o plano de revisao perderia a nocao do que e ponto fraco.
    """
    metas = db.scalars(
        select(Meta)
        .join(Plano, Plano.id == Meta.plano_id)
        .where(Plano.edital_id == edital.id, Meta.status == StatusMeta.CONCLUIDA)
        .order_by(Meta.data, Meta.ordem)
    ).all()

    agrupado: dict[tuple[str, str, str], dict] = {}
    for meta in metas:
        if meta.assunto is None:
            continue
        chave = (meta.assunto.disciplina.nome, meta.assunto.nome, meta.tipo.name)
        item = agrupado.setdefault(
            chave,
            {
                "disciplina": chave[0],
                "assunto": chave[1],
                "tipo": chave[2],
                "blocos": 0,
                "minutos": 0,
                "acertos": 0,
                "questoes": 0,
                "concluida_em": None,
            },
        )
        item["blocos"] += 1
        item["minutos"] += meta.minutos
        for sessao in meta.sessoes:
            item["acertos"] += sessao.acertos
            item["questoes"] += sessao.total_questoes
        if meta.concluida_em and (
            item["concluida_em"] is None or meta.concluida_em < item["concluida_em"]
        ):
            item["concluida_em"] = meta.concluida_em
    return list(agrupado.values())


def restaurar_progresso(db: Session, plano: Plano, snapshot: list[dict]) -> int:
    """Remarca num plano novo o que o snapshot diz que ja foi feito.

    Devolve quantos blocos voltaram. Assunto que saiu do edital na
    retificacao simplesmente nao acha par e e ignorado — retificacao que
    exclui conteudo e normal, e nao pode derrubar a restauracao inteira.
    """
    voltaram = 0
    for item in snapshot:
        assunto = db.scalar(
            select(Assunto)
            .join(Disciplina, Disciplina.id == Assunto.disciplina_id)
            .where(
                Assunto.nome == item["assunto"],
                Disciplina.edital_id == plano.edital_id,
            )
        )
        if assunto is None:
            continue

        blocos = db.scalars(
            select(Meta)
            .where(
                Meta.plano_id == plano.id,
                Meta.assunto_id == assunto.id,
                Meta.tipo == item["tipo"],
            )
            .order_by(Meta.data, Meta.ordem)
        ).all()

        # O alvo e "este assunto tem N blocos feitos", nao "marque mais N".
        # Olhar so as PENDENTES faria a segunda restauracao marcar outros N
        # blocos por cima dos que ja voltaram, inventando estudo que nao houve.
        ja_feitos = sum(1 for m in blocos if m.status == StatusMeta.CONCLUIDA)
        faltam = item["blocos"] - ja_feitos
        if faltam <= 0:
            continue

        pendentes = [m for m in blocos if m.status == StatusMeta.PENDENTE]
        for meta in pendentes[:faltam]:
            meta.status = StatusMeta.CONCLUIDA
            meta.concluida_em = item.get("concluida_em") or datetime.now()
            voltaram += 1

        if item.get("questoes") and pendentes:
            db.add(
                Sessao(
                    meta_id=pendentes[0].id,
                    minutos=item.get("minutos", 0),
                    acertos=item["acertos"],
                    total_questoes=item["questoes"],
                    nota="restaurado de importacao anterior",
                )
            )
    db.commit()
    return voltaram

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


def importar_edital(
    db: Session,
    caminho: Path,
    sobrescrever: bool = False,
    forcar: bool = False,
) -> Edital:
    """Le um YAML de edital e grava (ou devolve) o Edital correspondente.

    Sobrescrever recria o Edital do zero, e isso CASCATEIA ate as metas: o
    plano inteiro e o estudo ja feito vao junto. Por isso, havendo progresso,
    a funcao recusa em vez de apagar — quem quiser mesmo assim passa
    `forcar=True`, de preferencia depois de guardar `snapshot_progresso`.
    """
    dados = yaml.safe_load(caminho.read_text(encoding="utf-8"))
    cabecalho = dados["edital"]

    existente = db.scalar(select(Edital).where(Edital.nome == cabecalho["nome"]))
    if existente and not sobrescrever:
        # O edital fica como esta, mas a ficha e regravada: ela nao guarda
        # progresso, e e assim que um edital importado antes de a ficha
        # existir (Jaguaribe, no banco da nuvem) passa a ter a sua.
        if gravar_ficha(db, existente, dados.get("ficha")):
            db.commit()
        return existente

    if existente and not forcar:
        feitas = db.scalar(
            select(func.count(Meta.id))
            .join(Plano, Plano.id == Meta.plano_id)
            .where(Plano.edital_id == existente.id, Meta.status != StatusMeta.PENDENTE)
        )
        if feitas:
            raise ProgressoEmRisco(
                f"Reimportar apagaria {feitas} metas ja concluidas ou em andamento "
                f"do edital {existente.nome!r}, porque recriar o edital cascateia "
                "ate o plano. Guarde snapshot_progresso() e repita com "
                "forcar=True (no CLI: --forcar), ou use 'restaurar' depois de "
                "gerar o plano novo."
            )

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
                    material_nota=assunto.get("material_nota", ""),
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

    gravar_ficha(db, edital, dados.get("ficha"))
    db.commit()
    db.refresh(edital)
    return edital


CAMPOS_DA_FICHA = (
    "sigla",
    "apelido",
    "cargo",
    "orgao",
    "cor",
    "horario",
    "duracao_min",
    "alternativas",
    "vagas",
    "cadastro_reserva",
    "salario",
    "taxa",
    "minimo_disciplina",
    "regra",
)


def gravar_ficha(db: Session, edital: Edital, dados: dict | None) -> bool:
    """Cria ou atualiza a ficha do concurso a partir do bloco `ficha:` do seed.

    Devolve True se gravou algo. Seed sem `ficha:` nao apaga ficha que ja
    existe: a trilha, por exemplo, nao e concurso e nao tem ficha nenhuma.
    """
    if not dados:
        return False

    ficha = edital.ficha
    if ficha is None:
        ficha = FichaConcurso(edital=edital)
        db.add(ficha)

    for campo in CAMPOS_DA_FICHA:
        if campo in dados:
            setattr(ficha, campo, dados[campo])
    ficha.inscricao_ate = _data(dados.get("inscricao_ate"))
    ficha.estrutura_json = json.dumps(dados.get("estrutura") or [], ensure_ascii=False)
    return True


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
