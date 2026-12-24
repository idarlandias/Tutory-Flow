"""Cobranca diaria no Telegram: o que tem pra hoje e o que esta devendo.

Por que um endpoint e nao so o agendador interno: o Cloud Run roda com
`min-instances=0` e o container dorme sem uso. Um BackgroundScheduler dentro
do app so dispara se por acaso houver instancia acordada — ou seja, na maioria
dos dias a cobranca nao sairia. Quem acorda o container e o Cloud Scheduler,
batendo no endpoint; daqui pra frente e tudo igual.

A trava de um envio por dia mora em CobrancaEnviada, porque os dois gatilhos
(Scheduler e agendador local) podem coincidir.
"""
from __future__ import annotations

import logging
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import CobrancaEnviada, Meta, Plano, StatusMeta, TipoMeta

log = logging.getLogger("tutory")

TELEGRAM_API = "https://api.telegram.org"
TIMEOUT_S = 10

DIAS = ("segunda", "terca", "quarta", "quinta", "sexta", "sabado", "domingo")


@dataclass
class Cobranca:
    mensagem: str
    metas_hoje: int
    minutos_hoje: int
    atrasadas: int
    dias_para_prova: int | None


def _plano_ativo(db: Session) -> Plano | None:
    return db.scalar(select(Plano).where(Plano.ativo.is_(True)))


def montar(db: Session, hoje: date | None = None) -> Cobranca | None:
    """Monta o texto do dia. Sem plano ativo nao ha o que cobrar."""
    hoje = hoje or date.today()
    plano = _plano_ativo(db)
    if not plano:
        return None

    base = select(func.count(Meta.id), func.coalesce(func.sum(Meta.minutos), 0)).where(
        Meta.plano_id == plano.id, Meta.status == StatusMeta.PENDENTE
    )
    metas_hoje, minutos_hoje = db.execute(base.where(Meta.data == hoje)).one()
    # lei seca fica de fora da conta de atraso: e lembrete diario, nao divida.
    # Ela e descartada no replanejamento em vez de acumular.
    atrasadas = db.scalar(
        select(func.count(Meta.id)).where(
            Meta.plano_id == plano.id,
            Meta.status == StatusMeta.PENDENTE,
            Meta.data < hoje,
            Meta.tipo != TipoMeta.LEI_SECA,
        )
    )

    prova = plano.edital.data_prova if plano.edital else None
    faltam = (prova - hoje).days if prova else None

    linhas = [f"Tutory — {DIAS[hoje.weekday()]}, {hoje.strftime('%d/%m')}"]
    if metas_hoje:
        horas = minutos_hoje / 60
        tempo = f"{horas:.1f}h".replace(".", ",") if minutos_hoje >= 60 else f"{minutos_hoje}min"
        linhas.append(f"Hoje: {metas_hoje} metas, {tempo}.")
    else:
        linhas.append("Hoje: nada agendado.")

    if atrasadas:
        linhas.append(f"Atrasadas: {atrasadas}. Abra o app e use Replanejar.")
    else:
        linhas.append("Atrasadas: nenhuma.")

    if faltam is not None and faltam >= 0:
        linhas.append(f"Faltam {faltam} dias para a prova.")

    return Cobranca(
        mensagem="\n".join(linhas),
        metas_hoje=metas_hoje,
        minutos_hoje=minutos_hoje,
        atrasadas=atrasadas,
        dias_para_prova=faltam,
    )


def _postar_telegram(texto: str) -> None:
    """Manda a mensagem. Levanta em erro de rede ou resposta != 200."""
    dados = urllib.parse.urlencode(
        {
            "chat_id": settings.telegram_chat_id,
            "text": texto,
            "disable_web_page_preview": "true",
        }
    ).encode()
    url = f"{TELEGRAM_API}/bot{settings.telegram_token}/sendMessage"
    pedido = urllib.request.Request(url, data=dados, method="POST")
    with urllib.request.urlopen(pedido, timeout=TIMEOUT_S) as resposta:
        if resposta.status != 200:
            raise RuntimeError(f"Telegram devolveu {resposta.status}")


def enviar(
    db: Session, hoje: date | None = None, forcar: bool = False
) -> dict[str, object]:
    """Envia a cobranca do dia, no maximo uma vez por dia.

    `forcar` ignora a trava do dia — serve para testar o canal sem esperar o
    dia seguinte. Nao ignora a falta de configuracao.
    """
    hoje = hoje or date.today()

    if not settings.cobranca_ligada:
        return {"enviado": False, "motivo": "telegram não configurado"}

    if not forcar and db.get(CobrancaEnviada, hoje):
        return {"enviado": False, "motivo": "já enviada hoje"}

    cobranca = montar(db, hoje)
    if cobranca is None:
        return {"enviado": False, "motivo": "sem plano ativo"}

    try:
        _postar_telegram(cobranca.mensagem)
    except (urllib.error.URLError, RuntimeError, OSError) as erro:
        # nao registra a trava: falhou, entao a proxima tentativa deve tentar
        # de novo em vez de achar que o dia ja foi cobrado
        log.warning("cobranca do dia falhou: %s", erro)
        return {"enviado": False, "motivo": f"falha no envio: {erro}"}

    resumo = (
        f"{cobranca.metas_hoje} metas / {cobranca.minutos_hoje}min / "
        f"{cobranca.atrasadas} atrasadas"
    )
    if not db.get(CobrancaEnviada, hoje):
        db.add(CobrancaEnviada(data=hoje, resumo=resumo[:400]))
        db.commit()

    log.info("cobranca enviada: %s", resumo)
    return {"enviado": True, "resumo": resumo, "mensagem": cobranca.mensagem}
