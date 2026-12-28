"""Licoes: a lei ensinada em ideias curtas, com o texto oficial sempre a vista.

Mora em app/licoes/*.yaml (feita da lei oficial) ou chega pelo banco, como os
quizzes (`quiz_pacotes`, tipo "licao"), quando nasce de um PDF.

Uma licao tem de 3 a 7 ideias. Cada ideia segue a mesma ordem:
  tente    — um caso e uma pergunta, ANTES de ler;
  entenda  — a regra em portugues claro, o desenho, o texto da lei com a
             palavra que a prova cobra em destaque, a troca da banca e, quando
             ha um bom, o macete;
  perguntas — duas ou mais, sem o texto na tela: a primeira fecha a licao e as
             outras sao as que voltam nos dias seguintes.
No fim, um mapa: completo na primeira vez, com buracos quando volta.

Licao de Portugues (`materia: portugues`) segue a mesma ordem, mas nao tem lei:
no lugar de `lei` vem `regra`, com o nome certo na tela (a regra, no texto,
exemplos), e a troca da banca pode sair do texto que esta no desenho ou no caso.

O texto da lei nao e digitado: `artigo` e `onde` apontam para app/leis, e o app
busca o dispositivo inteiro. So lei que ainda nao esta em app/leis vem em
`texto`, com `base`. Arquivo com defeito impede o app de subir; pacote do banco
com defeito fica de fora e aparece na tela Estudo.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from functools import lru_cache
from pathlib import Path

import yaml

from app.config import BASE_DIR
from app.services.conteudo import CHAVE_VALIDA, LETRAS, ConteudoInvalido

PASTA = BASE_DIR / "app" / "licoes"
IDEIAS = (3, 7)
ALTERNATIVAS = (2, 5)
LIMITE_CLARO = 330  # letras por paragrafo do "em portugues claro"
LACUNA = re.compile(r"\*\*(.+?)\*\*")

VEICULOS = ("carro", "moto", "bicicleta", "onibus", "caminhao", "viatura", "ambulancia", "bonde", "pedestre")
LADOS = ("sul", "norte", "leste", "oeste")
TONS = ("", "ok", "quase", "nao")
MATERIAS = ("lei", "portugues")
NOMES_DA_REGRA = ("A regra", "No texto", "Exemplos")
# o que uma frase faz com o texto: (tom, carimbo na tela)
JULGA = {
    "dito": ("ok", "Está no texto"),
    "conclui": ("ok", "Dá para concluir"),
    "extrapola": ("nao", "Foi além do texto"),
    "reduz": ("nao", "Pegou só um pedaço"),
    "contradiz": ("nao", "Diz o contrário"),
    "troca": ("nao", "Trocou a peça"),
}


class LicaoInvalida(ConteudoInvalido):
    """Licao fora do formato. A mensagem diz onde."""


@dataclass(frozen=True)
class Pergunta:
    ident: str
    enunciado: str
    alternativas: tuple[str, ...]
    correta: int
    comentarios: tuple[str, ...]
    desenho: dict | None = None

    conferido = True  # licao so entra com a lei conferida; quem conta e scripts/quiz_pacote.py

    @property
    def certa(self) -> str:
        return self.alternativas[self.correta]


@dataclass(frozen=True)
class TrechoDeLei:
    base: str
    # (texto, destacado, nivel do dispositivo): juntar os textos de um
    # dispositivo devolve o dispositivo inteiro
    linhas: tuple[tuple[tuple[tuple[str, bool], ...], int], ...]
    nome: str = "Na letra da lei"

    @property
    def rotulo(self) -> str:
        return f"{self.nome}: {self.base}" if self.base else self.nome

    @property
    def texto(self) -> str:
        return " ".join("".join(t for t, _ in partes) for partes, _ in self.linhas)


@dataclass(frozen=True)
class Ideia:
    ident: str
    titulo: str
    tente: Pergunta
    caso: str
    claro: tuple[str, ...]
    desenho: dict | None
    lei: tuple[TrechoDeLei, ...]
    troca: dict | None
    macete: dict | None
    perguntas: tuple[Pergunta, ...]


@dataclass(frozen=True)
class Ramo:
    titulo: str
    folhas: tuple[tuple[tuple[str, bool], ...], ...]  # (texto, e lacuna)


@dataclass(frozen=True)
class Licao:
    chave: str
    nome: str
    promessa: str
    assunto: str
    rotulo: str
    tema: str
    minutos: int
    ordem: int
    fonte_nome: str
    fonte_url: str
    conferido_em: str
    ideias: tuple[Ideia, ...]
    centro: str
    ramos: tuple[Ramo, ...]
    aviso: str = ""
    do_banco: bool = False
    materia: str = "lei"
    _ideia: dict[str, Ideia] = field(default_factory=dict, compare=False, repr=False)

    @property
    def questoes(self) -> tuple[Pergunta, ...]:
        """Todas as perguntas, para quem conta ou confere (scripts, testes)."""
        return tuple(p for i in self.ideias for p in (i.tente, *i.perguntas))

    @property
    def lacunas(self) -> list[tuple[str, str]]:
        """(posicao "ramo.folha.parte", palavra escondida)."""
        return [
            (f"{r}.{f}.{p}", texto)
            for r, ramo in enumerate(self.ramos)
            for f, folha in enumerate(ramo.folhas)
            for p, (texto, some) in enumerate(folha)
            if some
        ]

    @property
    def conferido_br(self) -> str:
        return date.fromisoformat(self.conferido_em).strftime("%d/%m/%Y")

    def ideia(self, ident: str) -> Ideia | None:
        return self._ideia.get(ident)


# ------------------------------------------------------------------ leitura
def _texto(valor, onde: str, limite: int = 0) -> str:
    if not isinstance(valor, str) or not valor.strip():
        raise LicaoInvalida(f"{onde}: texto vazio")
    limpo = " ".join(valor.split())
    if limite and len(limpo) > limite:
        raise LicaoInvalida(f"{onde}: {len(limpo)} letras, o limite e {limite}; divida ou encurte")
    return limpo


def _lista(valor, onde: str, minimo: int, maximo: int) -> list:
    if not isinstance(valor, list) or not minimo <= len(valor) <= maximo:
        raise LicaoInvalida(f"{onde}: precisa de {minimo} a {maximo} itens")
    return valor


def _um_de(valor, opcoes, onde: str) -> str:
    if valor not in opcoes:
        raise LicaoInvalida(f"{onde}: {valor!r} nao existe; use {', '.join(o for o in opcoes if o)}")
    return valor


def _desenho(bruto, onde: str) -> dict | None:
    """Desenho por DADOS, e nao por SVG: assim ele tambem vem no pacote do
    banco, sem HTML, e tem sempre a mesma cara. `descricao` e o que o Ouvir le."""
    if bruto is None:
        return None
    if not isinstance(bruto, dict):
        raise LicaoInvalida(f"{onde}: desenho deve ser um objeto")
    tipo = _um_de(bruto.get("tipo"), ("cruzamento", "pista", "placas", "regua", "compara", "ordem", "numero",
                                      "texto", "frase", "soma", "decisao"), f"{onde}.tipo")
    if tipo == "texto":  # o proprio texto e a descricao
        return _desenho_de_texto(bruto, onde)
    d: dict = {"tipo": tipo, "descricao": _texto(bruto.get("descricao"), f"{onde}.descricao", 300)}
    if tipo == "cruzamento":
        d["forma"] = _um_de(bruto.get("forma", "cruz"), ("cruz", "rotatoria", "rodovia", "lote"), f"{onde}.forma")
        d["veiculos"] = [
            {
                "em": _um_de(v.get("em"), LADOS + ("dentro",), f"{onde}.em"),
                "tipo": _um_de(v.get("tipo", "carro"), VEICULOS, f"{onde}.veiculo"),
                "nome": str(v.get("nome", ""))[:1],
                "estado": _um_de(v.get("estado", ""), ("", "passa", "espera"), f"{onde}.estado"),
            }
            for v in _lista(bruto.get("veiculos"), f"{onde}.veiculos", 1, 4)
        ]
    elif tipo == "pista":
        d["linha"] = _um_de(bruto.get("linha", "tracejada"), ("tracejada", "continua", "dupla", "nenhuma"), f"{onde}.linha")
        d["sentidos"] = _um_de(bruto.get("sentidos", "dois"), ("um", "dois"), f"{onde}.sentidos")
        d["lateral"] = _um_de(bruto.get("lateral", ""), ("", "calcada", "acostamento", "ciclofaixa"), f"{onde}.lateral")
        d["veiculos"] = [
            {
                "faixa": _um_de(v.get("faixa"), ("esquerda", "direita", "lateral"), f"{onde}.faixa"),
                "pos": _um_de(v.get("pos", "meio"), ("frente", "meio", "atras"), f"{onde}.pos"),
                "tipo": _um_de(v.get("tipo", "carro"), VEICULOS, f"{onde}.veiculo"),
                "nome": str(v.get("nome", ""))[:1],
                "estado": _um_de(v.get("estado", ""), ("", "passa", "espera"), f"{onde}.estado"),
                "vira": _um_de(v.get("vira", ""), ("", "esquerda", "direita"), f"{onde}.vira"),
                "rumo": _um_de(v.get("rumo", "sobe"), ("sobe", "desce"), f"{onde}.rumo"),
            }
            for v in _lista(bruto.get("veiculos"), f"{onde}.veiculos", 1, 4)
        ]
    elif tipo == "placas":
        d["itens"] = [
            {"valor": _texto(str(i.get("valor", "")), f"{onde}.valor", 5), "nome": _texto(i.get("nome"), f"{onde}.nome", 40),
             "detalhe": " ".join(str(i.get("detalhe", "")).split())[:60]}
            for i in _lista(bruto.get("itens"), f"{onde}.itens", 1, 6)
        ]
    elif tipo == "regua":
        d["inicio"] = _texto(str(bruto.get("inicio", "0")), f"{onde}.inicio", 14)
        d["marcos"] = [
            {"ate": _texto(str(i.get("ate", "")), f"{onde}.ate", 22), "nome": _texto(i.get("nome"), f"{onde}.nome", 34),
             "detalhe": " ".join(str(i.get("detalhe", "")).split())[:60], "tom": _um_de(i.get("tom", ""), TONS, f"{onde}.tom")}
            for i in _lista(bruto.get("marcos"), f"{onde}.marcos", 2, 4)
        ]
    elif tipo == "compara":
        d["lados"] = [
            {"titulo": _texto(i.get("titulo"), f"{onde}.titulo", 34), "tom": _um_de(i.get("tom", ""), TONS, f"{onde}.tom"),
             "itens": [_texto(x, f"{onde}.item", 110) for x in _lista(i.get("itens"), f"{onde}.itens", 1, 5)]}
            for i in _lista(bruto.get("lados"), f"{onde}.lados", 2, 3)
        ]
    elif tipo == "ordem":
        d["itens"] = [
            {"nome": _texto(i.get("nome"), f"{onde}.nome", 44), "detalhe": " ".join(str(i.get("detalhe", "")).split())[:80],
             "veiculo": _um_de(i.get("veiculo", ""), ("",) + VEICULOS, f"{onde}.veiculo")}
            for i in _lista(bruto.get("itens"), f"{onde}.itens", 2, 6)
        ]
    elif tipo == "frase":
        d["blocos"] = [
            {"texto": _texto(str(i.get("texto", "")), f"{onde}.texto", 44), "papel": " ".join(str(i.get("papel", "")).split())[:34],
             "tom": _um_de(i.get("tom", ""), TONS + ("foco",), f"{onde}.tom")}
            for i in _lista(bruto.get("blocos"), f"{onde}.blocos", 2, 8)
        ]
        d["liga"] = _liga(bruto.get("liga"), d["blocos"], f"{onde}.liga")
    elif tipo == "soma":
        d["parcelas"] = [_parcela(i, f"{onde}.parcelas") for i in _lista(bruto.get("parcelas"), f"{onde}.parcelas", 2, 3)]
        d["total"] = _parcela(bruto.get("total"), f"{onde}.total")
        d["tom"] = _um_de(bruto.get("tom", "ok"), TONS, f"{onde}.tom")
    elif tipo == "decisao":
        d["pergunta"] = _texto(bruto.get("pergunta"), f"{onde}.pergunta", 100)
        d["saidas"] = [
            {"quando": _texto(str(i.get("quando", "")), f"{onde}.quando", 26), "entao": _texto(i.get("entao"), f"{onde}.entao", 70),
             "exemplo": " ".join(str(i.get("exemplo", "")).split())[:110], "tom": _um_de(i.get("tom", ""), TONS, f"{onde}.tom")}
            for i in _lista(bruto.get("saidas"), f"{onde}.saidas", 2, 4)
        ]
    else:
        d["valor"] = _texto(str(bruto.get("valor", "")), f"{onde}.valor", 12)
        d["nome"] = _texto(bruto.get("nome"), f"{onde}.nome", 80)
    return d


def _parcela(bruto, onde: str) -> dict:
    if not isinstance(bruto, dict):
        raise LicaoInvalida(f"{onde}: esperava valor e nome")
    return {"valor": _texto(str(bruto.get("valor", "")), f"{onde}.valor", 12), "nome": _texto(bruto.get("nome"), f"{onde}.nome", 70)}


def _liga(bruto, blocos: list[dict], onde: str) -> dict | None:
    """Quem manda em quem na frase: do bloco `de` para o bloco `para` (1 = primeiro)."""
    if bruto is None:
        return None
    de, para = bruto.get("de"), bruto.get("para")
    if not all(isinstance(x, int) and 1 <= x <= len(blocos) for x in (de, para)) or de == para:
        raise LicaoInvalida(f"{onde}: de e para sao numeros de blocos diferentes, a partir de 1")
    return {"de": blocos[de - 1]["texto"], "para": blocos[para - 1]["texto"], "nome": _texto(bruto.get("nome"), f"{onde}.nome", 40)}


def _desenho_de_texto(bruto, onde: str) -> dict:
    """Um texto curto com os trechos que decidem marcados e numerados e, se
    houver, frases carimbadas: o que esta no texto, o que da para concluir e o
    que foi alem, reduziu, contradisse ou trocou."""
    trecho = _texto(bruto.get("trecho"), f"{onde}.trecho", 800)
    marcas = _lista(bruto.get("marcas") or [], f"{onde}.marcas", 0, 4)
    tons, palavras = {}, []
    for m in marcas:
        palavra = _texto(m.get("palavra"), f"{onde}.palavra", 200)
        palavras.append(palavra)
        tons[palavra] = _um_de(m.get("tom", ""), TONS, f"{onde}.tom")
    partes = [
        {"texto": texto, "marca": palavras.index(texto) + 1 if forte else 0, "tom": tons.get(texto, "") if forte else ""}
        for texto, forte in _destacar(trecho, palavras, onde, "nao esta no trecho")
    ]
    julga = []
    for i in _lista(bruto.get("julga") or [], f"{onde}.julga", 0, 5):
        como = _um_de(i.get("como"), tuple(JULGA), f"{onde}.como")
        marca = i.get("marca", 0)
        if not isinstance(marca, int) or not 0 <= marca <= len(palavras):
            raise LicaoInvalida(f"{onde}: marca {marca!r} nao existe no trecho")
        julga.append({"como": como, "tom": JULGA[como][0], "carimbo": JULGA[como][1], "marca": marca,
                      "frase": _texto(i.get("frase"), f"{onde}.frase", 150), "nota": " ".join(str(i.get("nota", "")).split())[:140]})
    titulo = " ".join(str(bruto.get("titulo", "")).split())[:50]
    fala = [f"{titulo}." if titulo else "", trecho] + [f"{j['carimbo']}: {j['frase']} {j['nota']}" for j in julga]
    return {"tipo": "texto", "titulo": titulo, "trecho": trecho, "partes": partes, "julga": julga,
            "descricao": " ".join(x for x in fala if x).strip()}


def _pergunta(bruto, onde: str, com_desenho: bool = False) -> Pergunta:
    if not isinstance(bruto, dict):
        raise LicaoInvalida(f"{onde}: esperava uma pergunta")
    alternativas = tuple(_texto(a, f"{onde}.alternativas", 260) for a in
                         _lista(bruto.get("alternativas"), f"{onde}.alternativas", *ALTERNATIVAS))
    if len(set(alternativas)) != len(alternativas):
        raise LicaoInvalida(f"{onde}: alternativas repetidas")
    letra = str(bruto.get("correta", "")).strip().upper()
    if len(letra) != 1 or letra not in LETRAS[: len(alternativas)]:
        raise LicaoInvalida(f"{onde}: correta deve ser uma letra das alternativas")
    comentarios = tuple(_texto(c, f"{onde}.comentarios", 300) for c in
                        _lista(bruto.get("comentarios"), f"{onde}.comentarios", len(alternativas), len(alternativas)))
    ident = str(bruto.get("id") or "tente")
    if not CHAVE_VALIDA.match(ident):
        raise LicaoInvalida(f"{onde}: id invalido ({ident!r})")
    return Pergunta(
        ident, _texto(bruto.get("enunciado"), f"{onde}.enunciado", 520), alternativas, LETRAS.index(letra), comentarios,
        _desenho(bruto.get("desenho"), f"{onde}.desenho") if com_desenho else None,
    )


def _destacar(texto: str, marcar: list[str], onde: str, falta: str = "nao esta no texto da lei") -> tuple[tuple[str, bool], ...]:
    """Parte o texto nas palavras a destacar. Palavra que nao esta no texto,
    letra por letra, e erro: seria destacar o que a lei nao diz."""
    cortes: list[tuple[int, int]] = []
    for palavra in marcar:
        i = texto.find(palavra)
        if i < 0:
            raise LicaoInvalida(f"{onde}: {palavra!r} {falta}")
        cortes.append((i, i + len(palavra)))
    cortes.sort()
    saida, fim = [], 0
    for ini, ate in cortes:
        if ini < fim:
            raise LicaoInvalida(f"{onde}: destaques um em cima do outro")
        if ini > fim:
            saida.append((texto[fim:ini], False))
        saida.append((texto[ini:ate], True))
        fim = ate
    if fim < len(texto):
        saida.append((texto[fim:], False))
    return tuple(saida)


def _lei(bruto, onde: str) -> TrechoDeLei:
    from app.services import lei_seca

    if not isinstance(bruto, dict):
        raise LicaoInvalida(f"{onde}: esperava artigo e onde, ou texto e base")
    marcar = [str(m) for m in bruto.get("marcar") or []]
    if not bruto.get("artigo"):  # lei que ainda nao esta em app/leis
        texto = _texto(bruto.get("texto"), f"{onde}.texto", 900)
        return TrechoDeLei(_texto(bruto.get("base"), f"{onde}.base", 120), ((_destacar(texto, marcar, onde), 0),))
    artigo = lei_seca.artigos().get(str(bruto["artigo"]))
    if artigo is None:
        raise LicaoInvalida(f"{onde}: artigo {bruto['artigo']!r} nao esta em app/leis")
    pedidos = bruto.get("onde") or ["caput"]
    pedidos = [pedidos] if isinstance(pedidos, str) else pedidos
    por_endereco = {}
    for d in artigo.dispositivos:
        por_endereco.setdefault(d.endereco, d)
    linhas, sobra, enderecos = [], set(marcar), []
    for endereco in pedidos:
        d = por_endereco.get(endereco)
        if d is None or d.sem_vigor:
            raise LicaoInvalida(f"{onde}: {endereco!r} nao existe (ou nao vale mais) no art. {artigo.numero}")
        aqui = [m for m in marcar if m in d.sem_notas and m in sobra]
        sobra -= set(aqui)
        linhas.append((_destacar(d.sem_notas, aqui, onde), d.nivel))
        # "V, infração" e "§ 1º, II, a, 1" dizem demais: no rotulo basta "V" e "§ 1º, II, a"
        curto = re.sub(r"(, )?(infração|penalidade|medida administrativa)$", "", re.sub(r", \d+$", "", endereco))
        if curto and curto != "caput" and curto not in enderecos:
            enderecos.append(curto)
    if sobra:
        raise LicaoInvalida(f"{onde}: {sorted(sobra)} nao esta no texto da lei")
    # "III" e "III, c" juntos: quem diz onde esta a regra e o mais especifico
    enderecos = [e for e in enderecos if not any(o.startswith(f"{e}, ") for o in enderecos)]
    # "VII, a" e "VII, d" juntos viram "VII, a, d"
    grupos: dict[str, list[str]] = {}
    for e in enderecos:
        pai, _, fim = e.rpartition(", ")
        grupos.setdefault(pai, []).append(fim)
    junto = "; ".join(", ".join([pai, *fins] if pai else fins) for pai, fins in grupos.items())
    base = f"CTB, art. {artigo.numero}" + (f", {junto}" if junto else "")
    return TrechoDeLei(base, tuple(linhas))


def _regra(bruto, onde: str) -> TrechoDeLei:
    """O lugar da lei numa licao de Portugues: a regra, com exemplos nossos."""
    if not isinstance(bruto, dict):
        raise LicaoInvalida(f"{onde}: esperava nome, texto e marcar")
    texto = _texto(bruto.get("texto"), f"{onde}.texto", 900)
    marcar = [str(m) for m in bruto.get("marcar") or []]
    return TrechoDeLei(" ".join(str(bruto.get("base", "")).split())[:120], ((_destacar(texto, marcar, onde, "nao esta no texto da regra"), 0),),
                       _um_de(bruto.get("nome", NOMES_DA_REGRA[0]), NOMES_DA_REGRA, f"{onde}.nome"))


def _escrito(desenho: dict | None) -> str:
    """As palavras que o aluno ve no desenho de texto ou de frase."""
    if not desenho:
        return ""
    return desenho.get("trecho", "") or " ".join(b["texto"] for b in desenho.get("blocos", ()))


def _troca(bruto, visto: str, onde: str, falta: str) -> dict | None:
    if bruto is None:
        return None
    de = _texto(bruto.get("de"), f"{onde}.de", 90)
    if de.lower() not in visto.lower():
        raise LicaoInvalida(f"{onde}.de: {de!r} {falta}")
    return {"de": de, "para": _texto(bruto.get("para"), f"{onde}.para", 90),
            "aviso": _texto(bruto.get("aviso"), f"{onde}.aviso", 260)}


def _macete(bruto, onde: str) -> dict | None:
    if bruto is None:
        return None
    letras = [
        {"letra": _texto(str(x.get("letra", "")), f"{onde}.letra", 6), "vale": _texto(x.get("vale"), f"{onde}.vale", 60)}
        for x in bruto.get("letras") or []
    ]
    return {"frase": _texto(bruto.get("frase"), f"{onde}.frase", 160), "letras": letras}


def _ideia(bruto, onde: str, materia: str = "lei") -> Ideia:
    ident = str(bruto.get("id") or "")
    if not CHAVE_VALIDA.match(ident):
        raise LicaoInvalida(f"{onde}: id invalido ({ident!r})")
    onde = f"{onde} ({ident})"
    tente = bruto.get("tente") or {}
    entenda = bruto.get("entenda") or {}
    desenho = _desenho(entenda.get("desenho"), f"{onde}.entenda.desenho")
    pergunta = _pergunta(tente, f"{onde}.tente", com_desenho=True)
    caso = _texto(tente.get("caso"), f"{onde}.tente.caso", 420)
    if materia == "portugues":
        if entenda.get("lei"):
            raise LicaoInvalida(f"{onde}: licao de portugues nao tem lei; use regra")
        lei = tuple(_regra(x, f"{onde}.regra[{i}]") for i, x in enumerate(_lista(entenda.get("regra") or [], f"{onde}.regra", 0, 3)))
        if not lei and not desenho:
            raise LicaoInvalida(f"{onde}: precisa de regra ou de desenho")
        visto = " ".join([*(t.texto for t in lei), _escrito(desenho), _escrito(pergunta.desenho), caso])
        falta = "nao esta na regra, no desenho nem no caso"
    else:
        lei = tuple(_lei(x, f"{onde}.lei[{i}]") for i, x in enumerate(_lista(entenda.get("lei"), f"{onde}.lei", 1, 3)))
        visto, falta = " ".join(t.texto for t in lei), "nao esta no texto da lei mostrado"
    perguntas = tuple(
        _pergunta(p, f"{onde}.perguntas[{i}]", com_desenho=True)
        for i, p in enumerate(_lista(bruto.get("perguntas"), f"{onde}.perguntas", 2, 6))
    )
    if len({p.ident for p in perguntas}) != len(perguntas):
        raise LicaoInvalida(f"{onde}: id de pergunta repetido")
    return Ideia(
        ident=ident,
        titulo=_texto(bruto.get("titulo"), f"{onde}.titulo", 70),
        tente=pergunta,
        caso=caso,
        claro=tuple(_texto(c, f"{onde}.claro", LIMITE_CLARO) for c in _lista(entenda.get("claro"), f"{onde}.claro", 1, 3)),
        desenho=desenho,
        lei=lei,
        troca=_troca(entenda.get("troca"), visto, f"{onde}.troca", falta),
        macete=_macete(entenda.get("macete"), f"{onde}.macete"),
        perguntas=perguntas,
    )


def _folha(bruto, onde: str) -> tuple[tuple[str, bool], ...]:
    texto = _texto(bruto, onde, 90)
    partes, fim = [], 0
    for m in LACUNA.finditer(texto):
        if m.start() > fim:
            partes.append((texto[fim:m.start()], False))
        partes.append((m.group(1), True))
        fim = m.end()
    if fim < len(texto):
        partes.append((texto[fim:], False))
    if not any(some for _, some in partes):
        raise LicaoInvalida(f"{onde}: marque com ** a palavra que some quando o mapa volta")
    return tuple(partes)


def montar(dados: dict, nome: str, do_banco: bool = False) -> Licao:
    if not isinstance(dados, dict):
        raise LicaoInvalida(f"{nome}: esperava um objeto com os campos da licao")
    chave = str(dados.get("chave", ""))
    if not CHAVE_VALIDA.match(chave) or len(chave) > 60:
        raise LicaoInvalida(f"{nome}: chave invalida ({chave!r})")
    materia = _um_de(dados.get("materia", "lei"), MATERIAS, f"{nome}: materia")
    ideias = tuple(_ideia(x, f"{nome}: ideias[{i}]", materia) for i, x in enumerate(_lista(dados.get("ideias"), f"{nome}: ideias", *IDEIAS)))
    if len({i.ident for i in ideias}) != len(ideias):
        raise LicaoInvalida(f"{nome}: id de ideia repetido")
    mapa = dados.get("mapa") or {}
    ramos = tuple(
        Ramo(
            _texto(r.get("titulo"), f"{nome}: mapa.ramos[{i}].titulo", 40),
            tuple(_folha(f, f"{nome}: mapa.ramos[{i}].folhas[{j}]") for j, f in
                  enumerate(_lista(r.get("folhas"), f"{nome}: mapa.ramos[{i}].folhas", 1, 5))),
        )
        for i, r in enumerate(_lista(mapa.get("ramos"), f"{nome}: mapa.ramos", 2, 6))
    )
    fonte = dados.get("fonte") or {}
    conferido = str(fonte.get("conferido_em", "")).strip()
    try:
        date.fromisoformat(conferido)
    except ValueError:
        raise LicaoInvalida(f"{nome}: fonte.conferido_em precisa ser uma data AAAA-MM-DD") from None

    from app.services import temas

    tema = str(dados.get("tema") or "")
    if tema and tema not in temas.TEMAS:
        raise LicaoInvalida(f"{nome}: tema desconhecido ({tema!r})")
    minutos = dados.get("minutos", 0)
    if not isinstance(minutos, int) or not 4 <= minutos <= 20:
        raise LicaoInvalida(f"{nome}: minutos deve ficar entre 4 e 20")
    return Licao(
        chave=chave,
        nome=_texto(dados.get("nome"), f"{nome}: nome", 60),
        promessa=_texto(dados.get("promessa"), f"{nome}: promessa", 200),
        assunto=_texto(dados.get("assunto"), f"{nome}: assunto"),
        rotulo=" ".join(str(dados.get("rotulo", "")).split()),
        tema=temas.achar(tema, str(dados.get("rotulo", "")), str(dados.get("nome", "")), str(dados.get("assunto", ""))).chave,
        minutos=minutos,
        ordem=int(dados.get("ordem", 100)),
        fonte_nome=_texto(fonte.get("nome"), f"{nome}: fonte.nome"),
        fonte_url=str(fonte.get("url", "")).strip(),
        conferido_em=conferido,
        ideias=ideias,
        centro=_texto(mapa.get("centro"), f"{nome}: mapa.centro", 50),
        ramos=ramos,
        aviso=" ".join(str(dados.get("aviso", "")).split()),
        do_banco=do_banco,
        materia=materia,
        _ideia={i.ident: i for i in ideias},
    )


@lru_cache(maxsize=1)
def _arquivos() -> dict[str, Licao]:
    achadas: dict[str, Licao] = {}
    for caminho in sorted(PASTA.glob("*.yaml")):
        if caminho.name.startswith("_"):
            continue
        licao = montar(yaml.safe_load(caminho.read_text(encoding="utf-8")) or {}, caminho.name)
        if licao.chave in achadas:
            raise LicaoInvalida(f"{caminho.name}: chave {licao.chave} repetida")
        achadas[licao.chave] = licao
    return achadas


_banco: dict[str, Licao] = {}


def usar_do_banco(licoes: dict[str, Licao]) -> None:
    global _banco
    _banco = dict(licoes)


def do_repositorio(chave: str) -> bool:
    return chave in _arquivos()


def todas() -> list[Licao]:
    return sorted([*_arquivos().values(), *_banco.values()], key=lambda x: (x.do_banco, x.ordem, x.chave))


def por_chave(chave: str) -> Licao | None:
    return _arquivos().get(chave) or _banco.get(chave)


def do_assunto(nome: str | None) -> list[Licao]:
    return [x for x in todas() if x.assunto == nome] if nome else []
