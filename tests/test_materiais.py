"""Cadastro dos links de material por assunto."""
from __future__ import annotations

from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import Assunto, Disciplina, Edital, Meta
from app.routers.deps import plano_ativo
from app.services.acentos import acentuar

AULA = "https://exemplo.com/aula-sinalizacao.pdf"
QUESTOES = "https://exemplo.com/lista-sinalizacao"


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
                "nome": "Plano Materiais",
                "data_inicio": date.today().isoformat(),
                "minutos_seg": 120, "minutos_ter": 120, "minutos_qua": 120,
                "minutos_qui": 120, "minutos_sex": 120, "minutos_sab": 120,
                "minutos_dom": 0,
            },
            follow_redirects=False,
        )
        yield c


def _primeiro_assunto_id() -> int:
    with SessionLocal() as db:
        return db.query(Assunto).order_by(Assunto.id).first().id


def test_pagina_lista_os_assuntos_do_edital_ativo(client):
    pagina = client.get("/materiais")
    assert pagina.status_code == 200
    assert "Links dos materiais" in pagina.text
    assert 'name="material_url"' in pagina.text
    assert 'name="questoes_url"' in pagina.text

    # todos os assuntos do edital do plano ativo precisam estar na tela
    with SessionLocal() as db:
        plano = plano_ativo(db)
        assuntos = (
            db.query(Assunto)
            .join(Disciplina, Disciplina.id == Assunto.disciplina_id)
            .filter(Disciplina.edital_id == plano.edital_id)
            .all()
        )
        nomes = [a.nome for a in assuntos]

    assert len(nomes) > 10
    for nome in nomes:
        assert acentuar(nome) in pagina.text  # a tela mostra o nome com acento


def test_salvar_links_persiste_no_assunto(client):
    assunto_id = _primeiro_assunto_id()

    resposta = client.post(
        f"/assuntos/{assunto_id}/links",
        data={"material_url": AULA, "questoes_url": QUESTOES},
    )
    assert resposta.status_code == 200
    assert "salvo" in resposta.text

    with SessionLocal() as db:
        a = db.get(Assunto, assunto_id)
        assert a.material_url == AULA
        assert a.questoes_url == QUESTOES


def test_link_salvo_aparece_nas_metas_do_assunto(client):
    """O ponto da funcionalidade: a meta do dia ganha o botao da aula."""
    assunto_id = _primeiro_assunto_id()
    client.post(
        f"/assuntos/{assunto_id}/links",
        data={"material_url": AULA, "questoes_url": QUESTOES},
    )

    with SessionLocal() as db:
        meta = db.query(Meta).filter(Meta.assunto_id == assunto_id).first()
        dia = meta.data

    pagina = client.get(f"/?dia={dia.isoformat()}")
    assert AULA in pagina.text
    assert "Aula / PDF" in pagina.text


def test_link_sem_esquema_e_recusado(client):
    assunto_id = _primeiro_assunto_id()
    resposta = client.post(
        f"/assuntos/{assunto_id}/links",
        data={"material_url": "dso.com.br/aula", "questoes_url": ""},
    )
    assert resposta.status_code == 400


def test_pode_limpar_os_links(client):
    assunto_id = _primeiro_assunto_id()
    client.post(
        f"/assuntos/{assunto_id}/links",
        data={"material_url": AULA, "questoes_url": QUESTOES},
    )
    client.post(
        f"/assuntos/{assunto_id}/links", data={"material_url": "", "questoes_url": ""}
    )

    with SessionLocal() as db:
        a = db.get(Assunto, assunto_id)
        assert a.material_url == ""
        assert a.questoes_url == ""


def test_assunto_inexistente_devolve_404(client):
    assert client.post(
        "/assuntos/999999/links", data={"material_url": "", "questoes_url": ""}
    ).status_code == 404


def test_contador_acompanha_o_preenchimento(client):
    assunto_id = _primeiro_assunto_id()
    client.post(
        f"/assuntos/{assunto_id}/links",
        data={"material_url": AULA, "questoes_url": ""},
    )
    pagina = client.get("/materiais")
    assert "com aula" in pagina.text
