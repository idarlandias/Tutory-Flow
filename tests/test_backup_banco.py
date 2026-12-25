"""O backup tem de levar o banco inteiro: tabela esquecida so aparece na hora de restaurar."""
from __future__ import annotations

from datetime import date, datetime
from enum import Enum

import pytest
from sqlalchemy import create_engine, func, select

import app.models  # noqa: F401  (registra as tabelas)
from app.database import Base
from scripts.backup_banco import copiar


def _valor(coluna):
    if coluna.foreign_keys:
        return None if coluna.nullable else 1
    enums = getattr(coluna.type, "enum_class", None)
    if enums:
        return next(iter(enums))
    tipo = coluna.type.python_type
    if issubclass(tipo, Enum):
        return next(iter(tipo))
    return {int: 1, float: 1.0, str: "x", bool: True, date: date(2027, 3, 13),
            datetime: datetime(2027, 3, 13, 8, 40)}.get(tipo)


@pytest.fixture
def origem(tmp_path):
    """Banco com uma linha em CADA tabela do app, inclusive as que ainda vao nascer."""
    motor = create_engine(f"sqlite:///{tmp_path / 'origem.db'}")
    Base.metadata.create_all(motor)
    with motor.begin() as c:
        for t in Base.metadata.sorted_tables:
            c.execute(t.insert(), {col.name: _valor(col) for col in t.columns})
    yield motor
    motor.dispose()


def _conteudo(motor):
    with motor.connect() as c:
        return {t.name: [tuple(r) for r in c.execute(select(t))] for t in Base.metadata.sorted_tables}


def test_backup_leva_todas_as_tabelas(origem, tmp_path):
    destino = tmp_path / "copia.db"
    contagem = copiar(origem, destino)
    assert set(contagem) == set(Base.metadata.tables)
    assert all(n == 1 for n in contagem.values())
    copia = create_engine(f"sqlite:///{destino}")
    assert _conteudo(copia) == _conteudo(origem)
    copia.dispose()


def test_backup_vazio_falha_e_nao_apaga_a_copia_boa(tmp_path):
    vazio = create_engine(f"sqlite:///{tmp_path / 'vazio.db'}")
    Base.metadata.create_all(vazio)
    destino = tmp_path / "copia.db"
    destino.write_bytes(b"copia boa")
    with pytest.raises(RuntimeError, match="nenhuma linha"):
        copiar(vazio, destino)
    assert destino.read_bytes() == b"copia boa"
    assert [p.name for p in tmp_path.glob("copia*")] == ["copia.db"]
    vazio.dispose()


def test_tabela_que_falta_na_origem_faz_o_backup_falhar(origem, tmp_path):
    with origem.begin() as c:
        c.exec_driver_sql("DROP TABLE anotacoes")
    with pytest.raises(Exception, match="anotacoes"):
        copiar(origem, tmp_path / "copia.db")
    assert not (tmp_path / "copia.db").exists()
