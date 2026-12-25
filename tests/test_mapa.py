"""Mapa das provas: datas dos editais, minimos e o jeito de cada banca.

O que protege o usuario aqui:
  - data errada ou fora de ordem e pior que data nenhuma: o arquivo e
    conferido na carga;
  - o repositorio e publico e o pacote de origem tem links do Drive: nenhum
    pode chegar ao arquivo gerado;
  - a frase com a palavra trocada e destacada sem imprimir HTML de arquivo.
"""
from __future__ import annotations

import re
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.database import Base, engine
from app.main import app
from app.services import mapa
from scripts.importar_mapa import trechos


def test_arquivo_carrega_com_datas_provas_e_bancas():
    dados = mapa.carregar()
    assert [g["grupo"] for g in dados["datas"]] == [
        "Antes da prova", "As provas", "Se você for chamado",
    ]
    assert [p["id"] for p in dados["provas"]] == ["sim-t", "sim-g", "sim-j"]
    bancas = dados["bancas"]
    assert bancas["idib"] and bancas["consulpam"]
    assert len(bancas["seis_trocas"]) == 6
    assert bancas["em_cada_questao"] and bancas["na_prova_inteira"]
    assert mapa.carregar() is dados, "o arquivo e lido uma vez so"


def test_datas_sao_datas_e_estao_em_ordem():
    for grupo in mapa.carregar()["datas"]:
        dias = [item["de"] for item in grupo["itens"]]
        assert all(isinstance(d, date) for d in dias)
        assert dias == sorted(dias), grupo["grupo"]
        for item in grupo["itens"]:
            assert item.get("ate") is None or item["ate"] >= item["de"]
            assert item["prova"] in ("Itaitinga", "Jaguaribe")


def test_as_provas_batem_com_os_editais():
    """50 questoes e 4 horas em Itaitinga; 40 questoes e 3 horas em Jaguaribe."""
    provas = {p["id"]: p for p in mapa.carregar()["provas"]}
    for chave in ("sim-t", "sim-g"):
        p = provas[chave]
        assert (p["banca"], p["questoes"], p["alternativas"], p["duracao_minutos"]) == ("IDIB", 50, 5, 240)
        assert (p["total_de_pontos"], p["minimo_total"]) == (70, 35)
    j = provas["sim-j"]
    assert (j["banca"], j["questoes"], j["alternativas"], j["duracao_minutos"]) == ("Consulpam", 40, 4, 180)
    assert j["regra"][0]["pontos_cada_br"] == "2,5" and j["regra"][0]["pontos"] == "50"
    for p in provas.values():
        # os pontos por materia somam o total da prova
        assert sum(r["questoes"] * r["pontos_cada"] for r in p["regra"]) == p["total_de_pontos"]


def test_nenhum_link_no_arquivo_publico():
    texto = mapa.ARQUIVO.read_text(encoding="utf-8")
    for proibido in ("drive.google", "docs.google", "http://", "https://"):
        assert proibido not in texto
    assert "<mark>" not in texto and "<b>" not in texto, "o destaque e guardado em trechos"


def test_trechos_guardam_o_destaque_sem_html():
    assert trechos("vale por <mark>2 anos</mark>.") == [
        {"texto": "vale por "}, {"texto": "2 anos", "destaque": True}, {"texto": "."},
    ]
    assert trechos("O condutor <b>dever&aacute;</b> verificar")[1] == {"texto": "deverá", "destaque": True}
    with pytest.raises(ValueError):
        trechos('clique <a href="x">aqui</a>')
    for troca in mapa.carregar()["bancas"]["seis_trocas"]:
        for campo in ("frase_com_erro", "correcao"):
            assert any(t.get("destaque") for t in troca[campo]), troca["nome"]
            assert "<" not in "".join(t["texto"] for t in troca[campo])


def test_linha_do_tempo_marca_o_que_passou_e_o_proximo():
    grupos = mapa.linha_do_tempo(date(2027, 3, 14))
    itens = [i for g in grupos for i in g["itens"]]
    por_titulo = {i["titulo"]: i for i in itens}
    assert por_titulo["Prova de Jaguaribe"]["passou"]
    proximo = [i for i in itens if i["proximo"]]
    assert [i["titulo"] for i in proximo] == ["Gabarito preliminar de Jaguaribe"]
    assert proximo[0]["falta"] == "é amanhã"
    assert por_titulo["Provas de Itaitinga"]["falta"] == "faltam 6 dias"
    assert por_titulo["Provas de Itaitinga"]["quando"] == "20/03/2027"

    # periodo aberto: nao passou, esta em curso e e o proximo a cuidar
    em_curso = {i["titulo"]: i for g in mapa.linha_do_tempo(date(2026, 12, 28)) for i in g["itens"]}
    isencao = em_curso["Pedir isenção da taxa"]
    assert isencao["em_curso"] and isencao["proximo"] and not isencao["passou"]
    assert isencao["quando"] == "28 a 29/12/2026" and "29/12" in isencao["falta"]

    # depois de tudo: nada marcado como proximo, e a carga nao foi alterada
    fim = [i for g in mapa.linha_do_tempo(date(2028, 1, 1)) for i in g["itens"]]
    assert all(i["passou"] and not i["proximo"] for i in fim)
    assert "proximo" not in mapa.carregar()["datas"][0]["itens"][0]


# -------------------------------------------------------------------- HTTP
@pytest.fixture(scope="module")
def cliente():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with TestClient(app) as c:
        yield c


def test_pagina_abre_sem_plano_e_mostra_os_tres_concursos(cliente):
    r = cliente.get("/mapa")
    assert r.status_code == 200
    html = r.text
    for nome in ("Itaitinga, agente de trânsito", "Itaitinga, guarda municipal",
                 "Jaguaribe, agente de trânsito"):
        assert nome in html
    for trecho in ("Datas dos editais", "O mínimo de cada prova", "Como cada banca cobra",
                   "As seis trocas", "Em cada questão", "Na prova inteira",
                   "IDIB", "Consulpam", "4h00", "3h00", "35 de 70 pontos", "50 de 100 pontos"):
        assert trecho in html, trecho
    assert html.count("data-proxima") <= 1


def test_pagina_avisa_que_os_exemplos_nao_foram_conferidos(cliente):
    html = cliente.get("/mapa").text
    assert "ainda não foram conferidas" in html
    assert html.count("exemplo não conferido") == 6


def test_destaque_da_troca_e_montado_pelo_template(cliente):
    """A palavra trocada sai em <strong> escrito pelo template; o texto do
    arquivo passa pelo escape do Jinja (nada de |safe)."""
    html = cliente.get("/mapa").text
    assert re.search(r'<strong class="[^"]*text-rose-400">poderá</strong>', html)
    assert re.search(r'<strong class="[^"]*text-emerald-400">deverá</strong>', html)
    assert "<mark>" not in html
    fonte = (mapa.ARQUIVO.parents[1] / "templates" / "mapa.html").read_text(encoding="utf-8")
    assert "|safe" not in fonte and "| safe" not in fonte


def test_mapa_entra_pelo_menu_mais_e_nao_como_item_solto(cliente):
    """A barra de cima ja vazou a largura do celular com item demais."""
    html = cliente.get("/mapa").text
    i = html.index('class="menu-mais')
    menu = html[i:html.index("</details>", i)]
    assert 'href="/mapa"' in menu
    assert html.count('href="/mapa"') == 1
