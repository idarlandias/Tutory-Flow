"""Modo Lei seca: blocos de 5 a 10 artigos, em quatro passos.

  1. tentar  — 3 certo ou errado antes de ler;
  2. ler     — o texto literal, com destaques e botao Ouvir;
  3. lembrar — o mesmo texto com as palavras destacadas escondidas;
  4. cacar   — o texto com UM detalhe trocado, para apontar o erro.

O texto vem de app/leis; aqui moram os blocos, a nota de cada artigo e o que
vira flashcard. Os exercicios sao sorteados com semente fixa (artigo + numero
da rodada): a correcao refaz o sorteio em vez de confiar no que a tela manda.

Nota do artigo = media entre os passos 3 e 4 da ultima rodada. O passo 1 nao
entra (e chute antes da leitura), mas o erro nele tambem vira cartao.
"""
from __future__ import annotations

import random
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from functools import cached_property, lru_cache
from types import SimpleNamespace

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.leis.texto import NOTA, Artigo, Dispositivo, Troca, ler_fonte, trocas
from app.models import CartaoEstudo, Meta, StatusMeta, TentativaLeiSeca, TipoMeta
from app.services.conteudo import Cartao

DOMINIO = 0.80
QUESTOES = 3
TENTAR, LEMBRAR, CACAR = "tentar", "lembrar", "cacar"
PREFIXO = "lei-seca/"
MINUTOS_DO_BLOCO = 15
LACUNAS_POR_PARTE = 14

# Classificacao das vias e o que depende dela: velocidade maxima e minima e as
# infracoes ligadas a cada uma. Saem dos outros temas para nao repetir.
VIAS = ("60", "61", "62", "43", "218", "219")
TEMAS = (
    ("normas", "Normas de circulação", "ctb-art-26-a-67.txt"),
    ("infracoes", "Infrações", "ctb-art-161-a-255.txt"),
    ("medidas", "Medidas administrativas", "ctb-art-269-a-279.txt"),
    ("vias", "Classificação das vias e velocidade", None),
)
# Lembretes do plano que estes blocos cobrem. Os demais (CF, CP, crimes...)
# continuam como lembrete, marcados "nao conferido".
_COBERTO = re.compile(r"CTB.*\(arts?\. ?(?:26-67|161-255)\)", re.I)
_PARCIAL = re.compile(r"CTB.*\(arts?\. ?256-279\)", re.I)


# ------------------------------------------------------------- acervo
@lru_cache(maxsize=1)
def artigos() -> dict[str, Artigo]:
    return {
        a.chave: a for _, _, arquivo in TEMAS if arquivo for a in ler_fonte(arquivo).artigos
    }


@lru_cache(maxsize=None)
def partes(chave: str) -> tuple[tuple[Dispositivo, ...], ...]:
    """O artigo em telas do passo 3: ate ~14 lacunas por tela, sem quebrar
    dispositivo. Artigo sem palavra destacada nao tem passo 3."""
    artigo = artigos()[chave]
    if not artigo.palavras:
        return ()
    saida: list[list[Dispositivo]] = [[]]
    lacunas = 0
    for d in artigo.dispositivos:
        n = 0 if d.sem_vigor else len(d.palavras)
        # so abre tela nova em inciso ou paragrafo: a linha "Infração -" fica
        # junto da conduta
        if lacunas and lacunas + n > LACUNAS_POR_PARTE and d.tipo in ("inciso", "paragrafo"):
            saida.append([])
            lacunas = 0
        saida[-1].append(d)
        lacunas += n
    if len(saida) > 1 and not any(d.palavras for d in saida[-1] if not d.sem_vigor):
        saida[-2].extend(saida.pop())
    return tuple(tuple(p) for p in saida)


@lru_cache(maxsize=None)
def trocas_do_artigo(chave: str) -> tuple[Troca, ...]:
    return tuple(t for d in artigos()[chave].dispositivos for t in trocas(d))


def segundos(artigo: Artigo) -> int:
    """Estimativa honesta dos passos 2, 3 e 4: ler ~1.100 caracteres por
    minuto, 3 s por lacuna, 25 s por caca."""
    return int(
        artigo.tamanho / 1100 * 60
        + 3 * len(artigo.palavras)
        + (25 if trocas_do_artigo(artigo.chave) else 0)
    )


