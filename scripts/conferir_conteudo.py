"""Confere as citacoes de um conteudo de estudo contra o texto da fonte.

    python scripts/conferir_conteudo.py app/conteudo/ctb-normas-de-circulacao.yaml lei.htm

Para cada questao com `trecho`, verifica que a citacao aparece LITERALMENTE
no texto da lei e, quando a `base` cita um artigo, que ela esta dentro desse
artigo. A fonte e um arquivo baixado da pagina oficial (HTML do Planalto ou
texto puro); o script nao acessa a rede. Trecho riscado na pagina (revogado)
e descartado antes da busca.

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

ARTIGO = re.compile(r"Art\.? ?(\d+(?:-[A-Z])?)\s?[.ºo°]")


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
    marcas = [(m.start(), m.group(1)) for m in ARTIGO.finditer(texto)]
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
