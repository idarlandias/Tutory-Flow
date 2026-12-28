"""Barra de navegacao.

A barra ja vazou a largura do celular uma vez, quando chegou a 7 itens. Agora
tem menu, e o risco novo e outro: o menu esconder telas que ficam
inalcancaveis se o JavaScript nao carregar.
"""
from __future__ import annotations

from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import Edital

# O cronograma trocou de lugar com o caderno de erros: a proxima acao do
# cronograma e so em marco de 2027, e o caderno e uso diario. A barra nao
# comporta um sétimo item solto — ela ja vazou a largura do celular assim.
NO_MENU = ["/cronograma", "/simulados", "/materiais", "/lei-seca", "/mapa", "/plano/novo"]
SOLTOS = [
    "/", "/trilha", "/agenda", "/erros", "/estudo", "/cobertura", "/desempenho", "/apostas",
    "/concursos",
]
# No celular, estas cinco moram na barra de baixo, ao alcance do polegar.
# Estudo entrou no lugar da Agenda: resumo, flashcards e mini-simulado se abrem
# varias vezes por dia; a agenda da semana, uma. A Agenda continua a um toque,
# na barra de cima (teste abaixo).
BARRA_DE_BAIXO = ["/", "/trilha", "/estudo", "/erros", "/concursos"]


@pytest.fixture(scope="module")
def cliente():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with TestClient(app) as c:
        with SessionLocal() as db:
            ed = db.query(Edital).filter(Edital.nome.like("%Jaguaribe%")).first()
            edital_id = (ed or db.query(Edital).first()).id
        c.post(
            "/planos",
            data={
                "edital_id": edital_id, "nome": "Plano Nav",
                "data_inicio": date.today().isoformat(),
                "minutos_seg": 120, "minutos_ter": 120, "minutos_qua": 120,
                "minutos_qui": 120, "minutos_sex": 120, "minutos_sab": 120,
                "minutos_dom": 0,
            },
            follow_redirects=False,
        )
        yield c


def test_todas_as_telas_aparecem_na_barra(cliente):
    html = cliente.get("/").text
    for destino in SOLTOS + NO_MENU:
        assert f'href="{destino}"' in html, f"{destino} sumiu da navegacao"


def test_menu_e_details_nativo_e_nao_depende_de_javascript(cliente):
    """Se o CDN do Alpine cair, o menu precisa continuar abrindo — senao tres
    telas ficam inalcancaveis sem digitar a URL na mao."""
    html = cliente.get("/").text
    i = html.index('class="menu-mais')
    bloco = html[i:i + 1400]
    assert "<summary" in bloco
    for destino in NO_MENU:
        assert f'href="{destino}"' in bloco, f"{destino} deveria estar dentro do menu"
    # os do dia a dia NAO podem ficar so dentro do menu
    for destino in BARRA_DE_BAIXO:
        assert f'href="{destino}"' not in bloco


def test_todas_as_telas_da_barra_respondem(cliente):
    for destino in SOLTOS + NO_MENU:
        r = cliente.get(destino, follow_redirects=True)
        assert r.status_code == 200, f"{destino} devolveu {r.status_code}"


def test_barra_de_baixo_tem_as_telas_do_dia_a_dia(cliente):
    """A barra de cima escondeu esses links no celular (hidden sm:inline). Se
    a de baixo perder um deles, a tela some para quem esta no telefone."""
    html = cliente.get("/").text
    i = html.index('class="barra-baixo')
    bloco = html[i:html.index("</nav>", i)]
    # pedido do dono: a mesma barra no celular e no computador
    assert ":hidden" not in bloco and " hidden" not in bloco, "a barra de baixo sumiu em alguma largura"
    for destino in BARRA_DE_BAIXO:
        assert f'href="{destino}"' in bloco, f"{destino} sumiu da barra de baixo"
    # e link puro: funciona sem JavaScript
    assert "x-on" not in bloco and "onclick" not in bloco
    # a tela atual vem marcada
    assert bloco.count('aria-current="page"') == 1


def test_agenda_saiu_da_barra_de_baixo_mas_continua_visivel_no_celular(cliente):
    """Quem sai da barra de baixo nao pode ficar escondido tambem na de cima
    (hidden sm:inline), senao a tela some para quem esta no telefone."""
    html = cliente.get("/").text
    corpo = html[html.index('<main'):]
    i = corpo.index('href="/agenda"')
    link = corpo[corpo.rindex("<a", 0, i):corpo.index(">", i)]
    assert "hidden" not in link and "so-largo" not in link, "a Agenda ficou inalcancavel no celular"
    # e o menu "Mais" tambem leva a ela
    assert 'href="/agenda"' in html[html.index('class="menu-mais'):html.index("<main")]


def test_telas_de_estudo_acendem_a_aba_estudo(cliente):
    html = cliente.get("/estudo").text
    i = html.index('class="barra-baixo')
    bloco = html[i:html.index("</nav>", i)]
    marcada = bloco[:bloco.index('aria-current="page"')]
    assert marcada.rindex('href="/estudo"') > marcada.rindex('href="/trilha"')
