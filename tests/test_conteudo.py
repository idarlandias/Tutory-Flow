"""Conteudo de estudo: formato, fonte e gabarito.

Gabarito errado ensina errado, entao aqui o teste nao confia no arquivo:
  - cada citacao de lei tem de existir, literal, no artigo citado;
  - cada questao de logica proposicional tem o gabarito PROVADO por
    tabela-verdade: exatamente uma alternativa e equivalente ao que se pede;
  - cada questao de interpretacao aponta um trecho que existe no texto.
"""
from __future__ import annotations

from collections import Counter
from itertools import combinations, product
from pathlib import Path

import pytest
import yaml

from app.config import BASE_DIR
from app.services import conteudo
from app.services.conteudo import LETRAS, QUESTOES_DO_MINI, ConteudoInvalido, ler_arquivo
from scripts.conferir_conteudo import conferir, texto_da_fonte

FONTES = Path(BASE_DIR) / "tests" / "fontes"
ARQUIVOS = sorted(conteudo.PASTA.glob("*.yaml"))


def _assuntos_dos_seeds() -> set[str]:
    nomes: set[str] = set()
    for seed in (Path(BASE_DIR) / "seeds").glob("*.yaml"):
        dados = yaml.safe_load(seed.read_text(encoding="utf-8"))
        for disciplina in dados.get("disciplinas", []):
            for assunto in disciplina.get("assuntos", []):
                nomes.add(assunto["nome"] if isinstance(assunto, dict) else assunto)
    return nomes


# ----------------------------------------------------------------- formato
def test_ha_conteudo_e_todo_arquivo_carrega():
    assert ARQUIVOS, "app/conteudo esta vazio"
    conteudo.recarregar()
    assert len(conteudo.todos()) == len(ARQUIVOS)


@pytest.mark.parametrize("arquivo", ARQUIVOS, ids=lambda a: a.stem)
def test_assunto_existe_nos_seeds_com_o_mesmo_nome(arquivo):
    """O elo com o plano e o nome: um acento ou uma virgula a mais e o
    conteudo fica orfao, sem aparecer em meta nenhuma."""
    c = ler_arquivo(arquivo)
    assert c.assunto in _assuntos_dos_seeds(), f"{c.assunto!r} nao existe em seeds/"
    assert arquivo.stem == c.chave, "o nome do arquivo e a chave"


@pytest.mark.parametrize("arquivo", ARQUIVOS, ids=lambda a: a.stem)
def test_tem_resumo_cartoes_e_questoes_para_o_mini(arquivo):
    c = ler_arquivo(arquivo)
    assert c.resumo and len(c.cartoes) >= 10
    assert len(c.questoes) >= QUESTOES_DO_MINI
    assert c.conferido_br  # data valida


@pytest.mark.parametrize("arquivo", ARQUIVOS, ids=lambda a: a.stem)
def test_gabarito_nao_se_concentra_em_uma_letra(arquivo):
    """No arquivo, a certa se espalha pelas cinco letras. (Na prova as
    alternativas sao embaralhadas, mas arquivo viciado denuncia descuido.)"""
    c = ler_arquivo(arquivo)
    letras = Counter(q.correta for q in c.questoes)
    assert set(letras) == set(LETRAS)
    assert max(letras.values()) <= len(c.questoes) * 0.3


@pytest.mark.parametrize("arquivo", ARQUIVOS, ids=lambda a: a.stem)
def test_alternativas_sobrevivem_ao_embaralhamento(arquivo):
    c = ler_arquivo(arquivo)
    for q in c.questoes:
        for alternativa in q.alternativas:
            baixo = alternativa.lower()
            assert "anterior" not in baixo and "acima" not in baixo, q.chave
            assert "alternativa" not in baixo, q.chave


def test_arquivo_fora_do_formato_e_recusado(tmp_path):
    bom = yaml.safe_load(ARQUIVOS[0].read_text(encoding="utf-8"))

    def grava(dados) -> Path:
        destino = tmp_path / f"{dados['chave']}.yaml"
        destino.write_text(yaml.safe_dump(dados, allow_unicode=True), encoding="utf-8")
        return destino

    assert ler_arquivo(grava(bom)).chave == bom["chave"]

    for estrago in (
        lambda d: d["questoes"][0].update(alternativas=d["questoes"][0]["alternativas"][:4]),
        lambda d: d["questoes"][0].update(correta="F"),
        lambda d: d["questoes"][0].update(base=""),
        lambda d: d["questoes"][0].update(explicacao=""),
        lambda d: d["questoes"][1].update(id=d["questoes"][0]["id"]),
        lambda d: d["flashcards"][0].update(verso=""),
        lambda d: d["fonte"].update(conferido_em="ontem"),
        lambda d: d["questoes"][0].update(texto="nao-existe"),
    ):
        ruim = yaml.safe_load(ARQUIVOS[0].read_text(encoding="utf-8"))
        estrago(ruim)
        with pytest.raises(ConteudoInvalido):
            ler_arquivo(grava(ruim))


