"""Copia o banco local (SQLite) para o Postgres da nuvem.

Uso:

    set TUTORY_DATABASE_URL=postgresql://usuario:senha@host/banco?sslmode=require
    .venv/Scripts/python scripts/migrar_para_postgres.py

Por padrao recusa continuar se o destino ja tiver dados — para nao duplicar o
plano inteiro numa segunda execucao distraida. Use --substituir para apagar o
que estiver la e copiar de novo.

A ordem de insercao respeita as chaves estrangeiras, e as sequencias de id do
Postgres sao acertadas no fim: sem isso, o primeiro INSERT feito pelo app
tentaria reusar o id 1 e bateria em chave duplicada.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from sqlalchemy import create_engine, func, select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.database import Base  # noqa: E402
from app.models import (  # noqa: E402
    Assunto,
    Disciplina,
    Edital,
    LeiSecaTexto,
    Meta,
    Plano,
    Registro,
    RegistroItem,
    Sessao,
)

# ordem importa: pai antes de filho, senao a FK recusa
MODELOS = [
    Edital,
    Disciplina,
    Assunto,
    LeiSecaTexto,
    Plano,
    Meta,
    Sessao,
    Registro,
    RegistroItem,
]


def _do_env_deploy() -> str:
    """Le TUTORY_DATABASE_URL do .env.deploy, se existir.

    O mesmo arquivo usado pelo deploy — evita ter que exportar a variavel na
    mao so para rodar a migracao.
    """
    arquivo = RAIZ / ".env.deploy"
    if not arquivo.exists():
        return ""

    for linha in arquivo.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if linha.startswith("TUTORY_DATABASE_URL="):
            return linha.split("=", 1)[1].strip()
    return ""


def _url_destino() -> str:
    # variavel de ambiente vence, para dar como sobrescrever pontualmente
    url = os.environ.get("TUTORY_DATABASE_URL", "").strip() or _do_env_deploy()
    if not url:
        sys.exit(
            "Nao encontrei a conexao do Postgres.\n"
            "Crie o arquivo .env.deploy na raiz do projeto com a linha:\n"
            "  TUTORY_DATABASE_URL=postgresql://usuario:senha@host/banco?sslmode=require"
        )
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql+psycopg://", 1)
    elif url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+psycopg://", 1)
    return url


def _linhas(sessao: Session, modelo) -> list[dict]:
    """Le todas as linhas como dicionarios simples de coluna -> valor."""
    colunas = [c.name for c in modelo.__table__.columns]
    return [
        {coluna: getattr(obj, coluna) for coluna in colunas}
        for obj in sessao.scalars(select(modelo).order_by(modelo.id))
    ]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--substituir",
        action="store_true",
        help="apaga o conteudo do destino antes de copiar",
    )
    args = parser.parse_args()

    origem_path = RAIZ / "data" / "tutory.db"
    if not origem_path.exists():
        sys.exit(f"Banco local nao encontrado em {origem_path}")

    origem = create_engine(f"sqlite:///{origem_path}")
    destino = create_engine(_url_destino())

    print(f"origem : {origem_path}")
    print(f"destino: {destino.url.render_as_string(hide_password=True)}")

    Base.metadata.create_all(destino)

    with Session(origem) as leitura, Session(destino) as escrita:
        ja_existe = escrita.scalar(select(func.count(Edital.id))) or 0
        if ja_existe and not args.substituir:
            sys.exit(
                f"O destino ja tem {ja_existe} editais. "
                "Use --substituir para apagar e copiar de novo."
            )

        if args.substituir:
            for modelo in reversed(MODELOS):
                apagadas = escrita.query(modelo).delete()
                if apagadas:
                    print(f"  limpou {apagadas:>5} de {modelo.__tablename__}")
            escrita.commit()

        total = 0
        for modelo in MODELOS:
            registros = _linhas(leitura, modelo)
            if registros:
                escrita.execute(modelo.__table__.insert(), registros)
                escrita.commit()
            total += len(registros)
            print(f"  copiou {len(registros):>5} de {modelo.__tablename__}")

        # o Postgres nao sabe que inserimos ids na mao: a sequencia continua em
        # 1 e o proximo INSERT do app estouraria a chave primaria
        if destino.dialect.name == "postgresql":
            for modelo in MODELOS:
                tabela = modelo.__tablename__
                escrita.execute(
                    __import__("sqlalchemy").text(
                        f"SELECT setval(pg_get_serial_sequence('{tabela}', 'id'), "
                        f"COALESCE((SELECT MAX(id) FROM {tabela}), 1), true)"
                    )
                )
            escrita.commit()
            print("  sequencias de id acertadas")

    print(f"\n{total} linhas copiadas.")


if __name__ == "__main__":
    main()
