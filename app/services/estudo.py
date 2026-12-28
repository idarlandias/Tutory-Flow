"""Estudo ativo: flashcards com repeticao espacada e mini-simulado.

O conteudo (cartoes e questoes) vem de `app.services.conteudo`. Aqui mora o
que e do usuario: em que caixa cada cartao esta e as tentativas de prova.

Flashcards — caixas de Leitner, em portugues simples:
  errei   -> caixa 0, volta ainda hoje;
  dificil -> fica na mesma caixa (no minimo a 1) e volta no intervalo dela;
  acertei -> sobe uma caixa e volta no intervalo da caixa nova.
Intervalos das caixas 1 a 5: 1, 3, 7, 14 e 30 dias.

Mini-simulado (na tela, "quiz") — 10 questoes sorteadas de um assunto, com as
alternativas embaralhadas a cada tentativa. A tela corrige cada resposta na
hora, e por isso a primeira marcada e a que vale. Passa quem acerta 80%. Questao errada vai para
o caderno de erros com a resposta certa e a base legal.
"""
from __future__ import annotations

import random
from datetime import date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    Assunto,
    CartaoEstudo,
    Disciplina,
    Erro,
    Meta,
    Plano,
    ProvaEstudo,
    RespostaEstudo,
    RespostaMetodo,
)
from app.services import conteudo as acervo
from app.services.conteudo import LETRAS, QUESTOES_DO_MINI, Cartao, Conteudo, Questao

INTERVALOS = (1, 3, 7, 14, 30)  # dias de espera das caixas 1 a 5
ERREI, DIFICIL, ACERTEI = "errei", "dificil", "acertei"
RESULTADOS = (ERREI, DIFICIL, ACERTEI)
CAIXA_APRENDIDO = 3  # da caixa 3 em diante o cartao ja espera uma semana ou mais
TAXA_PARA_PASSAR = 0.80
MINI = "mini"
ERROS = "erros"  # refazer so as que errou: treina, mas nao conta para o dominado


# ------------------------------------------------------------- flashcards
def _estados(db: Session, chaves: list[str]) -> dict[str, CartaoEstudo]:
    if not chaves:
        return {}
    return {
        e.chave: e
        for e in db.scalars(select(CartaoEstudo).where(CartaoEstudo.chave.in_(chaves)))
    }


def fila_de_cartoes(
    db: Session, conteudos: list[Conteudo], hoje: date | None = None, com_novos: bool = True
) -> list[Cartao]:
    """Cartoes para agora, nesta ordem: os vencidos de outros dias (o mais
    antigo antes), os que nunca foram vistos (na ordem do arquivo) e, por
    ultimo, os que voce errou hoje — assim o cartao errado volta no fim da
    rodada, e nao logo em seguida."""
    hoje = hoje or date.today()
    cartoes = [c for conteudo in conteudos for c in conteudo.cartoes]
    estados = _estados(db, [c.chave for c in cartoes])
    vencidos = [c for c in cartoes if c.chave in estados and estados[c.chave].proxima <= hoje]
    vencidos.sort(key=lambda c: estados[c.chave].ultima_em)
    antigos = [c for c in vencidos if estados[c.chave].ultima_em.date() < hoje]
    de_hoje = [c for c in vencidos if estados[c.chave].ultima_em.date() >= hoje]
    novos = [c for c in cartoes if c.chave not in estados] if com_novos else []
    return antigos + novos + de_hoje


def responder_cartao(
    db: Session, chave: str, resultado: str, hoje: date | None = None
) -> CartaoEstudo:
    if resultado not in RESULTADOS:
        raise ValueError(f"resultado invalido: {resultado}")
    if acervo.cartao(chave) is None:
        raise KeyError(chave)
    hoje = hoje or date.today()
    estado = db.scalar(select(CartaoEstudo).where(CartaoEstudo.chave == chave))
    if estado is None:
        estado = CartaoEstudo(chave=chave, caixa=0, vistas=0, acertos=0)
        db.add(estado)

    estado.vistas += 1
    estado.ultima_em = datetime.now()
    if resultado == ERREI:
        estado.caixa = 0
        estado.proxima = hoje
    else:
        if resultado == ACERTEI:
            estado.acertos += 1
            estado.caixa = min(len(INTERVALOS), estado.caixa + 1)
        else:
            estado.caixa = max(1, estado.caixa)
        estado.proxima = hoje + timedelta(days=INTERVALOS[estado.caixa - 1])
    db.flush()
    return estado


def situacao_dos_cartoes(db: Session, conteudo: Conteudo, hoje: date | None = None) -> dict:
    return contar_cartoes(conteudo, _estados(db, [c.chave for c in conteudo.cartoes]), hoje)


