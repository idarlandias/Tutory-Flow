"""Conteudo de estudo por assunto: resumo, flashcards e questoes.

Mora em app/conteudo/*.yaml e vai junto com o codigo — nao e importado para o
banco. O banco guarda so o que e do usuario (em que caixa esta cada cartao, as
tentativas de mini-simulado), apontando para o conteudo por chave de texto.
Assim, corrigir uma questao e editar o arquivo e publicar; nao ha o que
sincronizar.

Ha uma segunda porta: o quiz feito a partir de um PDF chega como pacote no
banco (`app/services/pacotes.py`), no MESMO formato e pela mesma validacao
(`montar`), para nao depender de publicar o app de novo.

Cada alternativa pode ter o seu comentario. O do conteudo importado de
Itaitinga e o dos pacotes vem na propria questao (`comentarios`); o dos demais
fica em `comentarios/<chave>.json`, com uma impressao digital das alternativas:
se elas mudarem de ordem ou de texto, o app se recusa a subir em vez de mostrar
o comentario na alternativa errada.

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

import hashlib
import json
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
# O que a banca trocou na alternativa errada -> nome na tela. A soma por tipo e
# o conselho de cada um ficam em app/services/pegadinhas.py.
PEGADINHAS = {
    "verbo": "Verbo trocado",
    "numero": "Número ou prazo trocado",
    "orgao": "Órgão trocado",
    "conceito": "Conceito trocado",
    "lista": "Lista mexida",
    "palavra": "Palavra que fecha",
}
QUESTOES_DO_MINI = 10
_DESTAQUE = re.compile(r"\*\*(.+?)\*\*", re.S)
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
    # um por alternativa, na ordem do arquivo; vazio = ainda nao escrito
    comentarios: tuple[str, ...] = ()
    conferido: bool = True
    motivo: str = ""  # por que falta conferir
    # tipo da pegadinha de cada alternativa, na ordem do arquivo ("" = nenhum)
    pegadinhas: tuple[str, ...] = ()
    dica: str = ""  # pista para ANTES de responder
    macete: str = ""  # frase para decorar, para DEPOIS de responder

    @property
    def letras(self) -> str:
        """Letras que esta questao usa: "ABCD" ou "ABCDE"."""
        return LETRAS[: len(self.alternativas)]

    @property
    def certa(self) -> str:
        return self.alternativas[LETRAS.index(self.correta)]

    def comentario(self, letra: str) -> str:
        """O comentario da alternativa `letra` (letra do arquivo), ou vazio."""
        return self.comentarios[LETRAS.index(letra)] if self.comentarios else ""

    def pegadinha(self, letra: str) -> str:
        """O tipo da pegadinha da alternativa `letra` (letra do arquivo), ou vazio."""
        return pegadinha_de(self.pegadinhas, letra)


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
    tema: str = ""  # cenario do quiz (app/services/temas.py); vazio = pelo assunto
    do_banco: bool = False  # chegou como pacote no banco, sem publicar o app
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


def _linhas(valor, onde: str) -> str:
    """Enunciado e alternativa: guarda a quebra de linha (itens I, II e III)."""
    _texto(valor, onde)
    linhas = [" ".join(linha.split()) for linha in valor.strip().splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(linhas))


def sem_marcas(texto: str) -> str:
    """Numa linha so e sem o `**` do destaque (caderno de erros, cartao)."""
    return " ".join(_DESTAQUE.sub(r"\1", texto).split())


def impressao(alternativas) -> str:
    """Impressao digital das alternativas, na ordem. Prende o comentario a elas."""
    return hashlib.sha256("\n".join(alternativas).encode("utf-8")).hexdigest()[:8]


def ler_comentarios(caminho: Path) -> dict[str, dict]:
    """`comentarios/<chave>.json` ao lado do arquivo de conteudo, se existir."""
    arquivo = caminho.parent / "comentarios" / f"{caminho.stem}.json"
    return json.loads(arquivo.read_text(encoding="utf-8")) if arquivo.exists() else {}


def comentarios_da_questao(
    proprios, extras: dict | None, alternativas: tuple[str, ...], onde: str
) -> tuple[str, ...]:
    """Um comentario por alternativa, ou nenhum. Vem da propria questao
    (`comentarios`, lista na ordem das alternativas) ou do arquivo a parte."""
    if proprios is None and extras is None:
        return ()
    if proprios is None:
        if extras.get("confere") != impressao(alternativas):
            raise ConteudoInvalido(
                f"{onde}: as alternativas mudaram depois que os comentarios foram escritos"
            )
        proprios = extras.get("comentarios")
    if not isinstance(proprios, list) or len(proprios) != len(alternativas):
        raise ConteudoInvalido(f"{onde}: precisa de um comentario por alternativa")
    return tuple(_texto(c, f"{onde}.comentarios[{i}]") for i, c in enumerate(proprios))


def pegadinhas_da_questao(
    lista, alternativas: tuple[str, ...], correta: str, onde: str
) -> tuple[str, ...]:
    """O tipo de pegadinha de cada alternativa, na ordem do arquivo, com ""
    onde o arquivo traz null. Sem o campo, ou so com null, devolve ()."""
    if lista is None:
        return ()
    if not isinstance(lista, list) or len(lista) != len(alternativas):
        raise ConteudoInvalido(
            f"{onde}: pegadinhas precisa de um item por alternativa ({len(alternativas)}), "
            "com null onde nao houver tipo"
        )
    for i, tipo in enumerate(lista):
        if tipo is not None and (not isinstance(tipo, str) or tipo not in PEGADINHAS):
            raise ConteudoInvalido(
                f"{onde}: pegadinhas[{i}] desconhecida ({tipo!r}); use um de {list(PEGADINHAS)} ou null"
            )
    certa = LETRAS.index(correta)
    if lista[certa] is not None:
        raise ConteudoInvalido(
            f"{onde}: pegadinhas[{certa}] e a alternativa certa e deve ser null (veio {lista[certa]!r})"
        )
    return tuple(tipo or "" for tipo in lista) if any(lista) else ()


def pegadinha_de(pegadinhas: tuple[str, ...], letra: str) -> str:
    """O tipo da alternativa `letra`. Vazio tambem quando a letra gravada nao
    existe mais, porque a questao mudou depois da resposta."""
    i = LETRAS.find(letra) if letra else -1
    return pegadinhas[i] if 0 <= i < len(pegadinhas) else ""


def ler_arquivo(caminho: Path) -> Conteudo:
    dados = yaml.safe_load(caminho.read_text(encoding="utf-8")) or {}
    return montar(dados, caminho.name, ler_comentarios(caminho))


def montar(dados: dict, nome: str, extras: dict | None = None, do_banco: bool = False) -> Conteudo:
    """Valida os dados de um assunto e monta o `Conteudo`. `nome` so aparece
    nas mensagens de erro; `extras` sao os comentarios guardados a parte."""
    if not isinstance(dados, dict):
        raise ConteudoInvalido(f"{nome}: esperava um objeto com os campos do assunto")
    extras = extras or {}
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
        alternativas = tuple(_linhas(a, f"{onde}.alternativas") for a in (q.get("alternativas") or []))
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
        conferido_q = q.get("conferido", True)
        if not isinstance(conferido_q, bool):
            raise ConteudoInvalido(f"{onde}: conferido deve ser true ou false")
        questoes.append(
            Questao(
                chave=novo_id(q.get("id"), onde),
                enunciado=_linhas(q.get("enunciado"), f"{onde}.enunciado"),
                alternativas=alternativas,
                correta=correta,
                base=_texto(q.get("base"), f"{onde}.base"),
                explicacao=_texto(q.get("explicacao"), f"{onde}.explicacao"),
                trecho=" ".join(str(q.get("trecho", "")).split()),
                texto=apoio,
                comentarios=comentarios_da_questao(
                    q.get("comentarios"), extras.get(str(q.get("id"))), alternativas, onde
                ),
                conferido=conferido_q,
                motivo=" ".join(str(q.get("motivo") or "").split()),
                pegadinhas=pegadinhas_da_questao(q.get("pegadinhas"), alternativas, correta, onde),
                dica=_texto(q["dica"], f"{onde}.dica") if q.get("dica") else "",
                macete=_texto(q["macete"], f"{onde}.macete") if q.get("macete") else "",
            )
        )
    sobrando = set(extras) - {str(q.get("id")) for q in dados.get("questoes") or []}
    if sobrando:
        raise ConteudoInvalido(f"{nome}: comentarios de questao que nao existe: {sorted(sobrando)}")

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

    from app.services import temas  # aqui: temas usa so o nome do assunto

    tema = str(dados.get("tema") or "").strip()
    if tema and tema not in temas.TEMAS:
        raise ConteudoInvalido(f"{nome}: tema desconhecido ({tema!r}); use um de {sorted(temas.TEMAS)}")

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
        tema=tema,
        do_banco=do_banco,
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


# Conteudo que chegou pelo banco. Trocado inteiro a cada leitura
# (`app/services/pacotes.py`); o dos arquivos nunca muda com o app no ar.
_banco: dict[str, Conteudo] = {}


def usar_do_banco(conteudos: dict[str, Conteudo]) -> None:
    global _banco
    _banco = dict(conteudos)


def do_repositorio(chave: str) -> bool:
    return chave in _tudo()


def recarregar() -> None:
    _tudo.cache_clear()


def todos() -> list[Conteudo]:
    return [*_tudo().values(), *_banco.values()]


def por_chave(chave: str) -> Conteudo | None:
    return _tudo().get(chave) or _banco.get(chave)


def do_assunto(nome: str | None) -> list[Conteudo]:
    """Todo conteudo que cobre o assunto. Vem primeiro o escrito aqui (com
    citacao conferida), depois o de pacote e por fim o que chegou pelo banco;
    em cada grupo, primeiro aquele em que o assunto e o principal."""
    if not nome:
        return []
    achados = [c for c in todos() if nome in c.assuntos]
    return sorted(achados, key=lambda c: (c.do_banco, c.pacote, c.assunto != nome, c.chave))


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
