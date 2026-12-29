"""Videoaula do YouTube ligada ao conteudo: le o link colado e acha o id.

So o id sai daqui. Ele tem formato fixo (11 caracteres de letra, numero, "-"
ou "_"), entao o que vai para o endereco do player nunca e texto livre.
"""
from __future__ import annotations

import re
from urllib.parse import parse_qs, urlparse

_ID = re.compile(r"[A-Za-z0-9_-]{11}")
_CASAS = {"youtube.com", "m.youtube.com", "music.youtube.com", "youtube-nocookie.com"}
_CAMINHOS = ("embed", "shorts", "live", "v")


def id_do_youtube(link: str) -> str | None:
    """O id do video num link do YouTube, ou None se o texto nao for um."""
    link = (link or "").strip()
    if not link:
        return None
    if _ID.fullmatch(link):  # colou so o id
        return link
    if "://" not in link:
        link = "https://" + link
    try:
        partes = urlparse(link)
    except ValueError:
        return None
    casa = (partes.hostname or "").lower().removeprefix("www.")
    pedacos = [x for x in partes.path.split("/") if x]
    if casa == "youtu.be":
        candidato = pedacos[0] if pedacos else ""
    elif casa in _CASAS:
        if pedacos[:1] == ["watch"]:
            candidato = (parse_qs(partes.query).get("v") or [""])[0]
        elif len(pedacos) >= 2 and pedacos[0] in _CAMINHOS:
            candidato = pedacos[1]
        else:
            candidato = ""
    else:
        return None
    return candidato if _ID.fullmatch(candidato) else None