def contar_cartoes(
    conteudo: Conteudo, todos: dict[str, CartaoEstudo], hoje: date | None = None
) -> dict:
    """A mesma conta, com os estados ja lidos do banco (`todos`: chave ->
    cartao, de qualquer assunto)."""
    hoje = hoje or date.today()
    estados = {c.chave: todos[c.chave] for c in conteudo.cartoes if c.chave in todos}
    return {
        "total": len(conteudo.cartoes),
        "novos": len(conteudo.cartoes) - len(estados),
        "para_hoje": sum(1 for e in estados.values() if e.proxima <= hoje),
        "aprendidos": sum(1 for e in estados.values() if e.caixa >= CAIXA_APRENDIDO),
    }


def cartoes_para_hoje(db: Session, hoje: date | None = None) -> int:
    """Cartoes ja vistos que vencem hoje, em todos os assuntos. Chave de
    cartao que saiu do acervo nao conta."""
    hoje = hoje or date.today()
    vencidas = db.scalars(select(CartaoEstudo.chave).where(CartaoEstudo.proxima <= hoje))
    return sum(1 for chave in vencidas if acervo.cartao(chave) is not None)


# ---------------------------------------------------------- mini-simulado
def iniciar_mini(
    db: Session, conteudo: Conteudo, meta_id: int | None = None, sorteio: random.Random | None = None
) -> ProvaEstudo:
    if not conteudo.tem_mini:
        raise ValueError(f"{conteudo.chave} tem menos de {QUESTOES_DO_MINI} questoes")
    sorteio = sorteio or random.Random()
    escolhidas = sorteio.sample(list(conteudo.questoes), QUESTOES_DO_MINI)
    return _abrir(db, MINI, conteudo.chave, escolhidas, sorteio, meta_id)


def _abrir(
    db: Session, tipo: str, chave: str, escolhidas: list[Questao], sorteio: random.Random,
    meta_id: int | None = None,
) -> ProvaEstudo:
    prova = ProvaEstudo(tipo=tipo, conteudo_chave=chave, meta_id=meta_id, total=len(escolhidas))
    for ordem, q in enumerate(escolhidas, start=1):
        letras = list(q.letras)
        sorteio.shuffle(letras)
        prova.respostas.append(
            RespostaEstudo(ordem=ordem, questao_chave=q.chave, embaralho="".join(letras))
        )
    db.add(prova)
    db.flush()
    return prova


def erradas(prova: ProvaEstudo) -> list[Questao]:
    """Questoes que a prova entregue errou (ou deixou em branco) e que ainda
    estao no acervo."""
    achadas = (acervo.questao(r.questao_chave) for r in prova.respostas if not r.correta)
    return [q for q in achadas if q is not None]


def refazer_erros(
    db: Session, prova: ProvaEstudo, sorteio: random.Random | None = None
) -> ProvaEstudo | None:
    """Abre uma rodada so com as questoes erradas de `prova`, com as
    alternativas embaralhadas de novo. None quando nao ha o que refazer."""
    escolhidas = erradas(prova)
    if not prova.concluida_em or not escolhidas:
        return None
    sorteio = sorteio or random.Random()
    sorteio.shuffle(escolhidas)
    return _abrir(db, ERROS, prova.conteudo_chave, escolhidas, sorteio)


def marcar(db: Session, prova: ProvaEstudo, ordem: int, posicao: int) -> RespostaEstudo:
    """Marca a alternativa mostrada na `posicao` da questao `ordem`: 0 a 4,
    ou 0 a 3 quando a questao tem quatro alternativas."""
    if prova.concluida_em:
        raise ValueError("prova já entregue")
    resposta = next((r for r in prova.respostas if r.ordem == ordem), None)
    if resposta is None or not 0 <= posicao < len(resposta.embaralho):
        raise ValueError("questão ou alternativa invalida")
    resposta.marcada = resposta.embaralho[posicao]
    db.flush()
    return resposta


def _assunto_no_plano(
    db: Session, plano: Plano | None, nomes: tuple[str, ...], meta: Meta | None = None
) -> Assunto | None:
    """O assunto do plano a que a prova pertence. Conteudo que cobre varios
    assuntos (pacote) fica com o da meta de onde a prova saiu; sem meta, com o
    primeiro dos seus assuntos que o plano tiver."""
    if plano is None:
        return None
    if meta is not None and meta.plano_id == plano.id and meta.assunto and meta.assunto.nome in nomes:
        return meta.assunto
    for nome in nomes:
        achado = db.scalar(
            select(Assunto)
            .join(Disciplina, Assunto.disciplina_id == Disciplina.id)
            .where(Disciplina.edital_id == plano.edital_id, Assunto.nome == nome)
        )
        if achado is not None:
            return achado
    return None


