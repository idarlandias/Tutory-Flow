"""Fixtures: banco em memoria com um edital pequeno e um plano pronto."""
from __future__ import annotations

import os
import tempfile
from datetime import date
from pathlib import Path

# precisa vir antes de importar app.database: o engine e criado no import
os.environ["TUTORY_DB_PATH"] = str(Path(tempfile.gettempdir()) / "tutory_test.db")
# variavel de ambiente vence o .env: os testes rodam sem senha mesmo que a
# maquina local tenha o tunel configurado. A auth tem suite propria em
# tests/test_security.py.
os.environ["TUTORY_SENHA"] = ""

import pytest  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.database import Base  # noqa: E402
from app.models import Assunto, Disciplina, Edital, LeiSecaTexto, Plano  # noqa: E402


@pytest.fixture()
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, expire_on_commit=False)
    with Session() as sessao:
        yield sessao


@pytest.fixture()
def edital(db):
    """2 disciplinas: uma peso 2 (4h) e uma peso 1 (2h)."""
    ed = Edital(
        nome="Concurso Teste",
        banca="Banca Teste",
        data_prova=date(2026, 12, 31),
        total_questoes=100,
        total_pontos=145,
        nota_minima=73,
    )
    pesada = Disciplina(edital=ed, nome="Pesada", peso=2, questoes=20, pontos=40, ordem=0)
    leve = Disciplina(edital=ed, nome="Leve", peso=1, questoes=10, pontos=10, ordem=1)
    for i in range(2):
        db.add(Assunto(disciplina=pesada, nome=f"Pesada {i}", ordem=i, horas_teoria=2))
    db.add(Assunto(disciplina=leve, nome="Leve 0", ordem=0, horas_teoria=2))
    db.add(LeiSecaTexto(edital=ed, texto="Lei X", minutos=15, ordem=0))
    db.add_all([ed, pesada, leve])
    db.commit()
    return ed


@pytest.fixture()
def plano(db, edital):
    p = Plano(
        edital_id=edital.id,
        edital=edital,
        nome="Plano Teste",
        data_inicio=date(2026, 1, 5),  # segunda-feira
        minutos_seg=120,
        minutos_ter=120,
        minutos_qua=120,
        minutos_qui=120,
        minutos_sex=120,
        minutos_sab=180,
        minutos_dom=0,
        incluir_lei_seca=False,
    )
    db.add(p)
    db.commit()
    return p
