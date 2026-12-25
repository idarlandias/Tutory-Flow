"""Mapa das provas: datas dos editais, minimos de cada prova e o jeito de cada
banca cobrar.

Os dados moram em app/dados/mapa_das_provas.yaml, gerado por
scripts/importar_mapa.py. Nao ha banco aqui: o arquivo e lido uma vez e fica
em memoria; o que muda de um dia para o outro (o que ja passou, quantos dias
faltam) e calculado a cada visita em `linha_do_tempo`.
"""
from __future__ import annotations

from datetime import date
from functools import lru_cache
from pathlib import Path

import yaml

from app.config import BASE_DIR

ARQUIVO = Path(BASE_DIR) / "app" / "dados" / "mapa_das_provas.yaml"


def _numero(valor) -> str:
    """2.5 -> "2,5"; 2 -> "2" (virgula decimal, sem zero sobrando)."""
    return f"{float(valor):g}".replace(".", ",")


@lru_cache(maxsize=1)
def carregar() -> dict:
    """Le e confere o arquivo. Erro de formato estoura aqui, com o nome do
    campo, em vez de virar tela pela metade."""
    dados = yaml.safe_load(ARQUIVO.read_text(encoding="utf-8"))
    for grupo in dados["datas"]:
        dias = [item["de"] for item in grupo["itens"]]
        if not all(isinstance(d, date) for d in dias):
            raise ValueError(f"data fora do formato AAAA-MM-DD em '{grupo['grupo']}'")
        if dias != sorted(dias):
            raise ValueError(f"datas fora de ordem em '{grupo['grupo']}'")
    for prova in dados["provas"]:
        for regra in prova["regra"]:
            regra["pontos"] = _numero(regra["questoes"] * regra["pontos_cada"])
            regra["pontos_cada_br"] = _numero(regra["pontos_cada"])
        prova["questoes"] = sum(r["questoes"] for r in prova["regra"])
        prova["total_de_pontos_br"] = _numero(prova["total_de_pontos"])
        prova["minimo_total_br"] = _numero(prova["minimo_total"])
    return dados


def _quando(de: date, ate: date | None) -> str:
    if not ate or ate == de:
        return de.strftime("%d/%m/%Y")
    if (de.year, de.month) == (ate.year, ate.month):
        return f"{de.day:02d} a {ate.strftime('%d/%m/%Y')}"
    return f"{de.strftime('%d/%m')} a {ate.strftime('%d/%m/%Y')}"


def _falta(dias: int) -> str:
    if dias == 0:
        return "é hoje"
    if dias == 1:
        return "é amanhã"
    return f"faltam {dias} dias"


def linha_do_tempo(hoje: date | None = None) -> list[dict]:
    """Os grupos de datas com a situacao de cada item no dia `hoje`:
    `passou`, `em_curso` (periodo aberto), `proximo` (so um: o primeiro que
    ainda nao passou, olhando todos os grupos) e o texto de quanto falta."""
    hoje = hoje or date.today()
    grupos = []
    por_vir = []
    for grupo in carregar()["datas"]:
        itens = []
        for bruto in grupo["itens"]:
            de, ate = bruto["de"], bruto.get("ate")
            fim = ate or de
            item = {
                **bruto,
                "quando": _quando(de, ate),
                "passou": fim < hoje,
                "em_curso": de <= hoje <= fim and fim != de,
                "proximo": False,
            }
            if item["passou"]:
                item["falta"] = "já passou"
            elif item["em_curso"]:
                resto = (fim - hoje).days
                item["falta"] = "termina hoje" if resto == 0 else f"em curso, até {fim.strftime('%d/%m')}"
            else:
                item["falta"] = _falta((de - hoje).days)
            if not item["passou"]:
                por_vir.append(item)
            itens.append(item)
        grupos.append({"grupo": grupo["grupo"], "itens": itens})
    if por_vir:
        min(por_vir, key=lambda i: i["de"])["proximo"] = True
    return grupos
