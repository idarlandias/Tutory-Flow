"""O que mais derruba: os erros somados por tipo de pegadinha.

O tipo vem do conteudo (campo `pegadinhas` da questao) e o erro, do que ja esta
gravado: a letra marcada em `respostas_estudo` e em `respostas_simulado`. Nada
e gravado aqui, entao questao que ganhar o campo depois passa a contar sozinha.

O que conta:
  - a primeira resposta a cada questao, no quiz ou na prova. Da segunda em
    diante a pessoa ja viu o gabarito, e o erro mede outra coisa;
  - a rodada de refazer erros fica de fora, pelo mesmo motivo;
  - quiz aberto conta, porque cada resposta ja foi corrigida na tela; simulado,
    so depois de entregue, para a conta nao entregar o gabarito da prova.
Em branco, questao retirada e alternativa sem tipo nao entram.
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ProvaEstudo, RespostaEstudo, RespostaSimulado, SimuladoFeito
from app.services import conteudo as acervo
from app.services import simulado as provas
from app.services.conteudo import PEGADINHAS
from app.services.estudo import ERROS

# como se defender de cada tipo, numa frase
DEFESA = {
    "verbo": "Confira se a lei manda ou permite.",
    "numero": "Volte ao número ou ao prazo exato da lei.",
    "orgao": "Pergunte de quem é a função.",
    "conceito": "Diga a definição antes de ler as opções.",
    "lista": "Conte os itens da lei.",
    "palavra": "Desconfie de apenas, somente e sempre.",
}


@dataclass(frozen=True)
class Exemplo:
    enunciado: str
    marcada: str  # o texto da alternativa que a pessoa marcou
    destino: str  # link para estudar o assunto
    titulo: str  # nome do que o link abre


@dataclass(frozen=True)
class Queda:
    tipo: str
    erros: int
    exemplo: Exemplo  # o erro mais recente deste tipo

    @property
    def nome(self) -> str:
        return PEGADINHAS[self.tipo]

    @property
    def defesa(self) -> str:
        return DEFESA[self.tipo]


# (quando, tipo da pegadinha, exemplo)
_Erro = tuple[datetime, str, Exemplo]


def _erro_do_quiz(chave: str, marcada: str, quando: datetime) -> _Erro | None:
    questao = acervo.questao(chave)
    tipo = questao.pegadinha(marcada) if questao else ""
    if not tipo:
        return None
    conteudo = acervo.por_chave(chave.split("/", 1)[0])
    return quando, tipo, Exemplo(
        enunciado=acervo.sem_marcas(questao.enunciado),
        marcada=acervo.sem_marcas(questao.alternativas[acervo.LETRAS.index(marcada)]),
        destino=f"/estudo/{conteudo.chave}",
        titulo=conteudo.titulo,
    )


def _erro_do_simulado(
    chave: str, feito_id: int, numero: int, marcada: str, quando: datetime
) -> _Erro | None:
    simulado = provas.por_chave(chave)
    questao = simulado.questao(numero) if simulado else None
    tipo = questao.pegadinha(marcada) if questao else ""
    if not tipo:
        return None
    # sem o assunto no acervo, o link abre a correcao da propria prova
    conteudo = acervo.por_chave(questao.conteudo_chave) if questao.conteudo_chave else None
    return quando, tipo, Exemplo(
        enunciado=acervo.sem_marcas(questao.enunciado),
        marcada=acervo.sem_marcas(questao.alternativas[acervo.LETRAS.index(marcada)]),
        destino=f"/estudo/{conteudo.chave}" if conteudo else f"/simulado/prova/{feito_id}?ver=erradas",
        titulo=conteudo.titulo if conteudo else simulado.nome,
    )


def _agrupar(erros: Iterable[_Erro | None]) -> list[Queda]:
    """Do tipo que mais derruba para o que menos derruba."""
    quantos: dict[str, int] = {}
    recente: dict[str, _Erro] = {}
    for erro in erros:
        if erro is None:
            continue
        quando, tipo, _ = erro
        quantos[tipo] = quantos.get(tipo, 0) + 1
        if tipo not in recente or quando >= recente[tipo][0]:
            recente[tipo] = erro
    ordem = list(PEGADINHAS)
    return [
        Queda(tipo=tipo, erros=quantos[tipo], exemplo=recente[tipo][2])
        for tipo in sorted(quantos, key=lambda t: (-quantos[t], ordem.index(t)))
    ]


def da_prova(prova: ProvaEstudo) -> list[Queda]:
    """So os erros desta tentativa do quiz."""
    quando = prova.concluida_em or prova.criada_em
    return _agrupar(
        _erro_do_quiz(r.questao_chave, r.marcada, quando) for r in prova.respostas if r.marcada
    )


def somar(db: Session) -> list[Queda]:
    """Todos os erros gravados, contada a primeira resposta a cada questao. A
    alternativa certa nunca tem tipo, entao acerto nao soma."""
    primeiras: dict[tuple, _Erro | None] = {}
    do_quiz = db.execute(
        select(
            RespostaEstudo.questao_chave,
            RespostaEstudo.marcada,
            ProvaEstudo.concluida_em,
            ProvaEstudo.criada_em,
        )
        .join(ProvaEstudo, RespostaEstudo.prova_id == ProvaEstudo.id)
        .where(ProvaEstudo.tipo != ERROS, RespostaEstudo.marcada != "")
        .order_by(ProvaEstudo.criada_em, ProvaEstudo.id, RespostaEstudo.ordem)
    )
    for chave, marcada, concluida, criada in do_quiz:
        if (chave,) not in primeiras:
            primeiras[(chave,)] = _erro_do_quiz(chave, marcada, concluida or criada)
    dos_simulados = db.execute(
        select(
            SimuladoFeito.simulado_chave,
            SimuladoFeito.id,
            RespostaSimulado.numero,
            RespostaSimulado.marcada,
            SimuladoFeito.entregue_em,
        )
        .join(SimuladoFeito, RespostaSimulado.feito_id == SimuladoFeito.id)
        .where(SimuladoFeito.entregue_em.is_not(None), RespostaSimulado.marcada != "")
        .order_by(SimuladoFeito.entregue_em, SimuladoFeito.id, RespostaSimulado.numero)
    )
    for chave, feito_id, numero, marcada, entregue in dos_simulados:
        if (chave, numero) not in primeiras:
            primeiras[(chave, numero)] = _erro_do_simulado(chave, feito_id, numero, marcada, entregue)
    return _agrupar(primeiras.values())
