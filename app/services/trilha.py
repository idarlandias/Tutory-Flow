"""A trilha: disciplina por disciplina, assunto por assunto, onde voce esta.

Tres estados por assunto, do mais claro ao mais forte:
  - nao iniciado: nenhum bloco de teoria concluido;
  - em estudo: comecou, mas ainda nao provou que sabe;
  - dominado: teoria toda concluida E pelo menos 10 questoes registradas no
    assunto com 80% de acerto ou mais.

"Dominado" nao e "li tudo". Quem so leu fica em "falta treinar" ate resolver
questao — e quem resolveu e ficou abaixo de 80% fica em "reforcar".

Onde o assunto tem mini-simulado no app, quem decide e o ULTIMO mini entregue:
80% ou mais domina, menos que isso manda reforcar — mesmo que a soma antiga de
questoes diga outra coisa. E o ultimo, e nao o melhor, porque a pergunta e
"voce sabe hoje?". Sem nenhum mini entregue, vale a regra das questoes
registradas: o historico trazido de outro plano nao se perde.
"""
from __future__ import annotations

from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Meta, Plano, Sessao, StatusMeta, TipoMeta
from app.services import concursos, estudo
from app.services import conteudo as acervo
from app.services.planner import cota_semanal, fator_teoria, horizonte, minutos_de_teoria

QUESTOES_PARA_DOMINAR = 10
TAXA_PARA_DOMINAR = 0.80

NAO_INICIADO = "nao_iniciado"
EM_ESTUDO = "em_estudo"
FALTA_TREINAR = "falta_treinar"
REFORCAR = "reforcar"
DOMINADO = "dominado"

ROTULO_ESTADO = {
    NAO_INICIADO: "Não iniciado",
    EM_ESTUDO: "Em estudo",
    FALTA_TREINAR: "Falta treinar",
    REFORCAR: "Reforçar",
    DOMINADO: "Dominado",
}


def estado_do_assunto(
    teoria_feita: int,
    teoria_total: int,
    acertos: int,
    questoes: int,
    mini: bool | None = None,
) -> str:
    """`mini`: True/False = passou ou nao no ultimo mini-simulado entregue;
    None = nunca entregou um (ou o assunto nao tem mini)."""
    if teoria_total and teoria_feita >= teoria_total:
        if mini is not None:
            return DOMINADO if mini else REFORCAR
        if questoes >= QUESTOES_PARA_DOMINAR:
            if acertos / questoes >= TAXA_PARA_DOMINAR:
                return DOMINADO
            return REFORCAR
        return FALTA_TREINAR
    if teoria_feita or questoes or mini is not None:
        return EM_ESTUDO
    return NAO_INICIADO


