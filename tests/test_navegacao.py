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
NO_MENU = ["/cronograma", "/simulados", "/materiais", "/plano/novo"]
SOLTOS = ["/", "/agenda", "/erros", "/cobertura", "/desempenho", "/apostas"]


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
    # os do dia a dia NAO podem ter ido parar dentro do menu
    for destino in SOLTOS:
        assert f'href="{destino}"' not in bloco


def test_todas_as_telas_da_barra_respondem(cliente):
    for destino in SOLTOS + NO_MENU:
        r = cliente.get(destino, follow_redirects=True)
        assert r.status_code == 200, f"{destino} devolveu {r.status_code}"
