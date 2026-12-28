"""Quiz pelo banco: confere um pacote JSON e grava em `quiz_pacotes`.

    python -m scripts.quiz_pacote conferir pacote.json
    python -m scripts.quiz_pacote sql pacote.json > gravar.sql
    python -m scripts.quiz_pacote gravar pacote.json
    python -m scripts.quiz_pacote gravar pacotes/leva-1

Aceita um arquivo, varios ou uma pasta (todos os .json dela). Confere tudo
antes: com um pacote recusado, nada e gravado. Gravar de novo troca o pacote
pela versao nova e nao mexe no progresso de quem estuda.

`conferir` so valida, com as mesmas regras que o app usa ao ler. `sql` imprime
o comando para o editor do Supabase. `gravar` usa o banco do .env (o mesmo do
app). O quiz aparece na tela Estudo em ate 10 segundos, sem publicar de novo.

Formato: app/conteudo/_LEIAME.md, secao "Quiz pelo banco".
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def tipo_de(dados: dict) -> str:
    return "simulado" if "duracao_minutos" in dados else "assunto"


def sql_de(dados: dict) -> str:
    corpo = json.dumps(dados, ensure_ascii=False)
    if "$quiz$" in corpo:
        raise SystemExit("o texto $quiz$ nao pode aparecer no pacote")
    agora = "now() at time zone 'America/Sao_Paulo'"
    return (
        "insert into quiz_pacotes (chave, tipo, dados, ativo, criado_em, atualizado_em)\n"
        f"values ('{dados['chave']}', '{tipo_de(dados)}', $quiz${corpo}$quiz$, true, {agora}, {agora})\n"
        "on conflict (chave) do update set dados = excluded.dados, ativo = true, "
        "atualizado_em = excluded.atualizado_em;\n"
    )


def arquivos_de(caminhos: list[Path]) -> list[Path]:
    achados: list[Path] = []
    for c in caminhos:
        achados += sorted(c.rglob("*.json")) if c.is_dir() else [c]
    return achados


def main(argumentos: list[str] | None = None) -> int:
    from app.services import pacotes

    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("acao", choices=["conferir", "sql", "gravar"])
    p.add_argument("arquivo", type=Path, nargs="+", help="arquivo .json ou pasta")
    a = p.parse_args(argumentos)
    arquivos = arquivos_de(a.arquivo)
    if not arquivos:
        print("nenhum .json encontrado", file=sys.stderr)
        return 1

    lote: list[dict] = []
    vistas: dict[str, Path] = {}
    recusados = questoes = 0
    for arquivo in arquivos:
        dados = json.loads(arquivo.read_text(encoding="utf-8"))
        try:
            pronto = pacotes.conferir(tipo_de(dados), dados)
            if pronto.chave in vistas:
                raise pacotes.PacoteInvalido(f"{pronto.chave}: repetida em {vistas[pronto.chave]}")
        except pacotes.PacoteInvalido as erro:
            print(f"RECUSADO: {erro}", file=sys.stderr)
            recusados += 1
            continue
        vistas[pronto.chave] = arquivo
        lote.append(dados)
        questoes += len(pronto.questoes)
        if a.acao != "sql":
            a_conferir = sum(1 for q in pronto.questoes if not q.conferido)
            print(f"ok: {pronto.chave}, {len(pronto.questoes)} questoes, {a_conferir} a conferir")
    if recusados:
        print(f"{recusados} recusado(s); nada foi gravado", file=sys.stderr)
        return 1
    if a.acao == "sql":
        for dados in lote:
            print(sql_de(dados), end="")
        return 0
    print(f"total: {len(lote)} pacotes, {questoes} questoes")
    if a.acao == "gravar":
        from app.database import SessionLocal, init_db

        init_db()
        with SessionLocal() as db:
            for dados in lote:
                pacotes.gravar(db, tipo_de(dados), dados)
            db.commit()
        print("gravado")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
