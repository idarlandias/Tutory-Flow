"""Tema claro.

O claro nao reescreve os templates: ele REMAPEIA, em style.css, as classes
slate escuras que os templates ja usam. Isso mantem template nenhum mudando —
mas cria uma divida silenciosa: classe slate nova num template qualquer nasce
sem par no tema claro e vira texto invisivel ou cartao que some no fundo. E o
tipo de erro que so aparece quando alguem usa o claro, muito depois.

O teste abaixo cobra a paridade: toda cor slate usada nos templates precisa
ter regra correspondente no tema claro.
"""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import BASE_DIR
from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import Edital

TEMPLATES = Path(BASE_DIR) / "app" / "templates"
CSS = (Path(BASE_DIR) / "app" / "static" / "style.css").read_text(encoding="utf-8")
CLARO = CSS[CSS.index("TEMA CLARO"):] if "TEMA CLARO" in CSS else ""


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
                "edital_id": edital_id,
                "nome": "Plano Tema",
                "data_inicio": date.today().isoformat(),
                "minutos_seg": 120, "minutos_ter": 120, "minutos_qua": 120,
                "minutos_qui": 120, "minutos_sex": 120, "minutos_sab": 120,
                "minutos_dom": 0,
            },
            follow_redirects=False,
        )
        yield c


def _classes_slate() -> set[str]:
    usadas: set[str] = set()
    for arq in TEMPLATES.rglob("*.html"):
        texto = arq.read_text(encoding="utf-8")
        usadas.update(re.findall(r"(?:bg|text|border|ring|divide)-slate-\d+(?:\\?/\d+)?", texto))
    return usadas


def test_o_tema_claro_existe_e_tem_o_seletor_certo():
    assert CLARO, "o bloco do tema claro sumiu do style.css"
    assert 'html[data-tema="claro"]' in CLARO
    # color-scheme avisa o navegador para pintar scrollbar e campos no claro
    assert "color-scheme: light" in CLARO


def test_toda_cor_escura_usada_tem_par_no_tema_claro():
    """Sem isso, uma tela nova pinta texto cinza-claro sobre fundo branco."""
    faltando = []
    for classe in sorted(_classes_slate()):
        # no CSS a barra da opacidade aparece escapada (bg-slate-900\/60)
        procurado = classe.replace("/", r"\/")
        if procurado not in CLARO:
            faltando.append(classe)
    assert not faltando, (
        "estas classes aparecem nos templates mas nao tem regra no tema claro, "
        f"e vao sumir no fundo branco: {faltando}"
    )


def test_o_acento_nao_e_remapeado():
    """Verde e 'feito', ambar e 'atencao'. Trocar a cor troca o significado."""
    for cor in ("text-emerald-", "text-amber-", "text-sky-"):
        assert f"{cor}400 {{ color" not in CLARO, f"{cor} nao pode ser remapeado"


def test_a_pagina_carrega_o_tema_antes_de_pintar(cliente):
    """Aplicar o tema depois do body dá um flash escuro a cada navegação."""
    html = cliente.get("/cronograma").text
    pos_script = html.index("tutory-tema")
    pos_body = html.index("<body class=")
    assert pos_script < pos_body, "o tema tem que ser aplicado antes do <body>"
    assert 'id="icone-tema"' in html


def test_o_botao_de_tema_aparece_em_todas_as_telas(cliente):
    for rota in ("/", "/agenda", "/cronograma", "/cobertura", "/apostas", "/desempenho"):
        r = cliente.get(rota)
        assert r.status_code == 200, rota
        assert "alternarTema()" in r.text, f"{rota} ficou sem o alternador de tema"


# ------------------------------------------------------------ fonte e cores
def test_a_fonte_vai_junto_com_o_app_e_nao_depende_de_servidor_de_fora(cliente):
    """Fonte pedida a um servidor de terceiro e uma requisicao a mais a cada
    tela, falha em rede ruim e avisa esse servidor de cada acesso. O arquivo
    mora em app/static, que o Dockerfile ja copia."""
    pasta = Path(BASE_DIR) / "app" / "static" / "fonts"
    arquivo = pasta / "plus-jakarta-sans-latin.woff2"
    assert arquivo.read_bytes()[:4] == b"wOF2", "nao e um arquivo WOFF2"
    assert "SIL OPEN FONT LICENSE" in (pasta / "OFL.txt").read_text(encoding="utf-8"), (
        "a licenca da fonte exige que o texto dela acompanhe o arquivo"
    )
    assert 'url("/static/fonts/plus-jakarta-sans-latin.woff2")' in CSS

    resposta = cliente.get("/static/fonts/plus-jakarta-sans-latin.woff2")
    assert resposta.status_code == 200 and resposta.content[:4] == b"wOF2"

    html = cliente.get("/").text
    assert 'href="/static/fonts/plus-jakarta-sans-latin.woff2"' in html, "falta o preload"
    for servidor in ("fonts.googleapis.com", "fonts.gstatic.com"):
        assert servidor not in html and servidor not in CSS


def test_cor_propria_do_redesenho_tem_versao_clara():
    """As classes proprias (fora do Tailwind) nao entram no remapeamento
    automatico: cada uma precisa da sua regra no tema claro."""
    for classe in (".trilho", ".anel-dia", ".no-atual"):
        assert classe in CSS[:CSS.index("TEMA CLARO")], f"{classe} sumiu do tema escuro"
        assert f'html[data-tema="claro"] {classe}' in CLARO, f"{classe} sem versao clara"

