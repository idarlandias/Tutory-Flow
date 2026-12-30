"""Atalhos extras da barra de baixo, que so aparecem em tela larga.

No celular a barra comporta cinco abas. No PC sobra espaco, e Licoes, Agenda,
Lei seca e Desempenho ganham atalho proprio. O que nao pode acontecer: o
celular passar a mostrar nove abas, ou duas abas acesas ao mesmo tempo.
"""
from __future__ import annotations

import re
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.config import BASE_DIR
from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import Edital

EXTRAS = ["/licoes", "/agenda", "/lei-seca", "/desempenho"]
CSS = BASE_DIR / "app" / "static"


@pytest.fixture(scope="module")
def cliente():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with TestClient(app) as c:
        # Agenda e Desempenho mandam para a criacao de plano quando nao ha um
        with SessionLocal() as db:
            edital = db.query(Edital).filter(Edital.nome.like("%Trilha%")).first().id
        c.post("/planos", data={
            "edital_id": edital, "nome": "Plano Atalhos", "data_inicio": date.today().isoformat(),
            "ordem": "trilha", "minimo_semanal": "true", "revisao": "enxuta",
            **{f"minutos_{d}": 120 for d in ("seg", "ter", "qua", "qui", "sex", "sab", "dom")},
        })
        yield c


def _barra(html: str) -> str:
    i = html.index('class="barra-baixo')
    return html[i:html.index("</nav>", i)]


def test_a_barra_traz_os_quatro_atalhos_marcados_como_de_tela_larga(cliente):
    barra = _barra(cliente.get("/trilha").text)
    assert re.findall(r'<a class="so-pc[^"]*" href="([^"]+)"', barra) == EXTRAS
    # as cinco abas de sempre continuam sem a marca
    assert len(re.findall(r"<a ", barra)) == 9


def test_no_celular_os_atalhos_ficam_escondidos_e_so_a_folha_de_pc_os_mostra():
    base = (CSS / "visual.css").read_text(encoding="utf-8")
    pc = (CSS / "telas-pc.css").read_text(encoding="utf-8")
    assert ".barra-baixo a.so-pc { display: none; }" in base
    assert ".barra-baixo a.so-pc { display: flex; }" in pc
    assert "so-pc" not in base.replace(".barra-baixo a.so-pc { display: none; }", "")


@pytest.mark.parametrize("rota", EXTRAS)
def test_na_tela_do_atalho_ele_acende_e_a_aba_do_grupo_cede(cliente, rota):
    barra = _barra(cliente.get(rota).text)
    assert re.search(rf'<a class="so-pc aqui" href="{rota}"', barra)
    assert barra.count(" aqui") == 1
    # o celular so ve a aba do grupo: ela guarda o unico aria-current
    assert barra.count('aria-current="page"') == 1
    assert re.search(r'aria-current="page" class="cede"', barra)


def test_fora_das_telas_com_atalho_nada_cede(cliente):
    for rota in ("/", "/trilha", "/erros", "/cobertura"):
        barra = _barra(cliente.get(rota).text)
        assert "cede" not in barra and " aqui" not in barra, rota
