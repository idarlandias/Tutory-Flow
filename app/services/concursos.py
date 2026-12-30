"""Os concursos lado a lado: contagem regressiva, regra de cada prova e o
que e materia comum ou exclusiva de cada banca.

A parte "comum x exclusivo" sai das etiquetas da trilha. Cada assunto do seed
da trilha comeca a nota do material com as provas a que serve — "[J+T+G]",
"[T]" — e a letra e a `sigla` da ficha de cada concurso. A etiqueta mora na
nota, e nao numa coluna, porque o app nao tem migracao.
"""
from __future__ import annotations

import re
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Assunto, Disciplina, Edital, EventoCronograma, FichaConcurso

ETIQUETA = re.compile(r"^\s*\[([A-Z](?:\+[A-Z])*)\]\s*")


def etiquetas(nota: str | None) -> list[str]:
    """Letras das provas a que o assunto serve. Lista vazia = sem etiqueta."""
    achado = ETIQUETA.match(nota or "")
    return achado.group(1).split("+") if achado else []


def nota_sem_etiqueta(nota: str | None) -> str:
    return ETIQUETA.sub("", nota or "", count=1).strip()


def fichas(db: Session) -> list[FichaConcurso]:
    """Fichas em ordem de prova: quem vem primeiro aparece primeiro."""
    todas = list(
        db.scalars(select(FichaConcurso).join(Edital, Edital.id == FichaConcurso.edital_id))
    )
    todas.sort(key=lambda f: (f.edital.data_prova or date.max, _hora(f.horario), f.id))
    return todas


def horarios_da_prova(db: Session, edital: Edital, dia: date | None) -> list[FichaConcurso]:
    """Fichas com horario para o dia da prova mostrado no cronograma.

    O horario vem da ficha de cada concurso, nunca escrito na tela: o edital
    de Jaguaribe trocou a prova da tarde para a manha e um texto fixo ficaria
    ensinando o horario velho. Num plano de um concurso so, vale a ficha dele;
    num plano que junta varios, valem as provas daquele dia. Sem ficha, a tela
    nao mostra horario nenhum.
    """
    todas = [f for f in fichas(db) if f.horario]
    propria = [f for f in todas if f.edital_id == edital.id]
    if propria:
        return propria
    if dia is None:
        return []
    return [f for f in todas if f.edital.data_prova == dia]


def _hora(horario: str) -> int:
    """Hora de inicio da prova, para a da manha vir antes da da tarde.

    Ordenar o texto poria "14h" antes de "8h".
    """
    achado = re.match(r"\s*(\d{1,2})", horario or "")
    return int(achado.group(1)) if achado else 99


def painel(db: Session, hoje: date | None = None) -> list[dict]:
    """Um cartao por concurso, com o que a tela precisa ja calculado."""
    hoje = hoje or date.today()
    cartoes = []
    for ficha in fichas(db):
        edital = ficha.edital
        prova = edital.data_prova
        inscricao = ficha.inscricao_ate
        cartoes.append(
            {
                "ficha": ficha,
                "edital": edital,
                "dias": (prova - hoje).days if prova else None,
                "dias_inscricao": (inscricao - hoje).days if inscricao else None,
                "estrutura": ficha.estrutura,
                "ponto_por_questao": (
                    edital.total_pontos / edital.total_questoes
                    if edital.total_questoes
                    else None
                ),
            }
        )
    return cartoes


def proximos_prazos(db: Session, hoje: date | None = None, quantos: int = 6) -> list[dict]:
    """Proximas datas dos cronogramas, juntando os concursos.

    Os dois cargos de Itaitinga tem o mesmo cronograma: evento igual vira
    uma linha so, com os dois nomes.
    """
    hoje = hoje or date.today()
    juntos: dict[tuple, dict] = {}
    for ficha in fichas(db):
        eventos = db.scalars(
            select(EventoCronograma)
            .where(EventoCronograma.edital_id == ficha.edital_id)
            .order_by(EventoCronograma.inicio, EventoCronograma.item)
        )
        for evento in eventos:
            ultimo_dia = evento.fim or evento.inicio
            if ultimo_dia < hoje:
                continue
            chave = (evento.inicio, evento.fim, evento.titulo)
            linha = juntos.setdefault(
                chave,
                {
                    "titulo": evento.titulo,
                    "inicio": evento.inicio,
                    "fim": evento.fim,
                    "acao": False,
                    "aberto": evento.inicio <= hoje,
                    "dias": max(0, (evento.inicio - hoje).days),
                    "dias_fim": (ultimo_dia - hoje).days,
                    "fichas": [],
                },
            )
            linha["acao"] = linha["acao"] or evento.acao
            linha["fichas"].append(ficha)
    ordenados = sorted(juntos.values(), key=lambda e: (e["inicio"], e["titulo"]))
    return ordenados[:quantos]


