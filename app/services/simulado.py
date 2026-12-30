"""Simulado completo: a prova inteira, com relogio, pausa e nota por materia.

A prova mora em app/simulados/*.yaml (gerada por scripts/importar_pacote.py) e
vai junto com o codigo, como o conteudo de estudo. O banco guarda so a
tentativa do usuario (`SimuladoFeito`) e o que ele marcou em cada questao.

Diferente do mini-simulado, aqui nada e sorteado nem embaralhado: a ordem das
questoes e das alternativas e a da prova, e a letra marcada e a letra da prova.

Relogio — quem manda e o servidor:
  tempo usado = (agora - iniciado_em) - pausas, limitado a duracao da prova;
  em pausa, o relogio para e a questao some da tela;
  esgotou, a prova e entregue sozinha no proximo pedido (`conferir_relogio`),
  com a hora em que o tempo acabou, e nao a hora em que o pedido chegou.
Toda funcao de relogio aceita `agora`, para o teste nao precisar dormir.

Aprovacao — as duas condicoes do edital ao mesmo tempo: o minimo de pontos no
total E o minimo de acertos em cada materia da regra.

Caderno de erros — questao errada entra com a resposta certa, a fonte e o
comentario, quando o assunto dela esta no plano ativo. Questao em branco so
entra quando foi o usuario quem entregou: prova entregue pelo relogio (ou
abandonada) nao despeja no caderno o que nem chegou a ser lido.

Regras que `ler_arquivo` cobra, porque gabarito errado ensina errado:
  - toda questao tem o numero de alternativas declarado na prova (4 ou 5),
    sem repeticao, e gabarito dentro dessas letras;
  - as questoes sao numeradas de 1 a N, sem buraco;
  - cada questao pertence a uma materia da regra, e a contagem por materia
    bate com a regra; a soma dos pontos da regra bate com o total da prova;
  - os minimos cabem na prova.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from functools import lru_cache
from pathlib import Path

import yaml
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import BASE_DIR
from app.models import Plano, RespostaSimulado, SimuladoFeito
from app.services import conclusao
from app.services import conteudo as acervo
from app.services import estudo as motor
from app.services.conteudo import CHAVE_VALIDA, LETRAS, QUANTAS_ALTERNATIVAS

PASTA = BASE_DIR / "app" / "simulados"
PREFIXO_DO_CONTEUDO = "pacote-"  # questao do assunto "pt1" -> conteudo "pacote-pt1"
_DESTAQUE = re.compile(r"\*\*(.+?)\*\*", re.S)


class SimuladoInvalido(ValueError):
    """Arquivo de simulado fora do formato. A mensagem diz onde."""


class ProvaFechada(ValueError):
    """A tentativa nao aceita mais resposta: entregue, pausada ou sem tempo."""


# ------------------------------------------------------------------ a prova
@dataclass(frozen=True)
class RegraMateria:
    materia: str
    questoes: int
    pontos_cada: float
    minimo_de_acertos: int

    @property
    def pontos(self) -> float:
        return self.questoes * self.pontos_cada


@dataclass(frozen=True)
class QuestaoSimulado:
    numero: int
    materia: str  # a da regra de aprovacao
    enunciado: str
    alternativas: tuple[str, ...]
    gabarito: str
    comentario: str
    fonte: str
    area: str = ""  # materia original, quando a regra junta varias numa so
    assunto: str = ""  # id do assunto no pacote ("pt1")
    texto: str = ""  # texto de apoio, ja resolvido
    dica: str = ""
    conferido: bool = True
    comentarios: tuple[str, ...] = ()  # um por alternativa, na ordem da prova
    pegadinhas: tuple[str, ...] = ()  # tipo de cada alternativa ("" = nenhum)
    macete: str = ""  # frase para decorar; como a dica, so aparece na correcao

    @property
    def letras(self) -> str:
        return LETRAS[: len(self.alternativas)]

    def comentario_de(self, letra: str) -> str:
        return self.comentarios[LETRAS.index(letra)] if self.comentarios else ""

    def pegadinha(self, letra: str) -> str:
        return acervo.pegadinha_de(self.pegadinhas, letra)

    @property
    def certa(self) -> str:
        return self.alternativas[LETRAS.index(self.gabarito)]

    @property
    def conteudo_chave(self) -> str:
        return f"{PREFIXO_DO_CONTEUDO}{self.assunto}" if self.assunto else ""


@dataclass(frozen=True)
class Simulado:
    chave: str
    nome: str
    banca: str
    alternativas: int
    duracao_minutos: int
    total_de_pontos: float
    minimo_total: float
    regra: tuple[RegraMateria, ...]
    questoes: tuple[QuestaoSimulado, ...]
    observacao: str = ""
    aviso: str = ""
    conferido_em: str = ""
    tema: str = ""  # cenario; vazio = pelo nome da prova
    do_banco: bool = False
    _por_numero: dict[int, QuestaoSimulado] = field(default_factory=dict, compare=False, repr=False)

    @property
    def duracao_segundos(self) -> int:
        return self.duracao_minutos * 60

    @property
    def letras(self) -> str:
        return LETRAS[: self.alternativas]

    @property
    def sem_conferencia(self) -> tuple[int, ...]:
        """Numeros das questoes que ainda nao tiveram segunda conferencia."""
        return tuple(q.numero for q in self.questoes if not q.conferido)

    def questao(self, numero: int) -> QuestaoSimulado | None:
        return self._por_numero.get(numero)


def _linhas(valor, onde: str) -> str:
    """Texto de prova: guarda a quebra de linha, tira o espaco sobrando."""
    if not isinstance(valor, str) or not valor.strip():
        raise SimuladoInvalido(f"{onde}: texto vazio")
    linhas = [" ".join(linha.split()) for linha in valor.strip().splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(linhas))


def _numero(valor, onde: str) -> float:
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        raise SimuladoInvalido(f"{onde}: precisa ser um numero (veio {valor!r})")
    return float(valor)


def _inteiro(valor, onde: str) -> int:
    if isinstance(valor, bool) or not isinstance(valor, int):
        raise SimuladoInvalido(f"{onde}: precisa ser um numero inteiro (veio {valor!r})")
    return valor


def ler_arquivo(caminho: Path) -> Simulado:
    dados = yaml.safe_load(caminho.read_text(encoding="utf-8")) or {}
    simulado = montar(dados, caminho.name, acervo.ler_comentarios(caminho))
    if caminho.stem != simulado.chave:
        raise SimuladoInvalido(f"{caminho.name}: o arquivo deve se chamar {simulado.chave}.yaml")
    return simulado


def montar(dados: dict, nome: str, extras: dict | None = None, do_banco: bool = False) -> Simulado:
    """Valida os dados de uma prova e monta o `Simulado` (arquivo ou banco)."""
    if not isinstance(dados, dict):
        raise SimuladoInvalido(f"{nome}: esperava um objeto com os campos da prova")
    extras = extras or {}
    chave = str(dados.get("chave", ""))
    if not CHAVE_VALIDA.match(chave):
        raise SimuladoInvalido(f"{nome}: chave invalida ({chave!r}); use letras minusculas e hifen")

    quantas = _inteiro(dados.get("alternativas"), f"{nome}: alternativas")
    if quantas not in QUANTAS_ALTERNATIVAS:
        raise SimuladoInvalido(f"{nome}: alternativas deve ser 4 ou 5 (veio {quantas})")
    letras = LETRAS[:quantas]
    duracao = _inteiro(dados.get("duracao_minutos"), f"{nome}: duracao_minutos")
    if duracao <= 0:
        raise SimuladoInvalido(f"{nome}: duracao_minutos deve ser maior que zero")

    regra = []
    for i, r in enumerate(dados.get("regra") or []):
        onde = f"{nome}: regra[{i}]"
        item = RegraMateria(
            materia=_linhas(r.get("materia"), f"{onde}.materia"),
            questoes=_inteiro(r.get("questoes"), f"{onde}.questoes"),
            pontos_cada=_numero(r.get("pontos_cada"), f"{onde}.pontos_cada"),
            minimo_de_acertos=_inteiro(r.get("minimo_de_acertos"), f"{onde}.minimo_de_acertos"),
        )
        if item.questoes <= 0 or item.pontos_cada <= 0:
            raise SimuladoInvalido(f"{onde}: questoes e pontos_cada devem ser maiores que zero")
        if not 0 <= item.minimo_de_acertos <= item.questoes:
            raise SimuladoInvalido(
                f"{onde}: minimo_de_acertos ({item.minimo_de_acertos}) nao cabe em "
                f"{item.questoes} questoes"
            )
        regra.append(item)
    if not regra:
        raise SimuladoInvalido(f"{nome}: regra vazia")
    materias = [r.materia for r in regra]
    if len(set(materias)) != len(materias):
        raise SimuladoInvalido(f"{nome}: materia repetida na regra")

    total_de_pontos = _numero(dados.get("total_de_pontos"), f"{nome}: total_de_pontos")
    minimo_total = _numero(dados.get("minimo_total"), f"{nome}: minimo_total")
    soma = sum(r.pontos for r in regra)
    if abs(soma - total_de_pontos) > 1e-9:
        raise SimuladoInvalido(
            f"{nome}: a regra soma {soma:g} pontos, mas total_de_pontos diz {total_de_pontos:g}"
        )
    if not 0 <= minimo_total <= total_de_pontos:
        raise SimuladoInvalido(f"{nome}: minimo_total fora de 0 a {total_de_pontos:g}")

    textos = {
        str(k): _linhas(v, f"{nome}: textos.{k}") for k, v in (dados.get("textos") or {}).items()
    }
    questoes = []
    for i, q in enumerate(dados.get("questoes") or []):
        numero = q.get("numero")
        onde = f"{nome}: questao {numero}"
        if numero != i + 1:
            raise SimuladoInvalido(
                f"{nome}: questoes[{i}] deveria ser a de numero {i + 1} (veio {numero!r})"
            )
        alternativas = tuple(
            _linhas(a, f"{onde}.alternativas") for a in (q.get("alternativas") or [])
        )
        if len(alternativas) != quantas:
            raise SimuladoInvalido(
                f"{onde}: a prova tem {quantas} alternativas por questao, esta tem "
                f"{len(alternativas)}"
            )
        if len(set(alternativas)) != len(alternativas):
            raise SimuladoInvalido(f"{onde}: alternativas repetidas")
        gabarito = str(q.get("gabarito", "")).strip().upper()
        if len(gabarito) != 1 or gabarito not in letras:
            raise SimuladoInvalido(f"{onde}: gabarito deve ser uma letra de A a {letras[-1]}")
        materia = _linhas(q.get("materia"), f"{onde}.materia")
        if materia not in materias:
            raise SimuladoInvalido(f"{onde}: materia {materia!r} nao esta na regra")
        assunto = str(q.get("assunto") or "")
        if assunto and not CHAVE_VALIDA.match(assunto):
            raise SimuladoInvalido(f"{onde}: assunto invalido ({assunto!r})")
        apoio = ""
        if q.get("texto"):
            if q["texto"] not in textos:
                raise SimuladoInvalido(
                    f"{onde}: texto de apoio {q['texto']!r} nao existe em `textos`"
                )
            apoio = textos[q["texto"]]
        if not isinstance(q.get("conferido", True), bool):
            raise SimuladoInvalido(f"{onde}: conferido deve ser true ou false")
        try:
            comentarios = acervo.comentarios_da_questao(
                q.get("comentarios"), extras.get(str(numero)), alternativas, onde
            )
            pegadinhas = acervo.pegadinhas_da_questao(
                q.get("pegadinhas"), alternativas, gabarito, onde
            )
        except acervo.ConteudoInvalido as erro:
            raise SimuladoInvalido(str(erro)) from None
        questoes.append(
            QuestaoSimulado(
                numero=numero,
                materia=materia,
                area=" ".join(str(q.get("area") or "").split()),
                assunto=assunto,
                texto=apoio,
                enunciado=_linhas(q.get("enunciado"), f"{onde}.enunciado"),
                alternativas=alternativas,
                gabarito=gabarito,
                comentario=_linhas(q.get("comentario"), f"{onde}.comentario"),
                dica=_linhas(q["dica"], f"{onde}.dica") if q.get("dica") else "",
                fonte=_linhas(q.get("fonte"), f"{onde}.fonte"),
                conferido=q.get("conferido", True),
                comentarios=comentarios,
                pegadinhas=pegadinhas,
                macete=_linhas(q["macete"], f"{onde}.macete") if q.get("macete") else "",
            )
        )
    if not questoes:
        raise SimuladoInvalido(f"{nome}: prova sem questoes")
    for r in regra:
        achadas = sum(1 for q in questoes if q.materia == r.materia)
        if achadas != r.questoes:
            raise SimuladoInvalido(
                f"{nome}: a regra pede {r.questoes} questoes de {r.materia}, a prova tem {achadas}"
            )

    conferido = str(dados.get("conferido_em", "")).strip()
    try:
        date.fromisoformat(conferido)
    except ValueError:
        raise SimuladoInvalido(
            f"{nome}: conferido_em precisa ser uma data AAAA-MM-DD (veio {conferido!r})"
        ) from None

    from app.services import temas

    tema = str(dados.get("tema") or "").strip()
    if tema and tema not in temas.TEMAS:
        raise SimuladoInvalido(f"{nome}: tema desconhecido ({tema!r}); use um de {sorted(temas.TEMAS)}")

    return Simulado(
        chave=chave,
        nome=_linhas(dados.get("nome"), f"{nome}: nome"),
        banca=_linhas(dados.get("banca"), f"{nome}: banca"),
        alternativas=quantas,
        duracao_minutos=duracao,
        total_de_pontos=total_de_pontos,
        minimo_total=minimo_total,
        regra=tuple(regra),
        questoes=tuple(questoes),
        observacao=" ".join(str(dados.get("observacao") or "").split()),
        aviso=" ".join(str(dados.get("aviso") or "").split()),
        conferido_em=conferido,
        tema=tema,
        do_banco=do_banco,
        _por_numero={q.numero: q for q in questoes},
    )


@lru_cache(maxsize=1)
def _tudo() -> dict[str, Simulado]:
    achados = [
        ler_arquivo(caminho)
        for caminho in sorted(PASTA.glob("*.yaml"))
        if not caminho.name.startswith("_")
    ]
    return {s.chave: s for s in sorted(achados, key=lambda s: (s.nome, s.chave))}


# Provas que chegaram pelo banco (app/services/pacotes.py)
_banco: dict[str, Simulado] = {}


def usar_do_banco(simulados: dict[str, Simulado]) -> None:
    global _banco
    _banco = dict(simulados)


def do_repositorio(chave: str) -> bool:
    return chave in _tudo()


def recarregar() -> None:
    _tudo.cache_clear()


def todos() -> list[Simulado]:
    return [*_tudo().values(), *_banco.values()]


def por_chave(chave: str) -> Simulado | None:
    return _tudo().get(chave) or _banco.get(chave)


def sem_marcas(texto: str) -> str:
    """Texto de prova numa linha so e sem o `**` do destaque."""
    return " ".join(_DESTAQUE.sub(r"\1", texto).split())


# ------------------------------------------------------------------- a nota
@dataclass(frozen=True)
class NotaMateria:
    materia: str
    questoes: int
    acertos: int
    pontos: float
    pontos_possiveis: float
    minimo: int
    passou: bool

    @property
    def faltaram(self) -> int:
        return max(0, self.minimo - self.acertos)


@dataclass(frozen=True)
class Nota:
    materias: tuple[NotaMateria, ...]
    acertos: int
    total: int
    em_branco: int
    pontos: float
    total_de_pontos: float
    minimo_total: float
    passou_no_total: bool
    aprovado: bool

    @property
    def reprovou_em(self) -> tuple[str, ...]:
        return tuple(m.materia for m in self.materias if not m.passou)


def corrigir(simulado: Simulado, marcadas: dict[int, str]) -> Nota:
    """A nota da prova a partir do que foi marcado (numero -> letra; ausente
    ou vazio = em branco). Aprovado = minimo no total E em cada materia."""
    materias = []
    for r in simulado.regra:
        acertos = sum(
            1
            for q in simulado.questoes
            if q.materia == r.materia and marcadas.get(q.numero) == q.gabarito
        )
        materias.append(
            NotaMateria(
                materia=r.materia,
                questoes=r.questoes,
                acertos=acertos,
                pontos=acertos * r.pontos_cada,
                pontos_possiveis=r.pontos,
                minimo=r.minimo_de_acertos,
                passou=acertos >= r.minimo_de_acertos,
            )
        )
    pontos = sum(m.pontos for m in materias)
    passou_no_total = pontos >= simulado.minimo_total
    return Nota(
        materias=tuple(materias),
        acertos=sum(m.acertos for m in materias),
        total=len(simulado.questoes),
        em_branco=sum(1 for q in simulado.questoes if not marcadas.get(q.numero)),
        pontos=pontos,
        total_de_pontos=simulado.total_de_pontos,
        minimo_total=simulado.minimo_total,
        passou_no_total=passou_no_total,
        aprovado=passou_no_total and all(m.passou for m in materias),
    )


def marcadas(feito: SimuladoFeito) -> dict[int, str]:
    return {r.numero: r.marcada for r in feito.respostas if r.marcada}


def nota(feito: SimuladoFeito) -> Nota | None:
    simulado = por_chave(feito.simulado_chave)
    return corrigir(simulado, marcadas(feito)) if simulado else None


def historico(db: Session, limite: int = 20) -> list[dict]:
    """As provas entregues, da mais recente para a mais antiga, com a nota por
    materia. E o que o painel de Desempenho e /api/desempenho mostram.

    Fica fora da taxa de acerto e da projecao do plano de proposito: aquelas
    contas sao por disciplina do edital do plano ativo, e o simulado tem a
    regra de pontos da propria prova."""
    feitos = db.scalars(
        select(SimuladoFeito)
        .where(SimuladoFeito.entregue_em.is_not(None))
        .order_by(SimuladoFeito.entregue_em.desc(), SimuladoFeito.id.desc())
        .limit(limite)
    )
    linhas = []
    for feito in feitos:
        simulado, resultado = por_chave(feito.simulado_chave), nota(feito)
        if simulado is None or resultado is None:
            continue  # arquivo do simulado saiu do repositorio
        linhas.append(
            {
                "id": feito.id,
                "chave": simulado.chave,
                "nome": simulado.nome,
                "banca": simulado.banca,
                "entregue_em": feito.entregue_em.isoformat(timespec="minutes"),
                "automatica": feito.automatica,
                "minutos_usados": feito.segundos_usados // 60,
                "acertos": resultado.acertos,
                "total": resultado.total,
                "em_branco": resultado.em_branco,
                "pontos": resultado.pontos,
                "total_de_pontos": resultado.total_de_pontos,
                "minimo_total": resultado.minimo_total,
                "aprovado": resultado.aprovado,
                "materias": [
                    {
                        "materia": m.materia,
                        "acertos": m.acertos,
                        "questoes": m.questoes,
                        "minimo": m.minimo,
                        "passou": m.passou,
                    }
                    for m in resultado.materias
                ],
            }
        )
    return linhas


# ----------------------------------------------------------------- o relogio
def segundos_usados(feito: SimuladoFeito, agora: datetime | None = None) -> int:
    """Tempo de prova ja gasto, sem as pausas, limitado a duracao."""
    if feito.entregue_em is not None:
        return feito.segundos_usados
    ate = feito.pausado_em or agora or datetime.now()
    corridos = int((ate - feito.iniciado_em).total_seconds()) - feito.segundos_pausados
    return max(0, min(feito.duracao_segundos, corridos))


def segundos_restantes(feito: SimuladoFeito, agora: datetime | None = None) -> int:
    return feito.duracao_segundos - segundos_usados(feito, agora)


def esgotado(feito: SimuladoFeito, agora: datetime | None = None) -> bool:
    return feito.entregue_em is None and segundos_restantes(feito, agora) <= 0


def _fim_do_tempo(feito: SimuladoFeito) -> datetime:
    """A hora em que o relogio chega a zero, contadas as pausas ja encerradas."""
    return feito.iniciado_em + timedelta(seconds=feito.duracao_segundos + feito.segundos_pausados)


def iniciar(db: Session, simulado: Simulado, agora: datetime | None = None) -> SimuladoFeito:
    feito = SimuladoFeito(
        simulado_chave=simulado.chave,
        iniciado_em=agora or datetime.now(),
        duracao_segundos=simulado.duracao_segundos,
        segundos_pausados=0,
        total=len(simulado.questoes),
    )
    for q in simulado.questoes:
        feito.respostas.append(RespostaSimulado(numero=q.numero, marcada="", revisar=False))
    db.add(feito)
    db.flush()
    return feito


def em_aberto(db: Session, simulado: Simulado) -> SimuladoFeito | None:
    return db.scalar(
        select(SimuladoFeito)
        .where(
            SimuladoFeito.simulado_chave == simulado.chave,
            SimuladoFeito.entregue_em.is_(None),
        )
        .order_by(SimuladoFeito.id.desc())
    )


def pausar(db: Session, feito: SimuladoFeito, agora: datetime | None = None) -> None:
    """Para o relogio. Sem efeito em prova entregue, ja pausada ou sem tempo."""
    agora = agora or datetime.now()
    if feito.entregue_em is not None or feito.pausado_em is not None or esgotado(feito, agora):
        return
    feito.pausado_em = agora
    db.flush()


def retomar(db: Session, feito: SimuladoFeito, agora: datetime | None = None) -> None:
    if feito.entregue_em is not None or feito.pausado_em is None:
        return
    agora = agora or datetime.now()
    feito.segundos_pausados += max(0, int((agora - feito.pausado_em).total_seconds()))
    feito.pausado_em = None
    db.flush()


def _resposta(feito: SimuladoFeito, numero: int) -> RespostaSimulado:
    resposta = next((r for r in feito.respostas if r.numero == numero), None)
    if resposta is None:
        raise ValueError("questão inválida")
    return resposta


def _aberta_para_resposta(feito: SimuladoFeito, agora: datetime | None) -> None:
    if feito.entregue_em is not None:
        raise ProvaFechada("prova já entregue")
    if feito.pausado_em is not None:
        raise ProvaFechada("prova pausada")
    if esgotado(feito, agora):
        raise ProvaFechada("tempo esgotado")


def marcar(
    db: Session, feito: SimuladoFeito, numero: int, letra: str, agora: datetime | None = None
) -> RespostaSimulado:
    """Marca a alternativa `letra` na questao `numero`. Letra vazia apaga a
    resposta (volta a ficar em branco)."""
    _aberta_para_resposta(feito, agora)
    resposta = _resposta(feito, numero)
    simulado = por_chave(feito.simulado_chave)
    letra = (letra or "").strip().upper()
    if letra and (simulado is None or len(letra) != 1 or letra not in simulado.letras):
        raise ValueError("alternativa inválida")
    resposta.marcada = letra
    db.flush()
    return resposta


def marcar_revisar(
    db: Session,
    feito: SimuladoFeito,
    numero: int,
    valor: bool | None = None,
    agora: datetime | None = None,
) -> RespostaSimulado:
    """Liga ou desliga o "voltar nesta depois". Sem `valor`, inverte."""
    _aberta_para_resposta(feito, agora)
    resposta = _resposta(feito, numero)
    resposta.revisar = (not resposta.revisar) if valor is None else bool(valor)
    db.flush()
    return resposta


def entregar(
    db: Session,
    feito: SimuladoFeito,
    plano: Plano | None = None,
    agora: datetime | None = None,
    automatica: bool = False,
) -> int:
    """Corrige a prova, grava a nota e manda os erros para o caderno. Devolve
    quantos erros entraram no caderno. Entregar duas vezes nao faz nada."""
    if feito.entregue_em is not None:
        return 0
    agora = agora or datetime.now()
    # sem tempo, a entrega e do relogio, mesmo que o pedido tenha sido do usuario
    automatica = automatica or esgotado(feito, agora)
    if feito.pausado_em is not None:
        retomar(db, feito, agora)
    usados = segundos_usados(feito, agora)
    simulado = por_chave(feito.simulado_chave)
    resultado = corrigir(simulado, marcadas(feito)) if simulado else None

    no_caderno = 0
    assuntos: dict[str, object] = {}
    for resposta in feito.respostas:
        questao = simulado.questao(resposta.numero) if simulado else None
        resposta.correta = bool(questao and resposta.marcada == questao.gabarito)
        if resposta.correta or questao is None or plano is None:
            continue
        if not resposta.marcada and automatica:
            continue
        if questao.conteudo_chave not in assuntos:
            conteudo = acervo.por_chave(questao.conteudo_chave)
            assuntos[questao.conteudo_chave] = (
                motor._assunto_no_plano(db, plano, conteudo.assuntos) if conteudo else None
            )
        assunto = assuntos[questao.conteudo_chave]
        if assunto is None:
            continue
        certa = f"{questao.gabarito}) {sem_marcas(questao.certa)}"
        marcada = (
            f"{resposta.marcada}) "
            f"{sem_marcas(questao.alternativas[LETRAS.index(resposta.marcada)])}"
            if resposta.marcada
            else "em branco"
        )
        anotacao = (
            f"Simulado {simulado.nome}, questão {questao.numero}. Certa: {certa} "
            f"Marquei: {marcada} Fonte: {sem_marcas(questao.fonte)} "
            f"{sem_marcas(questao.comentario)}"
        )
        if questao.dica:
            anotacao += f" Dica: {sem_marcas(questao.dica)}"
        if motor.anotar_erro(db, plano, assunto, sem_marcas(questao.enunciado), anotacao):
            no_caderno += 1

    feito.segundos_usados = usados
    feito.automatica = automatica
    feito.entregue_em = _fim_do_tempo(feito) if automatica else agora
    feito.total = len(feito.respostas)
    feito.acertos = resultado.acertos if resultado else 0
    feito.pontos = resultado.pontos if resultado else 0.0
    feito.aprovado = resultado.aprovado if resultado else None
    db.flush()
    if marcadas(feito):  # entregue em branco nao conta como feito no plano
        conclusao.dar_baixa_no_simulado(db, plano, feito.simulado_chave, usados // 60)
    return no_caderno


def conferir_relogio(
    db: Session, feito: SimuladoFeito, plano: Plano | None = None, agora: datetime | None = None
) -> bool:
    """Entrega a prova se o tempo acabou. Devolve True quando entregou agora."""
    if not esgotado(feito, agora):
        return False
    entregar(db, feito, plano, agora, automatica=True)
    return True


def descartar(db: Session, feito: SimuladoFeito) -> None:
    """Apaga uma tentativa ainda nao entregue (aberta sem querer)."""
    if feito.entregue_em is not None:
        raise ProvaFechada("prova já entregue não é descartada")
    db.delete(feito)
    db.flush()


# --------------------------------------------------------------- o historico
def ultimos(db: Session) -> dict[str, SimuladoFeito]:
    """Ultima tentativa ENTREGUE de cada simulado (chave -> tentativa)."""
    feitos = db.scalars(
        select(SimuladoFeito)
        .where(SimuladoFeito.entregue_em.is_not(None))
        .order_by(SimuladoFeito.entregue_em, SimuladoFeito.id)
    )
    return {f.simulado_chave: f for f in feitos}  # a mais recente sobrescreve


def entregues(db: Session, simulado: Simulado) -> list[SimuladoFeito]:
    """Tentativas entregues de um simulado, a mais recente primeiro."""
    return list(
        db.scalars(
            select(SimuladoFeito)
            .where(
                SimuladoFeito.simulado_chave == simulado.chave,
                SimuladoFeito.entregue_em.is_not(None),
            )
            .order_by(SimuladoFeito.entregue_em.desc(), SimuladoFeito.id.desc())
        )
    )
