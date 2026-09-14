"""Engine, sessao e Base do SQLAlchemy (SQLite)."""
from collections.abc import Iterator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings

engine = create_engine(
    settings.db_url,
    connect_args={"check_same_thread": False, "timeout": 15},
)


@event.listens_for(engine, "connect")
def _configura_sqlite(dbapi_conn, _record) -> None:
    """WAL + espera pelo lock.

    Duas instancias compartilham o mesmo arquivo (a do tunel na 8600 e a local
    na 8601). No journal padrao, gravacoes concorrentes dao "database is
    locked"; com WAL, leitor e escritor convivem, e o busy_timeout faz a
    segunda gravacao esperar em vez de falhar.
    """
    cursor = dbapi_conn.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA busy_timeout=15000")
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db() -> Iterator[Session]:
    """Dependency do FastAPI: abre e fecha a sessao por request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    from app import models  # noqa: F401  (registra as tabelas no metadata)

    Base.metadata.create_all(bind=engine)