def edital_da_trilha(db: Session, preferido: Edital | None = None) -> Edital | None:
    """O edital cujos assuntos tem etiqueta. Se o plano ativo e trilha, e ele."""
    linhas = db.execute(
        select(Disciplina.edital_id, Assunto.material_nota)
        .join(Assunto, Assunto.disciplina_id == Disciplina.id)
        .where(Assunto.material_nota.like("[%"))
    ).all()
    contagem: dict[int, int] = {}
    for edital_id, nota in linhas:
        if etiquetas(nota):
            contagem[edital_id] = contagem.get(edital_id, 0) + 1
    if not contagem:
        return None
    if preferido is not None and preferido.id in contagem:
        return preferido
    return db.get(Edital, max(contagem, key=lambda i: (contagem[i], -i)))


def comparativo(db: Session, preferido: Edital | None = None) -> dict | None:
    """O que e comum entre as bancas e o que e so de cada uma.

    Um assunto e "comum" quando serve a provas de bancas diferentes. Se so
    serve a provas de uma banca, e exclusivo dela — mesmo que sirva a dois
    cargos dessa banca.
    """
    trilha = edital_da_trilha(db, preferido)
    if trilha is None:
        return None

    por_sigla = {f.sigla: f for f in fichas(db) if f.sigla}
    grupos: dict[str, dict] = {
        "comum": {
            "chave": "comum",
            "titulo": "Comum às bancas",
            "resumo": "Estuda uma vez, vale em mais de uma prova.",
            "cor": "#10b981",
        }
    }
    for ficha in por_sigla.values():
        banca = ficha.edital.banca or ficha.apelido
        grupos.setdefault(
            banca,
            {
                "chave": banca,
                "titulo": f"Só {banca}",
                "resumo": "",
                "cor": ficha.cor,
            },
        )
    for grupo in grupos.values():
        grupo.update({"assuntos": 0, "horas": 0.0, "disciplinas": []})

    tres = 0
    total_horas = 0.0
    for disciplina in trilha.disciplinas:
        por_grupo: dict[str, list[dict]] = {}
        for assunto in disciplina.assuntos:
            siglas = etiquetas(assunto.material_nota)
            bancas = {
                (por_sigla[s].edital.banca or por_sigla[s].apelido)
                for s in siglas
                if s in por_sigla
            }
            if not bancas:
                continue
            chave = "comum" if len(bancas) > 1 else next(iter(bancas))
            if len(siglas) == len(por_sigla) and len(por_sigla) > 2:
                tres += 1
            total_horas += assunto.horas_teoria
            grupos[chave]["assuntos"] += 1
            grupos[chave]["horas"] += assunto.horas_teoria
            por_grupo.setdefault(chave, []).append(
                {
                    "nome": assunto.nome,
                    "horas": assunto.horas_teoria,
                    "fichas": [por_sigla[s] for s in siglas if s in por_sigla],
                }
            )
        for chave, itens in por_grupo.items():
            grupos[chave]["disciplinas"].append(
                {"nome": disciplina.nome, "cor": disciplina.cor, "itens": itens}
            )

    lista = [g for g in grupos.values() if g["assuntos"]]
    for grupo in lista:
        grupo["fatia"] = (grupo["horas"] / total_horas * 100) if total_horas else 0
        if not grupo["resumo"]:
            provas = [
                f.apelido
                for f in por_sigla.values()
                if (f.edital.banca or f.apelido) == grupo["chave"]
            ]
            grupo["resumo"] = "Cai só em: " + ", ".join(provas) + "."
    return {
        "edital": trilha,
        "grupos": lista,
        "total_horas": total_horas,
        "total_assuntos": sum(g["assuntos"] for g in lista),
        "nas_tres": tres,
        "fichas": list(por_sigla.values()),
    }
