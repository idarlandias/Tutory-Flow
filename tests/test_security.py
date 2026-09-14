"""Autenticacao HTTP Basic — a trava que permite expor o app pelo tunel."""
from __future__ import annotations

import base64

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.security import BasicAuthMiddleware

USUARIO = "idarlan"
SENHA = "segredo-de-teste"


def _cabecalho(usuario: str, senha: str) -> dict[str, str]:
    cru = base64.b64encode(f"{usuario}:{senha}".encode()).decode()
    return {"Authorization": f"Basic {cru}"}


@pytest.fixture()
def client():
    app = FastAPI()
    app.add_middleware(BasicAuthMiddleware, usuario=USUARIO, senha=SENHA)

    @app.get("/")
    def raiz():
        return {"ok": True}

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/static/app.js")
    def estatico():
        return {"arquivo": True}

    # icone e service worker precisam abrir sem senha: o navegador busca os
    # dois antes de ter credencial, e sem eles o app nao instala no celular
    @app.get("/favicon.ico")
    def favicon():
        return {"icone": True}

    @app.get("/sw.js")
    def sw():
        return {"worker": True}

    return TestClient(app)


def test_sem_credencial_devolve_401_com_desafio(client):
    resposta = client.get("/")
    assert resposta.status_code == 401
    assert resposta.headers["WWW-Authenticate"].startswith("Basic")


def test_credencial_correta_libera(client):
    resposta = client.get("/", headers=_cabecalho(USUARIO, SENHA))
    assert resposta.status_code == 200
    assert resposta.json() == {"ok": True}


@pytest.mark.parametrize(
    "usuario,senha",
    [
        (USUARIO, "senha-errada"),
        ("outro", SENHA),
        (USUARIO, ""),
        (USUARIO, SENHA + "x"),  # prefixo correto nao pode passar
    ],
)
def test_credencial_errada_bloqueia(client, usuario, senha):
    assert client.get("/", headers=_cabecalho(usuario, senha)).status_code == 401


def test_header_malformado_nao_quebra(client):
    assert client.get("/", headers={"Authorization": "Basic !!!nao-base64"}).status_code == 401
    assert client.get("/", headers={"Authorization": "Bearer token"}).status_code == 401


def test_health_e_static_ficam_livres(client):
    assert client.get("/health").status_code == 200
    assert client.get("/static/app.js").status_code == 200


def test_recursos_de_instalacao_ficam_livres(client):
    assert client.get("/favicon.ico").status_code == 200
    assert client.get("/sw.js").status_code == 200


def test_senha_vazia_nao_liga_o_middleware():
    """Uso local em localhost continua sem senha."""
    from app.config import Settings

    assert Settings(senha="").protegido is False
    assert Settings(senha="abc").protegido is True


def test_sem_senha_desliga_a_autenticacao():
    """Sinalizador da instancia local do atalho (presa em 127.0.0.1).

    Existe porque no Windows definir TUTORY_SENHA="" apaga a variavel e o app
    voltava a ler a senha do .env.
    """
    from app.config import Settings

    assert Settings(senha="abc", sem_senha=True).protegido is False
    assert Settings(senha="abc", sem_senha=False).protegido is True
    # sem senha nenhuma o sinalizador nao muda nada
    assert Settings(senha="", sem_senha=True).protegido is False
