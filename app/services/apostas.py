"""Projecao do que deve cair na prova, a partir da incidencia medida.

A conta e simples de proposito: a fatia medida de cada assunto dentro da sua
disciplina, multiplicada pelo numero de questoes que o edital da aquela
disciplina. Nada de modelo — so regra de tres em cima de contagem.

O valor nao esta na formula, esta em ela ser auditavel: cada numero aqui
desce ate uma questao de prova que da pra abrir e ler.

LIMITE: a amostra de transito e penal tem 4 provas; a das demais, 13. Com 4
provas, um assunto que apareceu 1 vez tem incerteza enorme. Por isso toda
projecao sai acompanhada da frequencia (`assunto.provas`) e de um nivel de
confianca derivado dela — e a tela mostra os dois.
"""
from __future__ import annotations

from dataclasses import dataclass

from app.models import Disciplina, Edital

# uma questao precisa de pelo menos esta fatia projetada para virar "aposta
# cheia" na tela; abaixo disso e so ruido estatistico com nome bonito
CORTE_APOSTA = 0.45


@dataclass
class Aposta:
    assunto: object
    disciplina: Disciplina
    questoes: float
    pontos: float
    confianca: str  # "alta" | "media" | "baixa"
    motivo: str

    @property
    def certa(self) -> bool:
        return self.questoes >= 1.0


def _confianca(assunto) -> tuple[str, str]:
    """Nivel de confianca e a frase que o justifica.

    Frequencia pesa mais que percentual: um assunto que aparece em TODAS as
    provas da amostra e aposta melhor que outro com percentual alto vindo de
    uma prova so.
    """
    if not assunto.provas or "/" not in assunto.provas:
        return "baixa", "sem medicao"
    com, total = (int(x) for x in assunto.provas.split("/"))
    if total == 0:
        return "baixa", "sem medicao"
    razao = com / total

    if assunto.tendencia == "alta":
        return "alta", f"em alta — {com} de {total} provas e subindo a cada ano"
    if assunto.tendencia == "baixa":
        return "media", f"em queda — some nas provas mais recentes ({com}/{total})"
    if razao >= 0.75:
        return "alta", f"apareceu em {com} das {total} provas da amostra"
    if razao >= 0.4:
        return "media", f"apareceu em {com} das {total} provas"
    if com == 0:
        return "baixa", f"nao apareceu nas {total} provas medidas"
    return "baixa", f"so {com} vez em {total} provas"


def apostas_do_edital(edital: Edital) -> list[Aposta]:
    """Todas as apostas, da maior projecao para a menor."""
    saida: list[Aposta] = []
    for disciplina in edital.disciplinas:
        for assunto in disciplina.assuntos:
            nivel, motivo = _confianca(assunto)
            saida.append(
                Aposta(
                    assunto=assunto,
                    disciplina=disciplina,
                    questoes=assunto.questoes_previstas,
                    pontos=assunto.pontos_previstos,
                    confianca=nivel,
                    motivo=motivo,
                )
            )
    saida.sort(key=lambda a: -a.questoes)
    return saida


def cartao(edital: Edital) -> dict:
    """Resumo para o topo da tela: quanto da prova as apostas cobrem."""
    todas = apostas_do_edital(edital)
    cheias = [a for a in todas if a.questoes >= CORTE_APOSTA]
    alta = [a for a in cheias if a.confianca == "alta"]

    questoes_cobertas = sum(a.questoes for a in cheias)
    pontos_alta = sum(a.pontos for a in alta)
    return {
        "total_questoes": edital.total_questoes,
        "total_pontos": edital.total_pontos,
        "nota_minima": edital.nota_minima,
        "apostas": len(cheias),
        "questoes_cobertas": questoes_cobertas,
        "cobertura": (
            questoes_cobertas / edital.total_questoes if edital.total_questoes else 0
        ),
        "pontos_alta": pontos_alta,
        "apostas_alta": len(alta),
        # a nota minima e o alvo real: aprovar exige 50 pontos, nao 100
        "cobre_a_minima": pontos_alta >= edital.nota_minima,
    }


def por_disciplina(edital: Edital) -> list[dict]:
    """Uma linha por disciplina, com as tres maiores apostas de cada."""
    linhas = []
    for disciplina in edital.disciplinas:
        apostas = sorted(
            (
                Aposta(
                    assunto=a,
                    disciplina=disciplina,
                    questoes=a.questoes_previstas,
                    pontos=a.pontos_previstos,
                    confianca=_confianca(a)[0],
                    motivo=_confianca(a)[1],
                )
                for a in disciplina.assuntos
            ),
            key=lambda x: -x.questoes,
        )
        medidos = [a for a in apostas if a.assunto.provas]
        linhas.append(
            {
                "disciplina": disciplina,
                "topo": apostas[:3],
                "medidos": len(medidos),
                "total": len(disciplina.assuntos),
                # fatia da prova inteira que esta disciplina representa
                "fatia": (
                    disciplina.questoes / edital.total_questoes
                    if edital.total_questoes
                    else 0
                ),
            }
        )
    linhas.sort(key=lambda x: -x["disciplina"].questoes)
    return linhas