@dataclass(frozen=True)
class Bloco:
    chave: str  # "normas-1"
    tema: str
    titulo_do_tema: str
    ordem: int
    artigos: tuple[Artigo, ...]

    @property
    def rotulo(self) -> str:
        numeros = [a.numero for a in self.artigos]
        if self.tema == "vias":
            return "CTB, arts. " + ", ".join(numeros[:-1]) + " e " + numeros[-1]
        return f"CTB, arts. {numeros[0]} a {numeros[-1]}"

    @cached_property
    def minutos(self) -> int:
        return round((sum(map(segundos, self.artigos)) + 20 * QUESTOES) / 60)

    @property
    def lembrar(self) -> list[tuple[Artigo, int]]:
        """As telas do passo 3, em ordem: (artigo, numero da parte)."""
        return [(a, i) for a in self.artigos for i in range(1, len(partes(a.chave)) + 1)]

    @property
    def cacar(self) -> list[Artigo]:
        return [a for a in self.artigos if trocas_do_artigo(a.chave)]


def _repartir(lista: list[Artigo]) -> list[list[Artigo]]:
    """Grupos seguidos de 5 a 10 artigos, fechando perto de 15 minutos."""
    n = len(lista)
    custo = [segundos(a) for a in lista]
    alvo = (MINUTOS_DO_BLOCO - 1) * 60
    melhor: list[tuple[float, int]] = [(0.0, 0)] + [(float("inf"), 0)] * n
    for fim in range(1, n + 1):
        for tam in range(5, 11):
            ini = fim - tam
            if ini < 0 or melhor[ini][0] == float("inf"):
                continue
            nota = melhor[ini][0] + (sum(custo[ini:fim]) - alvo) ** 2
            if nota < melhor[fim][0]:
                melhor[fim] = (nota, ini)
    grupos = []
    fim = n
    while fim:
        ini = melhor[fim][1]
        grupos.append(lista[ini:fim])
        fim = ini
    return grupos[::-1]


@lru_cache(maxsize=1)
def blocos() -> tuple[Bloco, ...]:
    saida = []
    for tema, titulo, arquivo in TEMAS:
        if arquivo is None:
            grupos = [[artigos()[f"ctb-{n}"] for n in VIAS]]
        else:
            grupos = _repartir(
                [a for a in ler_fonte(arquivo).artigos if not a.vetado and a.numero not in VIAS]
            )
        saida += [
            Bloco(f"{tema}-{i}", tema, titulo, i, tuple(g)) for i, g in enumerate(grupos, 1)
        ]
    return tuple(saida)


def bloco(chave: str) -> Bloco | None:
    return next((b for b in blocos() if b.chave == chave), None)


# ------------------------------------------------------------- contexto
def acima(artigo: Artigo, d: Dispositivo) -> list[Dispositivo]:
    """Caput, paragrafo e inciso de que o dispositivo depende para ter sentido."""
    todos = artigo.dispositivos
    i = next(k for k, x in enumerate(todos) if x is d)
    achados: list[Dispositivo] = []
    nivel = d.nivel
    for x in reversed(todos[:i]):
        if x.tipo == "campo":
            continue
        if x.nivel < nivel or (d.tipo == "campo" and not achados and x.tipo == "inciso"):
            achados.insert(0, x)
            nivel = x.nivel
        if nivel == 0:
            break
    return achados


def base_legal(artigo: Artigo, d: Dispositivo) -> str:
    return f"CTB, art. {artigo.numero}" + ("" if d.endereco == "caput" else f", {d.endereco}")


# ------------------------------------------------------------- cartoes
def chave_do_cartao(artigo: Artigo, d: Dispositivo, inicio: int) -> str:
    return f"{PREFIXO}{artigo.chave}/{d.chave_de(inicio)}"


@lru_cache(maxsize=None)
def _cartoes_do(chave_artigo: str) -> dict[str, Cartao]:
    artigo = artigos().get(chave_artigo)
    if artigo is None:
        return {}
    saida: dict[str, Cartao] = {}
    for d in artigo.dispositivos:
        if d.sem_vigor:
            continue
        alvos = {t.inicio: t.texto for t in d.palavras}
        alvos.update({t.inicio: t.certo for t in trocas(d) if t.inicio not in alvos})
        contexto = " ".join(x.sem_notas for x in acima(artigo, d))
        for inicio, palavra in alvos.items():
            furado = d.texto[:inicio] + "______" + d.texto[inicio + len(palavra):]
            furado = " ".join(NOTA.sub(" ", furado).split()).replace(" ;", ";")
            saida[chave_do_cartao(artigo, d, inicio)] = Cartao(
                chave=chave_do_cartao(artigo, d, inicio),
                frente=f"Complete o art. {artigo.numero}: {contexto} {furado}".replace("  ", " "),
                verso=palavra,
                base=base_legal(artigo, d),
            )
    return saida


