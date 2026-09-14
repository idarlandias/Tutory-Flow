"""Tela de planos: listar, ativar e excluir sem perder o plano ativo."""
from __future__ import annotations

from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import Edital, Meta, Plano


@pytest.fixture(scope="module")
def client():
    # recria as tabelas em vez de apagar o arquivo: no Windows o .db fica
    # travado enquanto outro modulo de teste ainda tem conexao aberta
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with TestClient(app) as c:
        yield c


def _cria_plano(client, nome: str) -> int:
    with SessionLocal() as db:
        edital_id = db.query(Edital).order_by(Edital.id).first().id

    client.post(
        "/planos",
        data={
            "edital_id": edital_id,
            "nome": nome,
            "data_inicio": date.today().isoformat(),
            "minutos_seg": 60,
            "minutos_ter": 60,
            "minutos_qua": 60,
            "minutos_qui": 60,
            "minutos_sex": 60,
            "minutos_sab": 60,
            "minutos_dom": 0,
        },
        follow_redirects=False,
    )
    with SessionLocal() as db:
        return db.query(Plano).filter(Plano.nome == nome).one().id


def test_pagina_lista_os_planos_criados(client):
    _cria_plano(client, "Plano Um")
    _cria_plano(client, "Plano Dois")

    pagina = client.get("/plano/novo")
    assert pagina.status_code == 200
    assert "Seus planos" in pagina.text
    assert "Plano Um" in pagina.text
    assert "Plano Dois" in pagina.text


def test_criar_novo_arquiva_o_anterior_sem_apagar_metas(client):
    primeiro = _cria_plano(client, "Plano Antigo")
    _cria_plano(client, "Plano Novo")

    with SessionLocal() as db:
        antigo = db.get(Plano, primeiro)
        assert antigo.ativo is False
        assert db.query(Meta).filter(Meta.plano_id == primeiro).count() > 0


def test_ativar_plano_arquivado_troca_o_ativo(client):
    antigo = _cria_plano(client, "Plano Para Retomar")
    _cria_plano(client, "Plano Atual")

    resposta = client.post(f"/planos/{antigo}/ativar", follow_redirects=False)
    assert resposta.status_code == 303

    with SessionLocal() as db:
        assert db.get(Plano, antigo).ativo is True
        assert db.query(Plano).filter(Plano.ativo.is_(True)).count() == 1


def test_excluir_plano_arquivado_leva_as_metas_junto(client):
    descartavel = _cria_plano(client, "Plano Descartavel")
    _cria_plano(client, "Plano Que Fica")

    resposta = client.post(f"/planos/{descartavel}/excluir", follow_redirects=False)
    assert resposta.status_code == 303

    with SessionLocal() as db:
        assert db.get(Plano, descartavel) is None
        assert db.query(Meta).filter(Meta.plano_id == descartavel).count() == 0


def test_nao_deixa_excluir_o_plano_ativo(client):
    ativo = _cria_plano(client, "Plano Protegido")

    resposta = client.post(f"/planos/{ativo}/excluir", follow_redirects=False)
    assert resposta.status_code == 400

    with SessionLocal() as db:
        assert db.get(Plano, ativo) is not None
