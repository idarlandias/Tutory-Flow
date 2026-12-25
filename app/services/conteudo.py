"""Conteudo de estudo por assunto: resumo, flashcards e questoes.

Mora em app/conteudo/*.yaml e vai junto com o codigo — nao e importado para o
banco. O banco guarda so o que e do usuario (em que caixa esta cada cartao, as
tentativas de mini-simulado), apontando para o conteudo por chave de texto.
Assim, corrigir uma questao e editar o arquivo e publicar; nao ha o que
sincronizar.

O elo com o plano e o NOME do assunto, igual ao do seed. E o mesmo elo que
leva o progresso de um plano para outro: o conteudo vale para qualquer edital
que tenha um assunto com aquele nome.

Um arquivo pode servir a mais de um assunto do seed (`tambem:`), porque o
pacote importado da pagina de estudos junta varios assuntos do edital num so
(`origem: pacote`). Conteudo de pacote traz fonte e comentario, mas nao a
citacao literal conferida: por isso leva `aviso` obrigatorio, pode dividir um
assunto com o conteudo escrito aqui e, quando os dois existem, o daqui vem
primeiro.

Regras que `ler_arquivo` cobra, porque gabarito errado ensina errado:
  - toda questao tem 4 ou 5 alternativas, exatamente uma certa, a base (artigo,
    resolucao ou regra) e a explicacao;
  - todo cartao tem frente, verso e base;
  - nenhum id se repete.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from functools import lru_cache
from pathlib import Path

import yaml

from app.config import BASE_DIR

PASTA = BASE_DIR / "app" / "conteudo"
LETRAS = "ABCDE"
# Quatro (A-D) e o formato da prova de Jaguaribe (edital 002/2026, 13.1.2);
# cinco e o das demais. Vale por questao, nao por arquivo.
QUANTAS_ALTERNATIVAS = (4, 5)
ORIGEM_PACOTE = "pacote"
QUESTOES_DO_MINI = 10
CHAVE_VALIDA = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


class ConteudoInvalido(ValueError):
    """Arquivo de conteudo fora do formato. A mensagem diz onde."""


@dataclass(frozen=True)
class Ponto:
    texto: str
    base: str = ""


@dataclass(frozen=True)
class Secao:
    titulo: str
    pontos: tuple[Ponto, ...]


@dataclass(frozen=True)
class Cartao:
    chave: str  # "<conteudo>/<id>"
    frente: str
    verso: str
    base: str


@dataclass(frozen=True)
class Questao:
    chave: str  # "<conteudo>/<id>"
    enunciado: str
    alternativas: tuple[str, ...]
    correta: str  # letra, de A a E (A a D quando ha quatro alternativas)
    base: str
    explicacao: str
    trecho: str = ""  # citacao literal da fonte, quando a base e lei
    texto: str = ""  # texto de apoio (interpretacao), ja resolvido

    @property
    def letras(self) -> str:
        """Letras que esta questao usa: "ABCD" ou "ABCDE"."""
        return LETRAS[: len(self.alternativas)]

    @property
    def certa(self) -> str:
        return self.alternativas[LETRAS.index(self.correta)]


@dataclass(frozen=True)
class Conteudo:
    chave: str
    assunto: str
    rotulo: str
    fonte_nome: str
    fonte_url: str
    conferido_em: str
    resumo: tuple[Secao, ...]
    cartoes: tuple[Cartao, ...]
    questoes: tuple[Questao, ...]
    aviso: str = ""
    nome: str = ""  # titulo na tela; vazio = o proprio nome do assunto
    tambem: tuple[str, ...] = ()  # outros assuntos do seed que este conteudo cobre
    origem: str = ""  # "pacote" = importado, sem citacao literal conferida
    _questao: dict[str, Questao] = field(default_factory=dict, compare=False, repr=False)
    _cartao: dict[str, Cartao] = field(default_factory=dict, compare=False, repr=False)

    @property
    def titulo(self) -> str:
        return self.nome or self.assunto

    @property
    def assuntos(self) -> tuple[str, ...]:
        """Todos os assuntos do seed que este conteudo cobre, o principal primeiro."""
        return (self.assunto, *self.tambem)

    @property
    def pacote(self) -> bool:
        return self.origem == ORIGEM_PACOTE

    @property
    def tem_mini(self) -> bool:
        return len(self.questoes) >= QUESTOES_DO_MINI

    @property
    def conferido_br(self) -> str:
        return date.fromisoformat(self.conferido_em).strftime("%d/%m/%Y")


def _texto(valor, onde: str) -> str:
    if not isinstance(valor, str) or not valor.strip():
        raise ConteudoInvalido(f"{onde}: texto vazio")
    return " ".join(valor.split())


def ler_arquivo(caminho: Path) -> Conteudo:
    dados = yaml.safe_load(caminho.read_text(encoding="utf-8")) or {}
    nome = caminho.name
    chave = str(dados.get("chave", ""))
    if not CHAVE_VALIDA.match(chave):
        raise ConteudoInvalido(f"{nome}: chave invalida ({chave!r}); use letras minusculas e hifen")
    assunto = _texto(dados.get("assunto"), f"{nome}: assunto")
    fonte = dados.get("fonte") or {}
    textos = {k: str(v).strip() for k, v in (dados.get("textos") or {}).items()}

    resumo = tuple(
        Secao(
            titulo=_texto(sec.get("titulo"), f"{nome}: resumo[{i}].titulo"),
            pontos=tuple(
                Ponto(
                    texto=_texto(p.get("texto"), f"{nome}: resumo[{i}].pontos[{j}]"),
                    base=str(p.get("base", "")).strip(),
                )
                for j, p in enumerate(sec.get("pontos") or [])
            ),
        )
        for i, sec in enumerate(dados.get("resumo") or [])
    )
    if not resumo or any(not sec.pontos for sec in resumo):
        raise ConteudoInvalido(f"{nome}: resumo vazio ou secao sem pontos")

    vistos: set[str] = set()

    def novo_id(bruto, onde: str) -> str:
        ident = str(bruto or "")
        if not CHAVE_VALIDA.match(ident):
            raise ConteudoInvalido(f"{onde}: id invalido ({ident!r})")
        if ident in vistos:
            raise ConteudoInvalido(f"{onde}: id repetido ({ident})")
        vistos.add(ident)
        return f"{chave}/{ident}"

    cartoes = []
    for i, c in enumerate(dados.get("flashcards") or []):
        onde = f"{nome}: flashcards[{i}]"
        cartoes.append(
            Cartao(
                chave=novo_id(c.get("id"), onde),
                frente=_texto(c.get("frente"), f"{onde}.frente"),
                verso=_texto(c.get("verso"), f"{onde}.verso"),
                base=_texto(c.get("base"), f"{onde}.base"),
            )
        )

    questoes = []
    for i, q in enumerate(dados.get("questoes") or []):
        onde = f"{nome}: questoes[{i}]"
        alternativas = tuple(_texto(a, f"{onde}.alternativas") for a in (q.get("alternativas") or []))
        if len(alternativas) not in QUANTAS_ALTERNATIVAS:
            raise ConteudoInvalido(
                f"{onde}: precisa de 4 ou 5 alternativas, tem {len(alternativas)}"
            )
        if len(set(alternativas)) != len(alternativas):
            raise ConteudoInvalido(f"{onde}: alternativas repetidas")
        letras = LETRAS[: len(alternativas)]
        correta = str(q.get("correta", "")).strip().upper()
        if len(correta) != 1 or correta not in letras:
            raise ConteudoInvalido(f"{onde}: correta deve ser uma letra de A a {letras[-1]}")
        apoio = ""
        if q.get("texto"):
            if q["texto"] not in textos:
                raise ConteudoInvalido(f"{onde}: texto de apoio {q['texto']!r} nao existe em `textos`")
            apoio = textos[q["texto"]]
        questoes.append(
            Questao(
                chave=novo_id(q.get("id"), onde),
                enunciado=_texto(q.get("enunciado"), f"{onde}.enunciado"),
                alternativas=alternativas,
                correta=correta,
                base=_texto(q.get("base"), f"{onde}.base"),
                explicacao=_texto(q.get("explicacao"), f"{onde}.explicacao"),
                trecho=" ".join(str(q.get("trecho", "")).split()),
                texto=apoio,
            )
        )

    conferido = str(fonte.get("conferido_em", "")).strip()
    try:
        date.fromisoformat(conferido)
    except ValueError:
        raise ConteudoInvalido(
            f"{nome}: fonte.conferido_em precisa ser uma data AAAA-MM-DD (veio {conferido!r})"
        ) from None
    if not str(fonte.get("nome", "")).strip():
        raise ConteudoInvalido(f"{nome}: fonte.nome vazio")

    tambem = tuple(
        _texto(t, f"{nome}: tambem[{i}]") for i, t in enumerate(dados.get("tambem") or [])
    )
    if len({assunto, *tambem}) != len(tambem) + 1:
        raise ConteudoInvalido(f"{nome}: assunto repetido em `tambem`")
    origem = str(dados.get("origem", "")).strip()
    if origem not in ("", ORIGEM_PACOTE):
        raise ConteudoInvalido(f"{nome}: origem desconhecida ({origem!r})")
    aviso = " ".join(str(dados.get("aviso", "")).split())
    if origem == ORIGEM_PACOTE and not aviso:
        raise ConteudoInvalido(f"{nome}: conteudo de pacote precisa de `aviso`")

    return Conteudo(
        chave=chave,
        assunto=assunto,
        nome=" ".join(str(dados.get("nome", "")).split()),
        tambem=tambem,
        origem=origem,
        rotulo=str(dados.get("rotulo", "")).strip(),
        fonte_nome=str(fonte.get("nome", "")).strip(),
        fonte_url=str(fonte.get("url", "")).strip(),
        conferido_em=conferido,
        resumo=resumo,
        cartoes=tuple(cartoes),
        questoes=tuple(questoes),
        aviso=aviso,
        _questao={q.chave: q for q in questoes},
        _cartao={c.chave: c for c in cartoes},
    )


@lru_cache(maxsize=1)
def _tudo() -> dict[str, Conteudo]:
    achados: dict[str, Conteudo] = {}
    assuntos: dict[str, str] = {}
    for caminho in sorted(PASTA.glob("*.yaml")):
        if caminho.name.startswith("_"):
            continue
        conteudo = ler_arquivo(caminho)
        if conteudo.chave in achados:
            raise ConteudoInvalido(f"{caminho.name}: chave {conteudo.chave} repetida em outro arquivo")
        # um assunto, um conteudo escrito aqui. O de pacote e complemento:
        # pode repetir assunto, inclusive com outro pacote.
        if not conteudo.pacote:
            for assunto in conteudo.assuntos:
                if assunto in assuntos:
                    raise ConteudoInvalido(
                        f"{caminho.name}: o assunto ja tem conteudo em {assuntos[assunto]}"
                    )
                assuntos[assunto] = caminho.name
        achados[conteudo.chave] = conteudo
    return achados


def recarregar() -> None:
    _tudo.cache_clear()


def todos() -> list[Conteudo]:
    return list(_tudo().values())


def por_chave(chave: str) -> Conteudo | None:
    return _tudo().get(chave)


def do_assunto(nome: str | None) -> list[Conteudo]:
    """Todo conteudo que cobre o assunto. Vem primeiro o escrito aqui (com
    citacao conferida), depois o de pacote; em cada grupo, primeiro aquele em
    que o assunto e o principal."""
    if not nome:
        return []
    achados = [c for c in _tudo().values() if nome in c.assuntos]
    return sorted(achados, key=lambda c: (c.pacote, c.assunto != nome, c.chave))


def por_assunto(nome: str | None) -> Conteudo | None:
    achados = do_assunto(nome)
    return achados[0] if achados else None


def questao(chave: str) -> Questao | None:
    conteudo = por_chave(chave.split("/", 1)[0])
    return conteudo._questao.get(chave) if conteudo else None


def cartao(chave: str) -> Cartao | None:
    if chave.startswith("lei-seca/"):  # montado do texto da lei, nao de YAML
        from app.services import lei_seca

        return lei_seca.cartao(chave)
    conteudo = por_chave(chave.split("/", 1)[0])
    return conteudo._cartao.get(chave) if conteudo else None
