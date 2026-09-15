"""Quanto do edital ja foi estudado e quanto falta.

Tres decisoes que mudam o numero que aparece na tela:

1. **A unidade e MINUTO, nao assunto.** "Normas gerais de circulacao" tem 7h e
   "Motoristas profissionais" tem 0,5h. Contar assunto trataria os dois como
   iguais e daria um percentual que sobe rapido no comeco e trava depois.

2. **Assunto so conta como concluido quando TODOS os blocos de teoria dele
   estao concluidos.** Um assunto de 7h quebrado em 7 blocos, com 1 feito,
   esta "em andamento" — nao esta estudado.

3. **Alem do percentual de tempo, existe o percentual de PONTOS.** Sao coisas
   diferentes: terminar Direito Penal (7,5h, 5 pontos) mexe pouco na nota;
   terminar Portugues (33h, 25 pontos) mexe muito. Quem estuda quer saber os
   dois, e o segundo e o que responde "estou perto de passar?".

O exercicio e contado a parte da teoria de proposito. Teoria concluida sem
exercicio feito e conhecimento nao testado, e a tela mostra isso separado em
vez de esconder na media.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Meta, Plano, StatusMeta, TipoMeta


@dataclass
class AssuntoCobertura:
    assunto: object
    minutos_total: int
    minutos_feitos: int
    exercicio_feito: bool

    @property
    def fracao(self) -> float:
        if not self.minutos_total:
            return 0.0
        return self.minutos_feitos / self.minutos_total

    @property
    def teoria_concluida(self) -> bool:
        return self.minutos_total > 0 and self.minutos_feitos >= self.minutos_total

    @property
    def situacao(self) -> str:
        """completo | teoria | andamento | zerado."""
        if self.teoria_concluida:
            return "completo" if self.exercicio_feito else "teoria"
        return "andamento" if self.minutos_feitos else "zerado"


def _por_assunto(db: Session, plano: Plano) -> dict[int, AssuntoCobertura]:
    metas = db.scalars(
        select(Meta).where(Meta.plano_id == plano.id, Meta.assunto_id.isnot(None))
    ).all()

    mapa: dict[int, AssuntoCobertura] = {}
    for disciplina in plano.edital.disciplinas:
        for assunto in disciplina.assuntos:
            mapa[assunto.id] = AssuntoCobertura(assunto, 0, 0, False)

    for meta in metas:
        alvo = mapa.get(meta.assunto_id)
        if alvo is None:
            continue
        if meta.tipo == TipoMeta.TEORIA:
            alvo.minutos_total += meta.minutos
            if meta.status == StatusMeta.CONCLUIDA:
                alvo.minutos_feitos += meta.minutos
        elif meta.tipo == TipoMeta.EXERCICIO:
            if meta.status == StatusMeta.CONCLUIDA:
                alvo.exercicio_feito = True
    return mapa


def _ritmo(plano: Plano, feitos: int, restantes: int, hoje: date) -> dict:
    """Projecao de termino pelo ritmo real ate agora.

    Devolve `confiavel: False` enquanto a amostra for curta demais — nos
    primeiros dias, um dia bom ou ruim distorce tudo, e uma data de termino
    calculada em cima disso seria chute com cara de previsao.
    """
    dias = (hoje - plano.data_inicio).days + 1
    prova = plano.edital.data_prova if plano.edital else None
    dias_ate_prova = (prova - hoje).days if prova else None

    if dias < 7 or not feitos:
        return {
            "confiavel": False,
            "dias_corridos": max(dias, 0),
            "dias_ate_prova": dias_ate_prova,
            "motivo": "menos de 7 dias de historico" if dias < 7 else "nada concluido ainda",
        }

    por_dia = feitos / dias
    dias_faltando = restantes / por_dia if por_dia else None
    termino = date.fromordinal(hoje.toordinal() + int(dias_faltando)) if dias_faltando else None

    # o plano ja distribuiu as metas ate uma data; o ritmo real diz se voce
    # vai chegar la antes ou depois disso
    folga = (prova - termino).days if (prova and termino) else None
    return {
        "confiavel": True,
        "dias_corridos": dias,
        "dias_ate_prova": dias_ate_prova,
        "minutos_por_dia": por_dia,
        "termino": termino,
        "folga": folga,
        "no_ritmo": folga is not None and folga >= 0,
    }


def panorama(db: Session, plano: Plano, hoje: date | None = None) -> dict:
    hoje = hoje or date.today()
    mapa = _por_assunto(db, plano)
    edital = plano.edital

    disciplinas = []
    tot_min = tot_feito = 0
    pontos_cobertos = 0.0
    tot_pontos = 0.0

    for disciplina in edital.disciplinas:
        itens = [mapa[a.id] for a in disciplina.assuntos if a.id in mapa]
        minutos = sum(i.minutos_total for i in itens)
        feitos = sum(i.minutos_feitos for i in itens)
        concluidos = sum(1 for i in itens if i.teoria_concluida)
        completos = sum(1 for i in itens if i.situacao == "completo")

        fracao = feitos / minutos if minutos else 0.0
        tot_min += minutos
        tot_feito += feitos
        tot_pontos += disciplina.pontos
        pontos_cobertos += disciplina.pontos * fracao

        disciplinas.append(
            {
                "disciplina": disciplina,
                "itens": sorted(
                    itens,
                    # o que falta primeiro, e dentro disso o mais incidente
                    key=lambda i: (i.teoria_concluida, -i.assunto.incidencia),
                ),
                "minutos": minutos,
                "feitos": feitos,
                "fracao": fracao,
                "assuntos": len(itens),
                "concluidos": concluidos,
                "completos": completos,
                "pontos_cobertos": disciplina.pontos * fracao,
            }
        )

    disciplinas.sort(key=lambda d: d["fracao"])

    faltando = [i for i in mapa.values() if not i.teoria_concluida]
    # Ordena por PONTO PREVISTO, nao por incidencia crua. Incidencia e a fatia
    # do assunto DENTRO da disciplina: 60% de Direito Penal (5 pontos) vale 3
    # pontos, enquanto 34% de Portugues (25 pontos) vale 8,5. Ordenar pela
    # incidencia poria o primeiro no topo e mandaria o estudo para o lugar
    # errado — o mesmo erro que a analise das provas ja cometeu uma vez.
    faltando.sort(key=lambda i: -i.assunto.pontos_previstos)

    return {
        "hoje": hoje,
        "minutos": tot_min,
        "feitos": tot_feito,
        "restantes": tot_min - tot_feito,
        "fracao": tot_feito / tot_min if tot_min else 0.0,
        "pontos_cobertos": pontos_cobertos,
        "total_pontos": tot_pontos,
        "fracao_pontos": pontos_cobertos / tot_pontos if tot_pontos else 0.0,
        "assuntos": len(mapa),
        "concluidos": sum(1 for i in mapa.values() if i.teoria_concluida),
        "completos": sum(1 for i in mapa.values() if i.situacao == "completo"),
        "disciplinas": disciplinas,
        "faltando": faltando,
        "ritmo": _ritmo(plano, tot_feito, tot_min - tot_feito, hoje),
    }
