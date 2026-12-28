"""Tema visual do quiz: que cenario, que icone e que cor cada assunto usa.

Quiz novo nao precisa de codigo: o tema vem do campo `tema` do pacote ou, sem
ele, do rotulo e das palavras do nome. O que nao casar com nada fica com o
cenario `padrao`. As cores de cada tema moram em app/static/visual.css
(`[data-tema-quiz="..."]`) e as imagens em app/static/cenas/.

As imagens saem de modelos em 3D feitos para o app (assets/cenas/, Blender):
`<cena>-dia.webp` e `<cena>-noite.webp` para o celular, `-largo` para tela
grande, `-prof` com a distancia de cada ponto (usada em cena.js para o cenario
se mexer com profundidade) e `icone-<tema>.webp`.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass


@dataclass(frozen=True)
class Tema:
    chave: str
    nome: str
    descricao: str  # texto alternativo da imagem
    rotulos: tuple[str, ...] = ()
    palavras: tuple[str, ...] = ()


_LISTA = (
    Tema("guarda", "Guarda municipal", "Base da guarda com viatura e escudo",
         ("guarda municipal",),
         ("guarda municipal", "guardas municipais", "13.022", "maria da penha", "desarmamento", "drogas",
          "abuso de autoridade", "crianca e do adolescente", "seguranca publica")),
    Tema("sinalizacao", "Sinalização e resoluções", "Rodovia com placas, cones e radar",
         ("resolucoes do contran", "manuais de sinalizacao"),
         ("contran", "sinalizacao", "placas", "mbst", "semaforica", "fiscalizacao de velocidade")),
    Tema("transito", "Trânsito", "Cruzamento com semáforo, faixa e carros",
         ("ctb", "transito"),
         ("transito", "ctb", "9.503", "infracoes", "habilitacao", "veiculos", "pedestre", "circulacao")),
    Tema("itaitinga", "Itaitinga", "Estrada subindo a serra até a pedreira",
         ("itaitinga",), ("itaitinga",)),
    Tema("portugues", "Português", "Livro aberto, lápis e letras",
         ("portugues", "lingua portuguesa", "redacao"),
         ("portugues", "gramatica", "crase", "pontuacao", "ortografia", "interpretacao de texto", "regencia",
          "concordancia", "redacao", "literatura")),
    Tema("logica", "Lógica e matemática", "Ábaco, dado, sólidos e escada de números",
         ("logica", "matematica", "raciocinio logico"),
         ("logic", "matematica", "porcentagem", "probabilidade", "geometria", "equac", "estatistica",
          "conjuntos numericos", "contabil")),
    Tema("informatica", "Informática", "Notebook, servidores, nuvem e cadeado",
         ("informatica", "tecnologia da informacao"),
         ("informatica", "windows", "linux", "internet", "excel", "word", "software", "hardware", "redes de",
          "banco de dados", "computa", "ciberseguranca")),
    Tema("direito", "Direito", "Tribunal com colunas, balança e malhete",
         ("direito", "legislacao"),
         ("direito", "constitu", "penal", "processo", "licitac", "improbidade", "administra", "lei ", "crimes",
          "etica", "estatuto", "codigo")),
    Tema("padrao", "Estudo", "Livros em escada até a bandeira, relógio e caderno"),
)
TEMAS: dict[str, Tema] = {t.chave: t for t in _LISTA}
PADRAO = TEMAS["padrao"]


def _simples(texto: str) -> str:
    sem = unicodedata.normalize("NFD", texto or "")
    return "".join(c for c in sem if unicodedata.category(c) != "Mn").lower()


def achar(tema: str = "", rotulo: str = "", *textos: str) -> Tema:
    """O tema escolhido; sem ele, o do rotulo; sem ele, o da primeira palavra
    que aparecer nos textos, na ordem da lista (do mais especifico ao geral)."""
    if tema in TEMAS:
        return TEMAS[tema]
    rotulo = _simples(rotulo).strip()
    for t in _LISTA:
        if rotulo and rotulo in t.rotulos:
            return t
    junto = " ".join(_simples(x) for x in (rotulo, *textos))
    for t in _LISTA:
        if any(p in junto for p in t.palavras):
            return t
    return PADRAO


def do_assunto(assunto) -> Tema:
    """Tema de um assunto do plano (ou da meta sem assunto, que e lei seca).
    A disciplina manda, sem o "1. " ou o "Paralelo - " do comeco do nome."""
    if assunto is None:
        return TEMAS["transito"]
    return da_disciplina(assunto.disciplina.nome, assunto.nome)


def sem_ordem(nome: str) -> str:
    """O nome da disciplina sem a ordem do YAML ("1. ", "Paralelo - ")."""
    return re.sub(r"^(?:\d+\. |Paralelo - |Minimo - )", "", nome or "")


def da_disciplina(nome: str, *textos: str) -> Tema:
    return achar("", sem_ordem(nome), *textos)


def do_conteudo(conteudo) -> Tema:
    return achar(conteudo.tema, conteudo.rotulo, conteudo.titulo, conteudo.assunto)


# os quatro temas do modo Lei seca (app/services/lei_seca.py)
_LEI_SECA = {"normas": "transito", "infracoes": "sinalizacao", "medidas": "guarda", "vias": "transito"}


def da_lei_seca(tema: str) -> Tema:
    return TEMAS[_LEI_SECA.get(tema, "transito")]


def do_simulado(simulado) -> Tema:
    return achar(simulado.tema, "", simulado.nome)
