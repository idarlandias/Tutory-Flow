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


def _luz(hexa: str) -> float:
    def canal(v: int) -> float:
        c = v / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (int(hexa[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * canal(r) + 0.7152 * canal(g) + 0.0722 * canal(b)


def _contraste(a: str, b: str) -> float:
    la, lb = sorted((_luz(a), _luz(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def _matiz(hexa: str) -> float:
    import colorsys

    r, g, b = (int(hexa[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return colorsys.rgb_to_hls(r, g, b)[0] * 360


def _cor_no_claro(classe: str) -> str | None:
    achado = re.search(re.escape(f".{classe}") + r"(?::hover)?[,\s][^{}]*\{ color: (#[0-9a-f]{6})", CLARO)
    return achado.group(1) if achado else None


def _classes_de_acento() -> set[str]:
    usadas: set[str] = set()
    for arq in TEMPLATES.rglob("*.html"):
        usadas.update(
            re.findall(
                r"(?<![\w:-])text-(?:sky|emerald|amber|rose|violet)-(?:200|300|400|500|600)(?:/\d+)?",
                arq.read_text(encoding="utf-8"),
            )
        )
    return usadas


def test_o_acento_escurece_no_claro_sem_trocar_de_cor():
    """Verde e 'feito', ambar e 'atencao': o matiz nao muda. Mas o tom 400,
    feito para fundo escuro, dava perto de 2:1 sobre branco. No claro cada
    acento desce para um tom que passa de 4.5:1 no cartao e no fundo."""
    matiz_da_familia = {"sky": 213, "emerald": 160, "amber": 30, "rose": 345, "violet": 262}
    classes = _classes_de_acento()
    assert classes
    for classe in sorted(classes):
        cor = _cor_no_claro(classe.replace("/", "\\/"))
        assert cor, f"{classe} ficou sem tom proprio no tema claro"
        for fundo in ("#ffffff", "#f1f5f9", "#f8fafc"):
            assert _contraste(cor, fundo) >= 4.5, f"{classe} ({cor}) sobre {fundo}"
        familia = classe.split("-")[1]
        distancia = abs(_matiz(cor) - matiz_da_familia[familia])
        assert min(distancia, 360 - distancia) <= 20, f"{classe} mudou de cor: {cor}"


def test_a_pagina_carrega_o_tema_antes_de_pintar(cliente):
    """Aplicar o tema depois do body dá um flash escuro a cada navegação."""
    html = cliente.get("/cronograma").text
    pos_script = html.index("tutory-tema")
    pos_body = html.index("<body")
    assert pos_script < pos_body, "o tema tem que ser aplicado antes do <body>"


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
    visual = (Path(BASE_DIR) / "app" / "static" / "visual.css").read_text(encoding="utf-8")
    arquivo = pasta / "overpass-latin.woff2"
    assert arquivo.read_bytes()[:4] == b"wOF2", "nao e um arquivo WOFF2"
    assert "SIL OPEN FONT LICENSE" in (pasta / "OFL.txt").read_text(encoding="utf-8"), (
        "a licenca da fonte exige que o texto dela acompanhe o arquivo"
    )
    assert 'url("/static/fonts/overpass-latin.woff2")' in visual

    resposta = cliente.get("/static/fonts/overpass-latin.woff2")
    assert resposta.status_code == 200 and resposta.content[:4] == b"wOF2"

    html = cliente.get("/cronograma").text
    assert 'href="/static/fonts/overpass-latin.woff2"' in html, "falta o preload"
    for servidor in ("fonts.googleapis.com", "fonts.gstatic.com"):
        assert servidor not in html and servidor not in visual


def test_cor_propria_do_redesenho_tem_versao_clara():
    """As classes proprias (fora do Tailwind) nao entram no remapeamento
    automatico: cada uma precisa da sua regra no tema claro."""
    for classe in (".trilho", ".anel-dia", ".no-atual"):
        assert classe in CSS[:CSS.index("TEMA CLARO")], f"{classe} sumiu do tema escuro"
        assert f'html[data-tema="claro"] {classe}' in CLARO, f"{classe} sem versao clara"



def test_texto_fraco_e_botao_cheio_tambem_passam_no_claro():
    """Medido no navegador em 16 telas: o cinza de legenda dava 4.3:1 no fundo
    da pagina e o botao azul herdava texto escuro. Aqui fica a conta."""
    for classe in ("text-slate-400", "text-slate-500", "text-slate-600"):
        cor = _cor_no_claro(classe)
        assert cor and _contraste(cor, "#f1f5f9") >= 4.5, f"{classe}: {cor}"
    cheios = {"bg-sky-600": "#2370cd", "bg-rose-600": "#e11d48"}
    for classe in ("bg-emerald-600", "bg-amber-600"):
        achado = re.search(re.escape(f".{classe}") + r" \{ background-color: (#[0-9a-f]{6})", CLARO)
        assert achado, f"{classe} sem tom proprio no claro"
        cheios[classe] = achado.group(1)
    for classe, fundo in cheios.items():
        assert f'html[data-tema="claro"] .{classe}' in CLARO
        assert _contraste("#ffffff", fundo) >= 4.5, f"texto branco em {classe} ({fundo})"
    assert "{ color: #ffffff !important; }" in CLARO


def test_legenda_do_tema_escuro_passa_de_4_5():
    """O cinza de legenda dava 3.6:1 sobre o cartao escuro. A regra fica fora
    do bloco do claro e so vale quando o tema nao e o claro."""
    escuro = CSS[:CSS.index("TEMA CLARO")]
    for classe in ("text-slate-500", "text-slate-600"):
        achado = re.search(
            r'html:not\(\[data-tema="claro"\]\) \.' + classe + r" \{ color: (#[0-9a-f]{6})", escuro
        )
        assert achado, f"{classe} sem tom proprio no escuro"
        for fundo in ("#0a0f1e", "#141b2d"):  # pagina e cartao (tailwind.config)
            assert _contraste(achado.group(1), fundo) >= 4.5, f"{classe} sobre {fundo}"
    assert _contraste("#ffffff", "#047857") >= 4.5 and _contraste("#ffffff", "#2370cd") >= 4.5


# ------------------------------------------------------------ mouse e cache
def test_mouse_em_cima_tambem_tem_par_no_claro():
    """hover:bg-slate-800 nao e pega pela regra de .bg-slate-800: no computador
    o item do menu "Mais" ficava com fundo escuro e texto escuro (2.2:1)."""
    usadas: set[str] = set()
    for arq in TEMPLATES.rglob("*.html"):
        usadas.update(
            re.findall(r"(?<![\w:-])hover:(?:bg|text)-slate-\d+(?:/\d+)?", arq.read_text(encoding="utf-8"))
        )
    assert usadas
    for classe in usadas:
        seletor = "." + classe.replace(":", "\\:").replace("/", "\\/") + ":hover"
        assert seletor in CLARO, f"{classe} sem par no tema claro"


def test_botao_cheio_continua_legivel_com_o_mouse_em_cima():
    for cor in ("sky", "emerald", "rose", "amber"):
        achado = re.search(rf"\.hover\\:bg-{cor}-500:hover \{{ background-color: (#[0-9a-f]{{6}})", CSS)
        assert achado and _contraste("#ffffff", achado.group(1)) >= 4.5, cor


def test_tela_nova_nunca_usa_estilo_antigo(cliente):
    """O navegador guardava o style.css velho: cartao "Faca agora" sem o fundo
    azul, letra branca sobre branco."""
    html = cliente.get("/").text
    enderecos = re.findall(r'(?:href|src)="(/static/[\w-]+\.(?:css|js)[^"]*)"', html)
    assert len(enderecos) >= 3
    for endereco in enderecos:
        assert re.search(r"\?v=[0-9a-f]{10}$", endereco), endereco
        r = cliente.get(endereco)
        assert r.status_code == 200 and r.headers["cache-control"] == "no-cache"
    # nao mudou: responde 304, sem baixar de novo
    etiqueta = cliente.get(enderecos[0]).headers["etag"]
    repetida = cliente.get(enderecos[0], headers={"If-None-Match": etiqueta})
    assert repetida.status_code == 304 and repetida.headers["cache-control"] == "no-cache"
