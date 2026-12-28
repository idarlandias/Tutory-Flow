"""Pacotes de quiz guardados no banco (tabela `quiz_pacotes`).

E o caminho do PDF: quem prepara o quiz valida o pacote com `conferir`, grava
uma linha e ele aparece no app em segundos, sem publicar versao nova. Nada
aqui chama servico de fora.

O formato e o dos arquivos de app/conteudo (tipo "assunto") e de app/simulados
(tipo "simulado") e de app/licoes (tipo "licao"), em JSON, com exigencias a mais, porque ninguem revisa o
pacote num pull request:
  - comentario em TODA alternativa;
  - `origem: pacote` e `aviso` no assunto;
  - texto e texto: marca de HTML, link e caractere de controle sao recusados
    na entrada, e a tela escapa tudo de qualquer jeito;
  - tamanho limitado;
  - a chave nao pode repetir a de um arquivo do app.

Linha com defeito nunca derruba o app: fica de fora, vai para o log e aparece
em `defeitos()`, que a tela Estudo mostra.
"""
from __future__ import annotations

import json
import logging
import re
import time
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models import PacoteQuiz
from app.services import conteudo as acervo
from app.services import licoes
from app.services import simulado as provas

log = logging.getLogger("tutory.pacotes")

ASSUNTO, SIMULADO, LICAO = "assunto", "simulado", "licao"
LIMITE_DE_LETRAS = 600_000  # um pacote de 60 questoes comentadas tem uns 100 mil
LIMITE_POR_TEXTO = 6_000
MAXIMO_DE_QUESTOES = 120
INTERVALO = 10.0  # segundos entre duas conferencias da tabela

_HTML = re.compile(r"<\s*/?\s*[a-zA-Z!]|javascript:|&(?:#\d+|#x[0-9a-f]+|[a-z]{2,8});", re.I)
_LINK = re.compile(r"https?://|www\.", re.I)
_CONTROLE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


class PacoteInvalido(ValueError):
    """Pacote recusado. A mensagem diz onde e por que."""


def _textos(valor, onde: str):
    if isinstance(valor, str):
        yield onde, valor
    elif isinstance(valor, dict):
        for k, v in valor.items():
            yield from _textos(k, f"{onde} (nome de campo)")
            yield from _textos(v, f"{onde}.{k}")
    elif isinstance(valor, list):
        for i, v in enumerate(valor):
            yield from _textos(v, f"{onde}[{i}]")


def conferir(tipo: str, dados: dict):
    """Valida um pacote. Devolve o `Conteudo` ou o `Simulado` pronto para uso,
    ou levanta `PacoteInvalido` com o motivo."""
    if tipo not in (ASSUNTO, SIMULADO, LICAO):
        raise PacoteInvalido(f"tipo deve ser {ASSUNTO!r}, {SIMULADO!r} ou {LICAO!r} (veio {tipo!r})")
    if not isinstance(dados, dict):
        raise PacoteInvalido("o pacote deve ser um objeto JSON")
    chave = str(dados.get("chave", ""))[:80]
    if len(json.dumps(dados, ensure_ascii=False)) > LIMITE_DE_LETRAS:
        raise PacoteInvalido(f"{chave}: pacote grande demais (limite de {LIMITE_DE_LETRAS} letras)")
    for onde, texto in _textos(dados, chave or "pacote"):
        if len(texto) > LIMITE_POR_TEXTO:
            raise PacoteInvalido(f"{onde}: texto com mais de {LIMITE_POR_TEXTO} letras")
        if _CONTROLE.search(texto):
            raise PacoteInvalido(f"{onde}: caractere de controle no texto")
        if _HTML.search(texto):
            raise PacoteInvalido(f"{onde}: HTML nao entra; escreva texto simples")
        if _LINK.search(texto) and not onde.endswith("fonte.url"):
            raise PacoteInvalido(f"{onde}: link so em fonte.url")
    try:
        if tipo == ASSUNTO:
            pronto = acervo.montar(dados, chave or "pacote", do_banco=True)
        elif tipo == LICAO:
            pronto = licoes.montar(dados, chave or "pacote", do_banco=True)
        else:
            pronto = provas.montar(dados, chave or "pacote", do_banco=True)
    except (acervo.ConteudoInvalido, provas.SimuladoInvalido) as erro:
        raise PacoteInvalido(str(erro)) from None
    except (AttributeError, TypeError, KeyError, IndexError) as erro:
        raise PacoteInvalido(f"{chave}: campo com formato inesperado ({erro})") from None

    if len(chave) > {ASSUNTO: 80, LICAO: 60, SIMULADO: 40}[tipo]:  # tamanho das colunas de progresso
        raise PacoteInvalido(f"{chave}: chave comprida demais")
    dono = {ASSUNTO: acervo, LICAO: licoes, SIMULADO: provas}[tipo]
    repetida = dono.do_repositorio(chave)
    if repetida:
        raise PacoteInvalido(f"{chave}: ja existe um arquivo do app com esta chave")
    if not 0 < len(pronto.questoes) <= MAXIMO_DE_QUESTOES:
        raise PacoteInvalido(f"{chave}: de 1 a {MAXIMO_DE_QUESTOES} questoes (tem {len(pronto.questoes)})")
    if tipo == ASSUNTO:
        if not pronto.pacote:
            raise PacoteInvalido(f"{chave}: falta `origem: pacote`")
        if not pronto.tem_mini:
            raise PacoteInvalido(f"{chave}: precisa de pelo menos {acervo.QUESTOES_DO_MINI} questoes")
        if not pronto.fonte_url.startswith("https://") and pronto.fonte_url:
            raise PacoteInvalido(f"{chave}: fonte.url deve comecar com https://")
    for i, q in enumerate(pronto.questoes, start=1):
        if not q.comentarios:
            raise PacoteInvalido(f"{chave}: questao {i} sem comentario nas alternativas")
    return pronto


