"""Entrada pela conta Google, ao lado da senha.

O que estes testes seguram:
- sem as variaveis do Google, nada muda: 401 com o pedido de senha de sempre;
- com elas, o navegador vai para /entrar, e so o e-mail autorizado entra;
- a senha continua valendo, no cabecalho e pelo botao da tela de entrada;
- cookie adulterado, vencido ou de outro segredo nao abre nada.
"""
from __future__ import annotations

import base64
import time

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import security
from app.routers import entrar

USUARIO = "idarlan"
SENHA = "segredo-de-teste"
DONO = "dono@example.com"
HTML = {"Accept": "text/html"}


def _basic(usuario: str = USUARIO, senha: str = SENHA) -> dict[str, str]:
    cru = base64.b64encode(f"{usuario}:{senha}".encode()).decode()
    return {"Authorization": f"Basic {cru}"}


def _app(google: security.Google | None) -> FastAPI:
    app = FastAPI()
    app.add_middleware(security.BasicAuthMiddleware, usuario=USUARIO, senha=SENHA, google=google)
    app.include_router(entrar.criar(USUARIO, SENHA, google))

    @app.get("/")
    def raiz():
        return {"ok": True}

    @app.get("/licoes")
    def licoes():
        return {"licoes": 43}

    @app.post("/gravar")
    def gravar():
        return {"gravou": True}

    return app


@pytest.fixture()
def google() -> security.Google:
    return security.Google(
        client_id="id-de-teste.apps.googleusercontent.com",
        client_secret="segredo-do-google",
        emails=(DONO,),
        segredo="segredo-da-sessao",
    )


@pytest.fixture()
def client(google):
    return TestClient(_app(google), follow_redirects=False)


@pytest.fixture()
def responde(monkeypatch):
    """Troca a conversa com o Google por uma resposta escolhida no teste."""
    def instalar(**dados):
        base = {"email": DONO, "email_verified": True}
        monkeypatch.setattr(entrar, "trocar_codigo", lambda *a, **k: {**base, **dados})
    return instalar


def _ida(client: TestClient, proximo: str = "/") -> str:
    r = client.get("/entrar/google", params={"proximo": proximo})
    assert r.status_code == 303
    destino = r.headers["location"]
    assert destino.startswith("https://accounts.google.com/o/oauth2/v2/auth?")
    return destino.split("state=")[1].split("&")[0]


# ---------------- sem Google configurado: tudo como antes ----------------

def test_sem_google_o_navegador_recebe_o_pedido_de_senha_de_sempre():
    c = TestClient(_app(None), follow_redirects=False)
    r = c.get("/", headers=HTML)
    assert r.status_code == 401
    assert r.headers["www-authenticate"].startswith("Basic")


def test_sem_google_a_tela_de_entrada_nao_oferece_google():
    c = TestClient(_app(None), follow_redirects=False)
    assert c.get("/entrar/google").status_code == 404
    assert "Google" not in c.get("/entrar").text


def test_google_so_liga_com_as_tres_variaveis():
    assert security.Google.de("", "s", "a@b.c", "x", SENHA) is None
    assert security.Google.de("i", "", "a@b.c", "x", SENHA) is None
    assert security.Google.de("i", "s", "  ", "x", SENHA) is None
    g = security.Google.de("i", "s", " A@B.c , outro@x.y ", "", SENHA)
    assert g is not None and g.emails == ("a@b.c", "outro@x.y")


# ---------------- com Google: o caminho feliz ----------------

def test_navegador_sem_credencial_vai_para_a_tela_de_entrada(client):
    r = client.get("/licoes", headers=HTML)
    assert r.status_code == 303
    assert r.headers["location"] == "/entrar?proximo=%2Flicoes"


def test_tela_de_entrada_abre_sem_senha_e_oferece_os_dois_caminhos(client):
    r = client.get("/entrar", params={"proximo": "/licoes"})
    assert r.status_code == 200
    assert "/entrar/google?proximo=%2Flicoes" in r.text
    assert "/entrar/senha?proximo=%2Flicoes" in r.text
    assert DONO not in r.text  # a tela publica nao revela quem pode entrar


def test_ida_ao_google_nao_leva_o_segredo_nem_o_email(client, google):
    r = client.get("/entrar/google")
    destino = r.headers["location"]
    assert "client_id=id-de-teste.apps.googleusercontent.com" in destino
    assert "redirect_uri=http%3A%2F%2Ftestserver%2Fentrar%2Fgoogle%2Fvolta" in destino
    assert google.client_secret not in destino
    assert DONO.split("@")[0] not in destino


def test_email_autorizado_entra_e_volta_para_onde_ia(client, responde):
    responde()
    estado = _ida(client, "/licoes")
    r = client.get("/entrar/google/volta", params={"code": "abc", "state": estado})
    assert r.status_code == 303
    assert r.headers["location"] == "/licoes"
    assert client.get("/licoes", headers=HTML).json() == {"licoes": 43}
    assert client.post("/gravar").json() == {"gravou": True}


def test_cookie_da_sessao_nao_fica_ao_alcance_de_script(client, responde):
    responde()
    estado = _ida(client)
    r = client.get("/entrar/google/volta", params={"code": "abc", "state": estado})
    cookie = [c for c in r.headers.get_list("set-cookie") if c.startswith(security.COOKIE + "=")][0].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie


