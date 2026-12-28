"""Telas que sairam da base antiga (telas*.css): sem Tailwind, com contraste,
sem depender de JavaScript, e o flashcard que vira."""
from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from app.config import BASE_DIR
from app.database import Base, engine
from app.main import app
from app.services import conteudo as acervo
from app.services import temas
from tests.test_visual import CLARO, ESCURO, _contraste

ESTATICO = BASE_DIR / "app" / "static"
MOLDES = BASE_DIR / "app" / "templates"
FOLHAS = sorted(ESTATICO.glob("telas*.css"))
NOVAS = ["estudo_cartoes.html", "lei_seca.html", "lei_seca_bloco.html", "lei_seca_infracoes.html"]
CTB = "ctb-normas-de-circulacao"


@pytest.fixture(scope="module")
def cliente():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with TestClient(app) as c:
        yield c


@pytest.mark.parametrize("nome", NOVAS)
def test_tela_nova_usa_a_base_nova_e_nenhuma_classe_de_tailwind(nome):
    fonte = (MOLDES / nome).read_text(encoding="utf-8")
    assert '{% extends "visual_base.html" %}' in fonte and "telas.css" in fonte
    assert "ouvir.html" not in fonte and "icones.html" not in fonte, "peca da base antiga"
    assert not re.search(r'class="[^"]*\b(?:text|bg|border)-(?:slate|sky|rose|amber|emerald)-', fonte)


@pytest.mark.parametrize("folha", FOLHAS, ids=lambda f: f.name)
def test_movimento_so_para_quem_nao_pediu_menos_e_nada_de_fora(folha):
    css = folha.read_text(encoding="utf-8")
    antes, _, _ = css.partition("@media (prefers-reduced-motion: no-preference)")
    assert "animation:" not in antes and "transition:" not in antes and "@keyframes" not in antes
    assert "http://" not in css and "https://" not in css
    # cor solta fora da paleta da base e cor sem par no tema claro
    corpo = re.sub(r"(?m)^(?::root|html\[data-tema=\"claro\"\]) \{ --.*$", "", css)
    assert set(re.findall(r"#[0-9a-fA-F]{3,6}\b", corpo)) <= {"#12303a", "#fff", "#ffffff"}


@pytest.mark.parametrize("folha", FOLHAS, ids=lambda f: f.name)
def test_toda_variavel_de_cor_existe(folha):
    """Nome errado em var() nao da erro: a cor some e ninguem ve no teste."""
    visual = (ESTATICO / "visual.css").read_text(encoding="utf-8")
    css = folha.read_text(encoding="utf-8")
    # as do cenario vem no style do elemento
    existe = set(re.findall(r"(--[\w-]+):", visual + css)) | {"--dia", "--noite", "--dia-larga", "--noite-larga"}
    assert set(re.findall(r"var\((--[\w-]+)", css)) <= existe


def test_marcas_da_lei_passam_de_4_5_nos_dois_temas():
    css = (ESTATICO / "telas.css").read_text(encoding="utf-8")
    escuro, claro = (
        dict(re.findall(r"(--l-\w+): (#[0-9a-f]{6})", re.search(p + r" \{ (--l-verbo.*?)\}", css).group(1)))
        for p in (":root", r'html\[data-tema="claro"\]')
    )
    assert set(escuro) == set(claro) and len(escuro) == 5
    for marcas, base in ((escuro, ESCURO), (claro, CLARO)):
        for nome, cor in marcas.items():
            for fundo in ("--fundo", "--caixa", "--caixa2"):
                assert _contraste(cor, base[fundo]) >= 4.5, (nome, fundo)


