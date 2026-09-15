"""Leitura do cronograma do concurso com noção de urgência.

A tela existe pra responder "o que eu tenho que fazer e quando" sem abrir o
PDF do edital. Toda a inteligencia esta em ordenar por urgencia REAL, que nao
e a mesma coisa que ordenar por data:

- um prazo que fecha em 6 dias e mais urgente que uma prova daqui a 75, mesmo
  a prova sendo o evento mais importante do calendario;
- um evento que so divulga resultado nunca fica vermelho, por mais perto que
  esteja — nao ha nada a perder por chegar um dia depois;
- uma janela ABERTA agora e mais urgente que uma que ainda vai abrir.

O nivel devolvido e o que a tela pinta.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from app.models import Edital, EventoCronograma

# dias para o fechamento de um prazo de acao virar vermelho / ambar
CRITICO_DIAS = 7
ATENCAO_DIAS = 21


@dataclass
class Linha:
    evento: EventoCronograma
    situacao: str    # encerrado | aberto | futuro
    nivel: str       # critico | atencao | aguardando | encerrado
    dias: int        # para fechar, se aberto; para abrir, se futuro
    frase: str       # o texto curto que a tela mostra ao lado


def _frase(evento: EventoCronograma, situacao: str, dias: int) -> str:
    if situacao == "encerrado":
        return "encerrado"
    if situacao == "aberto":
        if evento.janela:
            if dias == 0:
                return "ULTIMO DIA"
            return f"aberto — fecha em {dias} dia{'s' if dias != 1 else ''}"
        return "e hoje"
    if dias == 0:
        return "e hoje"
    if dias == 1:
        return "amanha"
    return f"em {dias} dias"


def _nivel(evento: EventoCronograma, situacao: str, dias: int) -> str:
    if situacao == "encerrado":
        return "encerrado"
    # divulgacao nao tem prazo a perder: nunca alarma
    if not evento.acao:
        return "aguardando"
    if situacao == "aberto":
        return "critico" if dias <= CRITICO_DIAS else "atencao"
    if dias <= CRITICO_DIAS:
        return "critico"
    if dias <= ATENCAO_DIAS:
        return "atencao"
    return "aguardando"


def linha(evento: EventoCronograma, hoje: date | None = None) -> Linha:
    hoje = hoje or date.today()
    situacao = evento.situacao(hoje)
    dias = (
        evento.dias_para_fechar(hoje) if situacao == "aberto" else evento.dias(hoje)
    )
    return Linha(
        evento=evento,
        situacao=situacao,
        nivel=_nivel(evento, situacao, dias),
        dias=dias,
        frase=_frase(evento, situacao, dias),
    )


def agenda(edital: Edital, hoje: date | None = None) -> dict:
    """Tudo que a tela precisa, ja separado por situacao."""
    hoje = hoje or date.today()
    linhas = [linha(e, hoje) for e in edital.cronograma]

    abertos = [x for x in linhas if x.situacao == "aberto"]
    futuros = [x for x in linhas if x.situacao == "futuro"]
    encerrados = [x for x in linhas if x.situacao == "encerrado"]

    # o que exige acao e esta correndo agora, do mais apertado para o menos
    urgentes = sorted(
        [x for x in abertos if x.evento.acao], key=lambda x: x.dias
    )
    # a proxima coisa que voce tem que FAZER, aberta ou nao
    proxima_acao = next(
        iter(urgentes or [x for x in futuros if x.evento.acao]), None
    )

    prova = next(
        (x for x in linhas if "PROVA OBJETIVA" in x.evento.titulo.upper()), None
    )

    # so entra no checklist da tela o que ainda pode ser feito: providencia de
    # evento encerrado nao ajuda mais e so ocuparia espaco
    com_checklist = [
        x for x in linhas if x.evento.checklist and x.situacao != "encerrado"
    ]
    pendencias = sum(x.evento.pendentes for x in com_checklist)

    return {
        "hoje": hoje,
        "linhas": linhas,
        "abertos": abertos,
        "futuros": futuros,
        "encerrados": encerrados,
        "urgentes": urgentes,
        "proxima_acao": proxima_acao,
        "prova": prova,
        "acoes_restantes": sum(
            1 for x in linhas if x.evento.acao and x.situacao != "encerrado"
        ),
        "com_checklist": com_checklist,
        "pendencias": pendencias,
        "providencias": sum(len(x.evento.checklist) for x in com_checklist),
    }
