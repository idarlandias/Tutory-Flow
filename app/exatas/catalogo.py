"""Quais habilidades existem, em que ordem e para qual prova.

A ordem e a do que rende ponto com menos tempo. Fontes, lidas em 28/12/2026:
  - Itaitinga (edital 03/2026, IDIB): 5 questoes nas duas provas, minimo de
    50% em cada disciplina, ou seja, 3 certas;
  - IDIB em 2026: das 40 questoes mais novas que o QConcursos classifica em
    Raciocinio Logico, 32 sao de circulos (conjuntos e "todo, algum"), negacao
    e equivalencia ou sequencias. Porcentagem pode estar em outra categoria do
    site, que nao foi lida;
  - Consulpam: contagem deste repositorio (seeds e analise/), em que regra de
    tres com porcentagem e resolucao de problemas vem na frente.
"""
from __future__ import annotations

from dataclasses import dataclass

from app.exatas import barra, casos, circulos, contagens
from app.exatas.nucleo import Gerador


@dataclass(frozen=True)
class Maquina:
    chave: str
    nome: str
    serve: str  # quando usar, na tela "qual desenho resolve?"


@dataclass(frozen=True)
class Habilidade:
    chave: str
    nome: str
    maquina: Maquina
    grupo: int  # 1 garante o minimo, 2 completa, 3 so se sobrar tempo
    gerador: Gerador
    assunto: str  # nome igual ao do seed: e o elo com o plano
    cai_em: str


BARRA = Maquina("barra", "Barra", "Um pedaço de um total: porcentagem e regra de três direta")
CIRCULOS = Maquina("circulos", "Círculos", "Grupos que se misturam: conjuntos, todo, algum e nenhum")
CASOS = Maquina("casos", "Quem quebra a regra", "Negar ou trocar uma frase com e, ou, se")
ESCADA = Maquina("escada", "Escada", "O próximo da fila: sequências de números e letras")
AREA = Maquina("area", "Retângulo", "Um sobe e o outro desce: regra de três inversa")
CAIXAS = Maquina("caixas", "Caixas", "Repartir um total em partes que você não conhece")
COLUNAS = Maquina("colunas", "Colunas", "Nivelar valores diferentes: média")
SEMANA = Maquina("semana", "Semana", "Que dia vai cair: calendário")

GRUPOS = {
    1: ("Comece por aqui", "O que mais aparece nas duas bancas."),
    2: ("Depois, complete", "Aparece menos, ou é a virada de uma ideia que você já domina."),
    3: ("Só se sobrar tempo", "Não troque por trânsito nem por português."),
}

PORCENTO = "Regra de tres simples e porcentagem"
LOGICA = "Raciocinio logico e nocoes de logica"
SEQUENCIAS = "Sequencias, padroes e progressoes (PA e PG)"
PROBLEMAS = "Resolucao de problemas"
ESTATISTICA = "Fundamentos de estatistica"
IDIB, CONSULPAM, AMBAS = "Itaitinga", "Jaguaribe", "Itaitinga e Jaguaribe"

# Comeca pela porcentagem de proposito: sao dois passos, e o primeiro acerto
# vem cedo. Depois alterna o que pesa em cada banca.
TODAS: tuple[Habilidade, ...] = (
    Habilidade("parte", "Quanto é tantos por cento", BARRA, 1, barra.parte, PORCENTO, CONSULPAM),
    Habilidade("conjuntos", "Dois grupos que se misturam", CIRCULOS, 1, circulos.conjuntos, LOGICA, IDIB),
    Habilidade("desconto", "Desconto e o que sobra", BARRA, 1, barra.desconto, PORCENTO, CONSULPAM),
    Habilidade("nega-e-ou", "Negar uma frase com “e” ou “ou”", CASOS, 1, casos.nega_e_ou, LOGICA, AMBAS),
    Habilidade("sequencia", "O próximo da sequência", ESCADA, 1, contagens.sequencia, SEQUENCIAS, IDIB),
    Habilidade("direta", "Regra de três direta", BARRA, 1, barra.direta, PORCENTO, CONSULPAM),
    Habilidade("nega-se", "Negar “se, então”", CASOS, 1, casos.nega_se, LOGICA, AMBAS),
    Habilidade("todo-algum", "Todo, algum e nenhum: o que se conclui", CIRCULOS, 1, circulos.todo_algum, LOGICA, IDIB),
    Habilidade("nega-todo", "Negar “todo”, “algum” e “nenhum”", CIRCULOS, 2, casos.nega_todo, LOGICA, IDIB),
    Habilidade("inversa", "Regra de três inversa", AREA, 2, barra.inversa, PORCENTO, CONSULPAM),
    Habilidade("equivale-se", "Frase equivalente ao “se, então”", CASOS, 2, casos.equivale_se, LOGICA, AMBAS),
    Habilidade("que-porcento", "Que porcentagem é essa", BARRA, 2, barra.que_porcento, PORCENTO, CONSULPAM),
    Habilidade("repartir", "Repartir um total em partes desiguais", CAIXAS, 2, contagens.repartir, PROBLEMAS, CONSULPAM),
    Habilidade("aumento", "Preço depois do aumento", BARRA, 2, barra.aumento, PORCENTO, CONSULPAM),
    Habilidade("media", "Média", COLUNAS, 2, contagens.media, ESTATISTICA, CONSULPAM),
    Habilidade("os-dois", "Quantos estão nos dois grupos", CIRCULOS, 2, circulos.os_dois, LOGICA, IDIB),
    Habilidade("antes", "Preço antes do desconto", BARRA, 3, barra.antes, PORCENTO, CONSULPAM),
    Habilidade("seguidos", "Sobe e desce em seguida", BARRA, 3, barra.seguidos, PORCENTO, CONSULPAM),
    Habilidade("calendario", "Que dia da semana vai cair", SEMANA, 3, contagens.calendario, PROBLEMAS, IDIB),
    Habilidade("termo-distante", "O termo lá na frente (PA)", ESCADA, 3, contagens.termo_distante, SEQUENCIAS, IDIB),
)
POR_CHAVE = {h.chave: h for h in TODAS}
MAQUINAS = {h.maquina.chave: h.maquina for h in TODAS}
