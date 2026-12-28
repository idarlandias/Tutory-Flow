"""A porta do app: tela de entrada, ida e volta do Google, senha e saida.

Fluxo do Google (OAuth 2.0, codigo de autorizacao):
  /entrar/google        sorteia um `state`, guarda num cookie assinado e manda
                        o navegador para a tela de contas do Google
  /entrar/google/volta  confere o `state`, troca o codigo pelo e-mail direto
                        com o Google (servidor a servidor, com o segredo) e so
                        abre a sessao se o e-mail estiver na lista

A tela nao usa a base do app nem o banco: e a unica pagina que abre sem
credencial, entao depende do minimo.
"""
from __future__ import annotations

import base64
import binascii
import html
import json
import logging
import secrets
import time
from urllib.parse import quote, urlencode

import httpx
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from app import security

log = logging.getLogger(__name__)

AUTORIZAR = "https://accounts.google.com/o/oauth2/v2/auth"
TROCAR = "https://oauth2.googleapis.com/token"
EMISSORES = ("https://accounts.google.com", "accounts.google.com")
IDA = "tutory_ida"  # cookie curto que amarra a ida a volta
DEZ_MINUTOS = 600


class GoogleRecusou(Exception):
    """O Google nao confirmou quem e: codigo invalido, resposta estranha, rede."""


def seguro(proximo: str | None) -> str:
    """So aceita caminho de dentro do app; qualquer outra coisa vira a tela inicial."""
    p = proximo or "/"
    if not p.startswith("/") or p.startswith("//") or "\\" in p or p.startswith("/entrar"):
        return "/"
    return p


def trocar_codigo(google: security.Google, codigo: str, volta: str) -> dict:
    """Troca o codigo pelos dados da conta. Levanta GoogleRecusou se nao der."""
    try:
        r = httpx.post(
            TROCAR,
            data={
                "code": codigo,
                "client_id": google.client_id,
                "client_secret": google.client_secret,
                "redirect_uri": volta,
                "grant_type": "authorization_code",
            },
            timeout=10,
        )
    except httpx.HTTPError as e:
        raise GoogleRecusou(f"sem resposta do Google: {type(e).__name__}") from e
    if r.status_code != 200:
        raise GoogleRecusou(f"o Google respondeu {r.status_code}")
    try:
        # o id_token veio agora, direto do Google, por HTTPS e em troca do
        # nosso segredo: por isso basta ler o conteudo, sem conferir a
        # assinatura. Emissor, destinatario e validade sao conferidos abaixo.
        meio = r.json()["id_token"].split(".")[1]
        dados = json.loads(base64.urlsafe_b64decode(meio + "=" * (-len(meio) % 4)))
    except (KeyError, IndexError, ValueError, binascii.Error) as e:
        raise GoogleRecusou("resposta do Google sem identidade legivel") from e
    if dados.get("aud") != google.client_id or dados.get("iss") not in EMISSORES:
        raise GoogleRecusou("identidade emitida para outro aplicativo")
    if int(dados.get("exp", 0)) < time.time():
        raise GoogleRecusou("identidade vencida")
    return dados


def _pagina(titulo: str, corpo: str, status: int = 200) -> HTMLResponse:
    return HTMLResponse(status_code=status, content=f"""<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="robots" content="noindex">
<title>{html.escape(titulo)} · Tutory-Flow</title>
<link rel="icon" href="/static/favicon.ico" sizes="any">
<script>try {{ if (localStorage.getItem('tutory-tema') === 'claro') document.documentElement.setAttribute('data-tema', 'claro'); }} catch (e) {{}}</script>
<style>
:root {{ --fundo: #0a0f1e; --cartao: #131b30; --texto: #f1f5f9; --fraco: #a5b1c7; --linha: #2a3653; --sol: #ffc83d; --tinta: #1a1300; }}
[data-tema="claro"] {{ --fundo: #f3f5fa; --cartao: #ffffff; --texto: #101828; --fraco: #475467; --linha: #d0d5dd; }}
* {{ box-sizing: border-box; }}
body {{ margin: 0; min-height: 100vh; min-height: 100dvh; display: grid; place-items: center; padding: 24px 16px;
  background: var(--fundo); color: var(--texto); font: 17px/1.45 Overpass, system-ui, -apple-system, "Segoe UI", sans-serif; }}
main {{ width: 100%; max-width: 380px; background: var(--cartao); border: 2px solid var(--linha); border-radius: 22px; padding: 28px 22px; }}
h1 {{ margin: 0 0 6px; font-size: 26px; line-height: 1.15; }}
p {{ margin: 0 0 20px; color: var(--fraco); }}
a.botao {{ display: flex; align-items: center; justify-content: center; gap: 10px; min-height: 52px; padding: 12px 16px; margin-top: 12px;
  border-radius: 16px; border: 2px solid var(--linha); color: var(--texto); font-weight: 700; text-decoration: none; text-align: center; }}
a.botao.principal {{ background: var(--sol); border-color: var(--sol); color: var(--tinta); }}
a.botao:focus-visible {{ outline: 3px solid var(--sol); outline-offset: 3px; }}
.aviso {{ margin: 0 0 16px; padding: 10px 14px; border-radius: 12px; border: 2px solid var(--linha); color: var(--texto); }}
svg {{ flex: none; }}
</style>
</head>
<body><main>{corpo}</main></body>
</html>""")


