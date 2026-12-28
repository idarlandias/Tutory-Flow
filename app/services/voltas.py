"""As voltas: o que voce errou ou acertou sem certeza volta em dias diferentes.

A regra, e de onde ela vem (fontes em app/dados/metodo_fontes.yaml):
  - errou                  -> volta amanha e recomeca do zero;
  - errou com certeza      -> idem, e passa na frente da fila: esse erro corrige
                              facil, mas e o que mais reaparece depois de uma semana;
  - acertou em duvida ou no chute -> volta em 2 dias, sem subir de etapa;
  - acertou com certeza    -> sobe uma etapa. Tres etapas = aprendida.
Os intervalos das etapas sao 3 dias e, depois, uma fatia do tempo que falta
para a prova. Prova longe, volta espacada; prova perto, volta curta.

O que ja foi errado e depois aprendido ainda aparece uma ultima vez, poucos
dias antes da prova.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import RespostaMetodo, Volta
from app.services import conteudo as acervo
from app.services import licoes, temas
from app.services.licoes import Licao, Pergunta

CHUTE, DUVIDA, CERTEZA = 0, 1, 2
CERTEZAS = {CHUTE: "Chutei", DUVIDA: "Em dúvida", CERTEZA: "Tenho certeza"}
ETAPAS = 3
VOLTA_DO_ERRO = 1
VOLTA_DA_DUVIDA = 2
PRIMEIRO_INTERVALO = 3
FATIA_ATE_A_PROVA = 0.15
MAIOR_INTERVALO = 14
REVISAO_FINAL = 4  # dias antes da prova


def data_da_prova(db: Session, hoje: date | None = None) -> date | None:
    """A proxima prova: enquanto Jaguaribe nao passou, e ela que manda."""
    from app.services import concursos

    hoje = hoje or date.today()
    datas = [c["edital"].data_prova for c in concursos.painel(db, hoje)]
    futuras = [d for d in datas if d and d > hoje]
    return min(futuras) if futuras else None


def intervalo(etapa: int, faltam: int | None) -> int:
    """Dias ate a proxima volta depois de subir para `etapa` (1 ou 2)."""
    if etapa <= 1:
        dias = PRIMEIRO_INTERVALO
    else:
        dias = round((faltam if faltam is not None else 90) * FATIA_ATE_A_PROVA)
    dias = max(1, min(MAIOR_INTERVALO, dias))
    if faltam is not None and faltam > 0:
        # sem isto, na semana da prova a volta cairia depois dela
        dias = min(dias, max(1, faltam - 1))
    return dias


def registrar(
    db: Session, chave: str, certa: bool, certeza: int | None, momento: str,
    sessao_id: int | None = None, hoje: date | None = None, sempre: bool = False,
) -> Volta | None:
    """Guarda a resposta e marca a volta. Acerto com certeza de algo que nunca
    foi errado nao cria volta (so tomaria tempo), a nao ser com `sempre`, que e
    o caso da ideia da licao: aprendida hoje, ela precisa voltar."""
    hoje = hoje or date.today()
    volta = db.scalar(select(Volta).where(Volta.chave == chave))
    if momento in ("tente", "lembre") and db.scalar(
        select(RespostaMetodo.id).where(
            RespostaMetodo.chave == chave, RespostaMetodo.momento == momento,
            RespostaMetodo.em >= datetime.combine(hoje, datetime.min.time()),
        ).limit(1)
    ):
        return volta  # voltar no navegador e responder de novo: vale a primeira
    db.add(RespostaMetodo(chave=chave, momento=momento, certa=certa, certeza=certeza, sessao_id=sessao_id))
    firme = certa and certeza in (None, CERTEZA)
    if volta is None:
        if firme and not sempre:
            db.flush()
            return None
        volta = Volta(chave=chave, etapa=0, vistas=0, erros=0, alerta=False)
        db.add(volta)
    elif volta.vistas and volta.ultima_em.date() == hoje and firme:
        # a etapa mede dias diferentes: acertar de novo no mesmo dia nao sobe
        volta.vistas += 1
        db.flush()
        return volta
    prova = data_da_prova(db, hoje)
    faltam = (prova - hoje).days if prova else None
    volta.vistas += 1
    volta.ultima_em = datetime.combine(hoje, datetime.now().time())
    if not certa:
        volta.etapa, volta.erros = 0, volta.erros + 1
        volta.alerta = certeza == CERTEZA
        volta.proxima = hoje + timedelta(days=VOLTA_DO_ERRO)
    elif not firme:
        volta.proxima = hoje + timedelta(days=VOLTA_DA_DUVIDA)
    else:
        volta.alerta = False
        volta.etapa = min(ETAPAS, volta.etapa + 1)
        if volta.etapa < ETAPAS:
            volta.proxima = hoje + timedelta(days=intervalo(volta.etapa, faltam))
        else:
            final = prova - timedelta(days=REVISAO_FINAL) if prova and volta.erros else None
            volta.proxima = final if final and final > hoje + timedelta(days=REVISAO_FINAL) else None
    db.flush()
    return volta


# ------------------------------------------------------------- o que mostrar
@dataclass(frozen=True)
class Item:
    """Uma pergunta pronta para a tela, venha ela de um quiz ou de uma licao."""

    chave: str
    enunciado: str
    alternativas: tuple[str, ...]
    correta: int
    comentarios: tuple[str, ...]
    explicacao: str
    base: str
    origem: str  # nome do assunto ou da licao, para situar
    tema: str
    texto: str = ""
    trecho: str = ""
    desenho: dict | None = None
    conferido: bool = True
    motivo: str = ""
    dica: str = ""  # antes de responder
    macete: str = ""  # depois de responder
    pegadinhas: tuple[str, ...] = ()  # o que a banca trocou, por alternativa


def chave_da_questao(questao_chave: str) -> str:
    return f"q:{questao_chave}"


def chave_da_ideia(licao: Licao, ident: str) -> str:
    return f"l:{licao.chave}/{ident}"


def chave_do_mapa(licao: Licao) -> str:
    return f"m:{licao.chave}"


def da_questao(q) -> Item:
    dono = acervo.por_chave(q.chave.split("/", 1)[0])
    return Item(
        chave=chave_da_questao(q.chave), enunciado=q.enunciado, alternativas=q.alternativas,
        correta=q.letras.index(q.correta), comentarios=q.comentarios or ("",) * len(q.alternativas),
        explicacao=q.explicacao, base=q.base, origem=dono.titulo if dono else "",
        tema=temas.do_conteudo(dono).chave if dono else "padrao", texto=q.texto, trecho=q.trecho,
        conferido=q.conferido, motivo=q.motivo, dica=q.dica, macete=q.macete,
        pegadinhas=tuple(acervo.PEGADINHAS.get(q.pegadinha(letra), "") for letra in q.letras),
    )


def da_ideia(licao: Licao, ident: str, pergunta: Pergunta) -> Item:
    ideia = licao.ideia(ident)
    lei = ideia.lei[0] if ideia.lei else None  # interpretacao nao tem regra escrita: a base e o proprio texto
    return Item(
        chave=chave_da_ideia(licao, ident), enunciado=pergunta.enunciado, alternativas=pergunta.alternativas,
        correta=pergunta.correta, comentarios=pergunta.comentarios, explicacao=" ".join(ideia.claro),
        base=(lei.base if lei else "") or licao.fonte_nome, origem=licao.nome, tema=licao.tema,
        trecho=lei.texto if lei and len(lei.texto) <= 420 else "",
        desenho=pergunta.desenho, macete=ideia.macete["frase"] if ideia.macete else "",
    )


def item(volta: Volta) -> Item | None:
    """A pergunta da volta. A ideia troca de pergunta a cada vez, para voce
    lembrar da regra e nao da frase. None = saiu do acervo, ou e mapa."""
    tipo, _, resto = volta.chave.partition(":")
    if tipo == "q":
        q = acervo.questao(resto)
        return da_questao(q) if q else None
    if tipo == "l":
        chave, _, ident = resto.partition("/")
        licao = licoes.por_chave(chave)
        ideia = licao.ideia(ident) if licao else None
        if ideia is None:
            return None
        return da_ideia(licao, ident, ideia.perguntas[volta.vistas % len(ideia.perguntas)])
    return None


def mapa(volta: Volta) -> Licao | None:
    tipo, _, resto = volta.chave.partition(":")
    return licoes.por_chave(resto) if tipo == "m" else None


def quando(volta: Volta | None, hoje: date | None = None) -> str:
    """A frase da tela: quando esta pergunta volta."""
    hoje = hoje or date.today()
    if volta is None:
        return "Você sabia e tinha certeza: não precisa voltar."
    if volta.proxima is None:
        return "Aprendida: três acertos em dias diferentes."
    dias = (volta.proxima - hoje).days
    if volta.etapa >= ETAPAS:
        return f"Aprendida. Volta uma última vez em {volta.proxima:%d/%m}, perto da prova."
    return "Volta amanhã." if dias <= 1 else f"Volta em {dias} dias, {volta.proxima:%d/%m}."


def vencidas(db: Session, hoje: date | None = None) -> list[Volta]:
    """As voltas de hoje: primeiro o erro dito com certeza, depois as que estao
    ha mais tempo esperando. O que saiu do acervo nao conta."""
    hoje = hoje or date.today()
    todas = db.scalars(select(Volta).where(Volta.proxima.is_not(None), Volta.proxima <= hoje))
    boas = [v for v in todas if mapa(v) or item(v)]
    return sorted(boas, key=lambda v: (not v.alerta, v.proxima, v.id))


def resumo(db: Session, hoje: date | None = None) -> dict:
    hoje = hoje or date.today()
    linhas = db.execute(select(Volta.etapa, Volta.proxima)).all()
    return {
        "hoje": len(vencidas(db, hoje)),
        "aprendendo": sum(1 for etapa, _ in linhas if etapa < ETAPAS),
        "aprendidas": sum(1 for etapa, _ in linhas if etapa >= ETAPAS),
    }


def certezas(db: Session, sessao_id: int | None = None) -> list[dict]:
    """Quanto voce acerta em cada grau de certeza. O "tente" fica de fora: e
    chute antes da aula."""
    filtro = [RespostaMetodo.certeza.is_not(None), RespostaMetodo.momento != "tente"]
    if sessao_id is not None:
        filtro.append(RespostaMetodo.sessao_id == sessao_id)
    contagem: dict[int, list[int]] = {c: [0, 0] for c in CERTEZAS}
    for certeza, certa, n in db.execute(
        select(RespostaMetodo.certeza, RespostaMetodo.certa, func.count(RespostaMetodo.id))
        .where(*filtro).group_by(RespostaMetodo.certeza, RespostaMetodo.certa)
    ):
        contagem[certeza][0] += n if certa else 0
        contagem[certeza][1] += n
    return [
        {"nivel": c, "nome": CERTEZAS[c], "acertos": a, "total": t, "taxa": a / t if t else None}
        for c, (a, t) in sorted(contagem.items(), reverse=True)
    ]
