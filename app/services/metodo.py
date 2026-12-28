"""O metodo: que assunto vem agora, quanto de cada coisa e a sessao do dia.

O app decide a dose. A regra e uma so, e da para conferir na mao:
  1. cada disciplina "custa" os blocos que ja recebeu divididos pelos pontos
     que ela vale; a mais barata e a proxima. Como Itaitinga, logica e
     informatica somam 20% dos pontos, elas recebem 20% dos blocos, e nenhuma
     fica em zero;
  2. disciplina com menos de 50% de acerto (o corte de Itaitinga) ganha peso
     1,5; com 80% ou mais, 0,6;
  3. dentro da disciplina, primeiro o nucleo (o que mais cai), na ordem do
     edital, depois o resto. Assunto dominado sai da fila.

A sessao e: voltas do dia, um ou mais blocos novos e um mini-simulado misturado
de 10 questoes no fim. Bloco com licao: licao e quiz. Bloco de matematica: tres
contas de "Matematica na mao" e quiz. Bloco sem licao: quiz
comentado primeiro e leitura curta do que errou depois.
"""
from __future__ import annotations

import random
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    Assunto,
    Disciplina,
    Meta,
    Plano,
    ProvaEstudo,
    RespostaEstudo,
    RespostaMetodo,
    SessaoMetodo,
    StatusMeta,
    TipoMeta,
)
from app.services import conteudo as acervo
from app.services import estudo, exatas, licoes, temas, voltas
from app.services.conteudo import LETRAS, QUESTOES_DO_MINI

ORDEM = "metodo"  # opcoes_plano.ordem do plano gerado por este modulo
MISTO = "misto"  # provas_estudo.tipo do mini-simulado que fecha a sessao
MINUTOS = (25, 50, 90)
MINUTO_POR_QUESTAO = 1.2
FATIA_DAS_VOLTAS = 0.25
CORTE, DOMINIO = 0.50, estudo.TAXA_PARA_PASSAR
PESO_EM_RISCO, PESO_DOMINADA = 1.5, 0.6
TREINOS, MINUTOS_DE_TREINO = 3, 9  # matematica: ver uma pronta, fechar a segunda, fazer a terceira
LER_O_QUE_ERROU = 6  # minutos de leitura depois do quiz, em bloco sem licao
FOLGA = 5  # minutos que a sessao pode passar do pedido para nao perder um bloco
ESTUDAR = 10  # minutos de estudo que o calendario reserva por bloco

# O nucleo que ele definiu: o que mais cai. Procurado no nome do assunto e da
# disciplina, sem acento. O resto da disciplina vem depois, sem sumir.
_NUCLEO = re.compile(
    r"normas gerais de circulacao|infracoes de transito|medidas administrativas|penalidades"
    r"|sinalizacao de transito|classificacao das vias|sistema nacional de transito|crimes de transito"
    r"|res\. contran|interpretacao|crase|pontuacao|concordancia|regencia"
    r"|13\.022|13\.869|11\.340|8\.069|art\. 5\)|art\. 144|crimes contra a administracao"
)


def _simples(texto: str) -> str:
    sem = unicodedata.normalize("NFD", texto or "")
    return "".join(c for c in sem if unicodedata.category(c) != "Mn").lower()


def eh_nucleo(assunto: Assunto) -> bool:
    return bool(_NUCLEO.search(_simples(assunto.nome)))


def _de_apoio(assunto: Assunto) -> bool:
    """Itaitinga, logica e informatica: no seed da trilha, "Minimo - ..."."""
    return _simples(assunto.disciplina.nome).startswith("minimo")


# ------------------------------------------------------------------- a fila
@dataclass
class Situacao:
    """O que ja foi feito, lido uma vez."""

    blocos: Counter  # nome do assunto -> blocos concluidos em sessoes do metodo
    taxas: dict[str, float]  # nome do assunto -> ultima nota de quiz (0 a 1)
    licoes_feitas: set[str]
    provas: dict[str, ProvaEstudo]
    quizzes: Counter  # nome do assunto -> quizzes diferentes ja feitos nele


