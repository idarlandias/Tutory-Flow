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
# Conteudo tirado de texto oficial -> trecho da fonte guardado em tests/fontes.
FONTE_DE = {
    "ctb-normas-de-circulacao": "ctb-art-26-a-67.txt",
    "ctb-sistema-nacional-de-transito": "ctb-art-1-a-25.txt",
    "portugues-ortografia-acentuacao-e-crase": "acordo-ortografico-bases.txt",
}


@pytest.mark.parametrize("chave", sorted(FONTE_DE))
def test_citacoes_estao_no_artigo_ou_na_base_citada(chave):
    c = conteudo.por_chave(chave)
    fonte = texto_da_fonte(FONTES / FONTE_DE[chave])
    assert conferir(c, fonte) == []
    assert all(q.trecho for q in c.questoes), "questao de lei sem citacao literal"


def test_todo_conteudo_de_lei_tem_fonte_guardada():
    """Conteudo de CTB novo nao entra sem a conferencia contra a lei."""
    de_lei = {c.chave for c in conteudo.todos() if c.rotulo == "CTB"}
    assert de_lei <= set(FONTE_DE), f"sem fonte em tests/fontes: {de_lei - set(FONTE_DE)}"


def test_conferidor_separa_artigo_7_do_7_a_e_base_do_acordo():
    """'Art. 7o-A.' nao e outro art. 7º, e so o titulo abre uma Base (a
    remissao 'Base I, 3º' dentro da Base XIV nao conta)."""
    from scripts.conferir_conteudo import artigos, bases

    por_artigo = artigos(texto_da_fonte(FONTES / "ctb-art-1-a-25.txt"))
    assert por_artigo["7"].startswith("Art. 7º Compõem o Sistema Nacional de Trânsito")
    assert "autoridade portuária" in por_artigo["7-A"]
    assert "autoridade portuária" not in por_artigo["7"]
    assert {"10", "10-A", "24", "24-A", "25"} <= set(por_artigo)

    por_base = bases(texto_da_fonte(FONTES / "acordo-ortografico-bases.txt"))
    assert set(por_base) == {"III", "VIII", "IX", "X", "XI", "XII", "XIII", "XIV"}
    assert "hübneriano" in por_base["XIV"]  # vem depois da remissao a Base I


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


# ------------------------------------ ortografia: a palavra esta no Acordo
# Palavras do gabarito: cada uma e exemplo dado pelo proprio Acordo.
PALAVRAS_DO_GABARITO = {
    "q01": ["herói"],
    "q02": ["ideia", "heroico"],
    "q03": ["leem", "veem"],
    "q06": ["saída", "rainha"],
    "q07": ["plástico", "rústico", "lâmpada"],
    "q08": ["facilmente"],
    "q09": ["tranquilo"],
    "q10": ["juiz", "juízes"],
    "q17": ["analisar"],
    "q18": ["pechincha"],
    "q19": ["ferrugem"],
    "q20": ["estender", "extensão"],
}
# Forma certa das alternativas erradas, citada na explicacao.
FORMAS_CERTAS_CITADAS = {
    # "boia" e nao "jiboia": o proprio texto oficial deixou passar "jibóia"
    # na lista de palavras com j da Base III, embora a regra (Base IX, 3º)
    # traga "jiboia". A alternativa errada nao pode existir na fonte.
    "q01": ["ideia", "heroico", "boia", "assembleia"],
    "q17": ["pesquisa", "autorizar", "deslizar", "frisar"],
    "q18": ["flecha", "mexer", "puxar", "enxofre"],
    "q19": ["gengiva", "jeito", "majestade", "canjica"],
}
# Frases: o gabarito sai da regra citada (crase, tem/têm, pôde), nao de uma lista.
ORTOGRAFIA_POR_REGRA = {"q04", "q05", "q11", "q12", "q13", "q14", "q15", "q16"}


def _palavras(texto: str) -> set[str]:
    import re

    return set(re.findall(r"[^\W\d_]+", texto))


@pytest.fixture(scope="module")
def ortografia():
    c = conteudo.por_chave("portugues-ortografia-acentuacao-e-crase")
    return {q.chave.split("/")[1]: q for q in c.questoes}


@pytest.fixture(scope="module")
def acordo():
    return _palavras(texto_da_fonte(FONTES / "acordo-ortografico-bases.txt"))


@pytest.mark.parametrize("ident", sorted(PALAVRAS_DO_GABARITO))
def test_ortografia_gabarito_esta_no_acordo_e_as_erradas_nao(ortografia, acordo, ident):
    q = ortografia[ident]
    certas = PALAVRAS_DO_GABARITO[ident]
    assert set(certas) <= acordo, "a palavra do gabarito nao esta no texto oficial"
    assert set(certas) <= _palavras(q.certa)
    for letra, alternativa in zip(LETRAS, q.alternativas):
        if letra == q.correta:
            continue
        so_dela = _palavras(alternativa) - _palavras(q.certa)
        assert so_dela, f"{ident} {letra}: igual ao gabarito"
        assert not so_dela & acordo, f"{ident} {letra}: {so_dela & acordo} existe no Acordo"
    for forma in FORMAS_CERTAS_CITADAS.get(ident, []):
        assert forma in acordo and forma in q.explicacao


