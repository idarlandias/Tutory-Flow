"""Os arts. 162 a 255 do CTB em linhas de tabela, sem resumir.

Cada celula e pedaco exato do artigo. O CTB escreve "Infração / Penalidade /
Medida administrativa" uma vez para varios incisos (art. 230, I a VI): o grupo
vale para todos os incisos acumulados desde o grupo anterior.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache

from app.leis.texto import ARTIGO, ROTULO, Artigo, Dispositivo, ler_fonte

CAMPOS = {"Infração": "natureza", "Penalidade": "penalidade", "Medida administrativa": "medida"}
NATUREZAS = ("gravíssima", "grave", "média", "leve")


@dataclass
class Linha:
    artigo: str
    inciso: str
    conduta: str
    natureza: str = ""
    penalidade: str = ""
    medida: str = ""
    ressalvas: list[str] = field(default_factory=list)  # paragrafos que mexem na regra

    @property
    def grau(self) -> str:
        """gravíssima | grave | média | leve, ou "" quando a lei remete a outro artigo."""
        achadas = [n for n in NATUREZAS if re.search(rf"\b{n}\b", self.natureza)]
        return achadas[0] if len(achadas) == 1 else ""


def _corpo(d: Dispositivo) -> str:
    texto = d.sem_notas
    inicio = (ARTIGO if d.tipo == "caput" else ROTULO).match(texto)
    return texto[inicio.end():].strip() if inicio else texto


def linhas_do_artigo(artigo: Artigo) -> list[Linha]:
    linhas: list[Linha] = []
    caput = ""
    abertas: list[Linha] = []
    fechando = False
    ressalvas: list[str] = []
    for d in artigo.dispositivos:
        if d.tipo == "caput":
            caput = _corpo(d)
            continue
        if d.endereco.startswith(("§", "parágrafo")):
            if d.tipo == "paragrafo" and not d.sem_vigor:
                ressalvas.append(d.endereco)
            continue
        if d.sem_vigor:
            continue
        if d.tipo == "inciso":
            if fechando:
                abertas, fechando = [], False
            linha = Linha(artigo.numero, d.endereco, _corpo(d))
            abertas.append(linha)
            linhas.append(linha)
        elif d.tipo == "campo":
            if not abertas:
                abertas = [Linha(artigo.numero, "", "")]
                linhas.append(abertas[0])
            fechando = True
            campo = CAMPOS[ROTULO.match(d.texto).group("campo").capitalize()]
            for linha in abertas:
                if not getattr(linha, campo):
                    setattr(linha, campo, _corpo(d))
        elif abertas:  # alinea ou item: completa o ultimo texto aberto
            alvo = abertas[-1]
            if fechando:
                ultimo = next(c for c in ("medida", "penalidade", "natureza") if getattr(alvo, c))
                for linha in abertas:
                    setattr(linha, ultimo, f"{getattr(linha, ultimo)} {d.sem_notas}")
            else:
                alvo.conduta = f"{alvo.conduta} {d.sem_notas}"
    for linha in linhas:
        linha.conduta = f"{caput} {linha.conduta}".strip()
        linha.ressalvas = ressalvas
    return linhas


@lru_cache(maxsize=1)
def tabela() -> tuple[Linha, ...]:
    fonte = ler_fonte("ctb-art-161-a-255.txt")
    return tuple(
        linha
        for artigo in fonte.artigos
        if artigo.numero != "161" and not artigo.vetado
        for linha in linhas_do_artigo(artigo)
    )