def no_metodo(plano: Plano | None) -> bool:
    return bool(plano and plano.opcoes and plano.opcoes.ordem == ORDEM)


def situacao(db: Session) -> Situacao:
    blocos: Counter = Counter()
    for s in db.scalars(select(SessaoMetodo)):
        blocos.update(p["assunto"] for p in s.passos if p.get("feito") and p["tipo"] == "quiz")
    provas = estudo.ultimas_provas(db)
    taxas: dict[str, list[float]] = {}
    quizzes: Counter = Counter()
    for chave, prova in provas.items():
        c = acervo.por_chave(chave)
        for nome in c.assuntos if c else ():
            taxas.setdefault(nome, []).append(prova.taxa)
            quizzes[nome] += 1
    feitas = {
        chave.split(":", 1)[1]
        for chave in db.scalars(select(RespostaMetodo.chave).where(RespostaMetodo.chave.like("fim:%")).distinct())
    }
    return Situacao(blocos, {n: sum(v) / len(v) for n, v in taxas.items()}, feitas, provas, quizzes)


def _tem_estudo(assunto: Assunto) -> bool:
    return any(c.tem_mini for c in acervo.do_assunto(assunto.nome))


def _pontos(disciplina: Disciplina) -> float:
    return float(disciplina.pontos or 0)


def _peso(disciplina: Disciplina, s: Situacao) -> float:
    notas = [s.taxas[a.nome] for a in disciplina.assuntos if a.nome in s.taxas]
    if not notas:
        return 1.0
    media = sum(notas) / len(notas)
    return PESO_EM_RISCO if media < CORTE else PESO_DOMINADA if media >= DOMINIO else 1.0


def quota(assunto: Assunto) -> int:
    """Quantos blocos o assunto merece na primeira passada: um, ou um por
    licao pronta; assunto grande do nucleo ganha dois."""
    prontas = len(licoes.do_assunto(assunto.nome))
    return max(1, min(3, prontas), 2 if eh_nucleo(assunto) and assunto.horas_teoria >= 4 else 1)


def dominado(assunto: Assunto, s: Situacao) -> bool:
    """80% ou mais, com a quota inteira feita: um quiz bom num assunto que
    merece tres blocos ainda nao e assunto dominado."""
    feitos = max(s.blocos[assunto.nome], s.quizzes[assunto.nome])
    return s.taxas.get(assunto.nome, 0) >= DOMINIO and feitos >= quota(assunto)


def _ordem_dos_assuntos(disciplina: Disciplina) -> list[Assunto]:
    return sorted(disciplina.assuntos, key=lambda a: (not eh_nucleo(a), a.ordem))


