"""Dependencias e helpers compartilhados pelos routers."""
from __future__ import annotations

from datetime import date, timedelta

from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import BASE_DIR
from app.models import Meta, Plano, StatusMeta

templates = Jinja2Templates(directory=str(BASE_DIR / "app" / "templates"))

DIAS_PT = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo"]
ROTULO_TIPO = {
    "teoria": "Teoria",
    "exercicio": "Exercício",
    "revisao": "Revisão",
    "lei_seca": "Lei seca",
}


def _pt(texto):
    """Acento so na tela: o banco guarda os nomes sem acento (ver acentos.py)."""
    from markupsafe import Markup

    from app.services.acentos import acentuar

    pronto = acentuar(texto)
    return Markup(pronto) if isinstance(texto, Markup) else pronto


def _fmt_hm(minutos: int | None) -> str:
    minutos = int(minutos or 0)
    horas, resto = divmod(minutos, 60)
    return f"{horas}h{resto:02d}" if horas else f"{resto}min"


def _pct(valor: float | None) -> str:
    return "—" if valor is None else f"{valor * 100:.0f}%"


def _brl(valor: float | None) -> str:
    """1234.5 -> "R$ 1.234,50" (ponto no milhar, virgula no centavo)."""
    texto = f"{float(valor or 0):,.2f}"
    return "R$ " + texto.replace(",", "X").replace(".", ",").replace("X", ".")


def _etiquetas(nota: str | None) -> list[str]:
    # import aqui: o servico importa modelos, e deps e importado por todo router
    from app.services.concursos import etiquetas

    return etiquetas(nota)


def _sem_etiqueta(nota: str | None) -> str:
    from app.services.concursos import nota_sem_etiqueta

    return nota_sem_etiqueta(nota)


def _conteudo_do(nome: str | None):
    """Conteudo de estudo (resumo, cartoes, questoes) do assunto com este
    nome, ou None. Os templates usam para mostrar o atalho "Estudar"."""
    from app.services import conteudo

    return conteudo.por_assunto(nome) if nome else None


templates.env.globals["conteudo_do"] = _conteudo_do
templates.env.filters["etiquetas"] = _etiquetas
templates.env.filters["sem_etiqueta"] = _sem_etiqueta
templates.env.filters["hm"] = _fmt_hm
templates.env.filters["brl"] = _brl
templates.env.filters["pct"] = _pct
templates.env.filters["pt"] = _pt
templates.env.globals["DIAS_PT"] = DIAS_PT
templates.env.globals["ROTULO_TIPO"] = ROTULO_TIPO
templates.env.globals["timedelta"] = timedelta


def plano_ativo(db: Session) -> Plano | None:
    return db.scalar(
        select(Plano).where(Plano.ativo.is_(True)).order_by(Plano.criado_em.desc())
    )


def metas_do_dia(db: Session, plano: Plano, dia: date) -> list[Meta]:
    return list(
        db.scalars(
            select(Meta)
            .where(Meta.plano_id == plano.id, Meta.data == dia)
            .order_by(Meta.ordem, Meta.id)
        )
    )


def metas_atrasadas(db: Session, plano: Plano, hoje: date | None = None) -> list[Meta]:
    hoje = hoje or date.today()
    return list(
        db.scalars(
            select(Meta)
            .where(
                Meta.plano_id == plano.id,
                Meta.status == StatusMeta.PENDENTE,
                Meta.data < hoje,
            )
            .order_by(Meta.data, Meta.ordem)
        )
    )


def semana_de(dia: date) -> list[date]:
    inicio = dia - timedelta(days=dia.weekday())
    return [inicio + timedelta(days=i) for i in range(7)]