def cartao(chave: str) -> Cartao | None:
    """O cartao de lei seca, montado do texto. None se a lei mudou."""
    partes_da_chave = chave.split("/")
    if len(partes_da_chave) != 3:
        return None
    return _cartoes_do(partes_da_chave[1]).get(chave)


def cartoes_em_uso(db: Session) -> SimpleNamespace:
    """Os cartoes que ja nasceram de erro, no formato que a fila espera."""
    chaves = db.scalars(select(CartaoEstudo.chave).where(CartaoEstudo.chave.like(f"{PREFIXO}%")))
    return SimpleNamespace(cartoes=tuple(c for c in map(cartao, chaves) if c))


def _errou(db: Session, chave: str, hoje: date) -> None:
    """Erro vira cartao que volta amanha; acertando, 3, 7, 14 e 30 dias. Errar
    de novo recomeca a contagem."""
    if cartao(chave) is None:
        raise KeyError(chave)
    estado = db.scalar(select(CartaoEstudo).where(CartaoEstudo.chave == chave))
    if estado is None:
        estado = CartaoEstudo(chave=chave, vistas=0, acertos=0)
        db.add(estado)
    estado.caixa = 1
    estado.proxima = hoje + timedelta(days=1)
    estado.ultima_em = datetime.now()


# ------------------------------------------------------------- situacao
@dataclass
class Situacao:
    """O que o usuario ja fez, lido uma vez por tela."""

    ultimas: dict[tuple[str, str], TentativaLeiSeca]
    rodadas: dict[tuple[str, str], int]
    mexidos_hoje: dict[str, datetime]

    def feito(self, artigo: str, passo: str) -> bool:
        return (artigo, passo) in self.ultimas

    def _taxa(self, artigo: str, passos: list[str]) -> float | None:
        """None enquanto faltar alguma tela do passo."""
        achadas = [self.ultimas.get((artigo, p)) for p in passos]
        if not achadas or None in achadas:
            return None
        return sum(t.acertos for t in achadas) / max(1, sum(t.total for t in achadas))

    def nota(self, artigo: str) -> float | None:
        """0 a 1, ou None enquanto faltar passo. Artigo sem exercicio: None."""
        exigidos = []
        if partes(artigo):
            passos = [f"{LEMBRAR}:{i}" for i in range(1, len(partes(artigo)) + 1)]
            exigidos.append(self._taxa(artigo, passos))
        if trocas_do_artigo(artigo):
            exigidos.append(self._taxa(artigo, [CACAR]))
        if not exigidos or None in exigidos:
            return None
        return sum(exigidos) / len(exigidos)

    def dominado(self, artigo: str) -> bool:
        nota = self.nota(artigo)
        return nota is not None and nota >= DOMINIO

    def do_bloco(self, b: Bloco) -> dict:
        contam = [a for a in b.artigos if tem_exercicio(a.chave)]
        dominados = sum(self.dominado(a.chave) for a in contam)
        completos = sum(self.nota(a.chave) is not None for a in contam)
        return {
            "total": len(contam),
            "dominados": dominados,
            "completo": completos == len(contam),
            "comecado": any(k[0] in {a.chave for a in b.artigos} for k in self.ultimas),
            "dominado": dominados == len(contam),
        }


def tem_exercicio(artigo: str) -> bool:
    return bool(partes(artigo) or trocas_do_artigo(artigo))


def situacao(db: Session, hoje: date | None = None) -> Situacao:
    hoje = hoje or date.today()
    ultimas: dict = {}
    rodadas: dict = {}
    mexidos: dict = {}
    for t in db.scalars(select(TentativaLeiSeca).order_by(TentativaLeiSeca.em, TentativaLeiSeca.id)):
        ultimas[(t.artigo, t.passo)] = t
        rodadas[(t.artigo, t.passo)] = rodadas.get((t.artigo, t.passo), 0) + 1
        if t.em.date() == hoje:
            mexidos[t.artigo] = t.em
    return Situacao(ultimas, rodadas, mexidos)


