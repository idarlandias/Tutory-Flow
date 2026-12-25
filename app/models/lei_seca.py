"""O que e do usuario no modo Lei seca: cada tentativa em cada artigo.

Tabela nova, de proposito: o banco da nuvem so recebe `create_all`. O texto da
lei mora em app/leis/fontes e vai junto com o codigo.
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class TentativaLeiSeca(Base):
    __tablename__ = "lei_seca_tentativas"

    id: Mapped[int] = mapped_column(primary_key=True)
    artigo: Mapped[str] = mapped_column(String(40), index=True)  # "ctb-165-A"
    passo: Mapped[str] = mapped_column(String(20))  # tentar | lembrar:1, lembrar:2... | cacar
    acertos: Mapped[int] = mapped_column(Integer, default=0)
    total: Mapped[int] = mapped_column(Integer, default=0)
    em: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, index=True)