# ------------------------------------------------------ citacoes de lei
def test_citacoes_do_ctb_estao_no_artigo_citado():
    c = conteudo.por_chave("ctb-normas-de-circulacao")
    fonte = texto_da_fonte(FONTES / "ctb-art-26-a-67.txt")
    assert conferir(c, fonte) == []
    assert all(q.trecho for q in c.questoes), "questao de lei sem citacao literal"


def test_conferencia_acusa_citacao_trocada():
    """O conferidor tem de falhar quando deve: citacao que nao existe e
    citacao verdadeira atribuida ao artigo errado."""
    from dataclasses import replace

    c = conteudo.por_chave("ctb-normas-de-circulacao")
    fonte = texto_da_fonte(FONTES / "ctb-art-26-a-67.txt")
    q = c.questoes[0]
    inventada = replace(c, questoes=(replace(q, trecho="texto que a lei nao tem"),))
    assert "NAO esta na fonte" in conferir(inventada, fonte)[0]
    artigo_errado = replace(c, questoes=(replace(q, base="CTB, art. 61"),))
    assert "fora do art. 61" in conferir(artigo_errado, fonte)[0]


# ------------------------------------------- interpretacao: trecho no texto
def test_base_das_questoes_de_interpretacao_esta_no_texto():
    c = conteudo.por_chave("portugues-interpretacao-de-textos")
    conferidas = 0
    for q in c.questoes:
        assert q.texto, f"{q.chave}: questao de interpretacao sem texto de apoio"
        if not q.base.startswith("Texto "):
            continue  # base e uma regra (conectivo, tipo de texto), nao um trecho
        citacao = q.base.split(": ", 1)[1]
        for pedaco in citacao.split(" [...] "):
            assert pedaco.rstrip(".") in q.texto, f"{q.chave}: {pedaco!r} nao esta no texto"
        conferidas += 1
    assert conferidas >= 10


# ------------------------------------------------ logica: tabela-verdade
def _implica(a: bool, b: bool) -> bool:
    return (not a) or b


VALORES = list(product((True, False), repeat=2))


def _equivalentes(alvo, alternativas) -> set[str]:
    """Letras das alternativas com a MESMA tabela-verdade do alvo."""
    return {
        letra
        for letra, f in zip(LETRAS, alternativas)
        if all(f(p, q) == alvo(p, q) for p, q in VALORES)
    }


# id -> (o que a questao pede, as cinco alternativas na ordem do arquivo)
PROPOSICIONAIS = {
    # negacao de "P e Q"
    "q02": (lambda p, q: not (p and q), [
        lambda p, q: (not p) and (not q),
        lambda p, q: (not p) or (not q),
        lambda p, q: p or q,
        lambda p, q: _implica(not p, not q),
        lambda p, q: p and (not q),
    ]),
    # negacao de "P ou Q"
    "q03": (lambda p, q: not (p or q), [
        lambda p, q: (not p) or (not q),
        lambda p, q: p and q,
        lambda p, q: _implica(not p, q),
        lambda p, q: (not p) and (not q),
        lambda p, q: p and (not q),
    ]),
    # negacao de "se P, entao Q"
    "q04": (lambda p, q: not _implica(p, q), [
        lambda p, q: p and (not q),
        lambda p, q: _implica(not p, not q),
        lambda p, q: _implica(p, not q),
        lambda p, q: (not p) and q,
        lambda p, q: (not p) or q,
    ]),
    # equivalente de "se P, entao Q": contrapositiva
    "q05": (_implica, [
        lambda p, q: _implica(q, p),
        lambda p, q: _implica(not p, not q),
        lambda p, q: p and q,
        lambda p, q: p or (not q),
        lambda p, q: _implica(not q, not p),
    ]),
    # equivalente de "se P, entao Q": nao P ou Q
    "q06": (_implica, [
        lambda p, q: p and q,
        lambda p, q: (not p) or q,
        lambda p, q: p or (not q),
        lambda p, q: (not p) and (not q),
        lambda p, q: _implica(q, p),
    ]),
    # "se P, entao Q" (cearense -> brasileiro): suficiente e necessaria.
    # "X e suficiente para Y" = X -> Y; "X e necessaria para Y" = Y -> X.
    "q11": (_implica, [
        lambda p, q: _implica(q, p),
        lambda p, q: _implica(q, p),
        lambda p, q: _implica(p, q),
        lambda p, q: p == q,
        lambda p, q: _implica(not p, not q),
    ]),
    # tautologia: igual a "sempre verdadeira"
    "q15": (lambda p, q: True, [
        lambda p, q: p or (not p),
        lambda p, q: p and (not p),
        lambda p, q: p and q,
        lambda p, q: _implica(p, q),
        lambda p, q: p or q,
    ]),
    # disjuncao exclusiva
    "q16": (lambda p, q: p != q, [
        lambda p, q: p and q,
        lambda p, q: (not p) and (not q),
        lambda p, q: (p or q) and not (p and q),
        lambda p, q: p or q,
        lambda p, q: True,
    ]),
}