def bloco_do_dia(s: Situacao) -> Bloco:
    """O bloco em que voce mexeu hoje; senao, o primeiro ainda nao dominado,
    na ordem normas, infracoes, medidas, vias. Tudo dominado: o que esta ha
    mais tempo sem treino."""
    if s.mexidos_hoje:
        recente = max(s.mexidos_hoje, key=s.mexidos_hoje.get)
        for b in blocos():
            if recente in {a.chave for a in b.artigos}:
                return b
    for b in blocos():
        if not s.do_bloco(b)["dominado"]:
            return b
    return min(
        blocos(),
        key=lambda b: max(t.em for (a, _), t in s.ultimas.items() if a in {x.chave for x in b.artigos}),
    )


# ------------------------------------------------------------- passo 1
@dataclass(frozen=True)
class Afirmacao:
    artigo: Artigo
    dispositivo: Dispositivo
    contexto: tuple[Dispositivo, ...]
    troca: Troca | None  # None = o texto esta igual ao da lei
    inicio: int  # palavra que vira cartao se errar

    @property
    def texto(self) -> str:
        cru = self.troca.texto if self.troca else self.dispositivo.texto
        return " ".join(NOTA.sub(" ", cru).split()).replace(" ;", ";")

    @property
    def certa(self) -> bool:
        return self.troca is None

    @property
    def base(self) -> str:
        return base_legal(self.artigo, self.dispositivo)


def rodada_tentar(s: Situacao, b: Bloco) -> int:
    return sum(s.rodadas.get((a.chave, TENTAR), 0) for a in b.artigos) // QUESTOES


def afirmacoes(b: Bloco, rodada: int) -> list[Afirmacao]:
    """Tres afirmacoes de artigos diferentes, sempre com certas e erradas."""
    sorteio = random.Random(f"{b.chave}|{rodada}|{TENTAR}")
    curtos = {
        a.chave: [
            t for t in trocas_do_artigo(a.chave)
            # terminado em ":" e meia frase: nao da para julgar certo ou errado
            if len(t.dispositivo.sem_notas) <= 420 and not t.dispositivo.sem_notas.endswith(":")
        ]
        for a in b.artigos
    }
    escolhidos = sorteio.sample([a for a in b.artigos if curtos[a.chave]], QUESTOES)
    gabarito = [True, False, sorteio.random() < 0.5]
    sorteio.shuffle(gabarito)
    saida = []
    for artigo, certa in zip(escolhidos, gabarito):
        t = sorteio.choice(curtos[artigo.chave])
        saida.append(
            Afirmacao(
                artigo, t.dispositivo, tuple(acima(artigo, t.dispositivo)),
                None if certa else t, t.inicio,
            )
        )
    return saida


def corrigir_tentar(
    db: Session, b: Bloco, rodada: int, respostas: list[bool], hoje: date | None = None
) -> list[dict]:
    hoje = hoje or date.today()
    # reenvio da mesma tela (voltar, atualizar) corrige de novo, sem gravar
    gravar = rodada == rodada_tentar(situacao(db, hoje), b)
    saida = []
    for a, resposta in zip(afirmacoes(b, rodada), respostas, strict=True):
        acertou = resposta == a.certa
        saida.append({"afirmacao": a, "resposta": resposta, "acertou": acertou})
        if gravar:
            db.add(TentativaLeiSeca(artigo=a.artigo.chave, passo=TENTAR, acertos=int(acertou), total=1))
            if not acertou:
                _errou(db, chave_do_cartao(a.artigo, a.dispositivo, a.inicio), hoje)
    db.flush()
    return saida


# ------------------------------------------------------------- passo 3
def corrigir_lembrar(
    db: Session, artigo: Artigo, parte: int, erradas: set[str], hoje: date | None = None
) -> tuple[int, int]:
    """`erradas`: chaves dos cartoes das palavras que nao vieram a cabeca."""
    hoje = hoje or date.today()
    chaves = {
        chave_do_cartao(artigo, d, t.inicio)
        for d in partes(artigo.chave)[parte - 1] if not d.sem_vigor
        for t in d.palavras
    }
    if not erradas <= chaves:
        raise KeyError("palavra que nao e desta tela")
    for chave in erradas:
        _errou(db, chave, hoje)
    acertos, total = len(chaves) - len(erradas), len(chaves)
    db.add(TentativaLeiSeca(artigo=artigo.chave, passo=f"{LEMBRAR}:{parte}", acertos=acertos, total=total))
    db.flush()
    return acertos, total


