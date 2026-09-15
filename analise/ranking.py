# -*- coding: utf-8 -*-
"""Ranking de incidencia dos assuntos nas provas reais da Consulpam.

METODO
------
1. Extrai o texto de cada prova e corta em questoes pelo marcador "Questao NN".
2. Usa o marcador "CONHECIMENTOS ESPECIFICOS" da propria prova para separar os
   dois blocos. Isso evita ter que adivinhar a disciplina pela redacao.
3. Classifica cada questao por palavra-chave DENTRO do universo do seu bloco:
   - Especificos de AMT  -> CTB + Direito Adm + Direito Const + Penal
     (que e exatamente o recorte do edital 003/2026 de Jaguaribe)
   - Gerais              -> Portugues + Informatica + Matematica + Direito
4. Empate reparte o credito (0,5 + 0,5) em vez de eleger um vencedor
   arbitrario ou jogar a questao fora.

LIMITE CONHECIDO: e classificacao por palavra-chave, nao leitura. O percentual
de questoes sem padrao vem impresso no cabecalho de cada tabela — e a margem
de erro. Nao tratar as casas decimais como precisao real.
"""
import json
import re
import sys
import io
from collections import Counter, defaultdict
from pathlib import Path

from pypdf import PdfReader

sys.path.insert(0, str(Path(__file__).parent))
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from taxonomia import TAXONOMIA  # noqa: E402
from reforco import REFORCO      # noqa: E402

for _t, _ps in REFORCO.items():
    TAXONOMIA.setdefault(_t, []).extend(_ps)

COMP = {t: [re.compile(p, re.I) for p in ps] for t, ps in TAXONOMIA.items()}

AMT = (
    "2022-prefeitura-de-iraucuba-ce-agente-municipal-de-transito",
    "2024-prefeitura-de-guaraciaba-do-norte-ce-agente-municipal",
    "2024-semob-de-olinda-pe-agente-de-transito",
    "2026-prefeitura-de-aquiraz-ce-agente-municipal-de-transito",
)
# provas de nivel medio municipal cujo bloco de Conhecimentos Gerais tem a
# mesma composicao do edital de Jaguaribe (Portugues + Info + Mat + Dir)
MEDIO = AMT + (
    "2022-prefeitura-de-iraucuba-ce-guarda-municipal",
    "2023-prefeitura-de-olinda-pe-guarda-civil-municipal",
    "2024-prefeitura-de-guaraciaba-do-norte-ce-guarda-civil-municipal",
    "2025-prefeitura-de-aquiraz-ce-guarda-civil-municipal",
    "2026-prefeitura-de-franco-da-rocha-sp-guarda-municipal",
    "2024-prefeitura-de-guaraciaba-do-norte-ce-atendente-recepcionista",
    "2025-prefeitura-de-limoeiro-do-norte-ce-fiscal-ambiental",
    "2025-prefeitura-de-limoeiro-do-norte-ce-fiscal-de-controle-urbano",
    "2025-prefeitura-de-itapoa-sc-profissional-de-apoio-escolar",
)

ESPECIFICOS = ("CTB", "D.ADM", "D.CONST", "PENAL")
GERAIS = ("PORT", "INFO", "MAT", "D.ADM", "D.CONST")


def blocos_da_prova(caminho):
    t = "\n".join((p.extract_text() or "") for p in PdfReader(caminho).pages)
    t = re.sub(r"[ \t]+", " ", t)
    qs = [(int(m.group(1)), m.start(), m.end())
          for m in re.finditer(r"Quest[ãa]o\s*0*(\d{1,3})\b", t)]
    if not qs:
        return {}
    marcas = [m.start() for m in re.finditer(r"CONHECIMENTOS? ESPEC[ÍI]FICOS?", t, re.I)
              if m.start() > qs[0][1]]
    corte = marcas[0] if marcas else None
    out = {}
    for i, (n, ini, fim) in enumerate(qs):
        prox = qs[i + 1][1] if i + 1 < len(qs) else len(t)
        corpo = t[fim:prox][:2600]
        secao = "especificos" if (corte and ini > corte) else "gerais"
        if n not in out or len(corpo) > len(out[n][0]):
            out[n] = (corpo, secao)
    return out


def classificar(texto, prefixos):
    placar = [(sum(1 for r in rs if r.search(texto)), t)
              for t, rs in COMP.items() if t.startswith(prefixos)]
    placar = [(p, t) for p, t in placar if p]
    if not placar:
        return {}
    topo = max(p for p, _ in placar)
    venc = [t for p, t in placar if p == topo]
    return {t: 1.0 / len(venc) for t in venc}


def analisar(provas, secao_alvo, prefixos):
    cont = Counter()
    provas_com = defaultdict(set)
    total = sem = 0
    for pdf in sorted(Path(sys.argv[1]).glob("*.pdf")):
        if not any(c in pdf.stem for c in provas):
            continue
        for _, (corpo, secao) in blocos_da_prova(pdf).items():
            if secao != secao_alvo:
                continue
            total += 1
            pesos = classificar(corpo, prefixos)
            if not pesos:
                sem += 1
                continue
            for t, w in pesos.items():
                cont[t] += w
                provas_com[t].add(pdf.stem)
    return cont, provas_com, total, sem


def tabela(titulo, subtitulo, cont, provas_com, total, sem, n_provas):
    print(f"\n{'=' * 82}")
    print(titulo)
    print(subtitulo)
    print("=" * 82)
    cob = (total - sem) / total if total else 0
    print(f"questoes no bloco: {total} | com padrao: {total - sem} ({cob:.0%}) "
          f"| sem padrao: {sem}")
    print("-" * 82)
    base = sum(cont.values())
    print(f"{'assunto':50} {'peso':>6} {'%':>7} {'provas':>8}")
    for t, c in cont.most_common():
        print(f"{t:50} {c:>6.1f} {c / base:>6.1%} {len(provas_com[t]):>5}/{n_provas}")
    print(f"{'-' * 50} {base:>6.1f}")


c, p, t, s = analisar(AMT, "especificos", ESPECIFICOS)
tabela("BLOCO DE CONHECIMENTOS ESPECIFICOS",
       "4 provas de Agente Municipal de Transito (Iraucuba 2022, Guaraciaba 2024, "
       "Olinda/SEMOB 2024, Aquiraz 2026)", c, p, t, s, 4)

c2, p2, t2, s2 = analisar(MEDIO, "gerais", GERAIS)
tabela("BLOCO DE CONHECIMENTOS GERAIS",
       f"{len(MEDIO)} provas de nivel medio municipal da Consulpam (2022-2026)",
       c2, p2, t2, s2, len(MEDIO))

Path(sys.argv[2]).write_text(json.dumps({
    "especificos": {"contagem": dict(c), "total": t, "sem_padrao": s,
                    "provas": {k: sorted(v) for k, v in p.items()}},
    "gerais": {"contagem": dict(c2), "total": t2, "sem_padrao": s2,
               "provas": {k: sorted(v) for k, v in p2.items()}},
}, ensure_ascii=False, indent=1), encoding="utf-8")
