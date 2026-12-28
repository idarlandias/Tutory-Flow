"""Matematica na mao: em que nivel a pessoa esta e o que vem agora.

O caminho de cada habilidade tira a ajuda aos poucos, conforme o que a pessoa
mostra, e devolve a ajuda quando ela tropeca:

  1 veja pronto, um passo por vez
  2 so o ultimo passo e seu
  3 os dois ultimos sao seus
  4 todos os passos sao seus
  5 como na prova: so o enunciado e as alternativas

Nao ha tabela de nivel: ele sai do ultimo treino terminado da habilidade.
"""
from __future__ import annotations

import hashlib
import json
import random
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.exatas import catalogo
from app.exatas.catalogo import Habilidade
from app.exatas.nucleo import LETRAS, Passo, Problema, gerar, ler_numero
from app.models import TreinoExatas

PROVA = 5
NIVEIS = {1: "Veja como se faz", 2: "Agora feche a conta", 3: "Agora faça os dois últimos passos",
          4: "Agora é tudo com você", PROVA: "Como na prova"}
TENTATIVAS = 2  # no segundo erro o passo se abre: insistir no escuro so irrita
JANELA, PRECISA = 5, 4  # dominar: 4 certas nas 5 ultimas "como na prova" (80%)
VOLTA = timedelta(days=7)


# -------------------------------------------------------------- problema
def impressao(p: Problema) -> str:
    bruto = "|".join([p.enunciado, *(a.texto for a in p.alternativas), *(s.pede for s in p.passos)])
    return hashlib.sha256(bruto.encode()).hexdigest()[:12]


def problema(treino: TreinoExatas) -> Problema | None:
    """O problema do treino, ou None se o gerador mudou desde entao."""
    hab = catalogo.POR_CHAVE.get(treino.habilidade)
    if hab is None:
        return None
    p = gerar(hab.gerador, treino.semente)
    return p if impressao(p) == treino.impressao else None


def prontos(nivel: int, passos: int) -> int:
    """Quantos passos ja aparecem resolvidos ao abrir."""
    return max(0, passos - nivel + 1) if nivel in (2, 3) else 0


def _tem_nivel(nivel: int, passos: int) -> bool:
    """Com dois passos, "os dois ultimos" e o mesmo que "todos"."""
    return nivel != 3 or passos > 2


def tropecos(treino: TreinoExatas) -> list[dict]:
    return json.loads(treino.tropecos or "[]")


# ----------------------------------------------------------------- nivel
def _seguinte(treino: TreinoExatas, passos: int) -> int:
    n = treino.nivel
    if n == PROVA:
        return PROVA if treino.certa else 4
    erros = tropecos(treino)
    if n == 1 or not erros:
        alvo = n + 1
    elif any(t["abriu"] for t in erros):
        alvo = n - 1
    else:
        alvo = n
    while not _tem_nivel(alvo, passos):
        alvo += 1 if alvo > n else -1
    return max(1, alvo)


@dataclass(frozen=True)
class Situacao:
    habilidade: Habilidade
    nivel: int  # o do proximo treino
    feitos: int
    certas: int  # nas ultimas JANELA "como na prova"
    na_prova: int
    dominada: bool
    rever: bool  # dominada, mas faz uma semana


def situacoes(db: Session, agora: datetime | None = None) -> list[Situacao]:
    agora = agora or datetime.now()
    por: dict[str, list[TreinoExatas]] = {}
    for t in db.scalars(select(TreinoExatas).where(TreinoExatas.terminado_em.is_not(None)).order_by(TreinoExatas.id)):
        por.setdefault(t.habilidade, []).append(t)
    saida = []
    for hab in catalogo.TODAS:
        treinos = por.get(hab.chave, [])
        ultimas = [t for t in treinos if t.nivel == PROVA][-JANELA:]
        certas = sum(bool(t.certa) for t in ultimas)
        dominada = certas >= PRECISA and bool(ultimas[-1].certa)
        passos = len(gerar(hab.gerador, 1).passos)
        nivel = _seguinte(treinos[-1], passos) if treinos else 1
        saida.append(Situacao(hab, nivel, len(treinos), certas, len(ultimas), dominada,
                              dominada and agora - treinos[-1].terminado_em >= VOLTA))
    return saida


