"""Comandos para cadastrar e manter um concurso no Tutory.

Existe porque tudo isto vinha sendo feito com scripts improvisados, fora do
projeto. Um concurso novo nao deveria depender de alguem lembrar a sequencia
de passos nem de reescrever o mesmo codigo.

    python scripts/concurso.py listar
    python scripts/concurso.py importar seeds/meu-edital.yaml
    python scripts/concurso.py plano --edital Jaguaribe --nome "Reta final" \
        --inicio 2026-09-15 --limite 2026-11-24 --semana 210,210,210,210,210,240,120
    python scripts/concurso.py conferir

O que NAO e automatico, e nao da para prometer que seja: escrever o YAML. Ler
um edital exige julgamento — separar o que e oficial do que e estimativa,
decidir quantas questoes cada disciplina leva quando a banca nao diz, conferir
que a lista de assuntos bate com o anexo. Automatizar essa leitura produziria
um seed que parece certo e esta errado, que e o pior resultado possivel aqui.
Depois que o YAML existe, tudo o resto e um comando.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

import yaml  # noqa: E402
from sqlalchemy import func, select  # noqa: E402

from app.database import SessionLocal, init_db  # noqa: E402
from app.models import (  # noqa: E402
    Assunto,
    Disciplina,
    Edital,
    ItemChecklist,
    Meta,
    OpcoesPlano,
    Plano,
    StatusMeta,
)
from app.services import planner  # noqa: E402
from app.services.seed import (  # noqa: E402
    ProgressoEmRisco,
    importar_edital,
    restaurar_progresso,
    snapshot_progresso,
)

SEMANA = ["seg", "ter", "qua", "qui", "sex", "sab", "dom"]


def _edital_por_nome(db, trecho: str) -> Edital:
    achados = db.scalars(
        select(Edital).where(Edital.nome.ilike(f"%{trecho}%"))
    ).all()
    if not achados:
        raise SystemExit(f"Nenhum edital com '{trecho}' no nome. Use 'listar'.")
    if len(achados) > 1:
        nomes = "\n  ".join(e.nome for e in achados)
        raise SystemExit(f"'{trecho}' casa com mais de um edital:\n  {nomes}")
    return achados[0]


# --------------------------------------------------------------- listar
def cmd_listar(args) -> int:
    with SessionLocal() as db:
        editais = db.scalars(select(Edital).order_by(Edital.id)).all()
        if not editais:
            print("Nenhum edital importado. Rode 'importar'.")
            return 0
        for e in editais:
            assuntos = sum(len(d.assuntos) for d in e.disciplinas)
            horas = sum(a.horas_teoria for d in e.disciplinas for a in d.assuntos)
            prova = e.data_prova.strftime("%d/%m/%Y") if e.data_prova else "sem data"
            print(f"\n[{e.id}] {e.nome}")
            print(f"     prova {prova} · {e.total_questoes} questoes · {e.total_pontos} pontos")
            print(f"     {len(e.disciplinas)} disciplinas · {assuntos} assuntos · {horas:g}h")
            if e.cronograma:
                acoes = sum(1 for c in e.cronograma if c.acao)
                prov = sum(len(c.checklist) for c in e.cronograma)
                print(f"     cronograma: {len(e.cronograma)} eventos ({acoes} de acao) · {prov} providencias")
            for p in db.scalars(select(Plano).where(Plano.edital_id == e.id)).all():
                total = db.scalar(select(func.count(Meta.id)).where(Meta.plano_id == p.id))
                feitas = db.scalar(
                    select(func.count(Meta.id)).where(
                        Meta.plano_id == p.id, Meta.status != StatusMeta.PENDENTE
                    )
                )
                marca = "ativo" if p.ativo else "inativo"
                print(f"     plano [{p.id}] {p.nome!r} ({marca}) — {total} metas, {feitas} mexidas")
    return 0


# -------------------------------------------------------------- importar
def _guardar_snapshot(snapshot: list[dict], nome_edital: str) -> Path:
    """Grava o progresso em disco antes de qualquer delete.

    Fica fora do banco de proposito: o ponto e sobreviver a um banco que
    acabou de perder o plano.
    """
    pasta = RAIZ / "data" / "backups"
    pasta.mkdir(parents=True, exist_ok=True)
    apelido = "".join(c if c.isalnum() else "-" for c in nome_edital).strip("-")[:60]
    destino = pasta / f"progresso_{apelido}_{date.today():%Y%m%d}.json"
    destino.write_text(
        json.dumps(snapshot, indent=1, ensure_ascii=False, default=str),
        encoding="utf-8",
    )
    return destino


def cmd_importar(args) -> int:
    caminho = Path(args.arquivo)
    if not caminho.exists():
        raise SystemExit(f"Arquivo nao encontrado: {caminho}")

    with SessionLocal() as db:
        marcados_antes = db.scalar(
            select(func.count(ItemChecklist.id)).where(ItemChecklist.feito.is_(True))
        )

        # Antes de qualquer coisa destrutiva: fotografar o estudo feito. Se o
        # import recusar, o arquivo nao atrapalha; se for forcado, e o unico
        # jeito de trazer o progresso de volta depois.
        nome = yaml.safe_load(caminho.read_text(encoding="utf-8"))["edital"]["nome"]
        atual = db.scalar(select(Edital).where(Edital.nome == nome))
        backup = None
        if atual:
            snapshot = snapshot_progresso(db, atual)
            if snapshot:
                backup = _guardar_snapshot(snapshot, nome)
                print(f"progresso salvo em {backup.relative_to(RAIZ)}")

        try:
            edital = importar_edital(
                db, caminho, sobrescrever=True, forcar=args.forcar
            )
        except ProgressoEmRisco as erro:
            print(f"RECUSADO: {erro}", file=sys.stderr)
            if backup:
                print(f"O progresso ja esta salvo em {backup.relative_to(RAIZ)}.",
                      file=sys.stderr)
            return 1
        marcados_depois = db.scalar(
            select(func.count(ItemChecklist.id)).where(ItemChecklist.feito.is_(True))
        )
        assuntos = sum(len(d.assuntos) for d in edital.disciplinas)
        horas = sum(a.horas_teoria for d in edital.disciplinas for a in d.assuntos)

        print(f"importado: {edital.nome}")
        print(f"  {len(edital.disciplinas)} disciplinas · {assuntos} assuntos · {horas:g}h")
        print(f"  cronograma: {len(edital.cronograma)} eventos")
        print(f"  providencias marcadas preservadas: {marcados_depois} (eram {marcados_antes})")
        if marcados_depois < marcados_antes:
            print("  AVISO: alguma providencia marcada nao voltou — confira os titulos no YAML")
        if backup:
            print(f"  o plano foi apagado junto; depois de gerar o novo, rode:")
            print(f"    concurso.py restaurar --arquivo {backup.relative_to(RAIZ)}")
    return 0


# ------------------------------------------------------------- restaurar
def cmd_restaurar(args) -> int:
    caminho = Path(args.arquivo)
    if not caminho.exists():
        raise SystemExit(f"Arquivo nao encontrado: {caminho}")
    snapshot = json.loads(caminho.read_text(encoding="utf-8"))

    with SessionLocal() as db:
        plano = db.scalar(select(Plano).where(Plano.ativo.is_(True)))
        if plano is None:
            raise SystemExit("Nenhum plano ativo. Gere o plano antes de restaurar.")

        voltaram = restaurar_progresso(db, plano, snapshot)
        print(f"restaurado no plano [{plano.id}] {plano.nome!r}")
        print(f"  {voltaram} blocos remarcados como concluidos")
        sem_par = [
            i["assunto"]
            for i in snapshot
            if not db.scalar(
                select(func.count(Assunto.id))
                .join(Disciplina, Disciplina.id == Assunto.disciplina_id)
                .where(
                    Assunto.nome == i["assunto"],
                    Disciplina.edital_id == plano.edital_id,
                )
            )
        ]
        if sem_par:
            print(f"  {len(sem_par)} assuntos do backup nao existem mais no edital:")
            for nome in sorted(set(sem_par)):
                print(f"    - {nome}")
    return 0


# ----------------------------------------------------------------- plano
def cmd_plano(args) -> int:
    minutos = [int(x) for x in args.semana.split(",")]
    if len(minutos) != 7:
        raise SystemExit("--semana precisa de 7 numeros: seg,ter,qua,qui,sex,sab,dom")

    with SessionLocal() as db:
        edital = _edital_por_nome(db, args.edital)

        antigos = db.scalars(select(Plano).where(Plano.edital_id == edital.id)).all()
        for p in antigos:
            mexidas = db.scalar(
                select(func.count(Meta.id)).where(
                    Meta.plano_id == p.id, Meta.status != StatusMeta.PENDENTE
                )
            )
            if mexidas and not args.forcar:
                raise SystemExit(
                    f"O plano [{p.id}] {p.nome!r} tem {mexidas} metas ja concluidas ou "
                    "puladas.\nRefazer o plano apagaria esse historico. Use --forcar se "
                    "for mesmo isso que voce quer."
                )
            db.delete(p)
        db.flush()

        plano = Plano(
            edital_id=edital.id,
            nome=args.nome,
            data_inicio=date.fromisoformat(args.inicio),
            ativo=True,
            incluir_lei_seca=not args.sem_lei_seca,
            **{f"minutos_{dia}": m for dia, m in zip(SEMANA, minutos)},
        )
        db.add(plano)
        db.flush()
        db.refresh(plano)

        limite = date.fromisoformat(args.limite) if args.limite else None
        # Sem --revisao o plano sai como sempre saiu: revisoes completas e
        # nenhum lugar guardado para elas no calendario.
        if args.revisao:
            plano.opcoes = OpcoesPlano(
                ordem=args.ordem, minimo_semanal=not args.sem_minimo, revisao=args.revisao
            )
        metas, sobra = planner.gerar_plano(
            plano,
            limite=limite,
            modo=args.ordem,
            minimo_semanal=not args.sem_minimo,
            revisao=args.revisao,
        )
        for m in metas:
            db.add(m)
        db.commit()

        print(f"plano [{plano.id}] {plano.nome!r} criado")
        if metas:
            print(f"  {len(metas)} metas · {min(m.data for m in metas)} a {max(m.data for m in metas)}")
        else:
            # acontece quando a janela e curta demais para caber um bloco
            # sequer; sem esta guarda o min() de uma lista vazia estoura
            print("  NENHUMA meta coube na janela — a janela e curta demais")
        print(f"  {sum(minutos) / 60:g}h por semana")
        if sobra:
            print(f"  NAO COUBERAM {len(sobra)} blocos — aumente as horas ou estenda o limite:")
            for b in sobra[:5]:
                print(f"     {b.assunto.nome[:52]} ({b.tipo.value}, {b.minutos}min)")
            if len(sobra) > 5:
                print(f"     ... e mais {len(sobra) - 5}")
        else:
            print("  sobra 0 — tudo coube na janela")
    return 0


# -------------------------------------------------------------- conferir
def cmd_conferir(args) -> int:
    """Checagens que pegam os erros que ja aconteceram de verdade aqui."""
    problemas: list[str] = []
    with SessionLocal() as db:
        for edital in db.scalars(select(Edital).order_by(Edital.id)).all():
            rot = edital.nome[:40]
            questoes = sum(d.questoes for d in edital.disciplinas)
            pontos = sum(d.pontos for d in edital.disciplinas)
            if edital.total_questoes and questoes != edital.total_questoes:
                problemas.append(
                    f"{rot}: disciplinas somam {questoes} questoes, edital diz {edital.total_questoes}"
                )
            if edital.total_pontos and abs(pontos - edital.total_pontos) > 0.01:
                problemas.append(
                    f"{rot}: disciplinas somam {pontos:g} pontos, edital diz {edital.total_pontos}"
                )
            for d in edital.disciplinas:
                soma = sum(a.incidencia for a in d.assuntos)
                if soma and abs(soma - 100) > 2:
                    problemas.append(
                        f"{rot} / {d.nome[:28]}: incidencias somam {soma:g}%, deveriam somar 100"
                    )
            if edital.cronograma:
                itens = sorted(c.item for c in edital.cronograma)
                if itens != list(range(1, len(itens) + 1)):
                    problemas.append(f"{rot}: itens do cronograma fora de sequencia")

            for plano in db.scalars(
                select(Plano).where(Plano.edital_id == edital.id, Plano.ativo.is_(True))
            ).all():
                com_meta = {
                    m.assunto_id
                    for m in db.scalars(
                        select(Meta).where(Meta.plano_id == plano.id)
                    ).all()
                    if m.assunto_id
                }
                todos = {a.id for d in edital.disciplinas for a in d.assuntos}
                faltam = todos - com_meta
                if faltam:
                    nomes = db.scalars(
                        select(Assunto.nome).where(Assunto.id.in_(list(faltam)[:3]))
                    ).all()
                    problemas.append(
                        f"{rot} / plano {plano.nome!r}: {len(faltam)} assuntos sem meta "
                        f"({', '.join(n[:30] for n in nomes)}...)"
                    )

    if problemas:
        print(f"{len(problemas)} problema(s):")
        for p in problemas:
            print("  x", p)
        return 1
    print("tudo certo: totais fecham, incidencias somam 100%, todo assunto tem meta")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="concurso",
        description="Cadastra e mantem concursos no Tutory.",
    )
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("listar", help="mostra editais, planos e progresso").set_defaults(
        func=cmd_listar
    )

    pi = sub.add_parser("importar", help="le um YAML de seeds/ para o banco")
    pi.add_argument("arquivo")
    pi.add_argument(
        "--forcar",
        action="store_true",
        help="reimporta mesmo havendo estudo feito (apaga o plano; o progresso "
        "e salvo em data/backups/ e volta com 'restaurar')",
    )
    pi.set_defaults(func=cmd_importar)

    pr = sub.add_parser("restaurar", help="devolve o progresso salvo ao plano ativo")
    pr.add_argument("--arquivo", required=True, help="JSON gerado por 'importar'")
    pr.set_defaults(func=cmd_restaurar)

    pp = sub.add_parser("plano", help="gera o plano de estudo de um edital")
    pp.add_argument("--edital", required=True, help="trecho do nome do edital")
    pp.add_argument("--nome", required=True)
    pp.add_argument("--inicio", required=True, help="AAAA-MM-DD")
    pp.add_argument("--limite", help="AAAA-MM-DD; sem isto, vai ate a data da prova")
    pp.add_argument(
        "--semana",
        default="120,120,120,120,120,180,0",
        help="minutos por dia: seg,ter,qua,qui,sex,sab,dom",
    )
    pp.add_argument("--sem-lei-seca", action="store_true")
    pp.add_argument(
        "--ordem",
        choices=[planner.MODO_RODIZIO, planner.MODO_TRILHA],
        default=planner.MODO_RODIZIO,
        help="rodizio intercala pelo peso; trilha fecha uma disciplina antes da seguinte",
    )
    pp.add_argument(
        "--revisao",
        choices=[planner.REVISAO_COMPLETA, planner.REVISAO_ENXUTA],
        default=None,
        help=(
            "completa = tres revisoes por bloco; enxuta = tres por assunto. Com esta "
            "opcao o plano ja guarda no calendario o tempo das revisoes; sem ela, "
            "enche todo dia so com materia nova (comportamento antigo)"
        ),
    )
    pp.add_argument(
        "--sem-minimo",
        action="store_true",
        help="na trilha, deixa as disciplinas paralelas para o fim em vez da cota semanal",
    )
    pp.add_argument(
        "--forcar",
        action="store_true",
        help="refaz o plano mesmo havendo metas concluidas (apaga o historico)",
    )
    pp.set_defaults(func=cmd_plano)

    sub.add_parser("conferir", help="checa totais, incidencias e cobertura").set_defaults(
        func=cmd_conferir
    )

    args = ap.parse_args(argv)
    init_db()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
