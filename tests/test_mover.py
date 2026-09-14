"""Arrastar e soltar na agenda: mover meta de dia e reordenar dentro do dia."""
from __future__ import annotations

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import Edital, Meta, StatusMeta, TipoMeta
from app.routers.deps import plano_ativo

INICIO = date.today()


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with TestClient(app) as c:
        with SessionLocal() as db:
            edital_id = db.query(Edital).order_by(Edital.id).first().id
        c.post(
            "/planos",
            data={
                "edital_id": edital_id,
                "nome": "Plano Arrastar",
                "data_inicio": INICIO.isoformat(),
                "minutos_seg": 120,
                "minutos_ter": 120,
                "minutos_qua": 120,
                "minutos_qui": 120,
                "minutos_sex": 120,
                "minutos_sab": 120,
                "minutos_dom": 120,
            },
            follow_redirects=False,
        )
        yield c


def _metas_do_dia(db, dia: date) -> list[Meta]:
    plano = plano_ativo(db)
    return (
        db.query(Meta)
        .filter(Meta.plano_id == plano.id, Meta.data == dia)
        .order_by(Meta.ordem, Meta.id)
        .all()
    )


def test_mover_meta_para_outro_dia(client):
    with SessionLocal() as db:
        meta = _metas_do_dia(db, INICIO)[0]
        meta_id = meta.id

    destino = INICIO + timedelta(days=2)
    resposta = client.post(
        f"/metas/{meta_id}/mover", data={"data": destino.isoformat(), "ordem": 0}
    )
    assert resposta.status_code == 200

    with SessionLocal() as db:
        assert db.get(Meta, meta_id).data == destino
        # o fragmento devolvido redesenha a semana do destino
        assert destino.strftime("%d/%m") in resposta.text


def test_meta_movida_entra_na_posicao_pedida(client):
    dia = INICIO + timedelta(days=3)
    with SessionLocal() as db:
        antes = _metas_do_dia(db, dia)
        assert len(antes) >= 2
        ultima_id = antes[-1].id

    client.post(f"/metas/{ultima_id}/mover", data={"data": dia.isoformat(), "ordem": 0})

    with SessionLocal() as db:
        depois = _metas_do_dia(db, dia)
        assert depois[0].id == ultima_id
        # ordens ficam sequenciais, sem buracos
        assert [m.ordem for m in depois] == list(range(len(depois)))


def test_dia_de_origem_fica_sem_buraco_na_ordem(client):
    origem = INICIO + timedelta(days=4)
    destino = INICIO + timedelta(days=5)

    with SessionLocal() as db:
        metas = _metas_do_dia(db, origem)
        assert len(metas) >= 2
        movida_id = metas[0].id

    client.post(f"/metas/{movida_id}/mover", data={"data": destino.isoformat(), "ordem": 0})

    with SessionLocal() as db:
        restantes = _metas_do_dia(db, origem)
        assert movida_id not in [m.id for m in restantes]
        assert [m.ordem for m in restantes] == list(range(len(restantes)))


def test_meta_concluida_nao_pode_ser_movida(client):
    with SessionLocal() as db:
        meta = (
            db.query(Meta)
            .filter(Meta.status == StatusMeta.PENDENTE, Meta.tipo != TipoMeta.LEI_SECA)
            .first()
        )
        meta.status = StatusMeta.CONCLUIDA
        db.commit()
        meta_id, data_original = meta.id, meta.data

    resposta = client.post(
        f"/metas/{meta_id}/mover",
        data={"data": (INICIO + timedelta(days=6)).isoformat(), "ordem": 0},
    )
    assert resposta.status_code == 400

    with SessionLocal() as db:
        assert db.get(Meta, meta_id).data == data_original


def test_data_invalida_e_recusada(client):
    with SessionLocal() as db:
        meta_id = _metas_do_dia(db, INICIO + timedelta(days=1))[0].id

    assert client.post(f"/metas/{meta_id}/mover", data={"data": "ontem", "ordem": 0}).status_code == 400


def test_meta_inexistente_devolve_404(client):
    resposta = client.post(
        "/metas/999999/mover", data={"data": INICIO.isoformat(), "ordem": 0}
    )
    assert resposta.status_code == 404


def test_agenda_marca_os_blocos_como_arrastaveis(client):
    pagina = client.get("/agenda")
    assert pagina.status_code == 200
    assert 'class="coluna-dia' in pagina.text
    assert "bloco-meta" in pagina.text
    assert "data-meta-id=" in pagina.text
    assert 'data-dia=' in pagina.text
