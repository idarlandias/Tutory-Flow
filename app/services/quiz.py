"""O que mostrar no quiz: a lista de assuntos, os que chegaram agora e o
proximo. Serve a tela Estudo e ao cartao do quiz na tela Hoje.
"""
from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import CartaoEstudo, Meta, Plano, ProvaEstudo
from app.services import conteudo as acervo
from app.services import estudo as motor
from app.services import temas

NOVIDADE = timedelta(days=10)


def posicoes(plano: Plano | None) -> dict[str, tuple[int, int]]:
    """Nome do assunto -> lugar dele na ordem em que o plano manda estudar."""
    if plano is None:
        return {}
    return {
        a.nome: (i, j)
        for i, d in enumerate(plano.edital.disciplinas)
        for j, a in enumerate(d.assuntos)
    }


def assuntos(db: Session, plano: Plano | None, com_cartoes: bool = True) -> list[dict]:
    """Todos os assuntos com conteudo, na ordem do plano, cada um com o ultimo
    quiz entregue. Os cartoes saem de uma consulta so: eram oitenta, uma por
    assunto, e na nuvem cada uma paga a viagem ate o banco."""
    ultimas = motor.ultimas_provas(db)
    lugar = posicoes(plano)
    fora = (len(lugar), 0)
    estados = {e.chave: e for e in db.scalars(select(CartaoEstudo))} if com_cartoes else {}
    itens = []
    for c in acervo.todos():
        prova: ProvaEstudo | None = ultimas.get(c.chave)
        itens.append(
            {
                "conteudo": c,
                "tema": temas.do_conteudo(c).chave,
                "prova": prova,
                "passou": bool(prova and motor.passou(prova)),
                "cartoes": motor.contar_cartoes(c, estados),
            }
        )
    # conteudo de pacote cobre varios assuntos: vale o que o plano manda antes
    itens.sort(
        key=lambda i: (
            min(lugar.get(n, fora) for n in i["conteudo"].assuntos),
            i["conteudo"].pacote,
            i["conteudo"].titulo,
        )
    )
    return itens


def novidades(itens: list[dict], hoje: date | None = None) -> list[dict]:
    """Quizzes que chegaram ha pouco e ainda nao foram feitos, os mais novos
    primeiro. A data e a de conferencia do conteudo. A leva grande que entrou
    de uma vez nao conta: novidade e o que veio depois dela."""
    hoje = hoje or date.today()
    datas = [i["conteudo"].conferido_em for i in itens]
    leva = max(set(datas), key=datas.count) if datas else ""
    novos = [
        i
        for i in itens
        if not i["prova"]
        and i["conteudo"].tem_mini
        and i["conteudo"].conferido_em > leva
        and hoje - date.fromisoformat(i["conteudo"].conferido_em) <= NOVIDADE
    ]
    novos.sort(key=lambda i: i["conteudo"].conferido_em, reverse=True)
    return novos[:6]


def seguinte(itens: list[dict]):
    """O primeiro da ordem do plano que ainda nao passou de 80%."""
    com_quiz = [i for i in itens if i["conteudo"].tem_mini]
    fila = [i for i in com_quiz if not i["passou"]] or com_quiz
    return fila[0]["conteudo"] if fila else None


def do_inicio(db: Session, plano: Plano | None, metas: list[Meta]) -> dict | None:
    """O quiz do cartao da tela Hoje, nesta ordem: o que ficou pela metade, o
    do assunto de hoje, o que chegou agora, o proximo da fila."""
    aberta = motor.ultima_aberta(db)
    if aberta:
        conteudo = acervo.por_chave(aberta.conteudo_chave)
        feitas = sum(1 for r in aberta.respostas if r.marcada)
        total = len(aberta.respostas)
        falta = "Falta ver o resultado" if feitas == total else f"{feitas} de {total} respondidas"
        return _cartao(conteudo, "Continuar o quiz", falta, aberta)
    itens = assuntos(db, plano, com_cartoes=False)
    por_chave = {i["conteudo"].chave: i for i in itens}
    for meta in metas:
        conteudo = acervo.por_assunto(meta.assunto.nome) if meta.assunto else None
        if conteudo and conteudo.tem_mini and not por_chave[conteudo.chave]["passou"]:
            return _cartao(conteudo, "Quiz do assunto de hoje")
    novos = novidades(itens)
    if novos:
        return _cartao(novos[0]["conteudo"], "Quiz novo")
    proximo = seguinte(itens)
    return _cartao(proximo, "Próximo quiz") if proximo else None


def _cartao(conteudo, rotulo: str, detalhe: str = "", aberta: ProvaEstudo | None = None) -> dict:
    return {
        "conteudo": conteudo,
        "tema": temas.do_conteudo(conteudo).chave,
        "rotulo": rotulo,
        "detalhe": detalhe or "10 questões comentadas",
        "aberta": aberta,
    }