def seguinte(lista: list[Situacao]) -> Situacao:
    """O que treinar agora: a que passou uma semana parada; senao, a primeira
    ainda nao dominada, na ordem do que rende ponto; senao, a mais antiga."""
    return next((s for s in lista if s.rever), None) or next((s for s in lista if not s.dominada), lista[0])


def do_assunto(db: Session, nome: str) -> Habilidade | None:
    """A conta que este assunto do plano pede agora; None se nao ha treino para
    ele ou se tudo ja esta dominado e em dia."""
    dele = [s for s in situacoes(db) if s.habilidade.assunto == nome and (s.rever or not s.dominada)]
    return seguinte(dele).habilidade if dele else None


def terminados_por_assunto(db: Session) -> Counter:
    """Quantas contas ele ja terminou em cada assunto do plano."""
    feitas = db.scalars(select(TreinoExatas.habilidade).where(TreinoExatas.terminado_em.is_not(None)))
    return Counter(catalogo.POR_CHAVE[h].assunto for h in feitas if h in catalogo.POR_CHAVE)


# ---------------------------------------------------------------- treino
def abrir(db: Session, hab: Habilidade, nivel: int, modo: str = "trilha", semente: int | None = None) -> TreinoExatas:
    """Um treino novo. O que ficou aberto na mesma habilidade e largado."""
    for velho in db.scalars(select(TreinoExatas).where(
            TreinoExatas.habilidade == hab.chave, TreinoExatas.terminado_em.is_(None))):
        db.delete(velho)
    anteriores = set(db.scalars(select(TreinoExatas.impressao).where(TreinoExatas.habilidade == hab.chave)))
    for _ in range(40):
        numero = semente if semente is not None else random.randrange(1, 2**31 - 1)
        p = gerar(hab.gerador, numero)
        if semente is not None or impressao(p) not in anteriores:
            break
    if not _tem_nivel(nivel, len(p.passos)):
        nivel += 1
    treino = TreinoExatas(habilidade=hab.chave, semente=numero, impressao=impressao(p), nivel=nivel, modo=modo,
                          passo=prontos(nivel, len(p.passos)), tropecos="[]")
    db.add(treino)
    db.flush()
    return treino


def aberto(db: Session, chave: str = "") -> TreinoExatas | None:
    busca = select(TreinoExatas).where(TreinoExatas.terminado_em.is_(None)).order_by(TreinoExatas.id.desc())
    return db.scalar(busca.where(TreinoExatas.habilidade == chave) if chave else busca)


def continuar(db: Session, hab: Habilidade) -> TreinoExatas:
    """O treino aberto desta conta, ou um novo no degrau em que a pessoa esta."""
    velho = aberto(db, hab.chave)
    if velho and problema(velho):
        return velho
    return abrir(db, hab, next(s.nivel for s in situacoes(db) if s.habilidade is hab))


def _fechar(treino: TreinoExatas, certa: bool) -> None:
    treino.certa = certa
    treino.terminado_em = datetime.now()


def falta_palpite(treino: TreinoExatas, p: Problema) -> bool:
    """O chute vem ao conhecer a conta e ao fazer "como na prova", onde ele
    serve para cortar alternativa. No meio do caminho so atrasaria."""
    return p.palpite is not None and treino.nivel in (1, PROVA) and treino.palpite is None and treino.terminado_em is None


