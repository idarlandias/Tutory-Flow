"""Concurso que ja passou sai da escolha de plano, sem sair do banco."""
from __future__ import annotations

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import Edital, Plano


@pytest.fixture()
def cliente():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with TestClient(app) as c:
        hoje = date.today()
        with SessionLocal() as db:
            for nome, dia in [("Prova Passada", hoje - timedelta(days=1)), ("Prova Hoje", hoje), ("Prova Sem Data", None)]:
                db.add(Edital(nome=nome, banca="X", data_prova=dia))
            db.commit()
        yield c


def test_prova_passada_sem_plano_some_da_lista_e_fica_no_banco(cliente):
    html = cliente.get("/plano/novo").text
    assert "Prova Passada" not in html
    assert "Prova Hoje" in html and "Prova Sem Data" in html
    with SessionLocal() as db:
        assert db.query(Edital).filter_by(nome="Prova Passada").count() == 1


def test_prova_passada_com_plano_continua_na_lista(cliente):
    with SessionLocal() as db:
        edital = db.query(Edital).filter_by(nome="Prova Passada").one()
        db.add(Plano(edital_id=edital.id, nome="Plano velho", data_inicio=date.today()))
        db.commit()
        valor = f'<option value="{edital.id}"'
    assert valor in cliente.get("/plano/novo").text
