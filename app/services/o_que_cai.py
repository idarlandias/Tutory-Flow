"""Quanto cada assunto vale nas provas dele e a frase que explica isso.

A conta e a de app/dados/o_que_cai.yaml: pontos da materia na prova x fatia do
assunto nas questoes contadas, somando as tres provas. Serve para por em ordem
e para dizer o porque com numero de verdade; assunto sem contagem vale zero e a
tela diz que ele esta no edital, sem inventar motivo.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import yaml

from app.config import BASE_DIR

ARQUIVO = BASE_DIR / "app" / "dados" / "o_que_cai.yaml"
RESOLUCAO = "Res. CONTRAN"
POUCO = 3  # com menos questoes que isto, o numero nao sustenta motivo nenhum


@dataclass(frozen=True)
class Contagem:
    """O que a tela pode citar: `vistas` de `total` questoes, em `provas`."""

    materia: str  # "61 de 230 questoes de <materia>"
    onde: str  # "o que mais cai <onde>"
    vistas: int
    total: int
    provas: int
    lider: bool  # o assunto mais cobrado da materia


@lru_cache(maxsize=1)
def _dados() -> dict:
    return yaml.safe_load(ARQUIVO.read_text(encoding="utf-8"))


@lru_cache(maxsize=512)
def pontos(assunto: str) -> float:
    """Pontos que o assunto deve valer somando as tres provas. Estimativa."""
    d = _dados()
    return sum(d["amostras"][k]["pontos"] * n / d["amostras"][k]["de"] for k, n in d["assuntos"].get(assunto, {}).items())


def _vistas(assunto: str, materia: str) -> float:
    d = _dados()
    return sum(n for k, n in d["assuntos"].get(assunto, {}).items() if _citavel(k) == materia)


def _citavel(amostra: str) -> str:
    a = _dados()["amostras"][amostra]
    return a["materia"] if a.get("mostra", True) else ""


@lru_cache(maxsize=512)
def contagem(assunto: str) -> Contagem | None:
    """A contagem de questoes do assunto, na materia em que ele mais apareceu.
    Resolucao do Contran e contada junto: cada uma, sozinha, caiu pouco."""
    d = _dados()
    materias = {_citavel(k) for k in d["assuntos"].get(assunto, {})} - {""}
    if not materias:
        return None
    materia = max(materias, key=lambda m: _vistas(assunto, m))
    if assunto.startswith(RESOLUCAO):
        vistas = sum(_vistas(a, materia) for a in d["assuntos"] if a.startswith(RESOLUCAO))
    else:
        vistas = _vistas(assunto, materia)
    amostras = [a for a in d["amostras"].values() if a["materia"] == materia and a.get("mostra", True)]
    lider = not assunto.startswith(RESOLUCAO) and vistas >= max(
        _vistas(a, materia) for a in d["assuntos"] if not a.startswith(RESOLUCAO))
    return Contagem(d["materias"][materia]["de"], d["materias"][materia]["em"], round(vistas), sum(a["de"] for a in amostras),
                    sum(a["cadernos"] for a in amostras), lider)


def motivo(assunto: str, apoio: bool = False) -> str:
    """Uma linha, so com o que foi contado ou com a regra do edital."""
    if apoio:
        return _dados()["apoio"]
    c = contagem(assunto)
    if c and c.vistas >= POUCO:
        numeros = f"{c.vistas} de {c.total} questões"
        if assunto.startswith(RESOLUCAO):
            return f"As resoluções do Contran foram {numeros} de {c.materia}."
        return f"É o que mais cai {c.onde}: {numeros}." if c.lider else f"Caiu em {numeros} de {c.materia}."
    # sem contagem propria: a fatia medida nas provas da Consulpam, que e em %
    fatias = [(n, k) for k, n in _dados()["assuntos"].get(assunto, {}).items() if k in _dados()["em_cem"]]
    if fatias and max(fatias)[0] >= POUCO:
        n, k = max(fatias)
        return f"Na Consulpam, foi {n} em cada 100 questões de {_dados()['em_cem'][k]}."
    return "Está no edital, mas apareceu pouco nas provas contadas."