def palpitar(treino: TreinoExatas, p: Problema, texto: str) -> None:
    if not falta_palpite(treino, p):
        return
    valor = ler_numero(texto)
    if valor is not None:
        valor = min(max(valor, p.palpite.minimo), p.palpite.maximo)
    treino.palpite = "" if valor is None else str(valor)


def avancar(treino: TreinoExatas, p: Problema) -> None:
    """Nivel 1: mostra o passo seguinte."""
    if treino.nivel != 1 or treino.terminado_em is not None:
        return
    treino.passo = min(treino.passo + 1, len(p.passos))
    if treino.passo == len(p.passos):
        _fechar(treino, True)


def _confere(passo: Passo, resposta: list[str]) -> tuple[bool, str, str]:
    """(certo, o que a pessoa disse, onde ela se perdeu)."""
    if passo.tipo == "numero":
        valor = ler_numero(resposta[0] if resposta else "")
        if valor is None:
            raise ValueError("Escreva um número.")
        if valor == passo.resposta:
            return True, "", ""
        motivo = passo.erros.get(valor) or passo.empurrao
        return False, passo.unidade(valor) if (valor * 100).denominator == 1 else resposta[0], motivo
    opcoes = {o.chave: o for o in passo.opcoes}
    ditas = [r for r in resposta if r in opcoes]
    if not ditas:
        raise ValueError("Toque em uma opção.")
    if passo.tipo == "escolha":
        o = opcoes[ditas[0]]
        return o.chave == passo.resposta, o.texto, o.porque or passo.empurrao
    if frozenset(ditas) == passo.resposta:
        return True, "", ""
    sobrou = next((opcoes[d] for d in ditas if d not in passo.resposta), None)
    motivo = sobrou.porque if sobrou else "O que você tocou está certo, mas ainda falta."
    return False, ", ".join(opcoes[d].texto for d in ditas), motivo


def responder(treino: TreinoExatas, p: Problema, resposta: list[str]) -> None:
    """Um passo. Levanta ValueError quando nao ha o que corrigir."""
    if treino.terminado_em is not None or treino.nivel in (1, PROVA) or treino.passo >= len(p.passos):
        return
    certo, disse, motivo = _confere(p.passos[treino.passo], resposta)
    if not certo:
        lista = tropecos(treino)
        neste = sum(1 for t in lista if t["passo"] == treino.passo) + 1
        abriu = neste >= TENTATIVAS
        lista.append({"passo": treino.passo, "disse": disse[:120], "motivo": motivo, "abriu": abriu})
        treino.tropecos = json.dumps(lista, ensure_ascii=False)
        if not abriu:
            return
    treino.passo += 1
    if treino.passo == len(p.passos):
        _fechar(treino, not tropecos(treino))


def marcar(treino: TreinoExatas, p: Problema, letra: str) -> None:
    if treino.terminado_em is not None or treino.nivel != PROVA or letra not in LETRAS[:len(p.alternativas)]:
        return
    treino.marcada = letra
    treino.passo = len(p.passos)
    _fechar(treino, letra == p.certa)


# ----------------------------------------------------------------- misto
def para_misturar(lista: list[Situacao]) -> list[Situacao]:
    """So entra no misturado o que ja foi aprendido ate "tudo com voce"."""
    return [s for s in lista if s.nivel == PROVA]


def abrir_misto(db: Session, lista: list[Situacao]) -> TreinoExatas | None:
    aptas = para_misturar(lista)
    if len({s.habilidade.maquina.chave for s in aptas}) < 2:
        return None
    ultimo = db.scalar(select(TreinoExatas.habilidade).order_by(TreinoExatas.id.desc()))
    aptas = [s for s in aptas if s.habilidade.chave != ultimo] or aptas
    return abrir(db, random.choice(aptas).habilidade, PROVA, "misto")


def escolher_maquina(treino: TreinoExatas, chave: str) -> None:
    if treino.modo == "misto" and treino.maquina is None and chave in catalogo.MAQUINAS:
        treino.maquina = chave