_G = (
    '<svg width="22" height="22" viewBox="0 0 22 22" aria-hidden="true">'
    '<circle cx="11" cy="11" r="11" fill="#fff"/>'
    '<text x="11" y="16" text-anchor="middle" font-family="Arial, sans-serif" font-size="14" font-weight="700" fill="#1a73e8">G</text>'
    "</svg>"
)


def criar(usuario: str, senha: str, google: security.Google | None) -> APIRouter:
    router = APIRouter()

    def _volta(request: Request) -> str:
        esquema = "https" if security.https(request) else "http"
        return f"{esquema}://{request.headers.get('host', request.url.netloc)}/entrar/google/volta"

    def _abrir(resposta: Response, request: Request, quem: str) -> Response:
        if google is not None:
            resposta.set_cookie(
                security.COOKIE, security.assinar_sessao(google.segredo, quem),
                max_age=security.TRINTA_DIAS, httponly=True, samesite="lax",
                secure=security.https(request), path="/",
            )
        return resposta

    @router.get("/entrar", response_class=HTMLResponse)
    def entrar(request: Request, proximo: str = "/", aviso: str = ""):
        destino = seguro(proximo)
        if google is not None:
            quem = security.ler_sessao(google.segredo, request.cookies.get(security.COOKIE))
            if quem == usuario.lower() or google.autoriza(quem):
                return RedirectResponse(destino, status_code=303)
        q = quote(destino, safe="")
        corpo = "<h1>Tutory-Flow</h1><p>Este app é pessoal. Entre para continuar.</p>"
        if aviso:
            corpo += '<div class="aviso" role="status">A entrada não foi concluída. Tente de novo.</div>'
        if google is not None:
            corpo += f'<a class="botao principal" href="/entrar/google?proximo={q}">{_G} Entrar com Google</a>'
            corpo += f'<a class="botao" href="/entrar/senha?proximo={q}">Entrar com senha</a>'
        else:
            corpo += f'<a class="botao principal" href="/entrar/senha?proximo={q}">Entrar com senha</a>'
        return _pagina("Entrar", corpo)

    @router.get("/entrar/senha")
    def entrar_senha(request: Request, proximo: str = "/"):
        if not security.confere_basic(request.headers.get("authorization"), usuario, senha):
            return security.pedir_senha()
        return _abrir(RedirectResponse(seguro(proximo), status_code=303), request, usuario)

    @router.get("/sair")
    def sair():
        resposta = RedirectResponse("/entrar", status_code=303)
        resposta.delete_cookie(security.COOKIE, path="/")
        return resposta

    if google is None:
        return router

    @router.get("/entrar/google")
    def ida(request: Request, proximo: str = "/"):
        estado = secrets.token_urlsafe(24)
        resposta = RedirectResponse(
            f"{AUTORIZAR}?" + urlencode({
                "client_id": google.client_id,
                "redirect_uri": _volta(request),
                "response_type": "code",
                "scope": "openid email",
                "state": estado,
                "prompt": "select_account",
            }),
            status_code=303,
        )
        resposta.set_cookie(
            IDA, security.assinar(google.segredo, f"{estado}\n{seguro(proximo)}", DEZ_MINUTOS),
            max_age=DEZ_MINUTOS, httponly=True, samesite="lax",
            secure=security.https(request), path="/entrar",
        )
        return resposta

    @router.get("/entrar/google/volta")
    def volta(request: Request, code: str = "", state: str = "", error: str = ""):
        guardado = security.ler(google.segredo, request.cookies.get(IDA))
        estado, _, proximo = (guardado or "").partition("\n")
        if not guardado or not state or not secrets.compare_digest(estado, state):
            return _pagina(
                "Entrada interrompida",
                "<h1>Entrada interrompida</h1><p>O pedido não veio desta tela, ou passou de dez minutos.</p>"
                '<a class="botao principal" href="/entrar">Tentar de novo</a>',
                status=400,
            )
        if error or not code:
            resposta: Response = RedirectResponse("/entrar?aviso=1", status_code=303)
            resposta.delete_cookie(IDA, path="/entrar")
            return resposta

        try:
            dados = trocar_codigo(google, code, _volta(request))
            email = str(dados.get("email", ""))
            if dados.get("email_verified") is not True or not google.autoriza(email):
                raise GoogleRecusou("conta fora da lista")
        except GoogleRecusou as e:
            log.warning("Entrada pelo Google recusada: %s", e)  # sem o e-mail: registro nao guarda quem tentou
            resposta = _pagina(
                "Sem acesso",
                "<h1>Sem acesso</h1><p>Esta conta Google não tem acesso a este app.</p>"
                '<a class="botao principal" href="/entrar">Voltar</a>',
                status=403,
            )
            resposta.delete_cookie(IDA, path="/entrar")
            return resposta

        resposta = _abrir(RedirectResponse(seguro(proximo), status_code=303), request, email)
        resposta.delete_cookie(IDA, path="/entrar")
        return resposta

    return router
