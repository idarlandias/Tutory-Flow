"""Carrega no banco as aulas do curso ligadas a cada assunto do pacote.

    .venv/Scripts/python scripts/importar_aulas.py caminho/para/conteudo.json --confirmar

Os links sao do Drive pessoal do usuario. Por isso vao para a tabela
`aulas_conteudo` do banco, e nao para app/conteudo: o repositorio e publico.

O banco e o que o app enxerga (TUTORY_DATABASE_URL do .env, ou o SQLite
local). Sem --confirmar o script so mostra o que faria. Rodar de novo troca
as aulas dos assuntos do pacote pelas do arquivo; nao mexe em mais nada.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from sqlalchemy import delete  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from scripts.importar_pacote import limpar  # noqa: E402


def aulas_do_pacote(pacote: dict) -> list[dict]:
    """As aulas do pacote como linhas de `aulas_conteudo`."""
    linhas = []
    for assunto in pacote["assuntos"]:
        for ordem, aula in enumerate(assunto.get("aulas_estrategia") or []):
            linhas.append(
                {
                    "conteudo_chave": f"pacote-{assunto['id']}",
                    "ordem": ordem,
                    "aula": limpar(aula["aula"])[:200],
                    "o_que_ler": limpar(aula.get("o_que_ler") or ""),
                    "url": (aula.get("arquivo_no_drive") or "").strip()[:600],
                }
            )
    return linhas


def gravar(db: Session, linhas: list[dict]) -> int:
    from app.models.apoio import AulaConteudo

    chaves = {linha["conteudo_chave"] for linha in linhas}
    db.execute(delete(AulaConteudo).where(AulaConteudo.conteudo_chave.in_(chaves)))
    db.add_all(AulaConteudo(**linha) for linha in linhas)
    db.commit()
    return len(linhas)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("pacote", type=Path)
    parser.add_argument("--confirmar", action="store_true", help="grava no banco")
    args = parser.parse_args()

    linhas = aulas_do_pacote(json.loads(args.pacote.read_text(encoding="utf-8")))

    from app.database import SessionLocal, engine, init_db

    destino = engine.url.render_as_string(hide_password=True)
    print(f"{len(linhas)} aulas de {len({l['conteudo_chave'] for l in linhas})} assuntos")
    print(f"banco: {destino}")
    if not args.confirmar:
        print("Nada gravado. Rode de novo com --confirmar.")
        return
    init_db()  # cria a tabela se o app ainda nao subiu com ela
    with SessionLocal() as db:
        print(f"{gravar(db, linhas)} aulas gravadas.")


if __name__ == "__main__":
    main()
