"""Tentativas de simulado completo (a prova inteira, com relogio).

Tabelas novas, de proposito: o banco da nuvem so recebe `create_all`, que cria
tabela que falta mas nao altera a que existe. Por isso a tentativa de prova
completa nao reaproveita `provas_estudo` (faltariam as colunas do relogio).

A prova em si (questoes, gabarito, regra de aprovacao) mora em
app/simulados/*.yaml e vai junto com o codigo; aqui fica so o que e do
usuario, apontando para a prova pela chave e para a questao pelo numero.
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class SimuladoFeito(Base):
    """Uma tentativa de simulado completo.

    O relogio e do servidor: tempo usado = (agora - iniciado_em) - pausas.
    `segundos_pausados` soma as pausas ja encerradas; `pausado_em` marca a
    pausa em curso (vazio = relogio andando). Nada disso depende do navegador:
    fechar a aba e voltar retoma a mesma tentativa, com o tempo certo.
    """

    __tablename__ = "simulados_feitos"

    id: Mapped[int] = mapped_column(primary_key=True)
    simulado_chave: Mapped[str] = mapped_column(String(40), index=True)
    iniciado_em: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    # copiada da prova no inicio: mudar o arquivo nao mexe em tentativa aberta
    duracao_segundos: Mapped[int] = mapped_column(Integer)
    pausado_em: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    segundos_pausados: Mapped[int] = mapped_column(Integer, default=0)
    entregue_em: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    # True = o relogio esgotou e o servidor entregou; False = o usuario entregou
    automatica: Mapped[bool] = mapped_column(Boolean, default=False)
    segundos_usados: Mapped[int] = mapped_column(Integer, default=0)
    acertos: Mapped[int] = mapped_column(Integer, default=0)
    total: Mapped[int] = mapped_column(Integer, default=0)
    pontos: Mapped[float] = mapped_column(Float, default=0.0)
    aprovado: Mapped[bool | None] = mapped_column(Boolean, nullable=True)

    respostas: Mapped[list[RespostaSimulado]] = relationship(
        back_populates="feito", cascade="all, delete-orphan", order_by="RespostaSimulado.numero"
    )

    @property
    def pausado(self) -> bool:
        return self.entregue_em is None and self.pausado_em is not None


class RespostaSimulado(Base):
    """Uma questao da tentativa: o que foi marcado e se ficou para revisar."""

    __tablename__ = "respostas_simulado"
    __table_args__ = (UniqueConstraint("feito_id", "numero", name="uq_resposta_simulado"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    feito_id: Mapped[int] = mapped_column(
        ForeignKey("simulados_feitos.id", ondelete="CASCADE"), index=True
    )
    numero: Mapped[int] = mapped_column(Integer)
    # letra da alternativa marcada (a ordem da prova e fixa); vazio = em branco
    marcada: Mapped[str] = mapped_column(String(1), default="")
    revisar: Mapped[bool] = mapped_column(Boolean, default=False)
    correta: Mapped[bool | None] = mapped_column(Boolean, nullable=True)

    feito: Mapped[SimuladoFeito] = relationship(back_populates="respostas")
