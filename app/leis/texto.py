"""Le o texto literal da lei e o divide sem mudar uma letra.

A fonte sao os arquivos de app/leis/fontes, tirados da pagina compilada do
Planalto. Regra unica deste modulo: tudo o que sai daqui como texto de lei e
pedaco EXATO da fonte. Juntar os dispositivos de um artigo devolve o artigo
inteiro (tests/test_lei_seca.py cobra). Quem altera texto, de proposito e com
aviso na tela, e so a funcao `trocas`, usada nos exercicios.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from functools import cached_property, lru_cache, wraps
from pathlib import Path
from threading import RLock

FONTES = Path(__file__).resolve().parent / "fontes"

# "Art. 26.", "Art. 165-A.", "Art 67-B." (a pagina traz este sem o ponto)
ARTIGO = re.compile(r"Art\.? (\d+)(-[A-Z])?\.? ")

# Onde comeca cada dispositivo. O que vem antes tem de ser fim de frase ou de
# item: "no inciso V - ..." e "nos §§ 1º e 2º" no meio da frase nao dividem.
DIVISOR = re.compile(
    r"(?:(?<=[;:.,)])|(?<=Produção de efeitos)) (?="
    r"[IVXLC]+ ?[-–] "
    r"|[a-z]\) "
    r"|\d\. "
    r"|§ ?\d+[ºo°]?(?:-[A-Z])?\.? "
    r"|Parágrafo único\. "
    r"|(?:Infração|Penalidade|Medida [Aa]dministrativa) ?[-–:] ?"
    r")"
    r"|(?<=[;,] [e]) (?=[IVXLC]+ ?[-–] |[a-z]\) )"
    r"|(?<=[;,] ou) (?=[IVXLC]+ ?[-–] |[a-z]\) )"
)
ROTULO = re.compile(
    r"(?P<inciso>[IVXLC]+) ?[-–] |(?P<alinea>[a-z])\) |(?P<item>\d)\. "
    r"|(?P<paragrafo>§ ?\d+[ºo°]?(?:-[A-Z])?)\.? |(?P<unico>Parágrafo único)\. "
    r"|(?P<campo>Infração|Penalidade|Medida [Aa]dministrativa) ?[-–:] ?"
)

# Notas do texto compilado: dizem quem alterou, nao sao o comando da lei.
NOTA = re.compile(
    r"\((?:Redação dada|Incluíd[oa]|Revogad[oa] pel|Vide|Vigência|Renumerad|Acrescid"
    r"|Promulgação)[^()]*\)(?: Produção de efeitos)?"
)
LEI_DA_NOTA = re.compile(r"(Lei(?: Complementar)?|Medida Provisória) nº ([\d.]+), de (\d{4})")
SEM_VIGOR = re.compile(r"\((?:VETADO|[Rr]evogad[oa](?: pel[^()]*)?)\)")


_TRANCA = RLock()


def uma_vez(funcao):
    """lru_cache que calcula uma vez so, mesmo com duas telas abrindo juntas.

    O motor do Lei seca acha o dispositivo pelo proprio objeto ("is"), porque
    dois incisos podem ter texto igual. O lru_cache sozinho deixa duas telas
    calcularem ao mesmo tempo: ficavam duas copias da lei na memoria, uma nao
    achava a outra, e o bloco dava erro ate o app reiniciar.
    """
    guardada = lru_cache(maxsize=None)(funcao)

    @wraps(funcao)
    def chamar(*args):
        with _TRANCA:
            return guardada(*args)

    return chamar


@dataclass(frozen=True)
class Trecho:
    """Um pedaco de dispositivo. tipo "" = texto comum."""

    texto: str
    tipo: str = ""  # verbo | numero | prazo | orgao | chave | natureza | via | nota
    inicio: int = 0


@dataclass(frozen=True)
class Dispositivo:
    texto: str  # pedaco exato da fonte
    tipo: str  # caput | inciso | alinea | item | paragrafo | campo
    endereco: str  # "caput", "I", "§ 1º, II, a"

    @cached_property
    def trechos(self) -> tuple[Trecho, ...]:
        return _marcar(self.texto, self.tipo)

    @property
    def palavras(self) -> list[Trecho]:
        """So as palavras destacadas: sao elas que somem no passo 3."""
        return [t for t in self.trechos if t.tipo and t.tipo != "nota"]

    @property
    def sem_notas(self) -> str:
        return " ".join(NOTA.sub(" ", self.texto).split()).replace(" ;", ";")

    @property
    def sem_vigor(self) -> bool:
        return bool(SEM_VIGOR.search(self.texto)) and len(SEM_VIGOR.sub("", self.sem_notas)) < 25

    @property
    def nivel(self) -> int:
        return {"caput": 0, "paragrafo": 0, "campo": 1, "inciso": 1, "alinea": 2, "item": 3}[self.tipo]

    def chave_de(self, inicio: int) -> str:
        """Identidade de uma palavra. Leva o texto do dispositivo: se a lei
        mudar, o cartao antigo deixa de existir em vez de ensinar o revogado."""
        cru = f"{self.endereco}|{self.texto}|{inicio}"
        return hashlib.sha1(cru.encode()).hexdigest()[:12]


@dataclass(frozen=True)
class Artigo:
    numero: str
    texto: str
    fonte: str  # nome do arquivo

    @property
    def chave(self) -> str:
        return f"ctb-{self.numero}"

    @property
    def dispositivos(self) -> tuple[Dispositivo, ...]:
        with _TRANCA:
            if "_dispositivos" not in self.__dict__:
                self.__dict__["_dispositivos"] = _dividir(self.texto)
            return self.__dict__["_dispositivos"]

    @property
    def alteracoes(self) -> list[str]:
        """Leis citadas nas notas, da mais recente para a mais antiga."""
        achadas = {
            (int(ano), f"{tipo} {numero}/{ano}")
            for nota in NOTA.findall(self.texto)
            for tipo, numero, ano in LEI_DA_NOTA.findall(nota)
        }
        return [nome for _, nome in sorted(achadas, reverse=True)]

    @property
    def vetado(self) -> bool:
        """O artigo inteiro esta sem vigor (vetado ou revogado)."""
        return len(self.dispositivos) == 1 and self.dispositivos[0].sem_vigor

    @property
    def sem_vigor(self) -> list[str]:
        return [d.endereco for d in self.dispositivos if d.sem_vigor]

    @property
    def tamanho(self) -> int:
        return sum(len(d.sem_notas) for d in self.dispositivos)

    @property
    def palavras(self) -> list[tuple[Dispositivo, Trecho]]:
        return [(d, t) for d in self.dispositivos if not d.sem_vigor for t in d.palavras]


def _dividir(texto: str) -> tuple[Dispositivo, ...]:
    pedacos = []
    inicio = 0
    for corte in DIVISOR.finditer(texto):
        pedacos.append(texto[inicio:corte.start()])
        inicio = corte.end()
    pedacos.append(texto[inicio:])

    saida: list[Dispositivo] = []
    acima = {"paragrafo": "", "inciso": "", "alinea": ""}
    for i, pedaco in enumerate(pedacos):
        m = ROTULO.match(pedaco) if i else None
        if m is None:
            saida.append(Dispositivo(pedaco, "caput", "caput"))
            continue
        grupo = m.lastgroup
        if grupo in ("paragrafo", "unico"):
            nome = " ".join(re.sub(r"§ ?", "§ ", m.group(grupo)).split())
            nome = re.sub(r"(?<=\d)[o°]", "º", nome)
            nome = re.sub(r"^(§ \d)(?=$|-)", r"\1º", nome)  # a pagina perdeu o "º" em alguns
            acima = {"paragrafo": "parágrafo único" if grupo == "unico" else nome,
                     "inciso": "", "alinea": ""}
            tipo = "paragrafo"
            partes = [acima["paragrafo"]]
        elif grupo == "inciso":
            acima.update(inciso=m.group(grupo), alinea="")
            tipo, partes = "inciso", [acima["paragrafo"], acima["inciso"]]
        elif grupo == "alinea":
            acima["alinea"] = m.group(grupo)
            tipo, partes = "alinea", list(acima.values())
        elif grupo == "item":
            tipo, partes = "item", [*acima.values(), m.group(grupo)]
        else:
            tipo, partes = "campo", [acima["paragrafo"], acima["inciso"], m.group(grupo).lower()]
        saida.append(Dispositivo(pedaco, tipo, ", ".join(p for p in partes if p)))
    return tuple(saida)


# ------------------------------------------------------------- destaques
_UM_NUMERAL = (
    r"(?:cento e (?:dez|vinte)|oitenta|sessenta|cinq[uü]enta|quarenta|trinta|vinte|quinze|doze|dez"
    r"|nove|oito|sete|seis|cinco|quatro|três|duas|dois|cem|(?:um|uma)(?= (?:metro|hora|ano|mês)\b))"
)
# "vinte e duas", "três mil e quinhentos": o numero composto e um so
_NUMERAL = rf"{_UM_NUMERAL}(?: mil)?(?: e (?:{_UM_NUMERAL}|quinhentos|meia)\b)*"
_UNIDADE_PRAZO = r"(?:dias?|meses|mês|anos?|horas?|minutos?)"
_UNIDADE = (
    r"(?:quilômetros por hora|km/h|por cento|metros?|centímetros|vezes|toneladas|quilogramas"
    r"|rodas|eixos)"
)
_QUANTO = (
    rf"(?:(?<![\d.,])\d[\d.,]*%? ?(?:(?:km/h|kg|m) )?\([^()]*\)|\d+(?:,\d+)?%|\d+(?:,\d+)?(?= {_UNIDADE_PRAZO}\b| {_UNIDADE}\b)"
    rf"|\b{_NUMERAL}\b)"
)
# Ordem importa: a primeira que casar naquele ponto vale.
MARCAS = [
    ("nota", NOTA),
    ("prazo", re.compile(rf"{_QUANTO} {_UNIDADE_PRAZO}\b(?! por\b)", re.I)),
    ("numero", re.compile(rf"{_QUANTO}(?: {_UNIDADE}\b)?", re.I)),
    ("chave", re.compile(
        r"\b(?:salvo|exceto|excetuad[oa]s?|vedad[oa]s?|proibid[oa]s?|sempre|somente|apenas|só"
        r"|nunca|desde que|independentemente|obrigatóri[oa]s?)\b", re.I)),
    ("verbo", re.compile(
        r"\b(?:não )?(?:deverão|deverá|devem|deve|poderão|poderá|podem|pode|obedecerão|obedecerá"
        r"|terão|terá|manterá|utilizará|caberá|serão|será|ficam|fica|classificam-se|sujeita"
        r"|(?:dar|far)-se-(?:á|ão)|é (?=livre|condição|assegurad|permitid|obrigat))\b", re.I)),
    ("orgao", re.compile(
        r"\b(?:CONTRAN|Contran|SENATRAN|Senatran|RENAVAM|Renavam|RENACH|Renach"
        r"|Sistema Nacional de Trânsito"
        r"|[Aa]utoridade (?:de trânsito|competente|policial|com circunscrição sobre a via)"
        r"|[Óó]rg(?:ão|ãos) (?:ou|e) entidades? (?:executiv[oa]s? )?(?:de trânsito|competentes?)"
        r"(?: ou rodoviário)?|[Aa]gente(?:s)? (?:da autoridade )?de trânsito)")),
]
_NATUREZA = re.compile(r"\b(?:gravíssima|grave|média|leve)\b", re.I)
_MEDIDA = re.compile(
    r"\b(?:suspensão do direito de dirigir|apreensão|remoção|retenção|recolhimento)\b", re.I)
# Conduta da infracao comeca pelo verbo: "Dirigir", "Deixar", "Estacionar".
_VERBO_DA_CONDUTA = re.compile(r"(?<=\. )[A-Z][a-zà-ú]+[aei]r(?:-se|-lo)?(?= )")
# Numero que e endereco de norma nao e dado a decorar.
_REMISSAO = re.compile(
    r"(?:arts?\.|§§?|incisos?|nº|no|Lei|e) ?(?:\d[\d.]*(?:-[A-Z])?[ºo°]?(?:, | e )?)+", re.I)


# Classificacao das vias (arts. 60 e 61): aqui o nome da via e a resposta.
_VIA = re.compile(
    r"\b(?:vias? (?:urbanas|rurais|de trânsito rápido|arterial|arteriais|coletoras?|loca(?:l|is))"
    r"|rodovias(?: de pista (?:dupla|simples))?|estradas)\b")


def _marcar(texto: str, tipo: str) -> tuple[Trecho, ...]:
    marcas = list(MARCAS)
    if tipo == "campo":
        marcas += [("natureza", _NATUREZA), ("natureza", _MEDIDA)]
    if tipo == "caput":
        marcas.append(("verbo", _VERBO_DA_CONDUTA))
    if tipo in ("inciso", "alinea") and len(texto) < 90:
        marcas.append(("via", _VIA))
    remissoes = [m.span() for m in _REMISSAO.finditer(texto) if re.search(r"\d", m.group())
                 and re.match(r"(?i)arts?\.|§|inciso|nº|no |lei", m.group())]
    rotulo = ROTULO.match(texto) if tipo != "caput" else ARTIGO.match(texto)
    livre_de = rotulo.end() if rotulo else 0
    ocupado: list[tuple[int, int, str]] = []
    for nome, regra in marcas:
        for m in regra.finditer(texto):
            a, b = m.span()
            if a < livre_de and nome != "nota":
                continue
            if any(a < fim and b > ini for ini, fim, _ in ocupado):
                continue
            if nome in ("numero", "prazo") and any(a < fim and b > ini for ini, fim in remissoes):
                continue
            ocupado.append((a, b, nome))
    ocupado.sort()
    trechos: list[Trecho] = []
    cursor = 0
    for a, b, nome in ocupado:
        if a > cursor:
            trechos.append(Trecho(texto[cursor:a], "", cursor))
        trechos.append(Trecho(texto[a:b], nome, a))
        cursor = b
    if cursor < len(texto):
        trechos.append(Trecho(texto[cursor:], "", cursor))
    return tuple(trechos)


# ------------------------------------------------------------- trocas
# Cada par e uma pegadinha classica de prova. A troca vale nos dois sentidos,
# menos em _SO_IDA.
_PARES = [
    ("deverá", "poderá"), ("deverão", "poderão"), ("deve", "pode"), ("devem", "podem"),
    ("vedado", "permitido"), ("vedada", "permitida"), ("vedados", "permitidos"),
    ("vedadas", "permitidas"), ("proibido", "permitido"), ("proibida", "permitida"),
    ("obrigatório", "facultativo"), ("obrigatória", "facultativa"),
    ("obrigatórios", "facultativos"), ("obrigatórias", "facultativas"),
    ("direita", "esquerda"), ("direito da via", "esquerdo da via"),
    ("lado direito", "lado esquerdo"), ("bordo direito", "bordo esquerdo"),
    ("superior", "inferior"), ("luz baixa", "luz alta"), ("à noite", "durante o dia"),
    ("vias urbanas", "vias rurais"), ("vias arteriais", "vias coletoras"),
    ("vias locais", "vias de trânsito rápido"), ("pista dupla", "pista simples"),
    ("diurno", "noturno"),
    ("retenção", "remoção"), ("antes de", "depois de"),
]
_SO_IDA = [
    ("não poderá", "poderá"), ("não poderão", "poderão"), ("não deverá", "deverá"),
    ("não pode", "pode"),
    ("salvo", "inclusive"), ("exceto", "inclusive"), ("somente", "preferencialmente"),
    ("apenas", "preferencialmente"), ("só", "sempre"), ("sempre", "preferencialmente"),
    ("nunca", "sempre"), ("desde que", "ainda que não"),
    ("independentemente", "dependendo"),
    ("gravíssima", "grave"), ("grave", "média"), ("média", "grave"), ("leve", "média"),
]
_NUMEROS = {
    "duas": "três", "dois": "três", "três": "cinco", "quatro": "cinco", "cinco": "três",
    "seis": "doze", "sete": "cinco", "oito": "seis", "nove": "oito", "dez": "cinco",
    "doze": "seis", "quinze": "trinta", "vinte": "trinta", "trinta": "sessenta",
    "quarenta": "sessenta", "cinquenta": "vinte", "cinqüenta": "vinte", "sessenta": "oitenta",
    "oitenta": "sessenta", "cem": "oitenta", "noventa": "oitenta", "cento e dez": "noventa",
    "um": "dois", "uma": "duas",
}
_VALOR = {
    "um": 1, "uma": 1, "dois": 2, "duas": 2, "três": 3, "quatro": 4, "cinco": 5, "seis": 6,
    "oito": 8, "dez": 10, "doze": 12, "vinte": 20, "trinta": 30, "sessenta": 60, "oitenta": 80,
    "noventa": 90, "quinze": 15, "quarenta": 40, "cinquenta": 50, "cinqüenta": 50, "cem": 100,
    "cento e dez": 110, "sete": 7, "nove": 9,
}
_TROCA = {a: b for a, b in _PARES} | {b: a for a, b in _PARES} | {a: b for a, b in _SO_IDA}
# "permitido -> vedado" e "vedado -> permitido": o ultimo par nao pode vencer
_TROCA |= {"permitido": "proibido", "permitida": "proibida"}
_ALVO = re.compile(
    r"\b(?:" + "|".join(re.escape(k) for k in sorted(_TROCA, key=len, reverse=True)) + r")\b", re.I)


@dataclass(frozen=True)
class Troca:
    dispositivo: Dispositivo
    inicio: int
    certo: str
    errado: str

    @property
    def texto(self) -> str:
        """O dispositivo com a troca. NAO e texto de lei: so para treino."""
        t = self.dispositivo.texto
        return t[: self.inicio] + self.errado + t[self.inicio + len(self.certo):]


def _como(modelo: str, novo: str) -> str:
    return novo[0].upper() + novo[1:] if modelo[0].isupper() else novo


def _outro_numero(certo: str) -> str | None:
    """Troca o numero mantendo algarismo e extenso de acordo um com o outro."""
    achados = [n for n in sorted(_NUMEROS, key=len, reverse=True)
               if re.search(rf"\b{n}\b", certo, re.I)]
    if len(achados) != 1 and not (achados and achados[0] == "cento e dez"):
        return None
    velho = achados[0]
    novo = _NUMEROS[velho]
    digitos = re.findall(r"\d+", certo)
    if len(digitos) > 1 or (digitos and int(digitos[0]) != _VALOR[velho]):
        return None
    if re.search(rf"\b{velho} mil\b", certo, re.I) or re.search(r"\b(?:quinhentos|meia)\b", certo):
        return None
    saida = re.sub(rf"\b{velho}\b", lambda m: _como(m.group(), novo), certo, flags=re.I)
    if digitos:
        saida = re.sub(r"\d+", str(_VALOR[novo]), saida)
    if velho in ("um", "uma"):  # "um metro" -> "dois metros"
        saida = re.sub(r"\b(metro|hora|ano)\b", r"\1s", saida)
        saida = re.sub(r"\bmês\b", "meses", saida)
    return saida


# sem cache: Dispositivo igual em dois artigos ("Infração - gravíssima;")
# devolveria a troca presa ao artigo errado. O cache e por artigo, no servico.
def trocas(d: Dispositivo) -> tuple[Troca, ...]:
    """Todas as versoes erradas possiveis deste dispositivo, uma troca so em
    cada. Fora: dentro de nota, dispositivo sem vigor, e troca que repetiria
    uma palavra ja presente ("a esquerda ou a esquerda" entrega a resposta)."""
    if d.sem_vigor:
        return ()
    notas = [m.span() for m in NOTA.finditer(d.texto)]
    livre = lambda a, b: not any(a < f and b > i for i, f in notas)  # noqa: E731
    saida: list[Troca] = []
    for t in d.palavras:
        if t.tipo in ("numero", "prazo"):
            novo = _outro_numero(t.texto)
            if novo and novo.lower() not in d.texto.lower():
                saida.append(Troca(d, t.inicio, t.texto, novo))
    verbais = {"poderá", "poderão", "pode", "podem", "deverá", "deverão", "deve", "devem"}
    for m in _ALVO.finditer(d.texto):
        if not livre(*m.span()):
            continue
        certo = m.group()
        errado = _TROCA[certo.lower()]
        # natureza so se troca na linha "Infração - ..."
        if certo.lower() in ("gravíssima", "grave", "média", "leve") and not (
            d.tipo == "campo" and d.texto.startswith("Infração")
        ):
            continue
        # "dispositivo de retenção" e a cadeirinha, nao a medida administrativa
        if certo.lower() == "retenção" and d.texto[: m.start()].endswith(("dispositivo de ", "dispositivos de ")):
            continue
        if certo.lower() == "permitida" and d.texto[: m.start()].endswith("máxima "):
            continue
        if errado not in verbais and re.search(rf"\b{re.escape(errado)}\b", d.texto, re.I):
            continue
        saida.append(Troca(d, m.start(), certo, _como(certo, errado)))
    return tuple(saida)


# ------------------------------------------------------------- acervo
@dataclass(frozen=True)
class Fonte:
    arquivo: str
    titulo: str
    baixado_em: str  # AAAA-MM-DD
    url: str
    artigos: tuple[Artigo, ...]

    @property
    def baixado_br(self) -> str:
        return "/".join(reversed(self.baixado_em.split("-")))


# "Art 67-B." vem colado no fim do 67-A; titulo de capitulo, no fim do 67.
_ARTIGO_COLADO = re.compile(r"(?<=[.)]) (?=Art\.? \d+-[A-Z]\.? [A-ZÀ-Ú(])")
_CAPITULO_NO_FIM = re.compile(r" CAPÍTULO [IVXLC]+(?:-[A-Z])? .*$")


@uma_vez
def ler_fonte(arquivo: str) -> Fonte:
    linhas = (FONTES / arquivo).read_text(encoding="utf-8").splitlines()
    cabecalho = [l.lstrip("# ") for l in linhas if l.startswith("#")]
    junto = " ".join(cabecalho)
    artigos = []
    for linha in linhas:
        if not linha.strip() or linha.startswith("#"):
            continue
        for parte in _ARTIGO_COLADO.split(" ".join(linha.split())):
            parte = _CAPITULO_NO_FIM.sub("", parte)
            m = ARTIGO.match(parte)
            if m is None:
                raise ValueError(f"{arquivo}: linha que nao comeca por artigo: {parte[:60]}")
            artigos.append(Artigo(m.group(1) + (m.group(2) or ""), parte, arquivo))
    return Fonte(
        arquivo=arquivo,
        titulo=cabecalho[0],
        baixado_em=re.search(r"baixado em (\d{4}-\d\d-\d\d)", junto).group(1),
        url=re.search(r"https://\S+", junto).group(),
        artigos=tuple(artigos),
    )
