# -*- coding: utf-8 -*-
"""Padrao de construcao das questoes nas 5 provas recentes da Consulpam.

A analise anterior contou ASSUNTO. Esta conta FORMA: como a banca pergunta.
Isso e treinavel de um jeito que a lista de assuntos nao e — saber que metade
das questoes pede a alternativa INCORRETA muda como se le a prova.

Mede, por prova e no agregado:
  - comando da questao (CORRETA / INCORRETA / EXCETO / completar / calcular)
  - uso de caso hipotetico contra pergunta direta
  - tamanho do enunciado (proxy de "questao contextualizada")
  - citacoes legais explicitas: qual lei, qual artigo
  - resolucoes do CONTRAN citadas por numero
  - alternativas no formato "assertivas I/II/III"
"""
import re
import sys
import io
from collections import Counter, defaultdict
from pathlib import Path

from pypdf import PdfReader

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

ROTULOS = {
    "consulpam-2024-prefeitura-de-guaraciaba-do-norte-ce-agente-municipal-de-transito-prova":
        ("2024 Guaraciaba", "AMT"),
    "consulpam-2024-prefeitura-de-guaraciaba-do-norte-ce-guarda-civil-municipal-prova":
        ("2024 Guaraciaba", "GCM"),
    "consulpam-2025-prefeitura-de-aquiraz-ce-guarda-civil-municipal-prova":
        ("2025 Aquiraz", "GCM"),
    "consulpam-2026-prefeitura-de-aquiraz-ce-agente-municipal-de-transito-e-transportes-urbanos-prova":
        ("2026 Aquiraz", "AMT"),
    "consulpam-2026-prefeitura-de-franco-da-rocha-sp-guarda-municipal-prova":
        ("2026 Franco da Rocha", "GM"),
}

COMANDOS = [
    ("INCORRETA / EXCETO / NAO",
     r"\bINCORRETA\b|\bEXCETO\b|\bN[ÃA]O\s+(?:[ée]|corresponde|constitui|se|pode|faz|est[áa])\b|\bINCORRETO\b"),
    ("CORRETA / CORRETAMENTE", r"\bCORRETA(?:MENTE)?\b|\bCORRETO\b"),
    ("assertivas I / II / III", r"\bI+\.\s|\bassertivas?\b|\bafirmativas?\b|\bsenten[çc]as? a seguir\b"),
    ("caso hipotetico", r"situa[çc][ãa]o hipot[ée]tica|caso hipot[ée]tico|considere (?:o|a) seguinte"),
    ("calculo", r"quantos?|calcule|determine|qual (?:o|a) (?:valor|total|resultado|m[ée]dia)"),
]

# so o que cai no edital 003/2026 de Jaguaribe
NO_EDITAL = {
    "PORT": r"texto|voc[áa]bulo|ora[çc][ãa]o|sujeito|verbo|crase|pronome|concord[âa]ncia|pontua[çc][ãa]o",
    "INFO": r"Windows|Linux|Excel|Word|navegador|malware|firewall|nuvem|internet|arquivo|sistema operacional",
    "MAT": r"porcentagem|regra de tr[êe]s|m[ée]dia|estat[íi]stica|conjunto|racioc[íi]nio l[óo]gico|propos",
    "CTB": r"tr[âa]nsito|CTB|9\.503|CONTRAN|condutor|ve[íi]culo|CNH|infra[çc][ãa]o|pedestre|sinaliza",
    "D.ADM": r"administra[çc][ãa]o p[úu]blica|ato administrativo|licita[çc][ãa]o|servidor p[úu]blico|"
             r"poder de pol[íi]cia|improbidade",
    "D.CONST": r"Constitui[çc][ãa]o|CF/88|art(?:igo)?\.? ?5[ºo°]|direitos e garantias|"
               r"seguran[çc]a p[úu]blica|nacionalidade|direitos pol[íi]ticos",
    "PENAL": r"C[óo]digo Penal|crime|peculato|furto|roubo|homic[íi]dio|les[ãa]o corporal|"
             r"corrup[çc][ãa]o (?:passiva|ativa)|desacato",
}
FORA = (r"13\.022|estatuto geral das guardas|\bECA\b|8\.069|estatuto do idoso|10\.741|"
        r"Maria da Penha|11\.340|direitos humanos|declara[çc][ãa]o universal|"
        r"lei org[âa]nica|munic[íi]pio de \w+ (?:foi|tem|possui)|\bLBI\b|13\.146|"
        r"[ée]tica no servi[çc]o p[úu]blico|c[óo]digo de [ée]tica")