@pytest.fixture(scope="module")
def logica():
    return {q.chave.split("/")[1]: q for q in conteudo.por_chave("logica-nocoes-de-logica").questoes}


@pytest.mark.parametrize("ident", sorted(PROPOSICIONAIS))
def test_logica_so_a_alternativa_do_gabarito_e_equivalente(logica, ident):
    alvo, alternativas = PROPOSICIONAIS[ident]
    assert _equivalentes(alvo, alternativas) == {logica[ident].correta}


def test_logica_valor_das_compostas_com_p_verdadeira_e_q_falsa(logica):
    p, q = True, False
    valores = [p and q, _implica(p, q), p == q, p or q, not p]  # ordem do arquivo
    assert [letra for letra, v in zip(LETRAS, valores) if v] == [logica["q07"].correta]


def test_logica_condicional_so_e_falsa_em_um_caso(logica):
    casos = {"A": (True, True), "B": (False, True), "C": (True, False), "D": (False, False)}
    falsos = [letra for letra, (p, q) in casos.items() if not _implica(p, q)]
    assert falsos == [logica["q08"].correta]  # e nao e "em nenhum caso" (E)


def test_logica_argumentos_validos_e_falacia(logica):
    # q12: "se bebeu (P), nao pode dirigir (nao Q)" e "pode dirigir (Q)"
    modelos = [(p, q) for p, q in VALORES if _implica(p, not q) and q]
    conclusoes = [
        lambda p, q: p,
        lambda p, q: not p,
        None,  # "nada se pode concluir"
        lambda p, q: p and q,
        lambda p, q: not q,
    ]
    validas = [
        letra for letra, f in zip(LETRAS, conclusoes)
        if f and all(f(p, q) for p, q in modelos)
    ]
    assert validas == [logica["q12"].correta]

    # q13: "se chove (P), a rua molha (Q)" e "a rua esta molhada (Q)"
    modelos = [(p, q) for p, q in VALORES if _implica(p, q) and q]
    choveu = all(p for p, _ in modelos)
    nao_choveu = all(not p for p, _ in modelos)
    so_molha_com_chuva = all(_implica(q, p) for p, q in modelos)
    assert not choveu and not nao_choveu and not so_molha_com_chuva
    assert logica["q13"].correta == "D"  # "nao e possivel concluir"
    assert "possível concluir" in logica["q13"].certa


def test_logica_negacao_de_todo_e_de_algum(logica):
    """Quantificadores, provados em todos os mundos de ate 3 elementos:
    A e B sao subconjuntos quaisquer."""
    universo = (1, 2, 3)
    partes = [set(c) for n in range(4) for c in combinations(universo, n)]
    mundos = list(product(partes, repeat=2))

    def iguais(alvo, alternativas) -> set[str]:
        return {
            letra for letra, f in zip(LETRAS, alternativas)
            if all(f(a, b) == alvo(a, b) for a, b in mundos)
        }

    # q09: negacao de "todo A e B"
    assert iguais(lambda a, b: not a <= b, [
        lambda a, b: not (a & b),        # nenhum A e B
        lambda a, b: not (a & b),        # todo A nao e B
        lambda a, b: bool(a & b),        # algum A e B
        lambda a, b: b <= a,             # quem e B e A
        lambda a, b: bool(a - b),        # algum A nao e B
    ]) == {logica["q09"].correta}

    # q10: negacao de "algum A e B"
    assert iguais(lambda a, b: not (a & b), [
        lambda a, b: not (a & b),        # nenhum A e B
        lambda a, b: bool(a - b),        # algum A nao e B
        lambda a, b: a <= b,             # todo A e B
        lambda a, b: not a <= b,         # nem todo A e B
        lambda a, b: len(a & b) == 1,    # apenas um A e B
    ]) == {logica["q10"].correta}


def test_logica_linhas_da_tabela_verdade(logica):
    assert logica["q14"].certa == f"{2 ** 3}."


def test_logica_todas_as_questoes_tem_prova_ou_sao_de_conceito(logica):
    """Questao nova de logica entra aqui com a sua prova, ou na lista das que
    sao so definicao — nunca fica sem dono."""
    provadas = set(PROPOSICIONAIS) | {"q07", "q08", "q09", "q10", "q12", "q13", "q14"}
    de_conceito = {"q01"}  # o que e proposicao: definicao, nao calculo
    assert provadas | de_conceito == set(logica)
