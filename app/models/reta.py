"""Reta final do plano: ate que dia entra aula nova e quais metas sao simulado.

Tabelas proprias porque o banco da nuvem so recebe tabela nova (create_all):
nem coluna em `metas`, nem valor novo no tipo `tipometa` do Postgres. Plano sem
linha aqui segue como sempre.
"""
from __future__ import annotations

from datetime import date

from sqlalchemy import Date, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class RetaFinal(Base):
    __tablename__ = "retas_finais"

    id: Mapped[int] = mapped_column(primary_key=True)
    plano_id: Mapped[int] = mapped_column(
        ForeignKey("planos.id", ondelete="CASCADE"), unique=True
    )
    # depois deste dia, e ate a prova do edital, so revisao, questoes e simulado
    teoria_ate: Mapped[date] = mapped_column(Date)
    # quantas revisoes cada assunto gera; a reta final faz o papel da terceira
    revisoes: Mapped[int] = mapped_column(Integer, default=2)

    plano: Mapped["Plano"] = relationship(back_populates="reta")  # noqa: F821


class MetaSimulado(Base):
    """A meta que e um simulado, e qual. O tipo dela no banco e "exercicio"."""

    __tablename__ = "metas_simulado"

    id: Mapped[int] = mapped_column(primary_key=True)
    meta_id: Mapped[int] = mapped_column(ForeignKey("metas.id", ondelete="CASCADE"), unique=True)
    chave: Mapped[str] = mapped_column(String(40))

    meta: Mapped["Meta"] = relationship(back_populates="simulado")  # noqa: F821
