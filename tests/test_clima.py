"""Tempo na tela Hoje: so no dia de hoje, sem cidade fixa no codigo (o repo e
publico) e com a animacao parando para quem pediu menos movimento."""
from __future__ import annotations

import re
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.config import BASE_DIR
from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import Edital
from tests.test_visual import CLARO, ESCURO, _contraste

ESTATICO = BASE_DIR / "app" / "static"
JS = (ESTATICO / "clima.js").read_text(encoding="utf-8")
CSS = (ESTATICO / "clima.css").read_text(encoding="utf-8")
MOLDE = (BASE_DIR / "app" / "templates" / "partials" / "clima.html").read_text(encoding="utf-8")
HOJE = (BASE_DIR / "app" / "templates" / "dashboard.html").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def cliente():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with TestClient(app) as c:
        with SessionLocal() as db:
            edital_id = db.query(Edital).first().id
        c.post("/planos", data={"edital_id": edital_id, "nome": "Plano Clima", "data_inicio": date.today().isoformat(),
                                **{f"minutos_{d}": 120 for d in ("seg", "ter", "qua", "qui", "sex", "sab", "dom")}},
               follow_redirects=False)
        yield c


def test_aparece_hoje_uma_vez_so_e_some_nos_outros_dias(cliente):
    html = cliente.get("/").text
    assert html.count('id="clima"') == 1
    assert "/static/clima.css" in html and "/static/clima.js" in html
    outro = cliente.get(f"/?dia={date.today() + timedelta(days=2)}").text
    assert 'id="clima"' not in outro and "/static/clima.js" not in outro and "/static/clima.css" not in outro


def test_nasce_escondido_para_nao_sobrar_caixa_vazia_sem_javascript():
    assert re.search(r'<section id="clima"[^>]* hidden>', MOLDE)
    assert "caixa.hidden = false" in JS


def test_cada_lugar_que_o_script_preenche_existe_no_molde():
    usados = set(re.findall(r"\bparte\.(\w+)", JS))
    existem = set(re.findall(r'data-c="(\w+)"', MOLDE + HOJE)) | set(re.findall(r"dado\('(\w+)'", MOLDE))
    assert usados and usados <= existem


def test_so_fala_com_a_previsao_e_nao_traz_cidade_nem_coordenada():
    assert set(re.findall(r"https://([\w.-]+)", JS)) == {"api.open-meteo.com", "geocoding-api.open-meteo.com"}
    assert not re.search(r"-\d{1,2}\.\d{2,}", JS + MOLDE), "coordenada fixa: o repositorio e publico"
    assert "referrerPolicy: 'no-referrer'" in JS
    assert "innerHTML" not in JS, "nome de cidade vem de fora: so textContent"


def test_ceu_no_topo_da_hoje_e_cenario_da_materia_de_reserva(cliente):
    html = cliente.get("/").text
    topo = html[html.index('class="heroi baixo"'):html.index('id="agora"')]
    assert re.search(r'class="clima-ceu"[^>]* hidden', topo) and re.search(r'class="clima-linha"[^>]* hidden', topo)
    assert 'class="cena' in topo, "sem previsao, o topo continua com o cenario"
    assert 'id="clima"' not in topo, "os detalhes nao empurram o estudo para baixo"
    assert 'clima-ceu' not in cliente.get(f"/?dia={date.today() + timedelta(days=2)}").text


def test_temperatura_no_cabecalho_nasce_escondida_em_toda_tela(cliente):
    for tela in ("/", "/estudo", "/agenda", "/concursos"):
        html = cliente.get(tela).text
        assert re.search(r'<a class="topo-tempo num" href="/#clima" hidden>', html), tela
    icones = set(re.findall(r"'(sol|lua|nuvem|chuva)'", JS.split("icone = ")[1].split(";")[0]))
    base = (BASE_DIR / "app" / "templates" / "visual_base.html").read_text(encoding="utf-8")
    assert icones == {"sol", "lua", "nuvem", "chuva"} and all(f"{i}: 'M" in base for i in icones)


def test_busca_de_cidade_entende_o_estado_no_fim():
    """O servico so conhece o nome puro: "cidade ceara" voltava vazio."""
    siglas = JS.split("var ESTADOS = {")[1].split("}")[0]
    assert len(re.findall(r"\b\w\w: '", siglas)) == 27
    assert "separar(texto)" in JS


def test_respeita_menos_movimento_e_para_fora_da_tela():
    assert "prefers-reduced-motion: reduce" in JS and "IntersectionObserver" in JS and "document.hidden" in JS
    assert "animation:" not in CSS and "transition:" not in CSS


def test_cores_do_painel_vem_do_tema():
    base = (ESTATICO / "visual.css").read_text(encoding="utf-8")
    assert set(re.findall(r"var\((--[\w-]+)", CSS)) <= set(re.findall(r"(--[\w-]+):", base))


CORES = (ESTATICO / "clima-cores.css").read_text(encoding="utf-8")
HUMORES = {"calor", "seco", "nublado", "chuva", "trovoada"}


@pytest.mark.parametrize("humor", sorted(HUMORES))
@pytest.mark.parametrize("claro", [False, True], ids=["escuro", "claro"])
def test_texto_legivel_em_todo_tempo(humor, claro):
    telas = (ESTATICO / "telas.css").read_text(encoding="utf-8")
    leis = r'html\[data-tema="claro"\]' if claro else r"(?m)^:root"
    marcas = dict(re.findall(r"(--l-\w+): (#[0-9a-f]{6})", re.search(leis + r" \{ (--l-verbo.*?)\}", telas).group(1)))
    tema = '[data-tema="claro"]' if claro else ""
    fundos = dict(re.findall(r"--(\w+): (#[0-9a-f]{6})", CORES.split(f'html{tema}[data-clima="{humor}"]')[1].split("}")[0]))
    assert set(fundos) == {"fundo", "caixa", "caixa2", "linha"}
    base = CLARO if claro else ESCURO
    tintas = {n: base[n] for n in ("--tinta", "--tinta2", "--certo", "--errado", "--aviso")} | marcas
    for nome, cor in tintas.items():
        for onde in ("fundo", "caixa", "caixa2"):
            assert _contraste(cor, fundos[onde]) >= 4.5, (humor, nome, onde)


def test_script_e_folha_conhecem_os_mesmos_tempos(cliente):
    regra = JS.split("function humorDe")[1].split("return '';")[0]
    assert set(re.findall(r"return '(\w+)'", regra)) == HUMORES == set(re.findall(r'data-clima="(\w+)"', CORES))
    # vale em toda tela, antes de pintar, e tem como desligar
    for tela in ("/", "/estudo", "/agenda"):
        html = cliente.get(tela).text
        assert "clima-cores.css" in html and html.index("tutory-clima-humor") < html.index("<body")
    assert "tutory-clima-cores" in JS and 'class="clima-cores"' in MOLDE
