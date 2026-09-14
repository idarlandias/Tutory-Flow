"""Simulados e listas avulsas — desempenho que acontece fora do plano."""
from __future__ import annotations

from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import Disciplina, Edital, Registro, TipoRegistro
from app.routers.deps import plano_ativo
from app.services import stats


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
                "nome": "Plano Simulados",
                "data_inicio": date.today().isoformat(),
                "minutos_seg": 120, "minutos_ter": 120, "minutos_qua": 120,
                "minutos_qui": 120, "minutos_sex": 120, "minutos_sab": 120,
                "minutos_dom": 0,
            },
            follow_redirects=False,
        )
        yield c


def _disciplinas() -> list[Disciplina]:
    with SessionLocal() as db:
        plano = plano_ativo(db)
        return (
            db.query(Disciplina)
            .filter(Disciplina.edital_id == plano.edital_id)
            .order_by(Disciplina.ordem)
            .all()
        )


def _limpa_registros() -> None:
    with SessionLocal() as db:
        for r in db.query(Registro).all():
            db.delete(r)
        db.commit()


def test_pagina_abre_com_os_dois_formularios(client):
    pagina = client.get("/simulados")
    assert pagina.status_code == 200
    assert "Lista avulsa" in pagina.text
    assert "Simulado completo" in pagina.text


def test_lista_avulsa_entra_na_taxa_da_disciplina(client):
    """O ponto da funcionalidade: questao resolvida fora da meta precisa contar."""
    _limpa_registros()
    disc = _disciplinas()[0]

    with SessionLocal() as db:
        plano = plano_ativo(db)
        antes = next(d for d in stats.por_disciplina(db, plano) if d["id"] == disc.id)
        assert antes["questoes"] == 0

    resposta = client.post(
        "/registros/avulso",
        data={
            "disciplina_id": disc.id,
            "acertos": 24,
            "total_questoes": 30,
            "minutos": 45,
            "data": date.today().isoformat(),
        },
        follow_redirects=False,
    )
    assert resposta.status_code == 303

    with SessionLocal() as db:
        plano = plano_ativo(db)
        depois = next(d for d in stats.por_disciplina(db, plano) if d["id"] == disc.id)
        assert depois["questoes"] == 30
        assert depois["acertos"] == 24
        assert depois["taxa"] == 0.8
        # 30 questoes ja passam do minimo: a projecao agora tem base
        assert depois["projecao_confiavel"] is True


def test_minutos_do_registro_entram_nas_horas_estudadas(client):
    _limpa_registros()
    disc = _disciplinas()[0]

    with SessionLocal() as db:
        horas_antes = stats.resumo(db, plano_ativo(db))["horas"]

    client.post(
        "/registros/avulso",
        data={"disciplina_id": disc.id, "acertos": 5, "total_questoes": 10, "minutos": 60},
        follow_redirects=False,
    )

    with SessionLocal() as db:
        assert stats.resumo(db, plano_ativo(db))["horas"] == horas_antes + 1.0


def test_simulado_grava_um_item_por_disciplina_preenchida(client):
    _limpa_registros()
    discs = _disciplinas()[:3]

    dados = {"nome": "Simulado 1", "data": date.today().isoformat(), "minutos": 180}
    for d in discs:
        dados[f"acertos_{d.id}"] = 7
        dados[f"total_{d.id}"] = 10

    resposta = client.post("/registros/simulado", data=dados, follow_redirects=False)
    assert resposta.status_code == 303

    with SessionLocal() as db:
        reg = db.query(Registro).filter(Registro.tipo == TipoRegistro.SIMULADO).one()
        assert len(reg.itens) == 3
        assert reg.questoes == 30
        assert reg.acertos == 21
        assert reg.taxa == 0.7


def test_disciplina_em_branco_fica_de_fora_do_simulado(client):
    """Simulado parcial nao pode virar zero em disciplina que nao caiu."""
    _limpa_registros()
    discs = _disciplinas()
    dados = {"nome": "Parcial", "data": date.today().isoformat()}
    dados[f"acertos_{discs[0].id}"] = 8
    dados[f"total_{discs[0].id}"] = 10
    # as demais ficam vazias

    client.post("/registros/simulado", data=dados, follow_redirects=False)

    with SessionLocal() as db:
        reg = db.query(Registro).filter(Registro.tipo == TipoRegistro.SIMULADO).one()
        assert len(reg.itens) == 1
        assert reg.itens[0].disciplina_id == discs[0].id


def test_acertos_maior_que_total_e_recusado(client):
    disc = _disciplinas()[0]
    resposta = client.post(
        "/registros/avulso",
        data={"disciplina_id": disc.id, "acertos": 11, "total_questoes": 10},
        follow_redirects=False,
    )
    assert resposta.status_code == 400


def test_simulado_sem_nenhuma_disciplina_e_recusado(client):
    resposta = client.post(
        "/registros/simulado",
        data={"nome": "Vazio", "data": date.today().isoformat()},
        follow_redirects=False,
    )
    assert resposta.status_code == 400


def test_excluir_registro_tira_do_desempenho(client):
    _limpa_registros()
    disc = _disciplinas()[0]
    client.post(
        "/registros/avulso",
        data={"disciplina_id": disc.id, "acertos": 20, "total_questoes": 25},
        follow_redirects=False,
    )

    with SessionLocal() as db:
        registro_id = db.query(Registro).one().id

    client.post(f"/registros/{registro_id}/excluir", follow_redirects=False)

    with SessionLocal() as db:
        plano = plano_ativo(db)
        d = next(x for x in stats.por_disciplina(db, plano) if x["id"] == disc.id)
        assert d["questoes"] == 0
