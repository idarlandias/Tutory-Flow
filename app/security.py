"""Autenticacao HTTP Basic para quando o app fica exposto fora do PC.

Single-user por design: um usuario e uma senha vindos do .env. Se
`TUTORY_SENHA` estiver vazio (uso local em localhost), o middleware nem e
registrado e o app roda aberto como antes.
"""
from __future__ import annotations

import base64
import binascii
import secrets

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

# rotas que ficam abertas mesmo com senha ligada.
# /tarefas/ e chamada pelo Cloud Scheduler, que nao sabe fazer HTTP Basic;
# ela tem autenticacao propria por token no cabecalho X-Tutory-Cron.
LIVRES = ("/static/", "/health", "/favicon.ico", "/sw.js", "/tarefas/")


class BasicAuthMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, usuario: str, senha: str) -> None:
        super().__init__(app)
        self.usuario = usuario
        self.senha = senha

    def _confere(self, header: str | None) -> bool:
        if not header or not header.lower().startswith("basic "):
            return False
        try:
            cru = base64.b64decode(header[6:]).decode("utf-8")
            usuario, _, senha = cru.partition(":")
        except (binascii.Error, UnicodeDecodeError):
            return False

        # compare_digest nos dois campos: evita vazar tamanho por timing
        ok_usuario = secrets.compare_digest(usuario, self.usuario)
        ok_senha = secrets.compare_digest(senha, self.senha)
        return ok_usuario and ok_senha

    async def dispatch(self, request: Request, call_next):
        if request.url.path.startswith(LIVRES):
            return await call_next(request)

        if self._confere(request.headers.get("authorization")):
            return await call_next(request)

        return Response(
            status_code=401,
            content="Acesso restrito.",
            headers={"WWW-Authenticate": 'Basic realm="Tutory-Flow"'},
        )
