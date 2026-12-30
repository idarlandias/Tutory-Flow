"""Tutory-Flow — organizador pessoal de estudos para concursos.

Sobe o FastAPI, cria o banco, importa os editais de seeds/ na primeira execucao
e registra o lembrete diario de lei seca.
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import Depends, FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session

from app.config import BASE_DIR, settings
from app.database import SessionLocal, get_db, init_db
from app.routers import (
    apoio,
    apostas,
    cobertura,
    cronograma,
    desempenho,
    erros,
    estudo,
    exatas,
    lei_seca,
    mapa,
    materiais,
    metas,
    metodo,
    paginas,
    planos,
    registros,
    simulado,
    tarefas,
    trilha,
)
from app import fuso
from app.routers import entrar
from app.security import BasicAuthMiddleware, Google
from app.services import conteudo, licoes, pacotes
from app.services import simulado as provas
from app.services.seed import importar_pasta

log = logging.getLogger("tutory")
scheduler = BackgroundScheduler(timezone=settings.tz)


def _cobranca_diaria() -> None:
    """Dispara a cobranca do dia pelo agendador interno.

    Serve a instancia que fica acordada (local, ou Cloud Run com instancia
    viva na hora). Na nuvem com min-instances=0 quem garante o disparo e o
    Cloud Scheduler batendo em /tarefas/cobranca — os dois chamam o mesmo
    servico, e a trava de um envio por dia impede a mensagem dobrada.
    """
    from app.services.cobranca import enviar

    with SessionLocal() as db:
        resultado = enviar(db)
    if not resultado.get("enviado"):
        log.info("cobranca nao saiu: %s", resultado.get("motivo"))


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    with SessionLocal() as db:
        editais = importar_pasta(db, BASE_DIR / "seeds")
        log.info("Editais disponiveis: %s", [e.nome for e in editais])

    # Le o conteudo de estudo ja no boot: arquivo fora do formato derruba a
    # subida com a mensagem do erro, em vez de virar erro 500 na tela Hoje
    # depois que a versao nova ja esta no ar.
    log.info("Conteudo de estudo: %d assuntos", len(conteudo.todos()))
    log.info("Simulados completos: %d provas", len(provas.todos()))
    log.info("Licoes: %d", len(licoes.todas()))
    # Quiz que chegou pelo banco. Aqui a regra e a contraria: linha com defeito
    # fica de fora e o app sobe do mesmo jeito.
    with SessionLocal() as db:
        pacotes.esquecer()
        pacotes.sincronizar(db)

    hora, minuto = settings.cobranca_hora.split(":")
    scheduler.add_job(
        _cobranca_diaria,
        "cron",
        hour=int(hora),
        minute=int(minuto),
        id="cobranca_diaria",
        replace_existing=True,
    )
    scheduler.start()
    yield
    scheduler.shutdown(wait=False)


app = FastAPI(title="Tutory-Flow", lifespan=lifespan)

if settings.protegido:
    # so entra quando TUTORY_SENHA existe — em localhost o app segue aberto
    google = Google.de(
        settings.google_client_id, settings.google_client_secret,
        settings.google_emails, settings.sessao_segredo, settings.senha,
    )
    app.add_middleware(
        BasicAuthMiddleware, usuario=settings.usuario, senha=settings.senha, google=google
    )
    app.include_router(entrar.criar(settings.usuario, settings.senha, google))
    log.info("Autenticacao HTTP Basic ativa para o usuario '%s'", settings.usuario)
    if google:
        log.info("Entrada pelo Google ligada para %d conta(s)", len(google.emails))
elif settings.sem_senha and settings.senha:
    log.warning(
        "TUTORY_SEM_SENHA ligado: autenticacao desativada. "
        "So use assim em instancia presa em 127.0.0.1."
    )

class Estaticos(StaticFiles):
    """Arquivo estatico que o navegador confere a cada uso (304 se nao mudou).

    Sem Cache-Control o navegador inventa um prazo, de dias, e mistura folha de
    estilo velha com tela nova. As imagens dos cenarios sao a excecao: sao as
    pesadas, e a tela sempre as pede com a impressao do arquivo no endereco
    (`?v=`), entao podem ficar guardadas no celular.
    """

    async def get_response(self, path, scope):
        resposta = await super().get_response(path, scope)
        com_versao = b"v=" in scope.get("query_string", b"")
        fixa = com_versao and path.replace("\\", "/").startswith("cenas/")
        resposta.headers["Cache-Control"] = (
            "private, max-age=31536000, immutable" if fixa else "no-cache"
        )
        return resposta


app.mount("/static", Estaticos(directory=BASE_DIR / "app" / "static"), name="static")


ESTATICOS = BASE_DIR / "app" / "static"


@app.get("/health", include_in_schema=False)
def health() -> dict[str, str]:
    """Usado pelo tunel/monitoramento — fica fora da autenticacao."""
    return {"status": "ok", "fuso": fuso.atual()}


@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> FileResponse:
    """Navegadores pedem na raiz mesmo com <link rel="icon">."""
    return FileResponse(ESTATICOS / "favicon.ico")


@app.get("/sw.js", include_in_schema=False)
def serviceworker() -> FileResponse:
    """Servido da raiz de proposito: o escopo do service worker e o diretorio
    de onde ele vem, e precisamos do escopo "/" para o app instalar."""
    return FileResponse(ESTATICOS / "sw.js", media_type="application/javascript")


def _pacotes_em_dia(db: Session = Depends(get_db)) -> None:
    """Quiz gravado no banco aparece sem reiniciar (no maximo uma consulta
    leve a cada 10 segundos; ver services/pacotes.py)."""
    pacotes.sincronizar(db)


EM_DIA = [Depends(_pacotes_em_dia)]

app.include_router(paginas.router, dependencies=EM_DIA)
app.include_router(planos.router)
app.include_router(metas.router, dependencies=EM_DIA)
app.include_router(desempenho.router)
app.include_router(materiais.router)
app.include_router(registros.router)
app.include_router(apostas.router)
app.include_router(cronograma.router)
app.include_router(lei_seca.router)
app.include_router(cobertura.router)
app.include_router(erros.router, dependencies=EM_DIA)
app.include_router(tarefas.router)
app.include_router(trilha.router, dependencies=EM_DIA)
app.include_router(estudo.router, dependencies=EM_DIA)
app.include_router(simulado.router, dependencies=EM_DIA)
app.include_router(exatas.router)
app.include_router(mapa.router)
app.include_router(metodo.router, dependencies=EM_DIA)
app.include_router(apoio.router, dependencies=EM_DIA)