# ------------------------------------------------------------- passo 4
@dataclass(frozen=True)
class Palavra:
    texto: str
    posicao: str  # "<indice do dispositivo>:<inicio>"


@dataclass(frozen=True)
class Caca:
    artigo: Artigo
    troca: Troca
    dispositivos: tuple[Dispositivo, ...]  # os que aparecem na tela

    @property
    def recorte(self) -> bool:
        return len(self.dispositivos) < len(self.artigo.dispositivos)

    @property
    def linhas(self) -> list[dict]:
        """O texto na tela, palavra por palavra, ja com a troca."""
        saida = []
        for i, d in enumerate(self.dispositivos):
            alterado = d is self.troca.dispositivo
            texto = self.troca.texto if alterado else d.texto
            notas = [m.span() for m in NOTA.finditer(texto)]
            palavras = [
                Palavra(m.group(), f"{i}:{m.start()}")
                for m in re.finditer(r"\S+", texto)
                if not any(ini <= m.start() < fim for ini, fim in notas)
            ]
            saida.append({"dispositivo": d, "palavras": palavras})
        return saida

    def acertou(self, posicao: str) -> bool:
        try:
            i, inicio = (int(x) for x in posicao.split(":"))
        except ValueError:
            return False
        if not 0 <= i < len(self.dispositivos) or self.dispositivos[i] is not self.troca.dispositivo:
            return False
        fim_da_palavra = re.compile(r"\S+").match(self.troca.texto, inicio)
        return bool(fim_da_palavra) and (
            inicio < self.troca.inicio + len(self.troca.errado)
            and fim_da_palavra.end() > self.troca.inicio
        )


def caca(artigo: Artigo, rodada: int) -> Caca:
    sorteio = random.Random(f"{artigo.chave}|{rodada}|{CACAR}")
    troca = sorteio.choice(trocas_do_artigo(artigo.chave))
    todos = artigo.dispositivos
    if artigo.tamanho <= 900:
        return Caca(artigo, troca, todos)
    # artigo longo: a troca, o que a sustenta e os vizinhos
    i = next(k for k, d in enumerate(todos) if d is troca.dispositivo)
    antes = sorteio.randint(0, 3)
    perto = todos[max(0, i - antes): i + 4 - antes]
    quais = {id(d) for d in (todos[0], *acima(artigo, troca.dispositivo), *perto)}
    for d in perto:
        quais |= {id(x) for x in acima(artigo, d)}
    return Caca(artigo, troca, tuple(d for d in todos if id(d) in quais))


def corrigir_caca(
    db: Session, artigo: Artigo, rodada: int, posicao: str, hoje: date | None = None
) -> tuple[Caca, bool]:
    hoje = hoje or date.today()
    c = caca(artigo, rodada)
    acertou = c.acertou(posicao)
    if rodada == situacao(db, hoje).rodadas.get((artigo.chave, CACAR), 0):
        db.add(TentativaLeiSeca(artigo=artigo.chave, passo=CACAR, acertos=int(acertou), total=1))
        if not acertou:
            _errou(db, chave_do_cartao(artigo, c.troca.dispositivo, c.troca.inicio), hoje)
        db.flush()
    return c, acertou


# ------------------------------------------------------------- plano
def coberto(titulo: str) -> bool:
    return bool(_COBERTO.search(titulo or ""))


def aviso(titulo: str) -> str:
    """O que dizer de um lembrete do plano cujo texto nao esta (todo) aqui."""
    if coberto(titulo):
        return ""
    if _PARCIAL.search(titulo or ""):
        return "Só os arts. 269 a 279-A estão conferidos aqui. Os arts. 256 a 268, leia na fonte oficial."
    return "Texto não conferido no app: leia este na fonte oficial."


def meta_de_hoje(db: Session, plano, hoje: date | None = None) -> Meta | None:
    """A meta de lei seca pendente de hoje, para fechar no fim do bloco."""
    if plano is None:
        return None
    return db.scalars(
        select(Meta)
        .where(
            Meta.plano_id == plano.id, Meta.tipo == TipoMeta.LEI_SECA,
            Meta.data == (hoje or date.today()), Meta.status == StatusMeta.PENDENTE,
        )
        .order_by(Meta.ordem, Meta.id)
    ).first()

