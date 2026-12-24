"""Acento de tela: o banco guarda sem acento, a pessoa le com acento."""
from __future__ import annotations

from pathlib import Path

import yaml

from app.config import BASE_DIR
from app.routers.deps import templates
from app.services.acentos import PALAVRAS, acentuar


def test_nomes_do_plano_saem_com_acento():
    assert acentuar("Infracoes de transito: classificacao (art. 161-255)") == (
        "Infrações de trânsito: classificação (art. 161-255)"
    )
    assert acentuar("Raciocinio logico e nocoes de logica") == "Raciocínio lógico e noções de lógica"
    assert acentuar("1. CTB - Codigo de Transito Brasileiro") == "1. CTB - Código de Trânsito Brasileiro"
    assert acentuar("Minimo - Informatica") == "Mínimo - Informática"
    assert acentuar("2. Direito - comum as tres provas") == "2. Direito - comum às três provas"
    assert acentuar("Pontuacao") == "Pontuação"


def test_maiusculas_sao_mantidas():
    assert acentuar("AVALIACAO MEDICA") == "AVALIAÇÃO MÉDICA"
    assert acentuar("Orgao") == "Órgão" and acentuar("ultimo dia") == "último dia"
    assert acentuar("Sao Paulo") == "São Paulo"


def test_nao_mexe_no_que_ja_esta_certo_nem_no_que_tem_duas_leituras():
    certo = "Questão já revisada: você não precisa refazer."
    assert acentuar(certo) == certo
    # "e"/"é", "esta"/"está", "tem"/"têm" dependem da frase: ficam como estao
    assert acentuar("a prova e esta tem peso") == "a prova e esta tem peso"
    assert acentuar("ao balcao") == "ao balcão", "C duro nao vira cedilha"
    assert acentuar(None) == "" and acentuar("") == ""


def test_endereco_e_chave_nao_ganham_acento():
    assert acentuar("veja www.exemplo.com.br/inscricao") == "veja www.exemplo.com.br/inscricao"
    assert acentuar("https://site.gov.br/licitacoes") == "https://site.gov.br/licitacoes"
    assert acentuar("fulano@orgao.gov.br") == "fulano@orgao.gov.br"


def test_dicionario_so_troca_acento_e_cedilha():
    """Nenhuma entrada pode mudar as letras da palavra, so marcar acento."""
    import unicodedata

    def sem_marca(palavra: str) -> str:
        return "".join(
            c for c in unicodedata.normalize("NFD", palavra) if unicodedata.category(c) != "Mn"
        )

    for sem, com in PALAVRAS.items():
        assert sem.isascii() and sem == sem.lower(), sem
        assert sem_marca(com) == sem, f"{sem} -> {com}"
        assert com != sem, sem


def test_todo_nome_dos_seeds_passa_pelo_filtro_sem_perder_letra():
    import unicodedata

    def sem_marca(texto: str) -> str:
        return "".join(
            c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn"
        )

    nomes: list[str] = []

    def colhe(no):
        if isinstance(no, dict):
            if isinstance(no.get("nome"), str):
                nomes.append(no["nome"])
            for valor in no.values():
                colhe(valor)
        elif isinstance(no, list):
            for valor in no:
                colhe(valor)

    for arquivo in (Path(BASE_DIR) / "seeds").glob("*.yaml"):
        colhe(yaml.safe_load(arquivo.read_text(encoding="utf-8")))
    assert len(nomes) > 300
    for nome in nomes:
        assert sem_marca(acentuar(nome)) == sem_marca(nome), nome
    mudaram = [n for n in nomes if acentuar(n) != n]
    assert len(mudaram) > 150, "o filtro deixou de acentuar os nomes do plano"


def test_filtro_pt_esta_registrado_e_preserva_html_seguro():
    from markupsafe import Markup

    pt = templates.env.filters["pt"]
    assert pt("Revisao 1 - Sinalizacao") == "Revisão 1 - Sinalização"
    seguro = pt(Markup("<b>Revisao</b>"))
    assert isinstance(seguro, Markup) and seguro == "<b>Revisão</b>"
    saida = templates.env.from_string("{{ nome|pt }}").render(nome="Legislacao <de> transito")
    assert saida == "Legislação &lt;de&gt; trânsito", "texto comum continua escapado"


def test_valor_de_formulario_e_link_nao_usam_o_filtro():
    """`|pt` e so para texto de leitura: em value/href/name ele quebraria a
    volta do dado para o servidor."""
    import re

    ruim = re.compile(r'\b(?:value|href|name|action|id|for|hx-[a-z-]+|x-[a-z:.-]+)="[^"]*\|\s*pt\b')
    for arquivo in (Path(BASE_DIR) / "app" / "templates").rglob("*.html"):
        assert not ruim.search(arquivo.read_text(encoding="utf-8")), arquivo.name
