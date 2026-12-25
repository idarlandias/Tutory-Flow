"""Copia o banco da nuvem (hoje no Neon) para o Postgres do Supabase.

Uso, com as duas conexoes no .env.deploy:

    TUTORY_DATABASE_URL=postgresql://...neon.tech/neondb?sslmode=require      (origem)
    TUTORY_SUPABASE_URL=postgresql://postgres.<ref>:<senha>@aws-N-sa-east-1.pooler.supabase.com:5432/postgres

    .venv/Scripts/python scripts/migrar_para_supabase.py              # copia
    .venv/Scripts/python scripts/migrar_para_supabase.py --conferir   # so compara as contagens

A origem so e LIDA. O app continua no Neon ate voce trocar a
TUTORY_DATABASE_URL do .env.deploy pela do Supabase e publicar de novo.

Tres cuidados que este script toma e o migrar_para_postgres.py nao tomava:

  - copia TODAS as tabelas do modelo (`Base.metadata`), na ordem das chaves
    estrangeiras. Lista escrita a mao envelhece: a do script antigo parou em
    9 tabelas e o modelo tem 18.
  - confere, tabela a tabela, que o destino ficou com o mesmo numero de
    linhas da origem. Diferenca e erro, nao aviso.
  - liga Row Level Security em todas as tabelas do destino. O Supabase expoe
    o schema `public` por uma API REST que aceita a chave publica do projeto;
    tabela sem RLS fica legivel e gravavel por quem tiver essa chave. Com RLS
    ligado e nenhuma politica, a API nega tudo, e o app nao sente: ele entra
    como dono das tabelas, que passa por cima do RLS.

Por padrao recusa destino que ja tenha dados. --substituir apaga e copia de
novo (so o destino).
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from sqlalchemy import Engine, create_engine, func, select, text  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402

LOTE = 500


class MigracaoRecusada(RuntimeError):
    """A copia nao comecou, ou terminou com contagem diferente."""


def _tabelas():
    # import tardio: app.database cria o engine do app no import, e quem chama
    # (teste ou linha de comando) decide antes para onde ele aponta
    from app import models  # noqa: F401  (registra as tabelas no metadata)
    from app.database import Base

    return Base.metadata, list(Base.metadata.sorted_tables)


def contar(engine: Engine) -> dict[str, int]:
    _, tabelas = _tabelas()
    with engine.connect() as con:
        return {
            t.name: con.execute(select(func.count()).select_from(t)).scalar_one() for t in tabelas
        }


def copiar(origem: Engine, destino: Engine, substituir: bool = False) -> dict[str, int]:
    """Copia tudo de `origem` para `destino` e devolve linhas por tabela.

    Levanta MigracaoRecusada se o destino ja tiver dados (sem `substituir`) ou
    se alguma contagem nao bater no fim.
    """
    metadata, tabelas = _tabelas()
    metadata.create_all(destino)

    ja_tem = {nome: n for nome, n in contar(destino).items() if n}
    if ja_tem and not substituir:
        raise MigracaoRecusada(
            f"o destino ja tem dados ({', '.join(f'{k}: {v}' for k, v in ja_tem.items())}). "
            "Use --substituir para apagar o destino e copiar de novo."
        )

    copiadas: dict[str, int] = {}
    with origem.connect() as leitura, destino.begin() as escrita:
        if ja_tem:
            for tabela in reversed(tabelas):  # filho antes de pai
                escrita.execute(tabela.delete())
        for tabela in tabelas:  # pai antes de filho, senao a FK recusa
            ordem = list(tabela.primary_key.columns)
            linhas = [dict(l._mapping) for l in leitura.execute(select(tabela).order_by(*ordem))]
            for i in range(0, len(linhas), LOTE):
                escrita.execute(tabela.insert(), linhas[i : i + LOTE])
            copiadas[tabela.name] = len(linhas)

        if destino.dialect.name == "postgresql":
            for tabela in tabelas:
                # o Postgres nao sabe que os ids foram inseridos na mao: sem
                # isto o primeiro INSERT do app tentaria reusar o id 1
                if "id" in tabela.c:
                    escrita.execute(
                        text(
                            f"SELECT setval(pg_get_serial_sequence('{tabela.name}', 'id'), "
                            f"COALESCE((SELECT MAX(id) FROM {tabela.name}), 1), "
                            f"(SELECT COUNT(*) FROM {tabela.name}) > 0)"
                        )
                    )
                escrita.execute(text(f'ALTER TABLE "{tabela.name}" ENABLE ROW LEVEL SECURITY'))

    depois = contar(destino)
    faltando = {n: (copiadas[n], depois[n]) for n in copiadas if copiadas[n] != depois[n]}
    if faltando:
        raise MigracaoRecusada(f"contagem diferente (origem, destino): {faltando}")
    return copiadas


# ------------------------------------------------------------ linha de comando
def _do_env_deploy(nome: str) -> str:
    arquivo = RAIZ / ".env.deploy"
    if not arquivo.exists():
        return ""
    for linha in arquivo.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if linha.startswith(f"{nome}="):
            return linha.split("=", 1)[1].strip()
    return ""


def _url(nome: str) -> str:
    url = os.environ.get(nome, "").strip() or _do_env_deploy(nome)
    if not url:
        sys.exit(f"Falta {nome} (variavel de ambiente ou linha no .env.deploy).")
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql+psycopg://", 1)
    elif url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+psycopg://", 1)
    return url


def avisos_do_destino(url: str) -> list[str]:
    """O que na URL do Supabase costuma quebrar no Cloud Run."""
    u = make_url(url)
    host = u.host or ""
    avisos = []
    if host.startswith("db.") and host.endswith(".supabase.co"):
        avisos.append(
            "conexao DIRETA (db.<ref>.supabase.co) so responde por IPv6, e o Cloud Run sai "
            "por IPv4: use a do Session pooler (aws-N-<regiao>.pooler.supabase.com:5432)."
        )
    if host.endswith(".pooler.supabase.com") and u.port == 6543:
        avisos.append(
            "porta 6543 e o pooler em modo transacao, que nao aceita prepared statements; "
            "o app usa pool proprio: prefira a porta 5432 (modo sessao)."
        )
    if host.endswith(".pooler.supabase.com") and "." not in (u.username or ""):
        avisos.append("pelo pooler o usuario e postgres.<ref>, nao so postgres.")
    return avisos


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--substituir", action="store_true", help="apaga o destino antes de copiar")
    parser.add_argument("--conferir", action="store_true", help="so compara as contagens")
    args = parser.parse_args()

    url_origem, url_destino = _url("TUTORY_DATABASE_URL"), _url("TUTORY_SUPABASE_URL")
    if make_url(url_origem).host == make_url(url_destino).host:
        sys.exit("Origem e destino apontam para o mesmo servidor. Nada a fazer.")
    for aviso in avisos_do_destino(url_destino):
        print(f"AVISO: {aviso}")

    origem, destino = create_engine(url_origem), create_engine(url_destino)
    print(f"origem : {origem.url.render_as_string(hide_password=True)}")
    print(f"destino: {destino.url.render_as_string(hide_password=True)}")

    if args.conferir:
        la, ca = contar(origem), contar(destino)
        for nome in la:
            marca = "ok" if la[nome] == ca[nome] else "DIFERENTE"
            print(f"  {nome:<22} {la[nome]:>6} {ca[nome]:>6}  {marca}")
        sys.exit(0 if la == ca else 1)

    try:
        copiadas = copiar(origem, destino, substituir=args.substituir)
    except MigracaoRecusada as erro:
        sys.exit(f"Recusado: {erro}")
    for nome, n in copiadas.items():
        print(f"  copiou {n:>6} de {nome}")
    print(f"\n{sum(copiadas.values())} linhas copiadas e conferidas; RLS ligado nas tabelas.")
    print("O app ainda le o Neon. Para virar: troque TUTORY_DATABASE_URL no .env.deploy")
    print("pela do Supabase e rode scripts/deploy-cloudrun.ps1.")


if __name__ == "__main__":
    main()
