"""Engine, sessao e Base do SQLAlchemy.

Funciona nos dois mundos: SQLite em arquivo (uso local) e Postgres gerenciado
(Cloud Run + Neon). Quem decide e a `TUTORY_DATABASE_URL` / `TUTORY_DB_PATH`
resolvida em config.py — aqui so ajustamos o que cada banco precisa.
"""
import logging
from collections.abc import Iterator


from sqlalchemy import create_engine, event, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings

url = settings.db_url
usando_sqlite = url.startswith("sqlite")

if usando_sqlite:
    # check_same_thread: o FastAPI atende requisicoes em threads diferentes
    engine = create_engine(url, connect_args={"check_same_thread": False, "timeout": 15})
else:
    # Postgres gerenciado corta conexoes ociosas: pre_ping descarta a conexao
    # morta antes de usar, e o recycle renova antes de o servidor derrubar.
    # pool pequeno porque o Neon free tem limite de conexoes e o app e de
    # um usuario so.
    engine = create_engine(
        url,
        pool_pre_ping=True,
        pool_recycle=280,
        pool_size=3,
        max_overflow=2,
    )


if usando_sqlite:

    @event.listens_for(engine, "connect")
    def _configura_sqlite(dbapi_conn, _record) -> None:
        """WAL + espera pelo lock.

        Duas instancias compartilham o mesmo arquivo (a do tunel na 8600 e a
        local na 8601). No journal padrao, gravacoes concorrentes dao
        "database is locked"; com WAL, leitor e escritor convivem, e o
        busy_timeout faz a segunda gravacao esperar em vez de falhar.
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
    if not usando_sqlite:
        _fechar_api_publica()


def _fechar_api_publica() -> None:
    """No Supabase, tabela do schema `public` sem Row Level Security fica
    aberta na API REST do projeto. As de hoje ja estao fechadas; esta e a
    garantia para a tabela que o `create_all` acabou de criar. Sem politica
    nenhuma, a API nao le nada, e o app segue igual, porque e o dono da tabela.
    """
    abertas = text(
        "select c.relname from pg_class c join pg_namespace n on n.oid = c.relnamespace "
        "where n.nspname = current_schema() and c.relkind = 'r' and not c.relrowsecurity "
        "and pg_get_userbyid(c.relowner) = current_user"
    )
    try:
        with engine.begin() as conexao:
            for nome in conexao.scalars(abertas).all():
                if nome in Base.metadata.tables:  # so as deste app
                    conexao.execute(text(f'alter table "{nome}" enable row level security'))
    except SQLAlchemyError as erro:
        logging.getLogger("tutory").warning("RLS nao conferida: %s", type(erro).__name__)
