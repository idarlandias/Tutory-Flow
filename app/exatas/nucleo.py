"""As pecas de um problema: numero exato, passo, alternativa e desenho."""
from __future__ import annotations

import random
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from fractions import Fraction

F = Fraction
LETRAS = "ABCDE"


class Refazer(Exception):
    """O sorteio deu um problema ruim (alternativa repetida, conta quebrada).
    `gerar` sorteia de novo com a mesma semente, entao o resultado e estavel."""


# --------------------------------------------------------------- numeros
def exato(valor: Fraction) -> bool:
    """Cabe em ate duas casas, sem arredondar?"""
    return (F(valor) * 100).denominator == 1


def numero(valor, casas: int | None = None) -> str:
    """F(1251, 2) -> "625,5"; com casas=2 -> "625,50". Nunca arredonda: valor
    que nao cabe em duas casas e defeito do gerador, e aparece como erro."""
    valor = F(valor)
    if not exato(valor):
        raise ValueError(f"{valor} nao cabe em duas casas")
    centavos = abs(valor.numerator * 100 // valor.denominator)
    inteiro, resto = divmod(centavos, 100)
    texto = f"{inteiro:,}".replace(",", ".")
    decimais = f"{resto:02d}"
    if casas is None:
        decimais = decimais.rstrip("0")
    if decimais:
        texto += "," + decimais
    return ("-" if valor < 0 else "") + texto


@dataclass(frozen=True)
class Unidade:
    """Como o numero aparece: "R$ 80,00", "35%", "24 veículos"."""

    tipo: str = "nada"  # reais, porcento, coisa, nada
    um: str = ""
    muitos: str = ""

    def __call__(self, valor) -> str:
        if self.tipo == "reais":
            return "R$ " + numero(valor, 2)
        if self.tipo == "porcento":
            return numero(valor) + "%"
        if self.tipo == "coisa":
            return f"{numero(valor)} {self.um if abs(F(valor)) == 1 else self.muitos}"
        return numero(valor)

    @property
    def antes(self) -> str:
        return "R$" if self.tipo == "reais" else ""

    @property
    def depois(self) -> str:
        return {"porcento": "%", "coisa": self.muitos}.get(self.tipo, "")


REAIS = Unidade("reais")
PORCENTO = Unidade("porcento")
NADA = Unidade()


def coisa(um: str, muitos: str) -> Unidade:
    return Unidade("coisa", um, muitos)


_LIMPA = re.compile(r"[^\d,.\-]")


def ler_numero(texto: str) -> Fraction | None:
    """O que a pessoa digitou no celular: "R$ 1.250,50", "1250.5", "35%"."""
    t = _LIMPA.sub("", (texto or "").strip())
    if not re.search(r"\d", t) or len(t) > 15:
        return None
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"-?\d{1,3}(\.\d{3})+", t):
        t = t.replace(".", "")
    try:
        return F(t)
    except (ValueError, ZeroDivisionError):
        return None


# ----------------------------------------------------------------- pecas
@dataclass(frozen=True)
class Opcao:
    """Uma resposta de tocar (frase, regiao, carro) e o que dizer se errar."""

    chave: str
    texto: str
    porque: str = ""
    marcas: tuple[tuple[str, bool], ...] = ()  # nas situacoes: o que cada carro tem


@dataclass(frozen=True)
class Passo:
    """Um passo da resolucao.

    tipo "numero": resposta e Fraction; "escolha": a chave da opcao; "toque":
    o conjunto de chaves (toque em todos os que...).
    `erros` liga o valor errado ao motivo: e o que permite dizer ONDE a pessoa
    se perdeu, e nao so que errou.
    """

    pede: str
    resposta: object
    conta: str
    porque: str
    tipo: str = "numero"
    unidade: Unidade = NADA
    opcoes: tuple[Opcao, ...] = ()
    erros: dict = field(default_factory=dict)
    empurrao: str = ""
    mostra: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        # com certos numeros, a conta errada da o valor certo: ai nao e erro
        self.erros.pop(self.resposta, None)

    @property
    def dita(self) -> str:
        """A resposta por extenso."""
        if self.tipo == "numero":
            return self.unidade(self.resposta)
        certas = {self.resposta} if self.tipo == "escolha" else self.resposta
        return "; ".join(o.texto for o in self.opcoes if o.chave in certas)


