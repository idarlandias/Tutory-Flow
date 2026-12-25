"""Copia o banco ATIVO para um arquivo SQLite local.

Com o app na nuvem, a fonte da verdade e o Postgres — copiar o
data/tutory.db viraria um backup de dados congelados sem ninguem perceber.
Este script le de onde o app le (respeita TUTORY_DATABASE_URL) e grava um
SQLite portatil: abre em qualquer lugar, sem servidor, sem senha.

Leva TODAS as tabelas do app. A lista vem do proprio modelo, nao e escrita a
mao: a de antes parou em 9 das 24 e deixava de fora regras do plano,
anotacoes, erros, cartoes e simulados.

Serve tambem de plano de fuga: se a nuvem sair do ar ou a conta acabar, basta
apontar o TUTORY_DB_PATH para o arquivo e o app volta a rodar local.

Uso:
    .venv/Scripts/python scripts/backup_banco.py caminho/do/destino.db
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from sqlalchemy import Engine, create_engine, func, select  # noqa: E402

import app.models  # noqa: E402, F401  (registra todas as tabelas)
from app.config import settings  # noqa: E402
from app.database import Base  # noqa: E402


def copiar(origem: Engine, destino_path: Path) -> dict[str, int]:
    """Copia todas as tabelas para `destino_path`; devolve linhas por tabela.

    Escreve num arquivo ao lado e so troca no fim, depois de conferir a
    contagem: se algo falhar no meio, a copia que ja existia continua la.
    """
    provisorio = destino_path.with_name(destino_path.name + ".parcial")
    provisorio.unlink(missing_ok=True)
    destino = create_engine(f"sqlite:///{provisorio}")
    contagem: dict[str, int] = {}
    # No Postgres, todas as tabelas saem da mesma foto do banco, mesmo que
    # alguem use o app durante a copia.
    opcoes = {"isolation_level": "REPEATABLE READ"} if origem.dialect.name == "postgresql" else {}
    try:
        Base.metadata.create_all(destino)
        with origem.connect().execution_options(**opcoes) as leitura, destino.begin() as escrita:
            for tabela in Base.metadata.sorted_tables:  # pai antes de filho
                consulta = select(tabela).order_by(*tabela.primary_key.columns)
                linhas = [dict(linha) for linha in leitura.execute(consulta).mappings()]
                if linhas:
                    escrita.execute(tabela.insert(), linhas)
                gravadas = escrita.scalar(select(func.count()).select_from(tabela))
                if gravadas != len(linhas):
                    raise RuntimeError(f"{tabela.name}: li {len(linhas)}, gravei {gravadas}")
                contagem[tabela.name] = len(linhas)
        if not sum(contagem.values()):
            raise RuntimeError("nenhuma linha copiada — backup vazio nao serve de backup")
        destino.dispose()
        os.replace(provisorio, destino_path)
    finally:
        destino.dispose()  # no Windows, arquivo aberto nao pode ser apagado
        provisorio.unlink(missing_ok=True)
    return contagem


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit("Informe o arquivo de destino (.db)")

    destino_path = Path(sys.argv[1])
    destino_path.parent.mkdir(parents=True, exist_ok=True)
    origem = create_engine(settings.db_url)
    print(f"origem : {origem.url.render_as_string(hide_password=True)}")
    print(f"destino: {destino_path}")

    try:
        contagem = copiar(origem, destino_path)
    except RuntimeError as erro:
        sys.exit(f"ERRO: {erro}")
    for tabela, linhas in contagem.items():
        print(f"  {linhas:>5} de {tabela}")
    tamanho = destino_path.stat().st_size / 1024
    print(f"\n{sum(contagem.values())} linhas em {len(contagem)} tabelas | {tamanho:.1f} KB")


if __name__ == "__main__":
    main()
