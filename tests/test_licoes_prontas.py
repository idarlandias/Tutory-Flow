"""Licoes que esperam a gravacao no banco (pacotes/licoes-*): entram inteiras ou nao entram."""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pytest
import yaml

from app.services import licoes, pacotes

RAIZ = Path(__file__).resolve().parent.parent
ARQUIVOS = sorted((RAIZ / "pacotes").glob("licoes-*/*.json"))


def _dados(arquivo: Path) -> dict:
    return json.loads(arquivo.read_text(encoding="utf-8"))


def _perguntas(dados: dict):
    for ideia in dados["ideias"]:
        yield ideia["tente"]
        yield from ideia["perguntas"]


def test_ha_licoes_e_nenhuma_chave_repete():
    chaves = [_dados(a)["chave"] for a in ARQUIVOS]
    assert chaves
    assert len(set(chaves)) == len(chaves)
    assert not [c for c in chaves if licoes.do_repositorio(c)]


@pytest.mark.parametrize("arquivo", ARQUIVOS, ids=lambda a: a.stem)
def test_licao_passa_na_conferencia_do_app(arquivo):
    dados = _dados(arquivo)
    assert dados["chave"] == arquivo.stem
    assert pacotes.conferir("licao", dados).chave == arquivo.stem


def test_assunto_existe_na_trilha():
    trilha = yaml.safe_load((RAIZ / "seeds" / "trilha-2027-jaguaribe-itaitinga.yaml").read_text(encoding="utf-8"))
    nomes = {a["nome"] for d in trilha["disciplinas"] for a in d["assuntos"]}
    assert not [a.stem for a in ARQUIVOS if _dados(a)["assunto"] not in nomes]


def test_a_letra_certa_nao_entrega_a_resposta():
    letras = Counter(q["correta"] for a in ARQUIVOS for q in _perguntas(_dados(a)))
    total = sum(letras.values())
    assert set(letras) == set("ABCD")
    assert max(letras.values()) < total * 0.35
