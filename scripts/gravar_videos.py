"""Grava no banco as videoaulas do YouTube aprovadas para cada assunto.

    .venv/Scripts/python scripts/gravar_videos.py caminho/para/videos.json --confirmar

O arquivo e uma lista de {"assunto", "chave", "video_id"}: a chave e a do
conteudo de estudo (a tela em que o video aparece) e o nome do assunto vira
o nome da aula. A lista fica fora do repositorio; aqui so mora o script.

O banco e o que o app enxerga (TUTORY_DATABASE_URL do .env, ou o SQLite
local). Sem --confirmar o script so mostra o que faria. Rodar de novo nao
duplica: video que ja esta na tela so tem o nome atualizado. Nada e apagado.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402


def linhas_do_arquivo(itens: list[dict], chaves_validas: set[str], nome=lambda texto: texto) -> list[dict]:
    """As linhas de `videos_conteudo`. Para tudo se um item nao serve: gravar
    pela metade deixaria assunto sem aula sem ninguem perceber."""
    from app.services.video import id_do_youtube

    linhas, vistos = [], set()
    for n, item in enumerate(itens, 1):
        chave, video = str(item.get("chave", "")).strip(), str(item.get("video_id", "")).strip()
        if chave not in chaves_validas:
            raise SystemExit(f"item {n}: nao existe conteudo de estudo com a chave {chave!r}")
        if id_do_youtube(video) != video:
            raise SystemExit(f"item {n}: {video!r} nao e um id de video do YouTube")
        if (chave, video) in vistos:
            raise SystemExit(f"item {n}: video repetido no mesmo conteudo ({chave})")
        vistos.add((chave, video))
        titulo = " ".join(str(nome(item.get("assunto", ""))).split())[:200]
        linhas.append({"conteudo_chave": chave, "video_id": video, "titulo": titulo})
    return linhas


def gravar(db: Session, linhas: list[dict]) -> tuple[int, int]:
    """Devolve (novos, atualizados)."""
    from app.models.apoio import VideoConteudo

    novos = atualizados = 0
    for linha in linhas:
        video = db.scalar(
            select(VideoConteudo).where(
                VideoConteudo.conteudo_chave == linha["conteudo_chave"],
                VideoConteudo.video_id == linha["video_id"],
            )
        )
        if video is None:
            db.add(VideoConteudo(**linha, atualizado_em=datetime.now()))
            novos += 1
        elif linha["titulo"] and video.titulo != linha["titulo"]:
            video.titulo, video.atualizado_em = linha["titulo"], datetime.now()
            atualizados += 1
    db.commit()
    return novos, atualizados


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("arquivo", type=Path)
    parser.add_argument("--confirmar", action="store_true", help="grava no banco")
    args = parser.parse_args()

    from app.database import SessionLocal, engine, init_db
    from app.routers.deps import _pt
    from app.services import conteudo as acervo

    itens = json.loads(args.arquivo.read_text(encoding="utf-8"))
    chaves = {str(i.get("chave", "")).strip() for i in itens}
    validas = {c for c in chaves if acervo.por_chave(c) is not None}
    linhas = linhas_do_arquivo(itens, validas, _pt)

    print(f"{len(linhas)} videos em {len({l['conteudo_chave'] for l in linhas})} telas de assunto")
    print(f"banco: {engine.url.render_as_string(hide_password=True)}")
    if not args.confirmar:
        print("Nada gravado. Rode de novo com --confirmar.")
        return
    init_db()
    with SessionLocal() as db:
        novos, atualizados = gravar(db, linhas)
    print(f"gravado: {novos} novos, {atualizados} com nome atualizado")


if __name__ == "__main__":
    main()
