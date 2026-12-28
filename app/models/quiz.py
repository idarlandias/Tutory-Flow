"""Quiz que chega pelo banco, sem publicar o app de novo.

Tabela nova, de proposito: a producao so recebe `create_all`, que cria tabela
que falta e nao altera a que existe. Uma linha por pacote; `dados` e o JSON no
mesmo formato dos arquivos de app/conteudo ou app/simulados, validado por
`app/services/pacotes.py` na entrada e de novo a cada leitura.

O progresso continua nas tabelas de sempre (`provas_estudo`,
`respostas_estudo`, `simulados_feitos`...), apontando para a chave do pacote.
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class PacoteQuiz(Base):
    __tablename__ = "quiz_pacotes"

    chave: Mapped[str] = mapped_column(String(80), primary_key=True)
    tipo: Mapped[str] = mapped_column(String(12))  # "assunto" ou "simulado"
    dados: Mapped[str] = mapped_column(Text)
    # tirar do ar sem apagar: o progresso de quem ja fez continua no banco
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)
    criado_em: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    atualizado_em: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