@dataclass(frozen=True)
class Alternativa:
    texto: str
    certa: bool
    porque: str
    valor: Fraction | None = None


@dataclass(frozen=True)
class Palpite:
    """O chute com o dedo, antes da conta. A escala e a do desenho."""

    pede: str
    minimo: Fraction
    maximo: Fraction
    pulo: Fraction
    certo: Fraction
    unidade: Unidade

    def distancia(self, valor: Fraction) -> str:
        folga = abs(F(valor) - self.certo) / (self.maximo - self.minimo)
        return "na mosca" if folga <= F(3, 100) else "perto" if folga <= F(10, 100) else "longe"


@dataclass(frozen=True)
class Problema:
    enunciado: str
    passos: tuple[Passo, ...]
    alternativas: tuple[Alternativa, ...]
    figura: dict
    regra: str  # a ideia em uma linha, para levar para a prova
    atalho: str = ""  # como cortar alternativa sem fazer a conta
    cortadas: frozenset[int] = frozenset()  # posicoes que o atalho elimina
    palpite: Palpite | None = None

    @property
    def certa(self) -> str:
        return LETRAS[next(i for i, a in enumerate(self.alternativas) if a.certa)]

    def desenho(self, feitos: int) -> dict:
        """O desenho depois de `feitos` passos: cada passo acrescenta o seu."""
        atual = dict(self.figura)
        for passo in self.passos[:feitos]:
            atual.update(passo.mostra)
        return atual


def alternativas(
    certa: Fraction, porque: str, erros: Iterable[tuple[Fraction, str]], unidade: Unidade,
    quantas: int = 5, inteiro: bool = False,
) -> tuple[Alternativa, ...]:
    """A certa e as primeiras erradas que servem, em ordem de tamanho, como nas
    provas. Errada que nao da para escrever, repetida, negativa ou (quando se
    contam pessoas) quebrada fica de fora."""
    vistos = {F(certa): porque}
    for valor, motivo in erros:
        valor = F(valor)
        if valor in vistos or valor <= 0 or not exato(valor) or (inteiro and valor.denominator != 1):
            continue
        vistos[valor] = motivo
        if len(vistos) == quantas:
            break
    if len(vistos) < quantas:
        raise Refazer("faltou alternativa errada")
    return tuple(Alternativa(unidade(v), v == certa, m, v) for v, m in sorted(vistos.items()))


def embaralhadas(sorteio: random.Random, itens: list[Alternativa]) -> tuple[Alternativa, ...]:
    """Para frase, em que nao ha ordem de tamanho."""
    if len({a.texto for a in itens}) != len(itens) or sum(a.certa for a in itens) != 1:
        raise Refazer("alternativa repetida")
    sorteio.shuffle(itens)
    return tuple(itens)


def cortar(alts: tuple[Alternativa, ...], minimo=None, maximo=None) -> frozenset[int]:
    """Quais alternativas ficam fora da faixa que se ve sem fazer a conta."""
    fora = frozenset(
        i for i, a in enumerate(alts)
        if (minimo is not None and a.valor <= minimo) or (maximo is not None and a.valor >= maximo)
    )
    if any(alts[i].certa for i in fora):
        raise ValueError("o atalho cortou a alternativa certa")
    return fora


def cortar_frases(alts: tuple[Alternativa, ...], cai: Callable[[str], bool]) -> frozenset[int]:
    """O mesmo para frase: `cai` olha so a forma do texto."""
    fora = frozenset(i for i, a in enumerate(alts) if cai(a.texto))
    if any(alts[i].certa for i in fora):
        raise ValueError("o atalho cortou a alternativa certa")
    return fora


Gerador = Callable[[random.Random], Problema]


def gerar(gerador: Gerador, semente: int) -> Problema:
    sorteio = random.Random(semente)
    for _ in range(400):
        try:
            return gerador(sorteio)
        except Refazer:
            continue
    raise RuntimeError(f"{gerador.__name__}: 400 sorteios sem problema bom")
