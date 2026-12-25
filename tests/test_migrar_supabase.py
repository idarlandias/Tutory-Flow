"""Copia de um banco para outro (scripts/migrar_para_supabase.py).

Roda de SQLite para SQLite: o que se testa e a copia em si — todas as
tabelas, na ordem das chaves, com conferencia —, nao o servidor Postgres.
"""
from __future__ import annotations

from datetime import date

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

from app.database import Base
from app.models import Assunto, Disciplina, Edital, Plano
from scripts import migrar_para_supabase as migrar


def _engine(caminho):
    engine = create_engine(f"sqlite:///{caminho}")

    @event.listens_for(engine, "connect")
    def _fk(con, _):  # sem isto o SQLite aceita filho sem pai e o teste nao prova a ordem
        con.execute("PRAGMA foreign_keys=ON")

    return engine


@pytest.fixture()
def origem(tmp_path):
    engine = _engine(tmp_path / "origem.db")
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        ed = Edital(nome="Edital", banca="B", data_prova=date(2027, 3, 13))
        d = Disciplina(edital=ed, nome="CTB", peso=1, ordem=0)
        s.add_all([ed, d, Assunto(disciplina=d, nome="A1", ordem=0, horas_teoria=1),
                   Assunto(disciplina=d, nome="A2", ordem=1, horas_teoria=1),
                   Plano(edital=ed, nome="P", data_inicio=date(2027, 1, 4), ativo=True)])
        s.commit()
    return engine


def test_copia_todas_as_tabelas_do_modelo_e_confere(origem, tmp_path):
    destino = _engine(tmp_path / "destino.db")
    copiadas = migrar.copiar(origem, destino)
    assert set(copiadas) == set(Base.metadata.tables), "tabela do modelo ficou de fora"
    assert copiadas["editais"] == 1 and copiadas["assuntos"] == 2 and copiadas["planos"] == 1
    assert migrar.contar(destino) == migrar.contar(origem)
    with Session(destino) as s:
        assert s.get(Assunto, 2).disciplina.edital.nome == "Edital"


def test_recusa_destino_com_dados_e_substitui_so_quando_pedido(origem, tmp_path):
    destino = _engine(tmp_path / "destino.db")
    migrar.copiar(origem, destino)
    with pytest.raises(migrar.MigracaoRecusada):
        migrar.copiar(origem, destino)
    assert migrar.copiar(origem, destino, substituir=True)["assuntos"] == 2
    assert migrar.contar(destino) == migrar.contar(origem)


def test_a_origem_nao_e_alterada(origem, tmp_path):
    antes = migrar.contar(origem)
    migrar.copiar(origem, _engine(tmp_path / "destino.db"))
    assert migrar.contar(origem) == antes


@pytest.mark.parametrize(
    "url, trecho",
    [
        ("postgresql+psycopg://postgres:x@db.abc.supabase.co:5432/postgres", "IPv6"),
        ("postgresql+psycopg://postgres.abc:x@aws-1-sa-east-1.pooler.supabase.com:6543/postgres", "6543"),
        ("postgresql+psycopg://postgres:x@aws-1-sa-east-1.pooler.supabase.com:5432/postgres", "postgres.<ref>"),
    ],
)
def test_avisa_das_urls_que_quebram_no_cloud_run(url, trecho):
    assert any(trecho in aviso for aviso in migrar.avisos_do_destino(url))


def test_url_do_session_pooler_passa_sem_aviso():
    url = "postgresql+psycopg://postgres.abc:x@aws-1-sa-east-1.pooler.supabase.com:5432/postgres"
    assert migrar.avisos_do_destino(url) == []
