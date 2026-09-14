"""Compatibilidade com Postgres (Cloud Run + Neon).

O app roda em SQLite localmente e em Postgres na nuvem. Estes testes compilam
o SQL para os dois dialetos sem precisar de um servidor Postgres de pe — pegam
justamente os pontos onde os bancos divergem.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.dialects import postgresql, sqlite

from app.config import Settings
from app.models import Assunto, Disciplina, Meta, Sessao
from app.services.stats import _dia


def _sql(consulta, dialeto) -> str:
    return str(consulta.compile(dialect=dialeto))


def test_truncar_data_compila_diferente_em_cada_banco():
    """SQLite nao tem tipo DATE: CAST(x AS DATE) devolveria o ano (2026)."""
    consulta = select(_dia(Sessao.registrada_em))

    assert "date(" in _sql(consulta, sqlite.dialect()).lower()
    assert "cast(" in _sql(consulta, postgresql.dialect()).lower()
    assert "as date" in _sql(consulta, postgresql.dialect()).lower()


def test_serie_diaria_compila_no_postgres():
    from app.services.stats import func

    consulta = (
        select(_dia(Sessao.registrada_em), func.sum(Sessao.minutos))
        .join(Meta, Meta.id == Sessao.meta_id)
        .group_by(_dia(Sessao.registrada_em))
    )
    sql = _sql(consulta, postgresql.dialect())
    assert "GROUP BY CAST" in sql.upper()


def test_por_assunto_agrupa_todas_as_colunas_nao_agregadas():
    """Postgres recusa coluna nao agregada fora do GROUP BY.

    Assunto.nome depende funcionalmente de Assunto.id, mas Disciplina.nome nao
    — sem estar no GROUP BY, o Postgres derruba a consulta.
    """
    from app.services.stats import func

    consulta = (
        select(Assunto.nome, Disciplina.nome, func.sum(Sessao.acertos))
        .join(Disciplina, Disciplina.id == Assunto.disciplina_id)
        .join(Meta, Meta.assunto_id == Assunto.id)
        .join(Sessao, Sessao.meta_id == Meta.id)
        .group_by(Assunto.id, Assunto.nome, Disciplina.nome)
    )
    sql = _sql(consulta, postgresql.dialect()).upper()

    assert "DISCIPLINAS.NOME" in sql.split("GROUP BY")[1]
    assert "ASSUNTOS.NOME" in sql.split("GROUP BY")[1]


def test_url_do_postgres_ganha_driver_explicito():
    """Provedores entregam postgres:// ou postgresql://; o SQLAlchemy 2 exige
    o driver no esquema."""
    assert Settings(
        database_url="postgres://u:s@host/db"
    ).db_url.startswith("postgresql+psycopg://")

    assert Settings(
        database_url="postgresql://u:s@host/db"
    ).db_url.startswith("postgresql+psycopg://")

    # ja com driver, nao mexe
    url = "postgresql+psycopg://u:s@host/db"
    assert Settings(database_url=url).db_url == url


def test_sem_database_url_continua_em_sqlite():
    assert Settings(database_url="").db_url.startswith("sqlite:///")


def test_modelos_criam_todas_as_tabelas_no_postgres():
    """O DDL inteiro precisa compilar no dialeto do Postgres."""
    from app.database import Base
    from app.models import entities  # noqa: F401

    dialeto = postgresql.dialect()
    tabelas = list(Base.metadata.sorted_tables)
    assert {t.name for t in tabelas} >= {
        "editais", "disciplinas", "assuntos", "planos", "metas", "sessoes",
        "registros", "registro_itens",
    }

    from sqlalchemy.schema import CreateTable

    for tabela in tabelas:
        ddl = str(CreateTable(tabela).compile(dialect=dialeto))
        assert "CREATE TABLE" in ddl
