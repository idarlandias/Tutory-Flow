"""Quiz pelo banco: confere um pacote JSON e grava em `quiz_pacotes`.

    python -m scripts.quiz_pacote conferir pacote.json
    python -m scripts.quiz_pacote sql pacote.json > gravar.sql
    python -m scripts.quiz_pacote gravar pacote.json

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
    return "simulado" if "duracao_minutos" in dados else "licao" if "ideias" in dados else "assunto"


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


def main(argumentos: list[str] | None = None) -> int:
    from app.services import pacotes

    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("acao", choices=["conferir", "sql", "gravar"])
    p.add_argument("arquivo", type=Path)
    a = p.parse_args(argumentos)
    dados = json.loads(a.arquivo.read_text(encoding="utf-8"))
    try:
        pronto = pacotes.conferir(tipo_de(dados), dados)
    except pacotes.PacoteInvalido as erro:
        print(f"RECUSADO: {erro}", file=sys.stderr)
        return 1
    if a.acao == "sql":
        print(sql_de(dados), end="")
        return 0
    a_conferir = sum(1 for q in pronto.questoes if not q.conferido)
    print(f"ok: {pronto.chave}, {len(pronto.questoes)} questoes, {a_conferir} a conferir")
    if a.acao == "gravar":
        from app.database import SessionLocal, init_db

        init_db()
        with SessionLocal() as db:
            pacotes.gravar(db, tipo_de(dados), dados)
            db.commit()
        print("gravado")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