def panorama(db: Session, plano: Plano, hoje: date | None = None) -> dict:
    hoje = hoje or date.today()
    limite = horizonte(plano)

    # minutos de teoria por assunto, separados em feito e total, e a data da
    # proxima meta pendente — tudo numa consulta so
    teoria: dict[int, dict] = {}
    linhas = db.execute(
        select(
            Meta.assunto_id,
            Meta.status,
            func.sum(Meta.minutos),
            func.min(Meta.data),
        )
        .where(
            Meta.plano_id == plano.id,
            Meta.tipo == TipoMeta.TEORIA,
            Meta.assunto_id.is_not(None),
            Meta.status != StatusMeta.PULADA,
        )
        .group_by(Meta.assunto_id, Meta.status)
    ).all()
    for assunto_id, status, minutos, primeira in linhas:
        item = teoria.setdefault(assunto_id, {"feito": 0, "total": 0, "proxima": None})
        item["total"] += int(minutos or 0)
        if status == StatusMeta.CONCLUIDA:
            item["feito"] += int(minutos or 0)
        elif status == StatusMeta.PENDENTE:
            item["proxima"] = _como_data(primeira)

    questoes: dict[int, tuple[int, int]] = {
        assunto_id: (int(acertos or 0), int(total or 0))
        for assunto_id, acertos, total in db.execute(
            select(
                Meta.assunto_id,
                func.sum(Sessao.acertos),
                func.sum(Sessao.total_questoes),
            )
            .join(Sessao, Sessao.meta_id == Meta.id)
            .where(Meta.plano_id == plano.id, Meta.assunto_id.is_not(None))
            .group_by(Meta.assunto_id)
        ).all()
    }

    siglas = {f.sigla: f for f in concursos.fichas(db) if f.sigla}
    ultimas = estudo.ultimas_provas(db)

    etapas = []
    atual_marcada = False
    contagem = {estado: 0 for estado in ROTULO_ESTADO}
    for disciplina in plano.edital.disciplinas:
        itens = []
        feito_min = 0
        total_min = 0
        for assunto in disciplina.assuntos:
            t = teoria.get(assunto.id, {"feito": 0, "total": 0, "proxima": None})
            previsto = minutos_de_teoria(assunto, fator_teoria(plano))
            # assunto que nao coube no plano nao tem meta: vale o que o
            # edital preve, senao ele sumiria da conta de "quanto falta"
            total = max(t["total"], previsto)
            acertos, total_q = questoes.get(assunto.id, (0, 0))
            material = acervo.por_assunto(assunto.nome)
            prova = ultimas.get(material.chave) if material else None
            estado = estado_do_assunto(
                t["feito"], total, acertos, total_q, estudo.passou(prova) if prova else None
            )
            contagem[estado] += 1
            feito_min += min(t["feito"], total)
            total_min += total
            proxima = t["proxima"]
            itens.append(
                {
                    "assunto": assunto,
                    "nota": concursos.nota_sem_etiqueta(assunto.material_nota),
                    "fichas": [
                        siglas[s]
                        for s in concursos.etiquetas(assunto.material_nota)
                        if s in siglas
                    ],
                    "estado": estado,
                    "rotulo": ROTULO_ESTADO[estado],
                    "progresso": (t["feito"] / total * 100) if total else 0,
                    "acertos": acertos,
                    "questoes": total_q,
                    "taxa": (acertos / total_q) if total_q else None,
                    "proxima": proxima,
                    "conteudo": material,
                    "mini": prova,
                    "sem_meta": t["total"] == 0,
                    "depois_da_prova": bool(proxima and proxima > limite),
                    "atrasado": bool(proxima and proxima < hoje),
                }
            )
        if not itens:
            continue
        dominados = sum(1 for i in itens if i["estado"] == DOMINADO)
        concluida = all(i["estado"] not in (NAO_INICIADO, EM_ESTUDO) for i in itens)
        cota = cota_semanal(disciplina, plano.regras)
        minimo = cota > 0
        atual = False
        if not minimo and not concluida and not atual_marcada:
            atual = True
            atual_marcada = True
        etapas.append(
            {
                "horas_semana": cota // 60,
                "disciplina": disciplina,
                "minimo": minimo,
                "atual": atual,
                "concluida": concluida,
                "itens": itens,
                "dominados": dominados,
                "total": len(itens),
                "progresso": (feito_min / total_min * 100) if total_min else 0,
                "falta_min": max(0, total_min - feito_min),
                "fora": sum(1 for i in itens if i["sem_meta"] or i["depois_da_prova"]),
            }
        )

    total_assuntos = sum(e["total"] for e in etapas)
    return {
        "etapas": etapas,
        "contagem": contagem,
        "total_assuntos": total_assuntos,
        "dominados": contagem[DOMINADO],
        "fora": sum(e["fora"] for e in etapas),
        "limite": limite,
        "questoes_para_dominar": QUESTOES_PARA_DOMINAR,
        "taxa_para_dominar": TAXA_PARA_DOMINAR,
        "tem_etiqueta": any(i["fichas"] for e in etapas for i in e["itens"]),
    }


def _como_data(valor) -> date | None:
    """min() do SQLite pode voltar date ou string, dependendo do driver."""
    if valor is None or isinstance(valor, date):
        return valor
    return date.fromisoformat(str(valor))