# --------------------------------------------------------------- flashcard
def test_carta_vira_sem_javascript_e_traz_o_cenario_da_materia(cliente):
    html = cliente.get(f"/estudo/{CTB}/cartoes").text
    cartao = acervo.por_chave(CTB).cartoes[0]
    assert re.search(r'<input type="checkbox" id="virar"[^>]*aria-label="Virar', html)
    assert html.count('for="virar"') == 3, "a frente, o botao e o caminho de volta"
    assert 'data-tema-quiz="transito"' in html and "/static/cenas/transito-dia.webp?v=" in html
    # a resposta esta na pagina, so que na face de tras
    i = html.index('class="face verso"')
    assert html.index(cartao.frente) < i < html.index(cartao.verso)
    css = (ESTATICO / "telas.css").read_text(encoding="utf-8")
    assert ".verso { visibility: hidden;" in css, "leitor de tela leria a resposta antes da hora"
    assert "#virar:checked ~ .mesa .verso { visibility: visible; }" in css
    # as tres notas sao botoes de um formulario comum
    assert re.findall(r'name="resultado" value="(\w+)"', html) == ["errei", "dificil", "acertei"]


def test_na_revisao_geral_o_cenario_acompanha_o_cartao(cliente):
    chave = next(c.chave for c in acervo.todos() if temas.do_conteudo(c).chave == "portugues")
    primeiro = acervo.por_chave(chave).cartoes[0]
    cliente.post("/estudo/cartoes/responder", data={"chave": primeiro.chave, "resultado": "errei", "escopo": chave})
    html = cliente.get("/estudo/revisar").text
    assert primeiro.frente in html and 'data-tema-quiz="portugues"' in html
    cliente.post("/estudo/cartoes/responder", data={"chave": primeiro.chave, "resultado": "acertei"})
    assert "Nenhum cartão para agora" in cliente.get("/estudo/revisar").text


def test_controles_de_voz_em_toda_tela_que_le(cliente):
    for rota in (f"/estudo/{CTB}/cartoes", "/lei-seca/normas-1?passo=2"):
        html = cliente.get(rota).text
        assert html.count("data-ouvir-velocidade") == 1 and '<option value="2">2x</option>' in html, rota
        assert html.count("data-ouvir-voz>") == 1 and "data-ouvir-vozes hidden" in html, rota


# ---------------------------------------------------------------- Lei seca
def test_passos_da_lei_seca_tem_um_botao_que_segue_na_folha(cliente):
    for passo in (1, 2, 3, 4):
        html = cliente.get(f"/lei-seca/normas-1?passo={passo}").text
        assert html.count('class="folha"') == 1 and html.count('aria-current="step"') == 1, passo
        assert html.count('id="ver-historico"') == 1, "sem a caixa, as notas de alteracao aparecem sempre"
    # o que o lei-seca.js procura
    html = cliente.get("/lei-seca/normas-1?passo=3").text
    form = html[html.index("data-lembrar"):html.index("</form>", html.index("data-lembrar"))]
    assert "data-placar" in form and "data-enviar disabled" in form and "data-nao-sei" in form
    assert "data-lacuna=" in html and "data-palavra=" in html


def test_tabela_de_infracoes_vira_cartao_no_celular_sem_perder_coluna(cliente):
    html = cliente.get("/lei-seca/infracoes?natureza=leve").text
    linhas = html.count("<tr>") - 1
    for coluna in ("conduta", "natureza", "penalidade", "medida"):
        assert html.count(f'<td data-c="{coluna}"') == linhas, coluna
        assert f'data-esconder="{coluna}"' in html
    for rotulo in ("Natureza", "Penalidade", "Medida"):
        assert html.count(f'data-r="{rotulo}"') == linhas, "no celular o cabecalho some e o rotulo entra"


def test_telas_do_grupo_estudo_acendem_a_aba_estudo(cliente):
    for rota in ("/lei-seca", "/lei-seca/infracoes"):
        html = cliente.get(rota).text
        barra = html[html.index('class="barra-baixo'):]
        assert re.search(r'<a href="/estudo" aria-current="page"', barra), rota
        assert barra[:barra.index("</nav>")].count('aria-current="page"') == 1
