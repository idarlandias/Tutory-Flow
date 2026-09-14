"""Copia o banco ATIVO para um arquivo SQLite local.

Com o app na nuvem, a fonte da verdade e o Postgres do Neon — copiar o
data/tutory.db viraria um backup de dados congelados sem ninguem perceber.
Este script le de onde o app le (respeita TUTORY_DATABASE_URL) e grava um
SQLite portatil: abre em qualquer lugar, sem servidor, sem senha.

Serve tambem de plano de fuga: se o Neon sair do ar ou a conta acabar, basta
apontar o TUTORY_DB_PATH para o arquivo e o app volta a rodar local.

Uso:
    .venv/Scripts/python scripts/backup_banco.py caminho/do/destino.db
"""
from __future__ import annotations

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from sqlalchemy import create_engine, select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.config import settings  # noqa: E402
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

# pai antes de filho, senao a FK recusa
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


def _linhas(sessao: Session, modelo) -> list[dict]:
    colunas = [c.name for c in modelo.__table__.columns]
    return [
        {coluna: getattr(obj, coluna) for coluna in colunas}
        for obj in sessao.scalars(select(modelo).order_by(modelo.id))
    ]


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit("Informe o arquivo de destino (.db)")

    destino_path = Path(sys.argv[1])
    destino_path.parent.mkdir(parents=True, exist_ok=True)
    if destino_path.exists():
        destino_path.unlink()

    origem = create_engine(settings.db_url)
    destino = create_engine(f"sqlite:///{destino_path}")

    print(f"origem : {origem.url.render_as_string(hide_password=True)}")
    print(f"destino: {destino_path}")

    Base.metadata.create_all(destino)

    total = 0
    with Session(origem) as leitura, Session(destino) as escrita:
        for modelo in MODELOS:
            registros = _linhas(leitura, modelo)
            if registros:
                escrita.execute(modelo.__table__.insert(), registros)
                escrita.commit()
            total += len(registros)
            print(f"  {len(registros):>5} de {modelo.__tablename__}")

    if total == 0:
        sys.exit("ERRO: nenhuma linha copiada — backup vazio nao serve de backup.")

    tamanho = destino_path.stat().st_size / 1024
    print(f"\n{total} linhas | {tamanho:.1f} KB")


if __name__ == "__main__":
    main()