def test_sair_fecha_a_sessao(client, responde):
    responde()
    estado = _ida(client)
    client.get("/entrar/google/volta", params={"code": "abc", "state": estado})
    assert client.get("/sair").status_code == 303
    assert client.get("/", headers=HTML).status_code == 303


# ---------------- com Google: quem nao pode entrar ----------------

def test_outro_email_nao_entra(client, responde):
    responde(email="intruso@example.com")
    estado = _ida(client)
    r = client.get("/entrar/google/volta", params={"code": "abc", "state": estado})
    assert r.status_code == 403
    assert client.get("/", headers=HTML).status_code == 303


def test_email_nao_verificado_nao_entra(client, responde):
    responde(email_verified=False)
    estado = _ida(client)
    assert client.get("/entrar/google/volta", params={"code": "abc", "state": estado}).status_code == 403


def test_email_autorizado_entra_mesmo_com_maiusculas(client, responde):
    responde(email=DONO.upper())
    estado = _ida(client)
    assert client.get("/entrar/google/volta", params={"code": "abc", "state": estado}).status_code == 303


def test_volta_sem_o_estado_da_ida_e_recusada(client, responde):
    responde()
    _ida(client)
    assert client.get("/entrar/google/volta", params={"code": "abc", "state": "inventado"}).status_code == 400
    limpo = TestClient(client.app, follow_redirects=False)
    assert limpo.get("/entrar/google/volta", params={"code": "abc", "state": "x"}).status_code == 400


def test_google_recusando_o_codigo_nao_abre_o_app(client, monkeypatch):
    def falha(*a, **k):
        raise entrar.GoogleRecusou("codigo vencido")
    monkeypatch.setattr(entrar, "trocar_codigo", falha)
    estado = _ida(client)
    r = client.get("/entrar/google/volta", params={"code": "abc", "state": estado})
    assert r.status_code == 403
    assert client.get("/", headers=HTML).status_code == 303


def test_desistir_na_tela_do_google_volta_para_a_entrada(client):
    estado = _ida(client)
    r = client.get("/entrar/google/volta", params={"error": "access_denied", "state": estado})
    assert r.status_code == 303 and r.headers["location"].startswith("/entrar")


@pytest.mark.parametrize("ruim", ["https://mal.example.com", "//mal.example.com", "\\\\mal", "javascript:alert(1)"])
def test_proximo_nunca_leva_para_fora_do_app(client, responde, ruim):
    responde()
    estado = _ida(client, ruim)
    r = client.get("/entrar/google/volta", params={"code": "abc", "state": estado})
    assert r.headers["location"] == "/"


# ---------------- cookie ----------------

def test_cookie_adulterado_vencido_ou_de_outro_segredo_nao_abre(client, google):
    bom = security.assinar_sessao(google.segredo, DONO, validade=60)
    assert security.ler_sessao(google.segredo, bom) == DONO
    assert security.ler_sessao(google.segredo, bom[:-2] + "xx") is None
    assert security.ler_sessao("outro-segredo", bom) is None
    assert security.ler_sessao(google.segredo, security.assinar_sessao(google.segredo, DONO, validade=-1)) is None
    assert security.ler_sessao(google.segredo, "lixo") is None
    assert security.ler_sessao(google.segredo, "") is None

    client.cookies.set(security.COOKIE, bom[:-2] + "xx")
    assert client.get("/", headers=HTML).status_code == 303


def test_sessao_de_quem_saiu_da_lista_deixa_de_valer(google):
    velho = security.assinar_sessao(google.segredo, "antigo@example.com", validade=60)
    c = TestClient(_app(google), follow_redirects=False)
    c.cookies.set(security.COOKIE, velho)
    assert c.get("/", headers=HTML).status_code == 303


def test_sessao_dura_trinta_dias(google):
    valor = security.assinar_sessao(google.segredo, DONO)
    vence = int(valor.split(".")[1])
    assert 29 * 86400 < vence - time.time() <= 30 * 86400


# ---------------- a senha continua valendo ----------------

def test_senha_no_cabecalho_continua_abrindo(client):
    assert client.get("/", headers=_basic()).json() == {"ok": True}
    assert client.get("/", headers={**HTML, **_basic()}).json() == {"ok": True}


def test_senha_errada_no_cabecalho_nao_abre(client):
    assert client.get("/", headers={**HTML, **_basic(senha="errada")}).status_code == 303
    assert client.get("/", headers=_basic(senha="errada")).status_code == 401


def test_entrar_com_senha_pede_a_senha_e_depois_abre_a_sessao(client):
    r = client.get("/entrar/senha", params={"proximo": "/licoes"})
    assert r.status_code == 401 and r.headers["www-authenticate"].startswith("Basic")
    r = client.get("/entrar/senha", params={"proximo": "/licoes"}, headers=_basic())
    assert r.status_code == 303 and r.headers["location"] == "/licoes"
    assert client.get("/licoes", headers=HTML).json() == {"licoes": 43}


def test_pedido_que_nao_e_pagina_recebe_401_e_nao_redirecionamento(client):
    assert client.get("/licoes").status_code == 401
    assert client.post("/gravar", headers=HTML).status_code == 401


def test_htmx_sem_sessao_e_mandado_para_a_entrada(client):
    r = client.get("/licoes", headers={"HX-Request": "true", **HTML})
    assert r.status_code == 401
    assert r.headers["hx-redirect"] == "/entrar"
    assert "www-authenticate" not in r.headers
