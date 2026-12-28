"""Os pacotes da pasta `pacotes/`, que entram pelo banco: passam na mesma
validacao do app, sao de assuntos que existem no plano e trazem dica e tipo de
pegadinha coerentes com as alternativas."""
import json
from pathlib import Path

import pytest

from app.services import conteudo, pacotes, simulado
from scripts import quiz_pacote

PASTA = Path(__file__).resolve().parent.parent / "pacotes"
ARQUIVOS = sorted(PASTA.rglob("*.json"))
TIPOS = {"verbo", "numero", "orgao", "conceito", "lista", "palavra", None}


@pytest.mark.parametrize("arquivo", ARQUIVOS, ids=lambda a: a.stem)
def test_pacote_pronto(arquivo):
    dados = json.loads(arquivo.read_text(encoding="utf-8"))
    tipo = quiz_pacote.tipo_de(dados)
    pronto = pacotes.conferir(tipo, dados)
    assert pronto.chave == arquivo.stem
    if tipo == "assunto":
        conhecidos = {a for c in conteudo.todos() for a in c.assuntos}
        assert set(pronto.assuntos) <= conhecidos
    for bruta in dados["questoes"]:
        certa = bruta.get("correta") or bruta.get("gabarito")
        tipos = bruta["pegadinhas"]
        assert len(tipos) == len(bruta["alternativas"]) and set(tipos) <= TIPOS
        assert tipos["ABCDE".index(certa)] is None
        assert bruta["dica"].strip()


def test_chaves_nao_se_repetem():
    chaves = [a.stem for a in ARQUIVOS]
    assert len(chaves) == len(set(chaves))
    assert not set(chaves) & {c.chave for c in conteudo.todos()}
    assert not set(chaves) & {s.chave for s in simulado.todos()}


def test_pasta_recusada_nao_grava_nada(tmp_path, capsys):
    bom = json.loads(ARQUIVOS[0].read_text(encoding="utf-8"))
    ruim = {**bom, "chave": "quiz-ruim", "questoes": bom["questoes"][:2]}
    (tmp_path / "a.json").write_text(json.dumps(bom), encoding="utf-8")
    (tmp_path / "b.json").write_text(json.dumps(ruim), encoding="utf-8")
    assert quiz_pacote.main(["gravar", str(tmp_path)]) == 1
    assert "nada foi gravado" in capsys.readouterr().err
