"""Cobranca diaria no Telegram.

Nenhum teste aqui toca a rede: `_postar_telegram` e substituido por um
gravador. O que se verifica e o texto, a trava de um envio por dia, e o
fechamento do endpoint que o Cloud Scheduler usa.
"""
from __future__ import annotations

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import settings
from app.models import CobrancaEnviada, Meta, StatusMeta, TipoMeta
from app.services import cobranca as servico
from app.services.planner import gerar_plano

HOJE = date(2026, 1, 12)  # segunda


@pytest.fixture()
def enviadas(monkeypatch):
    """Intercepta o POST do Telegram e devolve a lista de textos enviados."""
    caixa: list[str] = []
    monkeypatch.setattr(servico, "_postar_telegram", lambda texto: caixa.append(texto))
    monkeypatch.setattr(settings, "telegram_token", "token-de-teste")
    monkeypatch.setattr(settings, "telegram_chat_id", "123")
    return caixa


def _materializar(db, plano):
    metas, _ = gerar_plano(plano)
    for meta in metas:
        meta.plano_id = plano.id
        db.add(meta)
    plano.ativo = True
    db.commit()
    return metas


def test_mensagem_traz_hoje_e_o_atraso(db, plano, enviadas):
    _materializar(db, plano)

    cobranca = servico.montar(db, HOJE)

    assert cobranca is not None
    assert "Tutory — segunda, 12/01" in cobranca.mensagem
    assert "Hoje:" in cobranca.mensagem
    assert cobranca.atrasadas > 0, "o plano comeca em 05/01, tem que haver atraso"
    assert f"Atrasadas: {cobranca.atrasadas}" in cobranca.mensagem
    assert "Replanejar" in cobranca.mensagem


def test_mensagem_conta_os_dias_para_a_prova(db, plano, enviadas):
    _materializar(db, plano)
    faltam = (plano.edital.data_prova - HOJE).days

    cobranca = servico.montar(db, HOJE)

    assert f"Faltam {faltam} dias para a prova" in cobranca.mensagem


def test_lei_seca_atrasada_nao_entra_na_conta_de_atraso(db, plano, enviadas):
    """Lei seca e lembrete diario, nao divida — contar como atraso seria mentir."""
    _materializar(db, plano)
    db.add(
        Meta(
            plano_id=plano.id,
            data=HOJE - timedelta(days=5),
            tipo=TipoMeta.LEI_SECA,
            titulo="Lei seca velha",
            minutos=15,
            status=StatusMeta.PENDENTE,
        )
    )
    db.commit()

    antes = servico.montar(db, HOJE).atrasadas
    reais = db.scalars(
        select(Meta).where(
            Meta.plano_id == plano.id,
            Meta.status == StatusMeta.PENDENTE,
            Meta.data < HOJE,
            Meta.tipo != TipoMeta.LEI_SECA,
        )
    ).all()
    assert antes == len(reais)


def test_envia_uma_vez_por_dia(db, plano, enviadas):
    _materializar(db, plano)

    primeiro = servico.enviar(db, HOJE)
    segundo = servico.enviar(db, HOJE)

    assert primeiro["enviado"] is True
    assert segundo["enviado"] is False
    assert segundo["motivo"] == "ja enviada hoje"
    assert len(enviadas) == 1
    assert db.get(CobrancaEnviada, HOJE) is not None


def test_forcar_reenvia_sem_quebrar_a_trava(db, plano, enviadas):
    _materializar(db, plano)
    servico.enviar(db, HOJE)

    forcado = servico.enviar(db, HOJE, forcar=True)

    assert forcado["enviado"] is True
    assert len(enviadas) == 2
    # a trava do dia continua uma linha so
    assert len(db.scalars(select(CobrancaEnviada)).all()) == 1


def test_falha_de_rede_nao_marca_o_dia_como_cobrado(db, plano, monkeypatch):
    """Se o envio falhou, a proxima tentativa tem que tentar de novo."""
    _materializar(db, plano)
    monkeypatch.setattr(settings, "telegram_token", "token-de-teste")
    monkeypatch.setattr(settings, "telegram_chat_id", "123")

    def explode(texto):
        raise OSError("sem rede")

    monkeypatch.setattr(servico, "_postar_telegram", explode)

    resultado = servico.enviar(db, HOJE)

    assert resultado["enviado"] is False
    assert "falha no envio" in resultado["motivo"]
    assert db.get(CobrancaEnviada, HOJE) is None, "dia nao pode ficar marcado"


def test_sem_telegram_configurado_nao_envia(db, plano, monkeypatch):
    _materializar(db, plano)
    monkeypatch.setattr(settings, "telegram_token", "")
    monkeypatch.setattr(settings, "telegram_chat_id", "")

    resultado = servico.enviar(db, HOJE)

    assert resultado["enviado"] is False
    assert resultado["motivo"] == "telegram nao configurado"


def test_sem_plano_ativo_nao_ha_o_que_cobrar(db, enviadas):
    assert servico.montar(db, HOJE) is None
    assert servico.enviar(db, HOJE)["enviado"] is False


# --------------------------------------------------------------- endpoint
def _cliente():
    from app.main import app

    return TestClient(app)


def test_endpoint_sem_token_configurado_responde_404(monkeypatch):
    """Melhor nao existir do que existir aberto."""
    monkeypatch.setattr(settings, "cron_token", "")

    resposta = _cliente().post("/tarefas/cobranca")

    assert resposta.status_code == 404


def test_endpoint_recusa_token_errado(monkeypatch):
    monkeypatch.setattr(settings, "cron_token", "segredo-certo")

    resposta = _cliente().post(
        "/tarefas/cobranca", headers={"X-Tutory-Cron": "segredo-errado"}
    )

    assert resposta.status_code == 403


def test_endpoint_aceita_o_token_certo(monkeypatch):
    monkeypatch.setattr(settings, "cron_token", "segredo-certo")
    monkeypatch.setattr(settings, "telegram_token", "")

    resposta = _cliente().post(
        "/tarefas/cobranca", headers={"X-Tutory-Cron": "segredo-certo"}
    )

    assert resposta.status_code == 200
    # sem Telegram configurado ele responde o motivo, nao estoura
    assert resposta.json()["enviado"] is False


def test_endpoint_fica_fora_do_http_basic():
    """O Cloud Scheduler nao sabe fazer Basic: a rota tem que estar liberada."""
    from app.security import LIVRES

    assert "/tarefas/".startswith(tuple(p for p in LIVRES if p == "/tarefas/"))
    assert "/tarefas/" in LIVRES