def gravar(db: Session, tipo: str, dados: dict) -> str:
    """Valida e grava (ou troca) um pacote. Devolve a chave."""
    pronto = conferir(tipo, dados)
    linha = db.get(PacoteQuiz, pronto.chave)
    if linha is None:
        linha = PacoteQuiz(chave=pronto.chave, criado_em=datetime.now())
        db.add(linha)
    elif linha.tipo != tipo:
        raise PacoteInvalido(f"{pronto.chave}: ja existe um pacote de outro tipo com esta chave")
    linha.tipo = tipo
    linha.dados = json.dumps(dados, ensure_ascii=False)
    linha.ativo = True
    linha.atualizado_em = datetime.now()
    db.flush()
    esquecer()
    return pronto.chave


# ------------------------------------------------------------------- leitura
_marca: tuple | None = None
_lido_em = 0.0
_defeitos: dict[str, str] = {}


def esquecer() -> None:
    """Obriga a proxima conferencia a ler a tabela."""
    global _marca, _lido_em
    _marca, _lido_em = None, 0.0


def defeitos() -> dict[str, str]:
    """Pacotes que estao no banco e nao entraram, com o motivo."""
    return dict(_defeitos)


def sincronizar(db: Session, agora: float | None = None) -> None:
    """Traz do banco o que mudou. Barato: no maximo uma consulta de contagem a
    cada INTERVALO segundos; o JSON so e lido quando a tabela muda."""
    global _marca, _lido_em, _defeitos
    agora = time.monotonic() if agora is None else agora
    if _lido_em and agora - _lido_em < INTERVALO:
        return
    try:
        marca = tuple(
            db.execute(
                select(
                    func.count(PacoteQuiz.chave),
                    func.max(PacoteQuiz.atualizado_em),
                    func.count(PacoteQuiz.chave).filter(PacoteQuiz.ativo.is_(True)),
                )
            ).one()
        )
        _lido_em = agora or 1e-9
        if marca == _marca:
            return
        linhas = db.scalars(
            select(PacoteQuiz).where(PacoteQuiz.ativo.is_(True)).order_by(PacoteQuiz.chave)
        ).all()
    except SQLAlchemyError as erro:
        # tabela ainda nao criada ou banco fora: o app segue com os arquivos
        db.rollback()
        _lido_em = agora or 1e-9
        log.warning("pacotes de quiz nao foram lidos: %s", type(erro).__name__)
        return
    prontos: dict[str, dict] = {ASSUNTO: {}, SIMULADO: {}, LICAO: {}}
    ruins = {}
    for linha in linhas:
        try:
            pronto = conferir(linha.tipo, json.loads(linha.dados))
            if pronto.chave != linha.chave:
                raise PacoteInvalido("a chave da linha difere da chave do pacote")
        except (PacoteInvalido, ValueError) as erro:
            ruins[linha.chave] = str(erro)
            log.warning("pacote %s ficou de fora: %s", linha.chave, erro)
            continue
        prontos[linha.tipo][linha.chave] = pronto
    acervo.usar_do_banco(prontos[ASSUNTO])
    provas.usar_do_banco(prontos[SIMULADO])
    licoes.usar_do_banco(prontos[LICAO])
    _defeitos, _marca = ruins, marca