def questoes(caminho):
    t = "\n".join((p.extract_text() or "") for p in PdfReader(caminho).pages)
    t = re.sub(r"[ \t]+", " ", t)
    marcas = [(int(m.group(1)), m.start(), m.end())
              for m in re.finditer(r"Quest[ãa]o\s*0*(\d{1,3})\b", t)]
    if not marcas:
        return {}
    esp = [m.start() for m in re.finditer(r"CONHECIMENTOS? ESPEC[ÍI]FICOS?", t, re.I)
           if m.start() > marcas[0][1]]
    corte = esp[0] if esp else None
    out = {}
    for i, (n, ini, fim) in enumerate(marcas):
        prox = marcas[i + 1][1] if i + 1 < len(marcas) else len(t)
        corpo = re.sub(r"\s+", " ", t[fim:prox]).strip()
        corpo = re.sub(r"\d+ CONCURSO P[ÚU]BLICO", " ", corpo)
        secao = "especificos" if (corte and ini > corte) else "gerais"
        if n not in out or len(corpo) > len(out[n][0]):
            out[n] = (corpo, secao)
    return out


def disciplina(texto):
    if re.search(FORA, texto, re.I):
        return None
    melhor, pontos = None, 0
    for d, pad in NO_EDITAL.items():
        p = len(set(m.group(0).lower() for m in re.finditer(pad, texto, re.I)))
        if p > pontos:
            melhor, pontos = d, p
    return melhor


comandos_tot = Counter()
comandos_ano = defaultdict(Counter)
tamanhos = defaultdict(list)
leis = Counter()
artigos = Counter()
resolucoes = Counter()
res_por_prova = defaultdict(set)
disc_por_prova = defaultdict(Counter)
fora_tot = Counter()
total = 0

for pdf in sorted(Path(sys.argv[1]).glob("*.pdf")):
    rot, cargo = ROTULOS[pdf.stem]
    etiqueta = f"{rot} · {cargo}"
    for n, (corpo, secao) in sorted(questoes(pdf).items()):
        total += 1
        tamanhos[etiqueta].append(len(corpo))
        for nome, pad in COMANDOS:
            if re.search(pad, corpo):
                comandos_tot[nome] += 1
                comandos_ano[etiqueta][nome] += 1
        if re.search(FORA, corpo, re.I):
            fora_tot[etiqueta] += 1
        d = disciplina(corpo)
        if d:
            disc_por_prova[etiqueta][d] += 1
        for m in re.finditer(r"Lei (?:n\.?[ºo°]? ?)?(\d{1,2}\.\d{3})", corpo):
            leis[m.group(1)] += 1
        for m in re.finditer(r"[Aa]rt(?:igo)?s?\.? ?(\d{1,3})", corpo):
            artigos[m.group(1)] += 1
        for m in re.finditer(r"[Rr]esolu[çc][ãa]o (?:do )?(?:CONTRAN )?n?\.? ?[ºo°]? ?(\d{2,3})", corpo):
            resolucoes[m.group(1)] += 1
            res_por_prova[m.group(1)].add(etiqueta)

print("=" * 78)
print(f"PADRAO ATUAL DA CONSULPAM — 5 provas de 2024 a 2026 · {total} questoes")
print("=" * 78)

print("\n--- COMO A BANCA PERGUNTA (questoes que usam cada construcao) ---")
for nome, _ in COMANDOS:
    c = comandos_tot[nome]
    print(f"  {nome:26} {c:>3}  {c / total:>5.0%}")

print("\n--- POR PROVA ---")
provas = sorted(tamanhos)
print(f"  {'prova':26} {'q':>3} {'enunciado':>10} {'INCORRETA':>10} {'caso':>6} {'fora edital':>12}")
for p in provas:
    n = len(tamanhos[p])
    med = sum(tamanhos[p]) // n
    print(f"  {p:26} {n:>3} {med:>9} c {comandos_ano[p]['INCORRETA / EXCETO / NAO']:>9} "
          f"{comandos_ano[p]['caso hipotetico']:>6} {fora_tot[p]:>11}")

print("\n--- DISCIPLINAS DO EDITAL, POR PROVA (questoes fora do edital ja descontadas) ---")
todas = sorted({d for c in disc_por_prova.values() for d in c})
print(f"  {'prova':26} " + " ".join(f"{d:>8}" for d in todas))
for p in provas:
    print(f"  {p:26} " + " ".join(f"{disc_por_prova[p][d]:>8}" for d in todas))

print("\n--- LEIS CITADAS POR NUMERO ---")
for lei, c in leis.most_common(12):
    print(f"  Lei {lei:<9} {c:>3}x")

print("\n--- RESOLUCOES DO CONTRAN CITADAS ---")
for r, c in resolucoes.most_common():
    print(f"  Res. {r:<5} {c:>2}x   {', '.join(sorted(res_por_prova[r]))}")

print("\n--- ARTIGOS MAIS CITADOS ---")
for a, c in artigos.most_common(18):
    print(f"  art. {a:<5} {c:>3}x")