def anotar_erro(
    db: Session,
    plano: Plano,
    assunto: Assunto,
    enunciado: str,
    anotacao: str,
    meta: Meta | None = None,
) -> bool:
    """Poe uma questao errada no caderno de erros. Devolve False quando ela ja
    esta la sem revisao: a mesma questao errada de novo nao duplica. Serve ao
    mini-simulado e ao simulado completo."""
    enunciado = enunciado[:300]
    repetida = db.scalar(
        select(func.count(Erro.id)).where(
            Erro.plano_id == plano.id,
            Erro.assunto_id == assunto.id,
            Erro.questao == enunciado,
            Erro.revisado_em.is_(None),
        )
    )
    if repetida:
        return False
    db.add(
        Erro(
            plano_id=plano.id,
            assunto_id=assunto.id,
            meta_id=meta.id if meta and meta.plano_id == plano.id else None,
            questao=enunciado,
            anotacao=anotacao,
        )
    )
    return True


def entregar(db: Session, prova: ProvaEstudo, plano: Plano | None = None, voltar: bool = True) -> int:
    """Corrige a prova e manda os erros para o caderno. Devolve quantos erros
    entraram no caderno (0 quando o assunto nao esta no plano ativo).

    Com `voltar`, a questao errada tambem ganha dia para voltar (services/voltas)."""
    from app.services import voltas

    if prova.concluida_em:
        return 0
    conteudo = acervo.por_chave(prova.conteudo_chave)
    # a meta pode ter sido apagada por um replanejamento: so liga se existir
    meta = db.get(Meta, prova.meta_id) if prova.meta_id else None
    assunto = _assunto_no_plano(db, plano, conteudo.assuntos, meta) if conteudo else None
    # quiz comecado numa sessao e terminado aqui: o que foi respondido la ja tem volta
    ja_marcadas = set(db.scalars(select(RespostaMetodo.chave).where(
        RespostaMetodo.em >= prova.criada_em, RespostaMetodo.sessao_id.is_not(None))))
    acertos = 0
    no_caderno = 0
    for resposta in prova.respostas:
        questao = acervo.questao(resposta.questao_chave)
        resposta.correta = bool(questao and resposta.marcada == questao.correta)
        if voltar and questao is not None and f"q:{questao.chave}" not in ja_marcadas:
            voltas.registrar(db, voltas.chave_da_questao(questao.chave), resposta.correta, None, "quiz")
        if resposta.correta:
            acertos += 1
            continue
        if questao is None or assunto is None:
            continue
        marcada = (
            acervo.sem_marcas(questao.alternativas[LETRAS.index(resposta.marcada)])
            if resposta.marcada
            else "em branco"
        )
        anotacao = (
            f"Certa: {acervo.sem_marcas(questao.certa)} Marquei: {marcada} "
            f"Base: {questao.base}. {questao.explicacao}"
        )
        if anotar_erro(db, plano, assunto, acervo.sem_marcas(questao.enunciado), anotacao, meta):
            no_caderno += 1
    prova.acertos = acertos
    prova.total = len(prova.respostas)
    prova.concluida_em = datetime.now()
    db.flush()
    return no_caderno


def passou(prova: ProvaEstudo) -> bool:
    return bool(prova.concluida_em) and prova.taxa >= TAXA_PARA_PASSAR


def ultimas_provas(db: Session) -> dict[str, ProvaEstudo]:
    """Ultimo mini-simulado ENTREGUE de cada conteudo (chave -> prova)."""
    provas = db.scalars(
        select(ProvaEstudo)
        .where(ProvaEstudo.tipo == MINI, ProvaEstudo.concluida_em.is_not(None))
        .order_by(ProvaEstudo.concluida_em)
    )
    return {p.conteudo_chave: p for p in provas}  # a mais recente sobrescreve


def ultima_aberta(db: Session) -> ProvaEstudo | None:
    """O quiz que ficou pela metade, o mais recente, de qualquer assunto. So
    vale o que tem ao menos uma resposta: aberto sem querer nao e pendencia."""
    abertas = db.scalars(
        select(ProvaEstudo)
        .where(ProvaEstudo.concluida_em.is_(None))
        .order_by(ProvaEstudo.id.desc())
        .limit(20)
    )
    for prova in abertas:
        if (
            acervo.por_chave(prova.conteudo_chave) is not None
            and any(r.marcada for r in prova.respostas)
            and _inteira(prova)
        ):
            return prova
    return None


def _inteira(prova: ProvaEstudo) -> bool:
    """Todas as questoes ainda existem, com o mesmo numero de alternativas. Se
    o conteudo mudou no meio, a prova aberta nao tem como continuar."""
    achadas = [(acervo.questao(r.questao_chave), r) for r in prova.respostas]
    return all(q is not None and len(q.alternativas) == len(r.embaralho) for q, r in achadas)


def prova_em_aberto(db: Session, conteudo: Conteudo) -> ProvaEstudo | None:
    prova = db.scalar(
        select(ProvaEstudo)
        .where(
            ProvaEstudo.tipo == MINI,
            ProvaEstudo.conteudo_chave == conteudo.chave,
            ProvaEstudo.concluida_em.is_(None),
        )
        .order_by(ProvaEstudo.id.desc())
    )
    return prova if prova is not None and _inteira(prova) else None
