"""Tutory-Flow — organizador pessoal de estudos para concursos.

Sobe o FastAPI, cria o banco, importa os editais de seeds/ na primeira execucao
e registra o lembrete diario de lei seca.
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.config import BASE_DIR, settings
from app.database import SessionLocal, init_db
from app.routers import (
    apostas,
    cobertura,
    cronograma,
    desempenho,
    erros,
    materiais,
    metas,
    paginas,
    planos,
    registros,
)
from app.security import BasicAuthMiddleware
from app.services.seed import importar_pasta

log = logging.getLogger("tutory")
scheduler = BackgroundScheduler(timezone=settings.tz)


def _lembrete_lei_seca() -> None:
    """Marca no log a leitura pendente do dia (gancho para o bot do Telegram)."""
    from datetime import date

    from sqlalchemy import select

    from app.models import Meta, StatusMeta, TipoMeta

    with SessionLocal() as db:
        pendente = db.scalar(
            select(Meta).where(
                Meta.tipo == TipoMeta.LEI_SECA,
                Meta.data == date.today(),
                Meta.status == StatusMeta.PENDENTE,
            )
        )
        if pendente:
            log.info("Lei seca pendente hoje: %s", pendente.rotulo)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    with SessionLocal() as db:
        editais = importar_pasta(db, BASE_DIR / "seeds")
        log.info("Editais disponiveis: %s", [e.nome for e in editais])

    hora, minuto = settings.lei_seca_hora.split(":")
    scheduler.add_job(
        _lembrete_lei_seca,
        "cron",
        hour=int(hora),
        minute=int(minuto),
        id="lei_seca",
        replace_existing=True,
    )
    scheduler.start()
    yield
    scheduler.shutdown(wait=False)


app = FastAPI(title="Tutory-Flow", lifespan=lifespan)

if settings.protegido:
    # so entra quando TUTORY_SENHA existe — em localhost o app segue aberto
    app.add_middleware(
        BasicAuthMiddleware, usuario=settings.usuario, senha=settings.senha
    )
    log.info("Autenticacao HTTP Basic ativa para o usuario '%s'", settings.usuario)
elif settings.sem_senha and settings.senha:
    log.warning(
        "TUTORY_SEM_SENHA ligado: autenticacao desativada. "
        "So use assim em instancia presa em 127.0.0.1."
    )

app.mount("/static", StaticFiles(directory=BASE_DIR / "app" / "static"), name="static")


ESTATICOS = BASE_DIR / "app" / "static"


@app.get("/health", include_in_schema=False)
def health() -> dict[str, str]:
    """Usado pelo tunel/monitoramento — fica fora da autenticacao."""
    return {"status": "ok"}


@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> FileResponse:
    """Navegadores pedem na raiz mesmo com <link rel="icon">."""
    return FileResponse(ESTATICOS / "favicon.ico")


@app.get("/sw.js", include_in_schema=False)
def serviceworker() -> FileResponse:
    """Servido da raiz de proposito: o escopo do service worker e o diretorio
    de onde ele vem, e precisamos do escopo "/" para o app instalar."""
    return FileResponse(ESTATICOS / "sw.js", media_type="application/javascript")

app.include_router(paginas.router)
app.include_router(planos.router)
app.include_router(metas.router)
app.include_router(desempenho.router)
app.include_router(materiais.router)
app.include_router(registros.router)
app.include_router(apostas.router)
app.include_router(cronograma.router)
app.include_router(cobertura.router)
app.include_router(erros.router)
