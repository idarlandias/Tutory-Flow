"""Lei em vigor na data do edital: o que a aula ensina e a prova nao cobra.

Os dados ficam em `vigencia.yaml`. Aqui so se le e se responde duas perguntas:
que avisos esta aula tem, e que aviso este cartao ou questao tem.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path

import yaml

ARQUIVO = Path(__file__).with_name("vigencia.yaml")


def _br(iso: str) -> str:
    return date.fromisoformat(iso).strftime("%d/%m/%Y")


@dataclass(frozen=True)
class Prova:
    nome: str
    edital: str
    regra: str

    @property
    def edital_br(self) -> str:
        return _br(self.edital)


@dataclass(frozen=True)
class Aviso:
    norma: str
    publicada: str
    conteudo: str
    titulo: str
    antes: tuple[str, ...]
    itens: tuple[str, ...]

    @property
    def publicada_br(self) -> str:
        return _br(self.publicada)


@lru_cache(maxsize=1)
def dados() -> dict:
    return yaml.safe_load(ARQUIVO.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def provas() -> dict[str, Prova]:
    return {chave: Prova(**valor) for chave, valor in dados()["provas"].items()}


@lru_cache(maxsize=1)
def avisos() -> tuple[Aviso, ...]:
    datas = dados()["posteriores"]
    return tuple(
        Aviso(
            norma=a["norma"],
            publicada=datas[a["norma"]],
            conteudo=a["conteudo"],
            titulo=a["titulo"],
            antes=tuple(a["antes"]),
            itens=tuple(a["itens"]),
        )
        for a in dados()["avisos"]
    )


def da_aula(conteudo: str) -> list[Aviso]:
    return [a for a in avisos() if a.conteudo == conteudo]


def do_item(chave: str) -> Aviso | None:
    """Aviso do cartao ou da questao de chave "pacote-gu2/q01" ("sim-j/38")."""
    conteudo, _, item = str(chave).partition("/")
    return next((a for a in da_aula(conteudo) if item in a.itens), None)
