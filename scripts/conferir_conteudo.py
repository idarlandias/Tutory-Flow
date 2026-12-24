"""Confere as citacoes de um conteudo de estudo contra o texto da fonte.

    python scripts/conferir_conteudo.py app/conteudo/ctb-normas-de-circulacao.yaml lei.htm

Para cada questao com `trecho`, verifica que a citacao aparece LITERALMENTE
no texto da fonte e, quando a `base` cita um artigo ("art. 29"), uma Base do
Acordo Ortografico ("Base IX") ou um item numerado de manual ("item 11.9.1"),
que ela esta dentro desse artigo, dessa Base ou desse item. A fonte e um
arquivo baixado da pagina oficial (HTML do Planalto ou texto puro; PDF passa
antes por `pdftotext -layout`); o script nao acessa a rede. Trecho riscado na
pagina (revogado) e descartado antes da busca.

E esta conferencia que autoriza escrever `conferido_em` no arquivo. Ela pega
citacao inventada, artigo trocado e lei alterada; nao pega enunciado mal
escrito — isso continua sendo leitura humana.
"""
from __future__ import annotations

import html
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services.conteudo import ler_arquivo  # noqa: E402

# "Art. 1º", "Art. 10.", "Art. 24-A." e tambem "Art. 7o-A." (ordinal antes do
# sufixo): sem o segundo caso o art. 7º-A seria lido como outro art. 7º.
ARTIGO = re.compile(
    r"Art\.? ?(\d+)\s?(?:[ºo°](?![a-zà-ú])\s?(-[A-Z](?![A-Za-zÀ-ú]))?|(-[A-Z])?\s?\.)"
)
BASE = re.compile(r"Base ([IVXL]+)\b")
# So o titulo da Base ("Base IX Da acentuacao..."): a nota explicativa no fim
# do decreto cita as Bases de novo ("Base IX, 3º") e nao pode contar.
TITULO_DE_BASE = re.compile(r"Base ([IVXL]+) D[aeo]s? ")
# Item numerado de manual: a `base` diz "item 11.9.1" e, na fonte, o titulo e
# "11.9.1 Virgula" (numero, espaco, maiuscula).
ITEM = re.compile(r"\bitem (\d+(?:\.\d+)+)")
TITULO_DE_ITEM = re.compile(r"(?<![\d.])(\d+\.\d+(?:\.\d+)?) (?=[A-ZÀ-Ú])")


def texto_da_fonte(caminho: Path) -> str:
    bruto = caminho.read_bytes()
    try:
        texto = bruto.decode("utf-8")
    except UnicodeDecodeError:
        texto = bruto.decode("cp1252", errors="replace")
    if "<" in texto and ">" in texto:
        texto = re.sub(r"(?is)<(script|style).*?</\1>", " ", texto)
        texto = re.sub(r"(?is)<(strike|s|del)\b.*?</\1>", " ", texto)
        texto = re.sub(r"(?s)<[^>]+>", " ", texto)
        texto = html.unescape(texto)
    texto = "\n".join(linha for linha in texto.splitlines() if not linha.startswith("#"))
    return " ".join(texto.replace("\xa0", " ").split())


def artigos(texto: str) -> dict[str, str]:
    """Numero do artigo -> texto do artigo (ate o comeco do proximo)."""
    marcas = [
        (m.start(), m.group(1) + (m.group(2) or m.group(3) or ""))
        for m in ARTIGO.finditer(texto)
    ]
    return _partes(texto, marcas)


def bases(texto: str) -> dict[str, str]:
    """Numero da Base (Acordo Ortografico) -> texto da Base."""
    return _partes(texto, [(m.start(), m.group(1)) for m in TITULO_DE_BASE.finditer(texto)])


def itens(texto: str) -> dict[str, str]:
    """Numero do item ("11.9.1") -> texto do item, ate o titulo do proximo."""
    return _partes(texto, [(m.start(), m.group(1)) for m in TITULO_DE_ITEM.finditer(texto)])


def _partes(texto: str, marcas: list[tuple[int, str]]) -> dict[str, str]:
    partes: dict[str, str] = {}
    for (inicio, numero), (fim, _) in zip(marcas, marcas[1:] + [(len(texto), "")]):
        # a primeira ocorrencia e o proprio artigo; as outras sao remissoes
        partes.setdefault(numero, "")
        if len(texto[inicio:fim]) > len(partes[numero]):
            partes[numero] = texto[inicio:fim]
    return partes


def conferir(conteudo, fonte: str) -> list[str]:
    """Problemas nas citacoes de `conteudo` contra o texto `fonte` (ja sem
    marcacao e com espaco simples). Lista vazia = tudo conferido."""
    por_artigo = artigos(fonte)
    por_base = bases(fonte)
    por_item = itens(fonte)
    problemas: list[str] = []
    for q in conteudo.questoes:
        ident = q.chave.split("/")[1]
        if not q.trecho:
            problemas.append(f"{ident}: sem trecho")
            continue
        if q.trecho not in fonte:
            problemas.append(f"{ident}: trecho NAO esta na fonte: {q.trecho[:60]!r}")
            continue
        citado = re.search(r"art\. (\d+(?:-[A-Z])?)", q.base)
        if citado and q.trecho not in por_artigo.get(citado.group(1), ""):
            problemas.append(f"{ident}: trecho existe, mas fora do art. {citado.group(1)} ({q.base})")
        na_base = BASE.search(q.base)
        if na_base and q.trecho not in por_base.get(na_base.group(1), ""):
            problemas.append(f"{ident}: trecho existe, mas fora da Base {na_base.group(1)} ({q.base})")
        no_item = ITEM.search(q.base)
        if no_item and q.trecho not in por_item.get(no_item.group(1), ""):
            problemas.append(f"{ident}: trecho existe, mas fora do item {no_item.group(1)} ({q.base})")
    return problemas


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    conteudo = ler_arquivo(Path(argv[0]))
    problemas = conferir(conteudo, texto_da_fonte(Path(argv[1])))

    letras = Counter(q.correta for q in conteudo.questoes)
    print(f"{conteudo.chave}: {len(conteudo.questoes)} questoes, {len(conteudo.cartoes)} cartoes")
    print("gabarito por letra:", dict(sorted(letras.items())))
    for problema in problemas:
        print("  PROBLEMA:", problema)
    print("citacoes conferidas" if not problemas else f"{len(problemas)} problema(s)")
    return 1 if problemas else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
