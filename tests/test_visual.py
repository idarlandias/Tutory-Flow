"""Base visual nova (visual.css, cena.js, quiz.js): contraste, movimento, cache
e o que acontece quando o JavaScript nao carrega."""
from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from app.config import BASE_DIR
from app.database import Base, engine
from app.main import app
from app.services import temas

ESTATICO = BASE_DIR / "app" / "static"
CSS = (ESTATICO / "visual.css").read_text(encoding="utf-8")


def _bloco(seletor: str) -> dict[str, str]:
    i = CSS.index(seletor + " {")
    return dict(re.findall(r"(--[\w-]+): (#[0-9a-f]{6})", CSS[i:CSS.index("}", i)]))


ESCURO = _bloco(":root")
CLARO = {**ESCURO, **_bloco('html[data-tema="claro"]')}


def _luz(hexa: str) -> float:
    canais = [int(hexa[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in canais]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contraste(a: str, b: str) -> float:
    la, lb = sorted((_luz(a), _luz(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


@pytest.mark.parametrize("cores", [ESCURO, CLARO], ids=["escuro", "claro"])
def test_todo_par_de_texto_e_fundo_passa_de_4_5(cores):
    pares = [
        ("--tinta", "--fundo"), ("--tinta2", "--fundo"), ("--tinta", "--caixa"), ("--tinta2", "--caixa"),
        ("--tinta", "--caixa2"), ("--tinta2", "--caixa2"), ("--botao-tinta", "--botao"),
        ("--certo", "--certo-leve"), ("--errado", "--errado-leve"), ("--tinta", "--certo-leve"),
        ("--tinta", "--errado-leve"), ("--certo", "--fundo"), ("--errado", "--fundo"), ("--aviso", "--fundo"),
        ("--certo", "--caixa2"), ("--errado", "--caixa2"), ("--aviso", "--caixa2"),
    ]
    for texto, fundo in pares:
        assert _contraste(cores[texto], cores[fundo]) >= 4.5, (texto, fundo)
    for campo in ("--certo-campo", "--errado-campo", "--petroleo"):
        assert _contraste("#ffffff", cores[campo]) >= 4.5, campo
    assert _contraste("#12303a", cores["--amarelo"]) >= 4.5


@pytest.mark.parametrize("tema", list(temas.TEMAS))
def test_titulo_legivel_no_campo_e_no_ceu_de_cada_tema(tema):
    for prefixo, base in (("", ESCURO), ('html[data-tema="claro"] ', CLARO)):
        cores = dict(base)
        if tema != "padrao":
            cores.update(_bloco(f'{prefixo}[data-tema-quiz="{tema}"]'))
        for fundo in ("--campo", "--ceu"):
            assert _contraste(cores["--campo-tinta"], cores[fundo]) >= 4.5, (tema, prefixo, fundo)


def test_movimento_so_para_quem_nao_pediu_menos():
    antes, depois = CSS.split("@media (prefers-reduced-motion: no-preference)")
    assert "animation:" not in antes and "transition:" not in antes and "@keyframes" in depois
    cena = (ESTATICO / "cena.js").read_text(encoding="utf-8")
    for freio in ("prefers-reduced-motion", "saveData", "deviceMemory", "visibilitychange", "webglcontextlost"):
        assert freio in cena, f"cena.js perdeu o freio: {freio}"


def test_nada_vem_de_servidor_de_fora():
    for nome in ("visual.css", "cena.js", "quiz.js"):
        texto = (ESTATICO / nome).read_text(encoding="utf-8")
        assert "http://" not in texto and "https://" not in texto and "//cdn" not in texto, nome
    assert (ESTATICO / "fonts" / "overpass-latin.woff2").read_bytes()[:4] == b"wOF2"
    assert "SIL Open Font License" in (ESTATICO / "fonts" / "OFL-overpass.txt").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def cliente():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with TestClient(app) as c:
        yield c


def test_cenario_fica_guardado_e_o_resto_e_conferido(cliente):
    html = cliente.get("/estudo/pacote-it5").text
    cenario = re.search(r"--noite: url\('(/static/cenas/[^']+)'\)", html).group(1)
    r = cliente.get(cenario)
    assert r.headers["content-type"] == "image/webp" and "immutable" in r.headers["cache-control"]
    # sem a versao no endereco, ou fora de /cenas, continua sendo conferido
    assert cliente.get(cenario.split("?")[0]).headers["cache-control"] == "no-cache"
    folha = re.search(r'href="(/static/visual\.css\?v=\w+)"', html).group(1)
    assert cliente.get(folha).headers["cache-control"] == "no-cache"


def test_quiz_inteiro_funciona_sem_javascript(cliente):
    """Cada alternativa e um botao de formulario e a proxima e um link."""
    destino = cliente.post("/estudo/pacote-it5/mini", follow_redirects=False).headers["location"]
    html = cliente.get(destino).text
    assert f'<form id="marcar" method="post" action="{destino}/responder"' in html
    assert len(re.findall(r'<button class="alt" form="marcar" name="posicao" value="\d"', html)) == 5
    html = cliente.post(f"{destino}/responder", data={"ordem": 1, "posicao": 0}).text
    assert f'href="{destino}?q=2"' in html
    # o mesmo elemento que o quiz.js troca existe nas duas respostas
    assert html.count('id="palco"') == 1


def test_telas_novas_tem_navegacao_e_tema(cliente):
    for rota in ("/estudo", "/estudo/pacote-it5", "/simulado"):
        html = cliente.get(rota).text
        i = html.index('class="barra-baixo')
        barra = html[i:html.index("</nav>", i)]
        assert barra.count('aria-current="page"') == 1 and 'href="/erros"' in barra, rota
        assert "alternarTema()" in html and html.index("tutory-tema") < html.index("<body")
        for destino in ("/agenda", "/cobertura", "/desempenho", "/apostas", "/cronograma", "/simulado",
                        "/simulados", "/materiais", "/lei-seca", "/mapa", "/plano/novo"):
            assert f'href="{destino}"' in html, (rota, destino)
