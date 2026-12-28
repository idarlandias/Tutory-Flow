"""Autenticacao para quando o app fica exposto fora do PC.

Single-user por design: um usuario e uma senha vindos do .env (HTTP Basic). Se
`TUTORY_SENHA` estiver vazio (uso local em localhost), o middleware nem e
registrado e o app roda aberto como antes.

Entrada pelo Google, opcional: com `TUTORY_GOOGLE_CLIENT_ID`,
`TUTORY_GOOGLE_CLIENT_SECRET` e `TUTORY_GOOGLE_EMAILS` preenchidas, o navegador
sem credencial vai para /entrar, e quem entra (pelo Google ou pela senha) leva
um cookie de sessao assinado. Sem as tres, nada muda: so a senha, como antes.
O fluxo em si esta em app/routers/entrar.py.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import secrets
import time
from dataclasses import dataclass
from urllib.parse import quote

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import RedirectResponse, Response

# rotas que ficam abertas mesmo com senha ligada.
# /tarefas/ e chamada pelo Cloud Scheduler, que nao sabe fazer HTTP Basic;
# ela tem autenticacao propria por token no cabecalho X-Tutory-Cron.
# /entrar e /sair sao a porta: tem de abrir para quem ainda nao entrou.
LIVRES = ("/static/", "/health", "/favicon.ico", "/sw.js", "/tarefas/", "/entrar", "/sair")

COOKIE = "tutory_sessao"
TRINTA_DIAS = 30 * 86400


@dataclass(frozen=True)
class Google:
    client_id: str
    client_secret: str
    emails: tuple[str, ...]
    segredo: str  # assina o cookie de sessao

    @classmethod
    def de(cls, client_id: str, client_secret: str, emails: str, segredo: str, senha: str) -> "Google | None":
        """Monta a configuracao, ou None se faltar qualquer uma das tres variaveis."""
        lista = tuple(e.strip().lower() for e in emails.split(",") if e.strip())
        if not (client_id.strip() and client_secret.strip() and lista):
            return None
        # sem segredo proprio, deriva dos dois que ja existem: trocar a senha
        # ou o segredo do Google derruba as sessoes abertas, que e o esperado
        chave = segredo.strip() or hashlib.sha256(
            f"tutory-sessao|{client_secret}|{senha}".encode()
        ).hexdigest()
        return cls(client_id.strip(), client_secret.strip(), lista, chave)

    def autoriza(self, email: str | None) -> bool:
        return bool(email) and email.strip().lower() in self.emails


def _b64(texto: str) -> str:
    return base64.urlsafe_b64encode(texto.encode()).decode().rstrip("=")


def _de_b64(texto: str) -> str:
    return base64.urlsafe_b64decode(texto + "=" * (-len(texto) % 4)).decode()


def assinar(segredo: str, texto: str, validade: int) -> str:
    """`texto` + vencimento + assinatura HMAC. Nao esconde o texto: so impede forjar."""
    corpo = f"{_b64(texto)}.{int(time.time()) + validade}"
    marca = hmac.new(segredo.encode(), corpo.encode(), hashlib.sha256).hexdigest()
    return f"{corpo}.{marca}"


def ler(segredo: str, valor: str | None) -> str | None:
    """O texto assinado, ou None se o valor for forjado, vencido ou ilegivel."""
    if not valor or valor.count(".") != 2:
        return None
    corpo, _, marca = valor.rpartition(".")
    certa = hmac.new(segredo.encode(), corpo.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(marca, certa):
        return None
    cru, _, vence = corpo.partition(".")
    try:
        if int(vence) < time.time():
            return None
        return _de_b64(cru)
    except (ValueError, binascii.Error, UnicodeDecodeError):
        return None


def assinar_sessao(segredo: str, quem: str, validade: int = TRINTA_DIAS) -> str:
    return assinar(segredo, quem.strip().lower(), validade)


def ler_sessao(segredo: str, valor: str | None) -> str | None:
    return ler(segredo, valor)


def confere_basic(header: str | None, usuario: str, senha: str) -> bool:
    if not header or not header.lower().startswith("basic "):
        return False
    try:
        cru = base64.b64decode(header[6:]).decode("utf-8")
        dado_usuario, _, dada_senha = cru.partition(":")
    except (binascii.Error, UnicodeDecodeError):
        return False

    # compare_digest nos dois campos: evita vazar tamanho por timing
    ok_usuario = secrets.compare_digest(dado_usuario, usuario)
    ok_senha = secrets.compare_digest(dada_senha, senha)
    return ok_usuario and ok_senha


def pedir_senha() -> Response:
    return Response(
        status_code=401,
        content="Acesso restrito.",
        headers={"WWW-Authenticate": 'Basic realm="Tutory-Flow"'},
    )


def https(request: Request) -> bool:
    # no Cloud Run o app recebe http do proxy; o esquema real vem no cabecalho
    return request.headers.get("x-forwarded-proto", request.url.scheme).split(",")[0].strip() == "https"


class BasicAuthMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, usuario: str, senha: str, google: Google | None = None) -> None:
        super().__init__(app)
        self.usuario = usuario
        self.senha = senha
        self.google = google

    def _confere(self, header: str | None) -> bool:
        return confere_basic(header, self.usuario, self.senha)

    def _sessao(self, request: Request) -> bool:
        if self.google is None:
            return False
        quem = ler_sessao(self.google.segredo, request.cookies.get(COOKIE))
        # a senha entra como o usuario do app; o Google, como um e-mail da lista.
        # Tirar um e-mail da lista derruba a sessao dele na hora.
        return quem == self.usuario.lower() or self.google.autoriza(quem)

    async def dispatch(self, request: Request, call_next):
        if request.url.path.startswith(LIVRES):
            return await call_next(request)

        if self._confere(request.headers.get("authorization")) or self._sessao(request):
            return await call_next(request)

        if self.google is None:
            return pedir_senha()

        if request.headers.get("hx-request"):
            # pedaco de tela pedido pelo HTMX com a sessao vencida: sem isto o
            # navegador abriria a caixa de senha no meio da tela
            return Response(status_code=401, content="Sessão encerrada.", headers={"HX-Redirect": "/entrar"})

        pagina = request.method == "GET" and "text/html" in request.headers.get("accept", "")
        if pagina:
            caminho = request.url.path + (f"?{request.url.query}" if request.url.query else "")
            return RedirectResponse(f"/entrar?proximo={quote(caminho, safe='')}", status_code=303)

        return pedir_senha()