def fila(edital, s: Situacao, quantos: int, so: set[str] | None = None) -> list[Assunto]:
    """Os proximos `quantos` blocos, ja descontando o que foi feito. Quando
    todo assunto ja teve a sua quota, a fila recomeca pelo nucleo que ainda
    nao chegou a 80%."""
    gasto = {d.id: float(sum(s.blocos[a.nome] for a in d.assuntos)) for d in edital.disciplinas}
    restam: dict[int, list[Assunto]] = {}
    for d in edital.disciplinas:
        itens = []
        for volta in range(3):  # a 2a passada do assunto grande vem depois da 1a dos outros
            for a in _ordem_dos_assuntos(d):
                if so is not None and a.nome not in so:
                    continue
                if not _tem_estudo(a) or dominado(a, s):
                    continue
                if s.blocos[a.nome] <= volta < quota(a):
                    itens.append(a)
        restam[d.id] = itens
    pesos = {d.id: _pontos(d) * _peso(d, s) for d in edital.disciplinas}
    ordem = {d.id: i for i, d in enumerate(edital.disciplinas)}
    saida: list[Assunto] = []

    def repartir() -> None:
        while len(saida) < quantos and any(restam.values()):
            # disciplina que vale zero ponto so entra quando as outras acabam
            vivas = [i for i, itens in restam.items() if itens]
            com_ponto = [i for i in vivas if pesos[i] > 0] or vivas
            d = min(com_ponto, key=lambda i: ((gasto[i] + 0.5) / (pesos[i] or 1), ordem[i]))
            saida.append(restam[d].pop(0))
            gasto[d] += 1

    repartir()
    if len(saida) < quantos:
        # sobrou dia: outra rodada do que nao chegou a 80%, na mesma proporcao
        # de pontos, com o nucleo na frente e o menos visto primeiro
        vistos = Counter(a.nome for a in saida) + s.blocos
        for d in edital.disciplinas:
            fracos = sorted(
                (a for a in d.assuntos if _tem_estudo(a) and not dominado(a, s) and (so is None or a.nome in so)),
                key=lambda a: (vistos[a.nome], not eh_nucleo(a), s.taxas.get(a.nome, 0), a.ordem),
            )
            restam[d.id] = fracos * (1 + (quantos - len(saida)) // max(1, len(fracos))) if fracos else []
        repartir()
    return saida


def proximos(db: Session, plano: Plano, quantos: int, s: Situacao | None = None) -> list[Assunto]:
    """Com o plano do metodo, a agenda e quem diz a ordem; com outro plano, a
    fila decide na hora."""
    s = s or situacao(db)
    if no_metodo(plano):
        metas = db.scalars(
            select(Meta).where(
                Meta.plano_id == plano.id, Meta.status == StatusMeta.PENDENTE,
                Meta.tipo == TipoMeta.TEORIA, Meta.assunto_id.is_not(None),
            ).order_by(Meta.data, Meta.ordem, Meta.id).limit(60)
        ).all()
        vistos: list[Assunto] = []
        for m in metas:
            if m.assunto not in vistos and _tem_estudo(m.assunto) and not dominado(m.assunto, s):
                vistos.append(m.assunto)
        if vistos:
            return vistos[:quantos]
    vistos = []
    for a in fila(plano.edital, s, quantos * 2):
        if a not in vistos:
            vistos.append(a)
    return vistos[:quantos]


def conteudo_da_vez(assunto: Assunto, s: Situacao):
    """O quiz do bloco: primeiro o que nunca foi feito, depois o de pior nota."""
    opcoes = [c for c in acervo.do_assunto(assunto.nome) if c.tem_mini]
    return min(opcoes, key=lambda c: s.provas[c.chave].taxa if c.chave in s.provas else -1)


def licao_da_vez(assunto: Assunto, s: Situacao):
    return next((x for x in licoes.do_assunto(assunto.nome) if x.chave not in s.licoes_feitas), None)


# ----------------------------------------------------------------- a sessao
def montar(db: Session, plano: Plano, minutos: int, hoje: date | None = None) -> list[dict]:
    """O roteiro de `minutos`. Cada passo diz o que e, quanto dura e por que."""
    hoje = hoje or date.today()
    s = situacao(db)
    passos: list[dict] = []
    resta = float(minutos)

    esperando = len(voltas.vencidas(db, hoje))
    if esperando:
        cabem = max(3, int(minutos * FATIA_DAS_VOLTAS / MINUTO_POR_QUESTAO))
        quantas = min(esperando, cabem)
        passos.append({"tipo": "voltas", "quantas": quantas, "feitas": 0, "minutos": _min(quantas)})
        resta -= quantas * MINUTO_POR_QUESTAO

    fim = _min(QUESTOES_DO_MINI)
    blocos: list[list[dict]] = []
    # o nucleo na frente: quem para no meio parou no que menos pesa. E so um
    # bloco de apoio (Itaitinga, logica, informatica) por sessao.
    candidatos = proximos(db, plano, 4 + minutos // 25, s)
    apoio = [a for a in candidatos if _de_apoio(a)]
    cabem = 1 + minutos // 25
    vez_do_apoio = bool(apoio) and apoio[0] in candidatos[:cabem]
    nucleo = [a for a in candidatos if a not in apoio]
    escolhidos = nucleo[: cabem - 1] + apoio[:1] if vez_do_apoio and nucleo else (nucleo or apoio)[:cabem]
    if vez_do_apoio and candidatos[0] is apoio[0] and minutos == MINUTOS[0]:
        escolhidos = apoio[:1]  # sessao de um bloco so: a vez e dele mesmo
    for assunto in escolhidos:
        licao, conteudo = licao_da_vez(assunto, s), conteudo_da_vez(assunto, s)
        comum = {"assunto": assunto.nome, "disciplina": assunto.disciplina.nome, "tema": temas.do_assunto(assunto).chave}
        quiz = {"tipo": "quiz", "chave": conteudo.chave, "nome": conteudo.titulo, "minutos": _min(QUESTOES_DO_MINI)} | comum
        if licao:
            par = [{"tipo": "licao", "chave": licao.chave, "nome": licao.nome, "minutos": licao.minutos} | comum, quiz]
        elif conta := exatas.do_assunto(db, assunto.nome):
            # matematica se aprende fazendo: a conta passo a passo antes do quiz
            par = [{"tipo": "exatas", "chave": conta.chave, "nome": conta.nome, "quantas": TREINOS, "feitos": 0,
                    "minutos": MINUTOS_DE_TREINO} | comum, quiz]
        else:
            # sem licao pronta, as questoes comentadas ensinam primeiro e a
            # leitura vem depois, curta, so para tapar o que ele errou
            par = [quiz, {"tipo": "resumo", "chave": conteudo.chave, "nome": conteudo.titulo, "minutos": LER_O_QUE_ERROU} | comum]
        custo = sum(p["minutos"] for p in par)
        # a sessao curta fica com um bloco e sem o misto: quem fecha e o quiz
        if blocos and custo + fim > resta + FOLGA:
            break
        blocos.append(par)
        resta -= custo
        if resta < fim:
            break
    for par in blocos:
        passos += par
    if resta + FOLGA >= fim or not blocos:
        passos.append({"tipo": MISTO, "minutos": fim})
    return passos


def _min(questoes: int) -> int:
    return round(questoes * MINUTO_POR_QUESTAO)


def total(passos: list[dict]) -> int:
    return sum(p["minutos"] for p in passos)


def sugestao_de_minutos(plano: Plano, hoje: date | None = None) -> int:
    """A maior sessao que cabe no tempo que o plano reserva para hoje."""
    livre = plano.capacidade[(hoje or date.today()).weekday()]
    return max((m for m in MINUTOS if m <= livre), default=MINUTOS[0])


def aberta(db: Session, hoje: date | None = None) -> SessaoMetodo | None:
    """A sessao de hoje que ainda nao terminou. A de ontem nao volta: amanha o
    app monta outra, com as voltas certas do dia."""
    return db.scalars(
        select(SessaoMetodo)
        .where(SessaoMetodo.dia == (hoje or date.today()), SessaoMetodo.concluida_em.is_(None))
        .order_by(SessaoMetodo.id.desc())
    ).first()


def para_hoje(db: Session, plano: Plano) -> dict:
    """O botao da tela Hoje: continuar, comecar ou ja feita."""
    sessao = aberta(db)
    atual = passo_atual(sessao) if sessao else None
    feitas = db.scalars(
        select(SessaoMetodo).where(SessaoMetodo.dia == date.today(), SessaoMetodo.concluida_em.is_not(None))
    ).all()
    return {
        "aberta": sessao, "passo": atual[0] + 1 if atual else 0, "passos": len(sessao.passos) if sessao else 0,
        "feitas": len(feitas), "minutos": sugestao_de_minutos(plano), "voltas": len(voltas.vencidas(db)),
    }


def comecar(db: Session, plano: Plano, minutos: int, hoje: date | None = None) -> SessaoMetodo:
    hoje = hoje or date.today()
    ja = aberta(db, hoje)
    if ja:
        return ja
    if no_metodo(plano) and db.scalar(
        select(Meta.id).where(Meta.plano_id == plano.id, Meta.status == StatusMeta.PENDENTE, Meta.data < hoje).limit(1)
    ):
        replanejar(db, plano, hoje)  # dia perdido nao vira pilha: a dose e refeita com o que falta
    sessao = SessaoMetodo(dia=hoje, minutos=minutos)
    sessao.passos = montar(db, plano, minutos, hoje)
    db.add(sessao)
    db.flush()
    return sessao


def passo_atual(sessao: SessaoMetodo) -> tuple[int, dict] | None:
    return next(((i, p) for i, p in enumerate(sessao.passos) if not p.get("feito")), None)


def concluir_passo(db: Session, sessao: SessaoMetodo, i: int, plano: Plano | None = None) -> None:
    passos = sessao.passos
    if passos[i].get("feito"):
        return
    passos[i]["feito"] = True
    sessao.passos = passos
    do_bloco = [p for p in passos if p.get("assunto") and p["assunto"] == passos[i].get("assunto")]
    if do_bloco and plano is not None and all(p.get("feito") for p in do_bloco):
        _dar_baixa(db, plano, passos[i]["assunto"], sum(p["minutos"] for p in do_bloco))
    if all(p.get("feito") for p in passos):
        sessao.concluida_em = datetime.now()
    db.flush()


def contar_treino(db: Session, chave: str, plano: Plano | None) -> None:
    """Terminou uma conta de matematica: se e o passo da vez, avanca a sessao."""
    sessao = aberta(db)
    atual = passo_atual(sessao) if sessao else None
    if atual is None or atual[1]["tipo"] != "exatas" or atual[1]["chave"] != chave:
        return
    i, passos = atual[0], sessao.passos
    passos[i]["feitos"] += 1
    sessao.passos = passos
    if passos[i]["feitos"] >= passos[i]["quantas"]:
        concluir_passo(db, sessao, i, plano)


def treino_na_sessao(db: Session, chave: str) -> dict | None:
    """O passo de matematica da sessao aberta que e desta conta, se houver:
    o da vez ou, se ja acabou, o ultimo feito."""
    sessao = aberta(db)
    passos = [p for p in sessao.passos if p["tipo"] == "exatas" and p["chave"] == chave] if sessao else []
    return next((p for p in passos if not p.get("feito")), passos[-1] if passos else None)


def _dar_baixa(db: Session, plano: Plano, nome: str, minutos: int) -> None:
    """No plano do metodo cada meta e um bloco: terminou o bloco, a meta fecha
    sozinha. Em outro plano as metas sao dele, e o metodo nao mexe nelas."""
    from app.models import Sessao

    if not no_metodo(plano):
        return
    metas = db.scalars(
        select(Meta).join(Assunto, Meta.assunto_id == Assunto.id)
        .where(Meta.plano_id == plano.id, Meta.status == StatusMeta.PENDENTE,
               Meta.tipo == TipoMeta.TEORIA, Assunto.nome == nome)
        .order_by(Meta.data, Meta.id)
    ).all()
    if not metas:
        return
    meta = metas[0]
    meta.status, meta.concluida_em = StatusMeta.CONCLUIDA, datetime.now()
    db.add(Sessao(meta_id=meta.id, minutos=minutos, acertos=0, total_questoes=0))
    if len(metas) > 1:
        # dominou antes da hora: a rodada extra marcada la na frente nao precisa mais
        db.flush()
        if dominado(meta.assunto, situacao(db)):
            for m in metas[1:]:
                m.status = StatusMeta.PULADA


# ------------------------------------------------- as 10 questoes misturadas
def abrir_quiz(db: Session, passo: dict) -> ProvaEstudo:
    conteudo = acervo.por_chave(passo["chave"])
    if conteudo is None or not conteudo.tem_mini:
        raise KeyError(passo["chave"])
    return estudo.iniciar_mini(db, conteudo)


def abrir_misto(db: Session, sessao: SessaoMetodo, plano: Plano, sorteio: random.Random | None = None) -> ProvaEstudo:
    """Dez questoes de assuntos ja estudados, no maximo duas de cada um, com
    lugar garantido para as disciplinas que eliminam. No primeiro dia, sem
    historico, saem do que vem primeiro na fila."""
    sorteio = sorteio or random.Random()
    s = situacao(db)
    hoje_ = [p["chave"] for p in sessao.passos if p["tipo"] == "quiz"]
    estudados = [c for c in s.provas if acervo.por_chave(c)]
    base = estudados + [c for c in hoje_ if c not in estudados]
    if len(base) < QUESTOES_DO_MINI:
        for a in fila(plano.edital, s, 40):
            chave = conteudo_da_vez(a, s).chave
            if chave not in base:
                base.append(chave)
            if len(base) >= QUESTOES_DO_MINI:
                break
    # quem tem a pior nota vem antes; empate no sorteio
    sorteio.shuffle(base)
    base.sort(key=lambda c: s.provas[c].taxa if c in s.provas else 0.5)
    usadas = {r for r in db.scalars(
        select(RespostaEstudo.questao_chave).join(ProvaEstudo)
        .where(ProvaEstudo.criada_em >= datetime.now() - timedelta(hours=12)))}
    escolhidas, por_tema = [], Counter()
    for limite in (1, 2, 4, 10):
        for chave in base:
            c = acervo.por_chave(chave)
            tema = temas.do_conteudo(c).chave
            novas = [q for q in c.questoes if q.chave not in usadas and q not in escolhidas]
            if novas and por_tema[tema] < limite * 2 and sum(q.chave.startswith(chave + "/") for q in escolhidas) < limite:
                escolhidas.append(sorteio.choice(novas))
                por_tema[tema] += 1
            if len(escolhidas) == QUESTOES_DO_MINI:
                break
        if len(escolhidas) == QUESTOES_DO_MINI:
            break
    sorteio.shuffle(escolhidas)
    prova = ProvaEstudo(tipo=MISTO, conteudo_chave=f"sessao-{sessao.id}", total=len(escolhidas))
    for ordem, q in enumerate(escolhidas, start=1):
        letras = list(q.letras)
        sorteio.shuffle(letras)
        prova.respostas.append(RespostaEstudo(ordem=ordem, questao_chave=q.chave, embaralho="".join(letras)))
    db.add(prova)
    db.flush()
    return prova


def fechar_prova(db: Session, prova: ProvaEstudo, plano: Plano | None) -> None:
    """Corrige e manda os erros para o caderno. No misto cada questao e de um
    assunto, entao o caderno recebe uma a uma."""
    if prova.tipo != MISTO:
        estudo.entregar(db, prova, plano, voltar=False)  # as voltas ja foram marcadas, com a certeza
        return
    acertos = 0
    for r in prova.respostas:
        q = acervo.questao(r.questao_chave)
        r.correta = bool(q and r.marcada == q.correta)
        acertos += r.correta
        dono = acervo.por_chave(r.questao_chave.split("/", 1)[0])
        assunto = estudo._assunto_no_plano(db, plano, dono.assuntos) if dono and not r.correta else None
        if assunto is not None:
            marcada = acervo.sem_marcas(q.alternativas[LETRAS.index(r.marcada)]) if r.marcada else "em branco"
            estudo.anotar_erro(db, plano, assunto, acervo.sem_marcas(q.enunciado),
                               f"Certa: {acervo.sem_marcas(q.certa)} Marquei: {marcada} Base: {q.base}. {q.explicacao}")
    prova.acertos, prova.total, prova.concluida_em = acertos, len(prova.respostas), datetime.now()
    db.flush()


# ------------------------------------------------------------------- a dose
def dose(plano: Plano, s: Situacao, hoje: date | None = None) -> dict:
    """Ate a prova, quantos blocos cada disciplina recebe pelo metodo e quantos
    assuntos tem hora marcada no plano de hoje."""
    from app.services.planner import horizonte

    hoje = hoje or date.today()
    blocos = _blocos_ate(plano, max(hoje, plano.data_inicio), horizonte(plano))
    escolhidos = fila(plano.edital, s, blocos)
    por_disciplina = Counter(a.disciplina_id for a in escolhidos)
    cobertos = {a.id for a in escolhidos}
    com_meta = {
        m.assunto_id for m in plano.metas
        if m.assunto_id and m.tipo in (TipoMeta.TEORIA, TipoMeta.EXERCICIO)
        and m.status in (StatusMeta.PENDENTE, StatusMeta.CONCLUIDA)
    }
    linhas = [
        {
            "nome": d.nome, "tema": temas.da_disciplina(d.nome).chave, "pontos": _pontos(d), "assuntos": len(d.assuntos),
            "blocos": por_disciplina[d.id],
            "no_metodo": sum(a.id in cobertos or dominado(a, s) for a in d.assuntos),
            "no_plano": sum(a.id in com_meta for a in d.assuntos),
        }
        for d in plano.edital.disciplinas
    ]
    return {
        "linhas": linhas, "blocos": blocos,
        "assuntos": sum(x["assuntos"] for x in linhas),
        "no_metodo": sum(x["no_metodo"] for x in linhas),
        "no_plano": sum(x["no_plano"] for x in linhas),
    }


def blocos_do_dia(minutos: int) -> int:
    """Quantos blocos novos cabem, deixando lugar para voltas e misto."""
    if minutos < 25:
        return 0
    livre = minutos * (1 - FATIA_DAS_VOLTAS) - _min(QUESTOES_DO_MINI)
    return max(1 if minutos >= 25 else 0, int(livre // (ESTUDAR + _min(QUESTOES_DO_MINI))))


def _blocos_ate(plano: Plano, inicio: date, fim: date) -> int:
    dias = max(0, (fim - inicio).days + 1)
    return sum(blocos_do_dia(plano.capacidade[(inicio + timedelta(days=i)).weekday()]) for i in range(dias))


def gerar_metas(plano: Plano, s: Situacao, hoje: date | None = None, feitos_hoje: int = 0) -> tuple[list[Meta], int]:
    """O calendario do plano do metodo: um bloco por meta, na ordem da fila.
    Respeita as regras do plano (ultimo dia, dia da prova, reta final)."""
    from app.services.planner import dia_aceita, horizonte, proximo_da_fila

    inicio, fim = max(plano.data_inicio, hoje or plano.data_inicio), horizonte(plano)
    pendentes = fila(plano.edital, s, _blocos_ate(plano, inicio, fim))
    metas: list[Meta] = []
    for i in range((fim - inicio).days + 1):
        dia = inicio + timedelta(days=i)
        cabem = blocos_do_dia(plano.capacidade[dia.weekday()]) - (feitos_hoje if i == 0 else 0)
        for ordem in range(cabem):
            j = next((k for k, a in enumerate(pendentes) if dia_aceita(plano, a, dia)), None) if not plano.regras \
                else proximo_da_fila(plano, pendentes, dia)
            if j is None:
                break
            a = pendentes.pop(j)
            metas.append(Meta(plano_id=plano.id, assunto_id=a.id, assunto=a, titulo="", tipo=TipoMeta.TEORIA,
                              status=StatusMeta.PENDENTE, data=dia, ordem=ordem,
                              minutos=ESTUDAR + _min(QUESTOES_DO_MINI)))
    return metas, len(pendentes)


def replanejar(db: Session, plano: Plano, hoje: date | None = None):
    """Refaz o calendario do plano do metodo a partir de hoje, com as notas de
    agora. Empilhar o atraso manteria a dose de semanas atras."""
    from app.services.scheduler import ResultadoReplanejamento

    hoje = hoje or date.today()
    pendentes = db.scalars(select(Meta).where(Meta.plano_id == plano.id, Meta.status == StatusMeta.PENDENTE)).all()
    atrasadas = sum(m.data < hoje for m in pendentes)
    for m in pendentes:
        db.delete(m)
    feitos = len(db.scalars(select(Meta.id).where(
        Meta.plano_id == plano.id, Meta.status == StatusMeta.CONCLUIDA, Meta.data == hoje, Meta.tipo == TipoMeta.TEORIA)).all())
    db.flush()
    metas, sobra = gerar_metas(plano, situacao(db), hoje, feitos)
    db.add_all(metas)
    db.flush()
    db.expire(plano, ["metas"])
    return ResultadoReplanejamento(movidas=len(metas), atrasadas=atrasadas, nao_couberam=sobra,
                                   novo_fim=max((m.data for m in metas), default=None))