def test_ortografia_exemplos_do_resumo_estao_no_acordo(acordo):
    """Palavra usada como exemplo de regra do Acordo tem de ser exemplo do Acordo."""
    c = conteudo.por_chave("portugues-ortografia-acentuacao-e-crase")
    exemplos = (
        "está até avó você avô também porém haréns papéis céu herói mesa homem floresta "
        "amável éden açúcar tórax bíceps órfã órgão jóquei júri álbum vírus ideia assembleia "
        "heroico jiboia creem deem leem veem enjoo voo público último exército lâmpada plástico "
        "saída baú país juízes raízes ciúme juiz raiz ruim ainda rainha baiuca facilmente somente "
        "avozinha chapeuzinho tranquilo frequentar cinquenta linguístico mexer puxar enxofre "
        "pechincha flecha mancha ferrugem gengiva estrangeiro jeito majestade canjica estender "
        "extensão analisar pesquisa frisar autorizar deslizar beleza"
    ).split()
    resumo = " ".join(p.texto for secao in c.resumo for p in secao.pontos)
    assert [e for e in exemplos if e not in acordo] == []
    assert [e for e in exemplos if e not in _palavras(resumo)] == []


def test_ortografia_toda_questao_tem_prova_ou_regra(ortografia):
    assert set(PALAVRAS_DO_GABARITO) | ORTOGRAFIA_POR_REGRA == set(ortografia)
    assert not set(PALAVRAS_DO_GABARITO) & ORTOGRAFIA_POR_REGRA


# ---------------------------------- problemas: o gabarito refeito por conta
def _reais(centavos: int) -> str:
    return f"R$ {centavos // 100},{centavos % 100:02d}"


def _unico(candidatos):
    achados = list(candidatos)
    assert len(achados) == 1, f"esperava uma resposta, achei {achados}"
    return achados[0]


def _respostas_dos_problemas() -> dict[str, str]:
    from datetime import date, timedelta

    r: dict[str, str] = {}
    # q01: dois numeros com soma 46 e diferenca 8; pede o maior
    r["q01"] = str(_unico(a for a in range(47) if a - (46 - a) == 8))
    # q02: pai = 3 x filho, soma 48; pede o pai
    r["q02"] = f"{_unico(3 * f for f in range(49) if 3 * f + f == 48)} anos"
    # q03: (n x 3 + 12) / 2 = 30
    r["q03"] = str(_unico(n for n in range(1, 500) if (n * 3 + 12) / 2 == 30))
    # q04: 20 veiculos, 56 rodas; pede os carros
    r["q04"] = str(_unico(c for c in range(21) if 4 * c + 2 * (20 - c) == 56))
    # q05: segunda-feira + 100 dias
    segunda = date(2026, 12, 28)
    assert segunda.weekday() == 0
    dias = ["Segunda-feira", "Terça-feira", "Quarta-feira", "Quinta-feira", "Sexta-feira", "Sábado", "Domingo"]
    r["q05"] = dias[(segunda + timedelta(days=100)).weekday()]
    # q06: 40 alunos, 25 futebol, 18 volei, 7 os dois; pede nenhum
    futebol, volei = set(range(25)), set(range(18, 36))
    assert len(futebol & volei) == 7
    r["q06"] = str(len(set(range(40)) - (futebol | volei)))
    # q07: menor n em que TODA retirada de n meias (10 pretas, 10 brancas) tem 2 iguais
    r["q07"] = str(next(
        n for n in range(1, 21)
        if all(max(p, n - p) >= 2 for p in range(11) if 0 <= n - p <= 10)
    ))
    # q08: menor n em que TODA retirada de n bolas (6 azuis, 9 vermelhas) tem 1 azul
    r["q08"] = str(next(
        n for n in range(1, 16)
        if all(a >= 1 for a in range(7) if 0 <= n - a <= 9)
    ))
    # q09: corda de 60 m, um pedaco e o quadruplo do outro; pede o maior
    r["q09"] = f"{_unico(4 * m for m in range(61) if 4 * m + m == 60)} metros"
    # q10: troco de R$ 50 para 3 x 12,00 + 2 x 4,50
    r["q10"] = _reais(5000 - (3 * 1200 + 2 * 450))
    # q11: postes de 25 em 25 m, de 0 a 300 m
    r["q11"] = str(len(range(0, 301, 25)))
    # q12: menor numero de onibus de 44 lugares para 300 pessoas
    r["q12"] = str(next(k for k in range(1, 300) if 44 * k >= 300))
    # q13: semaforo 40 verde, 5 amarelo, 35 vermelho; aos 210 s, quanto falta para o verde
    ciclo = 40 + 5 + 35
    posicao = 210 % ciclo
    assert posicao >= 45, "aos 210 s o sinal tem de estar vermelho"
    r["q13"] = f"{ciclo - posicao} segundos"
    # q14: x/2 - 15 = 25
    r["q14"] = _reais(_unico(x for x in range(0, 50001, 100) if x / 2 - 1500 == 2500))
    # q15: 30 pessoas, 22 ingles, 15 espanhol, ninguem de fora; pede os dois
    r["q15"] = str(_unico(k for k in range(16) if 22 + 15 - k == 30))
    # q16: 2 sucos + 1 salgado = 19,00; 1 suco + 1 salgado = 12,00; pede o suco
    r["q16"] = _reais(_unico(
        suco for suco in range(0, 2001, 50) for salgado in range(0, 2001, 50)
        if 2 * suco + salgado == 1900 and suco + salgado == 1200
    ))
    return r


def test_problemas_so_a_alternativa_do_gabarito_fecha_a_conta():
    c = conteudo.por_chave("logica-resolucao-de-problemas")
    questoes = {q.chave.split("/")[1]: q for q in c.questoes}
    respostas = _respostas_dos_problemas()
    assert set(respostas) == set(questoes), "questao sem conta no teste"
    for ident, esperado in respostas.items():
        q = questoes[ident]
        assert q.certa == esperado, f"{ident}: gabarito {q.certa!r}, a conta da {esperado!r}"
        assert list(q.alternativas).count(esperado) == 1
