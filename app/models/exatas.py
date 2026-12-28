"""Treinos de "Matematica na mao" (app/exatas).

Tabela nova, de proposito: a producao so recebe `create_all`, que cria tabela
que falta e nao altera a que existe.

O problema nao e gravado: ele renasce da semente. `impressao` guarda a
impressao digital do texto e das alternativas; se o codigo do gerador mudar, a
conta que a pessoa viu ja nao e a mesma, e o treino antigo so serve de
historico (nivel, tropecos, acerto), nunca para ser reaberto.
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class TreinoExatas(Base):
    __tablename__ = "exatas_treinos"

    id: Mapped[int] = mapped_column(primary_key=True)
    habilidade: Mapped[str] = mapped_column(String(40), index=True)
    semente: Mapped[int] = mapped_column(Integer)
    impressao: Mapped[str] = mapped_column(String(12))
    nivel: Mapped[int] = mapped_column(Integer)  # 1 ver pronto ... 5 como na prova
    modo: Mapped[str] = mapped_column(String(10), default="trilha")  # ou "misto"
    # quantos passos ja estao na tela, resolvidos por alguem
    passo: Mapped[int] = mapped_column(Integer, default=0)
    # JSON: [{"passo": 1, "disse": "84", "motivo": "...", "abriu": false}]
    tropecos: Mapped[str] = mapped_column(Text, default="[]")
    palpite: Mapped[str | None] = mapped_column(String(24), nullable=True)  # "" = pulou
    maquina: Mapped[str | None] = mapped_column(String(20), nullable=True)  # so no misto
    marcada: Mapped[str | None] = mapped_column(String(1), nullable=True)  # so no nivel 5
    certa: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    criado_em: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    terminado_em: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
