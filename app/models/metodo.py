"""O que e do usuario no metodo de estudo: as voltas, as respostas com o grau
de certeza e a sessao do dia.

Tabelas novas, de proposito: o banco da nuvem so recebe `create_all`, que cria
tabela que falta e nao altera a que existe. Nada aqui mexe em quiz, cartao ou
simulado; a chave de texto aponta para a questao ou para a licao.
"""
from __future__ import annotations

import json
from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Volta(Base):
    """Uma questao, ideia ou mapa que precisa voltar ate ser lembrado em tres
    dias diferentes. Regra em app/services/voltas.py."""

    __tablename__ = "voltas"

    id: Mapped[int] = mapped_column(primary_key=True)
    # "q:<conteudo>/<questao>", "l:<licao>/<ideia>" ou "m:<licao>"
    chave: Mapped[str] = mapped_column(String(180), unique=True, index=True)
    # acertos com certeza em dias seguidos de volta; 3 = aprendida
    etapa: Mapped[int] = mapped_column(Integer, default=0)
    # vazio = nao tem volta marcada (aprendida e fora da revisao final)
    proxima: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    vistas: Mapped[int] = mapped_column(Integer, default=0)
    erros: Mapped[int] = mapped_column(Integer, default=0)
    # errou dizendo que tinha certeza: passa na frente da fila
    alerta: Mapped[bool] = mapped_column(Boolean, default=False)
    criada_em: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    ultima_em: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class RespostaMetodo(Base):
    """Cada resposta dada dentro do metodo, com a certeza dita ANTES do
    gabarito. E daqui que sai a medida "quando voce tem certeza, acerta X%"."""

    __tablename__ = "respostas_metodo"

    id: Mapped[int] = mapped_column(primary_key=True)
    chave: Mapped[str] = mapped_column(String(180), index=True)
    momento: Mapped[str] = mapped_column(String(10))  # tente | lembre | volta | quiz | misto
    certa: Mapped[bool] = mapped_column(Boolean)
    # 0 = chutei, 1 = em duvida, 2 = tenho certeza; vazio = nao foi perguntado
    certeza: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sessao_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    em: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, index=True)


class SessaoMetodo(Base):
    """A sessao montada para um dia. `roteiro` e a lista de passos em JSON; o
    app monta uma vez e segue nela, para o passo nao mudar no meio do estudo."""

    __tablename__ = "sessoes_metodo"

    id: Mapped[int] = mapped_column(primary_key=True)
    dia: Mapped[date] = mapped_column(Date, default=date.today, index=True)
    minutos: Mapped[int] = mapped_column(Integer)
    roteiro: Mapped[str] = mapped_column(Text, default="[]")
    iniciada_em: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    concluida_em: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    @property
    def passos(self) -> list[dict]:
        return json.loads(self.roteiro or "[]")

    @passos.setter
    def passos(self, valor: list[dict]) -> None:
        self.roteiro = json.dumps(valor, ensure_ascii=False)
