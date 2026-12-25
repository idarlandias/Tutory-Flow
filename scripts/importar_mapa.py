"""Gera app/dados/mapa_das_provas.yaml a partir do pacote da pagina de estudos.

    .venv/Scripts/python -m scripts.importar_mapa caminho/para/conteudo.json

O pacote (`conteudo.json`) NAO fica no repositorio: traz links do Drive do
usuario em outros campos. Daqui so saem tres coisas, nenhuma com link:

  - `datas_dos_editais`  -> `datas` (linha do tempo, em ordem dentro do grupo);
  - `bancas`             -> `bancas` (como cada banca cobra, as seis trocas e
                            os dois checklists);
  - `simulados[]`, so o cabecalho -> `provas` (questoes, alternativas, tempo e
    minimo por materia). As questoes ficam com scripts/importar_pacote.py.

`frase_com_erro` e `correcao` vem com <mark> e <b>. O arquivo guarda cada uma
como lista de trechos ({texto, destaque}) para a tela destacar a palavra
trocada sem imprimir HTML vindo de arquivo (nada de |safe).
"""
from __future__ import annotations

import html
import json
import re
import sys
from datetime import date
from pathlib import Path

import yaml

from scripts.importar_pacote import limpar

RAIZ = Path(__file__).resolve().parent.parent
DESTINO = RAIZ / "app" / "dados" / "mapa_das_provas.yaml"

_DESTAQUE = re.compile(r"<(mark|b)>(.*?)</\1>", flags=re.S)
_PROIBIDO = ("drive.google", "docs.google", "http://", "https://")


def trechos(texto: str) -> list[dict]:
    """"vale por <mark>2 anos</mark>." -> [{texto: "vale por "}, {texto:
    "2 anos", destaque: true}, {texto: "."}]. Os espacos nas bordas ficam:
    juntando os trechos tem que sair a frase inteira."""
    limpar(texto)  # recusa HTML que a conversao nao conhece
    saida: list[dict] = []
    fim = 0
    for achado in _DESTAQUE.finditer(texto):
        antes = texto[fim:achado.start()]
        if antes:
            saida.append({"texto": html.unescape(antes)})
        saida.append({"texto": html.unescape(achado.group(2)), "destaque": True})
        fim = achado.end()
    if texto[fim:]:
        saida.append({"texto": html.unescape(texto[fim:])})
    return saida


def _data(item: dict) -> dict:
    saida = {"de": date.fromisoformat(item["de"])}
    if item.get("ate"):
        saida["ate"] = date.fromisoformat(item["ate"])
    saida["titulo"] = limpar(item["titulo"])
    if item.get("detalhe"):
        saida["detalhe"] = limpar(item["detalhe"])
    saida["prova"] = limpar(item["prova"])
    return saida


def _prova(simulado: dict) -> dict:
    saida = {
        "id": simulado["id"],
        "nome": limpar(simulado["nome"]),
        "banca": limpar(simulado["banca"]),
        "alternativas": int(simulado["alternativas"]),
        "duracao_minutos": int(simulado["duracao_minutos"]),
        "regra": [
            {
                "materia": limpar(r["materia"]),
                "questoes": int(r["questoes"]),
                "pontos_cada": r["pontos_cada"],
                "minimo_de_acertos": int(r["minimo_de_acertos"]),
            }
            for r in simulado["regra"]
        ],
        "total_de_pontos": simulado["total_de_pontos"],
        "minimo_total": simulado["minimo_total"],
    }
    if simulado.get("observacao"):
        saida["observacao"] = limpar(simulado["observacao"])
    return saida


def converter(pacote: dict) -> dict:
    bancas = pacote["bancas"]
    return {
        "gerado_em": pacote.get("gerado_em"),
        "datas": [
            {
                "grupo": limpar(grupo["grupo"]),
                "itens": sorted((_data(i) for i in grupo["itens"]), key=lambda i: i["de"]),
            }
            for grupo in pacote["datas_dos_editais"]
        ],
        "provas": [_prova(s) for s in pacote["simulados"]],
        "bancas": {
            "aviso": limpar(bancas["aviso"]),
            "idib": [limpar(t) for t in bancas["IDIB"]],
            "consulpam": [limpar(t) for t in bancas["Consulpam"]],
            "seis_trocas": [
                {
                    "nome": limpar(t["nome"]),
                    "o_que_a_banca_faz": limpar(t["o_que_a_banca_faz"]),
                    "frase_com_erro": trechos(t["frase_com_erro"]),
                    "correcao": trechos(t["correcao"]),
                    "fonte": limpar(t["fonte"]),
                    "exemplo_conferido": bool(t.get("exemplo_conferido")),
                }
                for t in bancas["seis_trocas"]
            ],
            "em_cada_questao": [limpar(t) for t in bancas["em_cada_questao"]],
            "na_prova_inteira": [limpar(t) for t in bancas["na_prova_inteira"]],
        },
    }


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("uso: python -m scripts.importar_mapa caminho/para/conteudo.json")
    pacote = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    texto = yaml.safe_dump(converter(pacote), allow_unicode=True, sort_keys=False, width=100)
    # o repositorio e publico: se um link entrar no pacote nesses campos, a
    # geracao para aqui em vez de publicar
    for proibido in _PROIBIDO:
        if proibido in texto:
            raise SystemExit(f"o mapa sairia com '{proibido}': confira o pacote antes de gerar")
    cabecalho = (
        "# Gerado por scripts/importar_mapa.py a partir do pacote da pagina de estudos.\n"
        "# Nao edite na mao: rode o script de novo. Sem links: o repositorio e publico.\n"
    )
    DESTINO.parent.mkdir(parents=True, exist_ok=True)
    DESTINO.write_text(cabecalho + texto, encoding="utf-8", newline="\n")
    print(f"{DESTINO.relative_to(RAIZ)}: {sum(len(g['itens']) for g in converter(pacote)['datas'])} datas")


if __name__ == "__main__":
    main()
