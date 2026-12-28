"""Conteudo de estudo: formato, fonte e gabarito.

Gabarito errado ensina errado, entao aqui o teste nao confia no arquivo:
  - cada citacao de lei tem de existir, literal, no artigo citado;
  - cada questao de logica proposicional tem o gabarito PROVADO por
    tabela-verdade: exatamente uma alternativa e equivalente ao que se pede;
  - cada questao de interpretacao aponta um trecho que existe no texto;
  - cada questao de infracao tem a gravidade, a multa e a medida da
    alternativa certa relidas no artigo guardado, e as erradas tem de falhar;
  - cada questao de conta (problemas, regra de tres, porcentagem) e refeita;
  - nas questoes "qual frase esta bem pontuada", as cinco alternativas sao a
    mesma frase e a certa e remontada pela regra do Manual.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from functools import lru_cache
from fractions import Fraction
from itertools import combinations, product
from pathlib import Path

import pytest
import yaml

from app.config import BASE_DIR
from app.services import conteudo
from app.services.conteudo import LETRAS, QUESTOES_DO_MINI, ConteudoInvalido, ler_arquivo
from scripts.conferir_conteudo import conferir, texto_da_fonte

FONTES = Path(BASE_DIR) / "tests" / "fontes"
# As do CTB que o modo Lei seca mostra vao com o app; as outras so servem aqui.
FONTES_DO_APP = Path(BASE_DIR) / "app" / "leis" / "fontes"
ARQUIVOS = sorted(a for a in conteudo.PASTA.glob("*.yaml") if not a.name.startswith("_"))
APONTA_OUTRA = re.compile(
    r"alternativas? (anterior|acima|abaixo|seguinte)|(todas|nenhuma) (as |das )?(anteriores|acima)"
)


@lru_cache(maxsize=1)  # 73 arquivos x 9 seeds: sem isto a suite leva minutos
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
    """No arquivo, a certa se espalha por todas as letras em uso (cinco, ou
    quatro em arquivo so de questoes A-D). (Na prova as alternativas sao
    embaralhadas, mas arquivo viciado denuncia descuido.)"""
    c = ler_arquivo(arquivo)
    letras = Counter(q.correta for q in c.questoes)
    assert set(letras) == set(max((q.letras for q in c.questoes), key=len))
    assert max(letras.values()) <= len(c.questoes) * 0.3


@pytest.mark.parametrize("arquivo", ARQUIVOS, ids=lambda a: a.stem)
def test_alternativas_sobrevivem_ao_embaralhamento(arquivo):
    c = ler_arquivo(arquivo)
    for q in c.questoes:
        for alternativa in q.alternativas:
            baixo = alternativa.lower()
            if c.pacote:
                # no pacote "anterior" e "acima" aparecem como palavra comum
                # ("acima de 50 t"); o que nao pode e apontar para outra alternativa
                assert not APONTA_OUTRA.search(baixo), q.chave
                continue
            assert "anterior" not in baixo and "acima" not in baixo, q.chave
            assert "alternativa" not in baixo, q.chave


# -------------------------------------------------------- conteudo de pacote
PACOTES = [a for a in ARQUIVOS if a.stem.startswith("pacote-")]


def test_o_pacote_inteiro_foi_importado():
    assert len(PACOTES) == 64  # 58 da pagina de estudos + 6 de Itaitinga (28/12)
    lidos = [ler_arquivo(a) for a in PACOTES]
    assert sum(len(c.questoes) for c in lidos) == 582 + 60
    assert sum(len(c.cartoes) for c in lidos) == 910 + 103


def test_novidades_de_2026_escritas_fora_do_pacote_continuam_la():
    """Reimportar o pacote sobrescreve os arquivos; sem isto as duas leis sumiriam caladas."""
    crimes = ler_arquivo(conteudo.PASTA / "pacote-gu3.yaml")
    penha = ler_arquivo(conteudo.PASTA / "pacote-gu4.yaml")
    for c, artigo in ((crimes, "15.517/2026"), (penha, "art. 12-D")):
        assert any(artigo in q.base for q in c.questoes)
        assert any(artigo in f.base for f in c.cartoes)


@pytest.mark.parametrize("arquivo", PACOTES, ids=lambda a: a.stem)
def test_pacote_avisa_que_nao_tem_citacao_e_nao_inventa_trecho(arquivo):
    c = ler_arquivo(arquivo)
    assert c.pacote and "citação literal" in c.aviso
    assert not any(q.trecho for q in c.questoes), "trecho em conteudo de pacote: de onde veio?"
    assert c.nome, "pacote sem titulo proprio"


@pytest.mark.parametrize("arquivo", PACOTES, ids=lambda a: a.stem)
def test_pacote_so_aponta_para_assunto_que_existe_nos_seeds(arquivo):
    c = ler_arquivo(arquivo)
    fora = [n for n in c.assuntos if n not in _assuntos_dos_seeds()]
    assert not fora, f"nao existe em seeds/: {fora}"


def test_pacote_nao_leva_link_do_drive_nem_html():
    for arquivo in PACOTES:
        texto = arquivo.read_text(encoding="utf-8")
        assert "drive.google" not in texto and "docs.google" not in texto, arquivo.name
        assert not re.search(r"</?(b|br|mark|i|sub|sup)>", texto), arquivo.name


def test_conteudo_escrito_aqui_vem_antes_do_pacote():
    """Onde os dois existem, a meta abre o conteudo com citacao conferida; o
    de pacote continua no indice de estudo."""
    conteudo.recarregar()
    nome = "Normas gerais de circulacao e conduta (art. 26-67)"
    achados = conteudo.do_assunto(nome)
    assert [c.chave for c in achados] == ["ctb-normas-de-circulacao", "pacote-normas"]
    assert conteudo.por_assunto(nome).chave == "ctb-normas-de-circulacao"
    # assunto que so o pacote cobre, e nao como principal
    so_pacote = conteudo.por_assunto("Penalidades (art. 256-268)")
    assert so_pacote.chave == "pacote-infracoes"


def test_dois_conteudos_escritos_aqui_nao_dividem_assunto(tmp_path, monkeypatch):
    bom = yaml.safe_load(ARQUIVOS[0].read_text(encoding="utf-8"))
    for chave in ("um", "dois"):
        (tmp_path / f"{chave}.yaml").write_text(
            yaml.safe_dump({**bom, "chave": chave}, allow_unicode=True), encoding="utf-8"
        )
    monkeypatch.setattr(conteudo, "PASTA", tmp_path)
    conteudo.recarregar()
    try:
        with pytest.raises(ConteudoInvalido):
            conteudo.todos()
    finally:
        monkeypatch.undo()
        conteudo.recarregar()


def test_questao_com_quatro_alternativas_e_aceita(tmp_path):
    """A prova de Jaguaribe tem quatro alternativas, A a D (edital 002/2026,
    13.1.2). O arquivo aceita quatro ou cinco, questao a questao."""
    dados = yaml.safe_load(ARQUIVOS[0].read_text(encoding="utf-8"))
    for q in dados["questoes"]:
        certa = q["alternativas"][LETRAS.index(q["correta"])]
        erradas = [a for a in q["alternativas"] if a != certa][:3]
        q["alternativas"] = erradas + [certa]
        q["correta"] = "D"
    destino = tmp_path / f"{dados['chave']}.yaml"
    destino.write_text(yaml.safe_dump(dados, allow_unicode=True), encoding="utf-8")
    c = ler_arquivo(destino)
    assert all(len(q.alternativas) == 4 and q.letras == "ABCD" for q in c.questoes)
    original = ler_arquivo(ARQUIVOS[0])
    assert [q.certa for q in c.questoes] == [q.certa for q in original.questoes]


def test_arquivo_fora_do_formato_e_recusado(tmp_path):
    # arquivo de cinco alternativas: so nele "mais uma" vira a sexta, proibida
    modelo = next(a for a in ARQUIVOS if a.stem == "ctb-infracoes-de-transito")
    bom = yaml.safe_load(modelo.read_text(encoding="utf-8"))
    assert len(bom["questoes"][0]["alternativas"]) == 5

    def grava(dados) -> Path:
        destino = tmp_path / f"{dados['chave']}.yaml"
        destino.write_text(yaml.safe_dump(dados, allow_unicode=True), encoding="utf-8")
        return destino

    assert ler_arquivo(grava(bom)).chave == bom["chave"]

    for estrago in (
        lambda d: d["questoes"][0].update(alternativas=d["questoes"][0]["alternativas"][:3]),
        lambda d: d["questoes"][0].update(
            alternativas=d["questoes"][0]["alternativas"] + ["uma sexta alternativa"]
        ),
        # com quatro alternativas a letra E nao existe
        lambda d: d["questoes"][0].update(
            alternativas=d["questoes"][0]["alternativas"][:4], correta="E"
        ),
        lambda d: d["questoes"][0].update(correta="F"),
        lambda d: d["questoes"][0].update(base=""),
        lambda d: d["questoes"][0].update(explicacao=""),
        lambda d: d["questoes"][1].update(id=d["questoes"][0]["id"]),
        lambda d: d["flashcards"][0].update(verso=""),
        lambda d: d["fonte"].update(conferido_em="ontem"),
        lambda d: d["questoes"][0].update(texto="nao-existe"),
    ):
        ruim = yaml.safe_load(modelo.read_text(encoding="utf-8"))
        estrago(ruim)
        with pytest.raises(ConteudoInvalido):
            ler_arquivo(grava(ruim))


# ------------------------------------------------------ citacoes de lei
# Conteudo tirado de texto oficial -> trecho da fonte guardado em tests/fontes.
FONTE_DE = {
    "ctb-anexo-ii-sinalizacao": "ctb-anexo-ii-sinalizacao.txt",
    "ctb-infracoes-de-transito": "ctb-art-161-a-255.txt",
    "ctb-normas-de-circulacao": "ctb-art-26-a-67.txt",
    "ctb-sistema-nacional-de-transito": "ctb-art-1-a-25.txt",
    "portugues-ortografia-acentuacao-e-crase": "acordo-ortografico-bases.txt",
    "portugues-concordancia": "manual-redacao-pr-concordancia-e-regencia.txt",
    "portugues-pontuacao": "manual-redacao-pr-pontuacao.txt",
    "portugues-regencia": "manual-redacao-pr-concordancia-e-regencia.txt",
    "portugues-termos-da-oracao": "manual-redacao-pr-construcao-de-frases.txt",
    "direito-estado-governo-e-administracao": "direito-estado-e-administracao.txt",
    "direito-invalidacao-revogacao-e-prescricao": "direito-invalidacao-e-prescricao.txt",
    "direito-jurisdicao-e-competencia": "direito-jurisdicao-e-competencia.txt",
}


def _fonte(chave: str) -> Path:
    return next(p / FONTE_DE[chave] for p in (FONTES, FONTES_DO_APP) if (p / FONTE_DE[chave]).exists())


@pytest.mark.parametrize("chave", sorted(FONTE_DE))
def test_citacoes_estao_no_artigo_ou_na_base_citada(chave):
    c = conteudo.por_chave(chave)
    fonte = texto_da_fonte(_fonte(chave))
    assert conferir(c, fonte) == []
    assert all(q.trecho for q in c.questoes), "questao de lei sem citacao literal"


def test_todo_conteudo_de_lei_tem_fonte_guardada():
    """Conteudo de CTB novo nao entra sem a conferencia contra a lei."""
    # o de pacote entra sem citacao literal, com aviso na tela (teste proprio)
    de_lei = {c.chave for c in conteudo.todos() if c.rotulo in ("CTB", "Direito") and not c.pacote}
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
    fonte = texto_da_fonte(FONTES_DO_APP / "ctb-art-26-a-67.txt")
    q = c.questoes[0]
    inventada = replace(c, questoes=(replace(q, trecho="texto que a lei nao tem"),))
    assert "NAO esta na fonte" in conferir(inventada, fonte)[0]
    artigo_errado = replace(c, questoes=(replace(q, base="CTB, art. 61"),))
    assert "fora do art. 61" in conferir(artigo_errado, fonte)[0]


def test_conferidor_prende_a_citacao_ao_item_do_manual():
    """Base "item 11.9.2" so aceita trecho que esta no item 11.9.2."""
    from dataclasses import replace

    from scripts.conferir_conteudo import itens

    fonte = texto_da_fonte(FONTES / "manual-redacao-pr-pontuacao.txt")
    por_item = itens(fonte)
    assert set(por_item) == {"10.1", "10.4", "10.5", "11.9", "11.9.1", "11.9.2", "11.9.3", "11.9.4", "11.9.5"}
    assert "elipse" in por_item["11.9.1"] and "elipse" not in por_item["11.9.2"]

    c = conteudo.por_chave("portugues-pontuacao")
    q = next(q for q in c.questoes if "item 11.9.1, f" in q.base)
    trocada = replace(c, questoes=(replace(q, base="Manual de Redação da PR, item 11.9.2"),))
    assert "fora do item 11.9.2" in conferir(trocada, fonte)[0]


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



# ------------------------------- infracoes: a pena da alternativa esta na lei
# ident -> (artigo, comeco do inciso ou do caput). A gravidade, a multa e a
# medida sao LIDAS do artigo guardado; nada disso e repetido aqui.
INFRACAO_NA_LEI = {
    "q03": ("165", "Dirigir sob a influência de álcool"),
    "q05": ("167", "Deixar o condutor ou passageiro de usar o cinto"),
    "q06": ("168", "Transportar crianças em veículo automotor"),
    "q07": ("169", "Dirigir sem atenção"),
    "q08": ("175", "Utilizar-se de veículo para demonstrar ou exibir manobra perigosa"),
    "q09": ("176", "Deixar o condutor envolvido em sinistro com vítima"),
    "q10": ("181", "XI - ao lado de outro veículo em fila dupla"),
    "q11": ("182", "VI - no passeio ou sobre faixa destinada a pedestres"),
    "q12": ("186", "II - vias com sinalização de regulamentação de sentido único"),
    "q13": ("193", "Transitar com o veículo em calçadas"),
    "q14": ("201", "Deixar de guardar a distância lateral"),
    "q15": ("202", "Ultrapassar outro veículo"),
    "q17": ("218", "III - quando a velocidade for superior à máxima em mais de 50%"),
    "q18": ("244", "I - sem usar capacete de segurança"),
}
# Questoes em que as alternativas nao sao penas: valem pela citacao literal.
INFRACAO_SO_TEXTO = {"q01", "q02", "q04", "q16", "q19", "q20"}

ANOTACAO = re.compile(r"\((?:Redação|Incluíd[oa]|Vigência|Vide|Renumerad)[^)]*\)")
PENA = re.compile(
    r"Infração\s*[-–]\s*(leve|média|grave|gravíssima)\s*;?\s*"
    r"Penalidade\s*[-–]\s*([^;.]*)[;.]?\s*"
    r"(?:Medida administrativa\s*[-–]\s*([^;.]*))?"
)
GRAVIDADE = re.compile(r"\b(leve|média|grave|gravíssima)\b")


def _pena_na_lei(artigo: str, comeco: str) -> dict:
    """O que o artigo da para o inciso que comeca em `comeco`: a primeira
    'Infracao - ...; Penalidade - ...; Medida administrativa - ...' depois dele."""
    limpo = " ".join(ANOTACAO.sub(" ", artigo).split())
    achado = PENA.search(limpo, limpo.index(comeco))
    return {
        "artigo": limpo,
        "gravidade": achado.group(1),
        "penalidade": achado.group(2),
        "medida": achado.group(3) or "",
    }


def _afirma_o_que_a_lei_diz(alternativa: str, lei: dict) -> bool:
    """A alternativa so e verdadeira se TUDO o que ela afirma esta no artigo.
    Alternativa que nao afirma nada conferivel conta como falsa."""
    pena, medida = lei["penalidade"], lei["medida"]
    afirmou = False

    gravidades = set(GRAVIDADE.findall(alternativa))
    if gravidades:
        afirmou = True
        if gravidades != {lei["gravidade"]}:
            return False
    vezes = re.search(r"\((\w+) vezes\)", alternativa)
    vezes_na_lei = re.search(r"\((\w+) vezes\)", pena)
    if vezes:
        afirmou = True
        if not vezes_na_lei or vezes.group(1) != vezes_na_lei.group(1):
            return False
    if "multa simples" in alternativa and vezes_na_lei:
        return False
    if "sem multa" in alternativa or "advertência" in alternativa:
        return False  # todo artigo deste capitulo pune com multa
    if "sem suspensão" in alternativa:
        afirmou = True
        if "suspensão" in pena:
            return False
    elif "suspensão" in alternativa:
        afirmou = True
        if "suspensão" not in pena:
            return False
    meses = re.search(r"por (\d+) meses", alternativa)
    if meses and f"por {meses.group(1)} (" not in pena:
        return False
    if "apreensão" in alternativa:
        afirmou = True
        if "apreensão" not in pena:
            return False
    if "sem medida administrativa" in alternativa:
        afirmou = True
        if medida:
            return False
    for palavra in ("remoção", "retenção"):
        if palavra in alternativa:
            afirmou = True
            if palavra not in medida:
                return False
    if "metro" in alternativa:  # distancia: "um metro e cinquenta centimetros; ..."
        afirmou = True
        distancia = alternativa.split(";")[0].replace("cinquenta", "cinqüenta")
        if f"de {distancia} ao" not in lei["artigo"]:
            return False
    return afirmou


def test_infracoes_so_a_alternativa_do_gabarito_bate_com_o_artigo():
    from scripts.conferir_conteudo import artigos

    c = conteudo.por_chave("ctb-infracoes-de-transito")
    por_artigo = artigos(texto_da_fonte(_fonte(c.chave)))
    questoes = {q.chave.split("/")[1]: q for q in c.questoes}
    assert set(INFRACAO_NA_LEI) | INFRACAO_SO_TEXTO == set(questoes), "questao sem prova"
    for ident, (artigo, comeco) in INFRACAO_NA_LEI.items():
        q = questoes[ident]
        assert f"art. {artigo}" in q.base, f"{ident}: a base nao cita o art. {artigo}"
        lei = _pena_na_lei(por_artigo[artigo], comeco)
        verdadeiras = [a for a in q.alternativas if _afirma_o_que_a_lei_diz(a, lei)]
        assert verdadeiras == [q.certa], f"{ident}: pela lei {lei['gravidade']!r}, batem {verdadeiras}"


def test_infracoes_o_leitor_da_pena_acerta_casos_conhecidos():
    """O leitor acima tem de separar incisos do mesmo artigo."""
    from scripts.conferir_conteudo import artigos

    por_artigo = artigos(texto_da_fonte(FONTES_DO_APP / "ctb-art-161-a-255.txt"))
    estacionar = _pena_na_lei(por_artigo["181"], "VIII - no passeio")
    parar = _pena_na_lei(por_artigo["182"], "VI - no passeio")
    assert (estacionar["gravidade"], parar["gravidade"]) == ("grave", "leve")
    assert "remoção" in estacionar["medida"] and parar["medida"] == ""
    alcool = _pena_na_lei(por_artigo["165"], "Dirigir sob a influência")
    assert alcool["gravidade"] == "gravíssima"
    assert "(dez vezes)" in alcool["penalidade"] and "12 (doze) meses" in alcool["penalidade"]
    velocidade = [
        _pena_na_lei(por_artigo["218"], f"{inciso} - quando a velocidade")["gravidade"]
        for inciso in ("I", "II", "III")
    ]
    assert velocidade == ["média", "grave", "gravíssima"]


# ------------------------------ pontuacao: a frase certa remontada pela regra
# Cada regra do Manual (item 11.9.1) monta a frase a partir dos seus pedacos.
def _entre_virgulas(antes: str, meio: str, depois: str) -> str:
    return f"{antes}, {meio}, {depois}"


FRASE_PELA_REGRA = {
    # e) vocativo separado por virgula
    "q01": "Senhores candidatos" + ", " + "a prova começa às oito horas.",
    # a) itens justapostos separados por virgula; o ultimo vem com "e"
    "q05": "O candidato levou " + ", ".join(["caneta", "documento", "garrafa de água"]) + " e lanche.",
    # c) expressao explicativa entre virgulas
    "q06": _entre_virgulas("O mínimo é 50% em cada disciplina", "ou seja", "metade dos pontos."),
    # d) conjuncao intercalada entre virgulas
    "q07": _entre_virgulas("O sinal estava verde; o motorista", "porém", "não avançou."),
    # g) toponimo separado da data
    "q08": "Itaitinga" + ", " + "20 de março de 2027.",
    # b) intercalacao entre virgulas
    "q15": _entre_virgulas("A prova", "segundo o edital", "terá quatro horas de duração."),
}


def _so_as_palavras(frase: str) -> str:
    return " ".join(re.sub(r"[,;.]", " ", frase).split())


def test_pontuacao_frase_certa_e_a_que_a_regra_monta():
    c = conteudo.por_chave("portugues-pontuacao")
    questoes = {q.chave.split("/")[1]: q for q in c.questoes}
    for ident, esperada in FRASE_PELA_REGRA.items():
        q = questoes[ident]
        assert q.certa == esperada, f"{ident}: gabarito {q.certa!r}, a regra monta {esperada!r}"
        # as cinco sao a mesma frase: so a pontuacao muda de uma para outra
        assert {_so_as_palavras(a) for a in q.alternativas} == {_so_as_palavras(esperada)}, ident
        assert len(set(q.alternativas)) == 5


def test_pontuacao_exemplos_do_resumo_seguem_o_gabarito_das_questoes():
    """A frase ensinada no resumo e a mesma que a questao cobra como certa."""
    c = conteudo.por_chave("portugues-pontuacao")
    resumo = " ".join(p.texto for bloco in c.resumo for p in bloco.pontos)
    for trecho in (
        "Senhores candidatos, a prova começa às oito horas.",
        "Levou caneta, documento, garrafa de água e lanche.",
        "O motorista, porém, não avançou.",
        "Itaitinga, 20 de março de 2027.",
        "O guarda municipal registrou a ocorrência.",
    ):
        assert trecho in resumo, trecho


# ------------------------- regra de tres e porcentagem: a conta refeita
def _reais_br(valor: Fraction) -> str:
    centavos = valor * 100
    assert centavos.denominator == 1, f"valor com fracao de centavo: {valor}"
    inteiro, resto = divmod(int(centavos), 100)
    return f"R$ {inteiro:,}".replace(",", ".") + f",{resto:02d}"


def _inteiro(valor: Fraction) -> int:
    assert valor.denominator == 1, f"esperava numero inteiro, deu {valor}"
    return int(valor)


def _respostas_de_regra_de_tres() -> dict[str, str]:
    F = Fraction
    r: dict[str, str] = {}
    # q01 direta: 4 cadernos custam 36; 7 custam x
    r["q01"] = _reais_br(F(36) * 7 / 4)
    # q02 inversa: 6 pintores, 12 dias; 9 pintores, x dias (mesmo trabalho)
    r["q02"] = f"{_inteiro(F(6 * 12, 9))} dias"
    # q03 direta: 150 km com 12 litros; x km com 20 litros
    r["q03"] = f"{_inteiro(F(150) * 20 / 12)} km"
    # q04 inversa: 60 km/h por 4 h; a 80 km/h, x horas (mesma distancia)
    r["q04"] = f"{_inteiro(F(60 * 4, 80))} horas"
    # q05: 70% de 50 questoes
    r["q05"] = str(_inteiro(F(50) * 70 / 100))
    # q06: 14 de 40, em porcentagem
    r["q06"] = f"{_inteiro(F(14, 40) * 100)}%"
    # q07: 130 com 20% de desconto
    r["q07"] = _reais_br(F(130) * (100 - 20) / 100)
    # q08: 2.275,30 com reajuste de 10%
    r["q08"] = _reais_br(F(227530, 100) * 110 / 100)
    # q09: 30% dos inscritos sao 180
    r["q09"] = str(_inteiro(F(180) * 100 / 30))
    # q10: 200 com dois aumentos seguidos de 10%
    r["q10"] = _reais_br(F(200) * F(110, 100) * F(110, 100))
    # q11: 100 sobe 20% e depois cai 20%
    r["q11"] = _reais_br(F(100) * F(120, 100) * F(80, 100))
    # q12: 50% de 40 pontos, 2 pontos por questao
    r["q12"] = f"{_inteiro(F(40) * 50 / 100 / 2)} questões"
    # q13 inversa: 3 torneiras, 10 horas; x torneiras, 6 horas
    r["q13"] = f"{_inteiro(F(3 * 10, 6))} torneiras"
    # q14: de 25 para 20, reducao sobre o valor antigo
    r["q14"] = f"{_inteiro(F(25 - 20, 25) * 100)}%"
    # q15: pagou 150 com 25% de desconto; preco cheio
    r["q15"] = _reais_br(F(150) / F(100 - 25, 100))
    # q16 direta: 45 paginas em 3 minutos; x em 10 minutos
    r["q16"] = str(_inteiro(F(45) * 10 / 3))
    return r


def test_regra_de_tres_so_a_alternativa_do_gabarito_fecha_a_conta():
    c = conteudo.por_chave("logica-regra-de-tres-e-porcentagem")
    questoes = {q.chave.split("/")[1]: q for q in c.questoes}
    respostas = _respostas_de_regra_de_tres()
    assert set(respostas) == set(questoes), "questao sem conta no teste"
    for ident, esperado in respostas.items():
        q = questoes[ident]
        assert q.certa == esperado, f"{ident}: gabarito {q.certa!r}, a conta da {esperado!r}"
        assert list(q.alternativas).count(esperado) == 1


def test_regra_de_tres_contas_do_resumo_fecham():
    """Os numeros usados para ensinar tambem sao refeitos."""
    F = Fraction
    assert F(12) * 5 / 3 == 20                      # 3 canetas custam 12; 5 custam 20
    assert F(4 * 15, 6) == 10                       # 4 pedreiros, 15 dias; 6 pedreiros
    assert F(80) * 25 / 100 == 20                   # 25% de 80
    assert F(40) * 35 / 100 == 4 * 3 + 2 == 14      # 35% de 40 pelos atalhos
    assert F(12, 48) * 100 == 25                    # 12 de 48
    assert F(60, 30) * 100 == 200                   # 30% valem 60
    assert F(60 - 50, 50) * 100 == 20               # de 50 para 60
    assert F(100) * F(110, 100) * F(90, 100) == 99  # sobe 10%, desce 10%
    assert F(100) * F(110, 100) ** 2 == 121         # dois aumentos de 10%
    assert F(80) / F(80, 100) == 100                # pagou 80 com 20% de desconto
    assert F(70) / 2 == 35 and F(20 * 2) / 2 / 2 == 10   # minimos da prova
    c = conteudo.por_chave("logica-regra-de-tres-e-porcentagem")
    resumo = " ".join(p.texto for bloco in c.resumo for p in bloco.pontos)
    for numero in ("R$ 20,00", "10 dias", "= 20.", "35% é 14", "= 25%", "vale 200", "= 20%",
                   "desce para 99", "depois a 121", "R$ 100,00", "35 pontos", "10 questões certas"):
        assert numero in resumo, numero



# ------------------- concordancia e regencia: a forma que a regra pede
# Para cada questao de "qual frase esta certa" ou de lacuna, a forma que o
# Manual manda usar. Ela tem de aparecer em UMA alternativa so, e essa
# alternativa tem de ser a do gabarito. Pega letra trocada e alternativa
# errada que, sem querer, tambem ficou certa.
FORMA_DA_CONCORDANCIA = {
    "q01": r"^Houve muitos",                 # haver = existir: singular
    "q02": r"^Faz dois anos",                # fazer = tempo: singular
    "q03": r"^Deve haver",                   # o auxiliar herda o singular
    "q04": r"^Vendem-se casas",              # sem preposicao: concorda
    "q06": r"^entregamos$",                  # eu + ele = nos
    "q08": r"^respeitou$",                   # nem um, nem outro: singular
    "q09": r"^Agora são oito horas",         # ser concorda com as horas
    "q10": r"^é$",                           # "e pouco": singular
    "q12": r"^sou$",                         # ser concorda com o pronome
    "q13": r"candidatos devem chegar com",   # so o primeiro verbo flexiona
    "q14": r"^Seguem anexas as",             # anexo concorda com copias
    "q15": r"^As duas primeiras viaturas novas chegaram",
}
# Questoes sobre o que o Manual admite (duas formas certas) ou sobre o motivo
# da regra: a prova e a citacao do item, conferida contra a fonte.
CONCORDANCIA_SO_REGRA = {"q05", "q07", "q11", "q16", "q17"}

FORMA_DA_REGENCIA = {
    "q01": r"assistiram à palestra",                 # assistir a (ver)
    "q02": r"aspira ao cargo",                       # aspirar a (desejar)
    "q03": r"implica a eliminação",                  # implicar sem preposicao
    "q04": r"consiste em ",                          # consistir em
    "q05": r"obedeceram à sinalização",              # obedecer a
    "q06": r"^Prefiro estudar de manhã a estudar",   # preferir uma coisa a outra
    "q07": r"pediu aos candidatos que desligassem",  # pedir a alguem que
    "q09": r"equipamentos de que a guarda",          # dispor de: "de que"
    "q13": r"^Custou-me entender",                   # custar na 3a pessoa
    "q14": r"obediência às leis",                    # o nome segue o verbo
    "q15": r"é preferível a correr",                 # preferivel a
    "q16": r"avisou os moradores da interdição",     # avisar alguem de algo
    "q17": r"compareceram (ao|no) local",            # comparecer a ou em
}
REGENCIA_SO_REGRA = {"q08", "q10", "q11", "q12"}


@pytest.mark.parametrize(
    ("chave", "formas", "so_regra"),
    [
        ("portugues-concordancia", FORMA_DA_CONCORDANCIA, CONCORDANCIA_SO_REGRA),
        ("portugues-regencia", FORMA_DA_REGENCIA, REGENCIA_SO_REGRA),
    ],
)
def test_forma_que_o_manual_pede_so_aparece_no_gabarito(chave, formas, so_regra):
    c = conteudo.por_chave(chave)
    questoes = {q.chave.split("/")[1]: q for q in c.questoes}
    assert set(formas) | so_regra == set(questoes), "questao sem prova e fora da lista de regra"
    assert not set(formas) & so_regra
    for ident, forma in formas.items():
        q = questoes[ident]
        batem = [a for a in q.alternativas if re.search(forma, a)]
        assert batem == [q.certa], f"{ident}: a forma da regra bate com {batem}, gabarito {q.certa!r}"


def test_regencia_informar_a_errada_e_a_que_deixa_os_dois_sem_preposicao():
    """q08 pede a frase que NAO segue o Manual: as duas regencias certas sao
    'informar alguem de algo' e 'informar a alguem algo'."""
    q = {q.chave.split("/")[1]: q for q in conteudo.por_chave("portugues-regencia").questoes}["q08"]
    certas = re.compile(r"informou (os candidatos da|aos candidatos a) data|informou-os da|informou-lhes a")
    fora = [a for a in q.alternativas if not certas.search(a)]
    assert fora == [q.certa]


def test_concordancia_e_regencia_exemplos_do_resumo_estao_no_manual():
    """Exemplo entre aspas simples no resumo, quando e frase do Manual, tem
    de estar la letra por letra (os demais sao frases escritas para o app)."""
    manual = texto_da_fonte(FONTES / "manual-redacao-pr-concordancia-e-regencia.txt")
    for trecho in (
        "Eu e Maria queremos viajar em maio.",
        "Faz cinco anos que não vou a Brasília.",
        "Precisa-se de homens corajosos",
        "Uma ou outra opção acabará por prevalecer.",
        "Nem uma, nem outra medida resolverá o problema.",
        "Duas horas é pouco.",
        "As assessoras podem (ou devem) ter dúvidas",
        "Vão anexos os pareceres",
        "As reformas obedeceram à lógica do programa de governo.",
        "Prefiro a democracia ao totalitarismo.",
        "O Relatório consta de dez itens.",
        "Custa-me entender esse problema.",
        "Esses são os recursos de que o Estado dispõe",
        "A reunião foi assistida por dez pessoas.",
    ):
        assert trecho in manual, trecho


# ----------------- conjuntos numericos e operacoes: a conta refeita
def _fracao_br(valor: Fraction) -> str:
    return str(valor.numerator) if valor.denominator == 1 else f"{valor.numerator}/{valor.denominator}"


def _decimal_br(valor: Fraction) -> str:
    texto = f"{float(valor):.3f}".rstrip("0").rstrip(".")
    assert Fraction(texto) == valor, f"decimal nao exato: {valor}"
    return texto.replace(".", ",").replace("-", "−")


def _numero(texto: str) -> Fraction | None:
    """Le '−1/2', '0,5', '12'. Raiz que nao e exata devolve None (irracional)."""
    texto = texto.replace("−", "-").replace(",", ".")
    if texto.startswith("√"):
        n = int(texto[1:])
        raiz = math.isqrt(n)
        return Fraction(raiz) if raiz * raiz == n else None
    return Fraction(texto)


def _primo(n: int) -> bool:
    return n > 1 and all(n % d for d in range(2, math.isqrt(n) + 1))


def _respostas_de_conjuntos() -> dict[str, str]:
    F = Fraction
    r: dict[str, str] = {}
    r["q01"] = str(_inteiro(8 + F(12, 4) * 3))
    r["q02"] = str(_inteiro((-6) * (-4) - F(30, -5)))
    r["q03"] = _fracao_br(F(2, 3) + F(3, 4))
    r["q04"] = str(_inteiro(F(3, 5) * 250))
    r["q05"] = _fracao_br(F(3, 4) / F(3, 8))
    r["q06"] = str(math.lcm(12, 18))
    r["q07"] = str(math.gcd(48, 60))
    r["q11"] = _decimal_br(F(25, 100) + F(1, 2) + F(125, 1000))
    r["q14"] = str(2**3 * 5 - 3**2)
    r["q15"] = _fracao_br(1 - F(1, 4) - F(1, 3))
    r["q16"] = _reais_br(F(50) - 3 * F(750, 100))
    return r


def test_conjuntos_so_a_alternativa_do_gabarito_fecha_a_conta():
    c = conteudo.por_chave("logica-conjuntos-numericos-e-operacoes")
    questoes = {q.chave.split("/")[1]: q for q in c.questoes}
    respostas = _respostas_de_conjuntos()
    for ident, esperado in respostas.items():
        q = questoes[ident]
        assert q.certa == esperado, f"{ident}: gabarito {q.certa!r}, a conta da {esperado!r}"
        assert list(q.alternativas).count(esperado) == 1

    # q08: a unica alternativa irracional
    assert [a for a in questoes["q08"].alternativas if _numero(a) is None] == [questoes["q08"].certa]
    # q09: a unica inteira e negativa (inteiro que nao e natural)
    q = questoes["q09"]
    assert [a for a in q.alternativas if _numero(a).denominator == 1 and _numero(a) < 0] == [q.certa]
    # q10: a ordem crescente de verdade
    q = questoes["q10"]
    em_ordem = "; ".join(sorted(["−2", "0,5", "−1/2", "3/4"], key=_numero))
    assert q.certa == em_ordem and list(q.alternativas).count(em_ordem) == 1
    # q12: divisivel por 3 e por 5; q13: primo
    q = questoes["q12"]
    assert [a for a in q.alternativas if int(a) % 15 == 0] == [q.certa]
    q = questoes["q13"]
    assert [a for a in q.alternativas if _primo(int(a))] == [q.certa]
    provadas = set(respostas) | {"q08", "q09", "q10", "q12", "q13"}
    assert provadas == set(questoes), "questao sem conta no teste"


def test_conjuntos_contas_do_resumo_fecham():
    F = Fraction
    assert 5 + 3 * 4 == 17 and (5 + 3) * 4 == 32
    assert F(20, 4) * 2 == 10
    assert (-3) * (-5) == 15 and F(-12, 4) == -3 and 7 - (-2) == 9
    assert F(1, 2) + F(1, 3) == F(5, 6)
    assert F(2, 5) * F(3, 4) == F(3, 10)
    assert F(1, 2) / F(1, 4) == 2
    assert F(2, 5) * 100 == 40
    assert (F(1, 2), F(1, 4), F(3, 4), F(1, 8), F(1, 5)) == (
        F("0.5"), F("0.25"), F("0.75"), F("0.125"), F("0.2"))
    assert math.lcm(4, 6) == 12 and math.gcd(18, 24) == 6
    assert 123 % 3 == 0 and sum(map(int, "123")) == 6
    assert [n for n in range(30) if _primo(n)] == [2, 3, 5, 7, 11, 13, 17, 19, 23, 29]
    assert math.isqrt(9) ** 2 == 9 and math.isqrt(2) ** 2 != 2


# ------------------------------------ estatistica: a conta refeita
def _media(valores) -> Fraction:
    return Fraction(sum(valores), len(valores))


def _mediana(valores) -> Fraction:
    v = sorted(valores)
    meio = len(v) // 2
    return Fraction(v[meio]) if len(v) % 2 else Fraction(v[meio - 1] + v[meio], 2)


def _moda(valores) -> list[int]:
    from collections import Counter

    conta = Counter(valores)
    topo = max(conta.values())
    return sorted(v for v, n in conta.items() if n == topo)


def _respostas_de_estatistica() -> dict[str, str]:
    F = Fraction
    multas = [4, 6, 5, 9, 6]
    salarios = [2, 2, 2, 3, 21]
    r: dict[str, str] = {}
    r["q01"] = _decimal_br(_media([6, 8, 7, 9, 10]))
    r["q02"] = _decimal_br(_mediana([3, 9, 5, 7, 1]))
    r["q03"] = _decimal_br(_mediana([4, 8, 6, 10]))
    (moda,) = _moda([2, 3, 3, 5, 7, 3, 5])
    r["q04"] = str(moda)
    idades = [12, 7, 19, 4, 15]
    r["q05"] = str(max(idades) - min(idades))
    r["q06"] = _decimal_br(F(6 * 1 + 9 * 2, 1 + 2))
    r["q07"] = str(7 * 4 - (6 + 8 + 5))
    r["q08"] = str(12 * 5)
    r["q09"] = _decimal_br(_media(multas))
    r["q10"] = f"{_inteiro(F(max(multas), sum(multas)) * 100)}%"
    r["q11"] = f"{_inteiro(F(10, 40) * 100)}%"
    antes, depois = _media([4, 6, 8]), _media([n + 2 for n in (4, 6, 8)])
    r["q12"] = f"Sobe de {_decimal_br(antes)} para {_decimal_br(depois)}."
    r["q13"] = f"{_decimal_br(_media(salarios))} e {_decimal_br(_mediana(salarios))}"
    r["q14"] = _decimal_br(F(30 * 4 + 40, 5))
    r["q15"] = _decimal_br(F(2 * 30 + 3 * 40, 2 + 3))
    return r


def test_estatistica_so_a_alternativa_do_gabarito_fecha_a_conta():
    c = conteudo.por_chave("logica-fundamentos-de-estatistica")
    questoes = {q.chave.split("/")[1]: q for q in c.questoes}
    respostas = _respostas_de_estatistica()
    for ident, esperado in respostas.items():
        q = questoes[ident]
        assert q.certa == esperado, f"{ident}: gabarito {q.certa!r}, a conta da {esperado!r}"
        assert list(q.alternativas).count(esperado) == 1
    # q16: quatro notas 5 -> media, mediana e moda iguais a 5
    notas = [5, 5, 5, 5]
    assert _media(notas) == _mediana(notas) == 5 and _moda(notas) == [5]
    assert questoes["q16"].certa == "as três são iguais a 5."
    assert set(respostas) | {"q16"} == set(questoes), "questao sem conta no teste"


def test_estatistica_contas_do_resumo_fecham():
    F = Fraction
    assert _media([6, 7, 8]) == 7 and 7 * 4 == 28
    assert F(6 * 1 + 9 * 2, 3) == 8
    assert F(2 * 30 + 3 * 40, 5) == 36
    assert _mediana([1, 3, 5, 7, 9]) == 5 and _mediana([4, 6, 8, 10]) == 7
    assert _moda([2, 3, 3, 5, 7, 3, 5]) == [3]
    assert max([4, 7, 12, 15, 19]) - min([4, 7, 12, 15, 19]) == 15
    assert _media([2, 2, 2, 3, 21]) == 6 and _mediana([2, 2, 2, 3, 21]) == 2
    assert F(10, 40) * 100 == 25


# --------------------- termos da oracao: a forma que a regra pede
FORMA_DOS_TERMOS = {
    "q04": r"^objeto direto$",                        # completa o verbo sem preposicao
    "q05": r"^objeto indireto$",                      # completa com preposicao
    "q06": r"^predicativo$",                          # depois de verbo de ligacao
    "q07": r"^adjunto adverbial$",                    # informacao acessoria de tempo
    "q08": r"^objeto direto e objeto indireto$",
    "q09": r"^O guarda registrou a ocorrência na delegacia",   # sujeito-verbo-complemento-adjunto
    "q11": r"hora de o candidato",                    # sujeito nao leva preposicao
    "q12": r"^Apesar de a prova",
    "q13": r"\. Depois de ser revisado",              # subordinada sozinha depois do ponto
    "q14": r"chegar cedo e levar documento",          # dois infinitivos
}
TERMOS_SO_REGRA = {"q02", "q03", "q10", "q16"}


def test_termos_da_oracao_forma_da_regra_so_aparece_no_gabarito():
    c = conteudo.por_chave("portugues-termos-da-oracao")
    questoes = {q.chave.split("/")[1]: q for q in c.questoes}
    for ident, forma in FORMA_DOS_TERMOS.items():
        q = questoes[ident]
        batem = [a for a in q.alternativas if re.search(forma, a)]
        assert batem == [q.certa], f"{ident}: {batem} x {q.certa!r}"
    # q01: uma oracao por verbo nao auxiliar
    frase = "O agente parou o trânsito, orientou os pedestres e liberou a via"
    assert frase in questoes["q01"].enunciado
    verbos = [v for v in ("parou", "orientou", "liberou") if v in frase]
    assert questoes["q01"].certa == {1: "Uma", 2: "Duas", 3: "Três"}[len(verbos)]
    # q15: so a certa nao usa "e que"
    q = questoes["q15"]
    assert [a for a in q.alternativas if "e que" not in a] == [q.certa]
    provadas = set(FORMA_DOS_TERMOS) | TERMOS_SO_REGRA | {"q01", "q15"}
    assert provadas == set(questoes), "questao sem prova e fora da lista de regra"
    manual = texto_da_fonte(FONTES / "manual-redacao-pr-construcao-de-frases.txt")
    for trecho in (
        "É tempo de o Congresso votar a emenda.",
        "Apesar de a Assessoria ter informado em tempo",
        "O Brasil – precisa – de gente honesta",
        "O novo procurador é jurista renomado e tem sólida formação acadêmica.",
    ):
        assert trecho in manual, trecho


# ------------------------------------------- aulas que faltavam (25/12/2026)
def test_todo_assunto_da_trilha_tem_aula():
    seed = yaml.safe_load(
        (Path(BASE_DIR) / "seeds" / "trilha-2027-jaguaribe-itaitinga.yaml").read_text(encoding="utf-8")
    )
    nomes = [a["nome"] for d in seed["disciplinas"] for a in d["assuntos"]]
    assert len(nomes) == 131
    assert [n for n in nomes if not conteudo.do_assunto(n)] == []


def _fonemas(palavra: str) -> int:
    """Conta os sons das palavras usadas na aula: digrafo vale um, X de "taxi" vale dois."""
    p = re.sub(r"ch|lh|nh|rr|ss|qu(?=[ei])|gu(?=[ei])", "1", palavra)
    p = re.sub(r"(?<=[aeiou])[mn](?![aeiou1])", "", p)
    p = p.replace("x", "ks")
    return len(re.sub(r"^h", "", p))


def test_fonologia_letras_e_fonemas_refeitos():
    assert [_fonemas(p) for p in ("hora", "táxi", "campo", "onda", "pato")] == [3, 5, 4, 3, 4]
    questoes = {q.chave.split("/")[1]: q for q in conteudo.por_chave("portugues-fonologia").questoes}
    menos = [a for a in questoes["q01"].alternativas if _fonemas(a) < len(a)]
    mais = [a for a in questoes["q03"].alternativas if _fonemas(a) > len(a)]
    assert menos == [questoes["q01"].certa] and mais == [questoes["q03"].certa]
    assert questoes["q02"].certa == f"{len('guerra')} letras e {_fonemas('guerra')} fonemas."


def test_banco_de_dados_a_consulta_do_enunciado_devolve_o_gabarito():
    import sqlite3

    c = conteudo.por_chave("informatica-banco-de-dados")
    q = next(q for q in c.questoes if q.chave.endswith("/q06"))
    linhas = re.findall(r"placa: (\w+), cor: (\w+), ano: (\d+)", q.texto)
    assert len(linhas) == 3
    banco = sqlite3.connect(":memory:")
    banco.execute("CREATE TABLE VEICULOS (placa TEXT PRIMARY KEY, cor TEXT, ano INTEGER)")
    banco.executemany("INSERT INTO VEICULOS VALUES (?, ?, ?)", linhas)
    sql = re.search(r"SELECT .*?;", q.enunciado).group(0)
    assert " e ".join(p for (p,) in banco.execute(sql)) == q.certa
    banco.execute("DELETE FROM VEICULOS;")  # q08: sem WHERE some tudo, menos a tabela
    assert banco.execute("SELECT count(*) FROM VEICULOS").fetchone() == (0,)
    banco.close()
