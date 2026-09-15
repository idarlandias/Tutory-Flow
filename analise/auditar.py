# -*- coding: utf-8 -*-
"""Auditoria do classificador: mostra o que ele NAO pegou e o que ele rotulou.

Existe para eu conferir se o numero do ranking significa alguma coisa, em vez
de confiar no percentual so porque saiu formatado.
"""
import re
import sys
import io
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from taxonomia import TAXONOMIA  # noqa: E402
from reforco import REFORCO      # noqa: E402

for _t, _ps in REFORCO.items():
    TAXONOMIA.setdefault(_t, []).extend(_ps)

COMP = {t: [re.compile(p, re.I) for p in ps] for t, ps in TAXONOMIA.items()}

PROVAS_TRANSITO = (
    "2022-prefeitura-de-iraucuba-ce-agente-municipal-de-transito",
    "2024-prefeitura-de-guaraciaba-do-norte-ce-agente-municipal",
    "2024-semob-de-olinda-pe-agente-de-transito",
    "2026-prefeitura-de-aquiraz-ce-agente-municipal-de-transito",
)


def secoes(caminho):
    from pypdf import PdfReader
    t = "\n".join((p.extract_text() or "") for p in PdfReader(caminho).pages)
    t = re.sub(r"[ \t]+", " ", t)
    qs = [(int(m.group(1)), m.start(), m.end())
          for m in re.finditer(r"Quest[ãa]o\s*0*(\d{1,3})\b", t)]
    if not qs:
        return {}
    primeira = qs[0][1]
    marcas = [m.start() for m in re.finditer(r"CONHECIMENTOS? ESPEC[ÍI]FICOS?", t, re.I)
              if m.start() > primeira]
    corte = marcas[0] if marcas else None
    blocos = {}
    for i, (n, ini, fim) in enumerate(qs):
        prox = qs[i + 1][1] if i + 1 < len(qs) else len(t)
        corpo = t[fim:prox][:2600]
        secao = "especificos" if (corte and ini > corte) else "gerais"
        if n not in blocos or len(corpo) > len(blocos[n][0]):
            blocos[n] = (corpo, secao)
    return blocos


def classificar(texto, prefixos):
    placar = []
    for topico, regexes in COMP.items():
        if not topico.startswith(prefixos):
            continue
        p = sum(1 for r in regexes if r.search(texto))
        if p:
            placar.append((p, topico))
    if not placar:
        return {}
    topo = max(p for p, _ in placar)
    venc = [t for p, t in placar if p == topo]
    return {t: 1.0 / len(venc) for t in venc}


modo = sys.argv[2] if len(sys.argv) > 2 else "faltando"

for pdf in sorted(Path(sys.argv[1]).glob("*.pdf")):
    if not any(c in pdf.stem for c in PROVAS_TRANSITO):
        continue
    for n, (corpo, secao) in sorted(secoes(pdf).items()):
        if secao != "especificos":
            continue
        pesos = classificar(corpo, ("CTB",))
        limpo = re.sub(r"\s+", " ", corpo).strip()
        if modo == "faltando" and not pesos:
            print(f"[{pdf.stem[10:36]} Q{n}] {limpo[:150]}")
        elif modo == "rotulado" and pesos:
            rot = " + ".join(sorted(pesos))
            print(f"[{pdf.stem[10:32]} Q{n}] {rot}\n    {limpo[:120]}")
