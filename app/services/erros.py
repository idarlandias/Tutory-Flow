"""Caderno de erros: o que errei, por que, e o que ainda nao revisei.

Tres decisoes mudam o que a tela diz:

1. **A fila de revisao vem antes da estatistica.** Caderno de erros que nao
   se revisa e diario de frustracao. Entao o topo da tela nao e um grafico
   bonito, e a lista do que esta vencido para rever.

2. **Assunto se ordena por PONTO EM JOGO, nao por numero de erros.** Oito
   erros em Fonologia (0 incidencia, 25 pontos de Portugues) importam menos
   que dois em Licitacoes (30% de 12,5 pontos). E o mesmo erro de peso que a
   analise das provas ja cometeu uma vez e a tela de cobertura corrigiu.

3. **O motivo e o que gera acao.** "Errei 6 de 10" devolve um numero;
   "errei 4 por desatencao" devolve uma mudanca de comportamento. Por isso o
   resumo por motivo fica ao lado do resumo por assunto, e cada motivo carrega
   o conserto que lhe cabe.

A revisao usa intervalo fixo e curto (3 dias), nao espacado: erro recente e
justamente o que ainda nao assentou, e esticar o intervalo aqui deixaria
passar o que mais precisa voltar.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import CONSERTO_DO_MOTIVO, Erro, MotivoErro, Plano

# Dias ate um erro voltar para a fila. Curto de proposito: ver mais de uma vez
# na primeira semana e o que separa "anotei" de "aprendi".
DIAS_PARA_REVER = 3


@dataclass
class AssuntoErros:
    assunto: object
    erros: list[Erro] = field(default_factory=list)

    @property
    def total(self) -> int:
        return len(self.erros)

    @property
    def a_rever(self) -> int:
        return sum(1 for e in self.erros if _vencido(e))

    @property
    def pontos_previstos(self) -> float:
        return getattr(self.assunto, "pontos_previstos", 0.0) or 0.0

    @property
    def risco(self) -> float:
        """Ponto em jogo x erros. E por este numero que a lista se ordena.

        Multiplicar em vez de so somar erros evita que um assunto que nao cai
        suba no ranking so porque voce resolveu muita questao dele.
        """
        return self.pontos_previstos * self.total


def _vencido(erro: Erro) -> bool:
    base = erro.revisado_em.date() if erro.revisado_em else erro.data
    return (date.today() - base).days >= DIAS_PARA_REVER


def listar(db: Session, plano: Plano) -> list[Erro]:
    return list(
        db.scalars(
            select(Erro)
            .where(Erro.plano_id == plano.id)
            .order_by(Erro.data.desc(), Erro.id.desc())
        )
    )


def panorama(db: Session, plano: Plano) -> dict:
    erros = listar(db, plano)

    por_assunto: dict[int, AssuntoErros] = {}
    for erro in erros:
        if erro.assunto is None:
            continue
        alvo = por_assunto.setdefault(erro.assunto_id, AssuntoErros(erro.assunto))
        alvo.erros.append(erro)

    ranking = sorted(por_assunto.values(), key=lambda a: (-a.risco, -a.total))

    por_motivo = []
    for motivo in MotivoErro:
        do_motivo = [e for e in erros if e.motivo == motivo]
        if do_motivo:
            por_motivo.append(
                {
                    "motivo": motivo,
                    "quantos": len(do_motivo),
                    "fatia": len(do_motivo) / len(erros),
                    "conserto": CONSERTO_DO_MOTIVO[motivo],
                }
            )
    por_motivo.sort(key=lambda m: -m["quantos"])

    a_rever = [e for e in erros if _vencido(e)]
    # o mais antigo primeiro: quem ficou mais tempo parado e quem mais escapou
    a_rever.sort(key=lambda e: (e.revisado_em or e.data, e.id))

    return {
        "erros": erros,
        "total": len(erros),
        "a_rever": a_rever,
        "nunca_revisados": sum(1 for e in erros if e.revisado_em is None),
        "ranking": ranking,
        "por_motivo": por_motivo,
        "dias_para_rever": DIAS_PARA_REVER,
        "desde": min((e.data for e in erros), default=None),
        "ultimos_7": sum(1 for e in erros if (date.today() - e.data).days < 7),
    }


def marcar_revisado(db: Session, erro: Erro) -> Erro:
    from datetime import datetime

    erro.revisado_em = datetime.now()
    db.commit()
    return erro


def proxima_revisao(erro: Erro) -> date:
    base = erro.revisado_em.date() if erro.revisado_em else erro.data
    return base + timedelta(days=DIAS_PARA_REVER)
