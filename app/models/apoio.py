"""O que e do usuario em volta do conteudo de estudo: anotacoes e aulas.

Tabelas novas, de proposito: o banco da nuvem so recebe `create_all`, que
cria tabela que falta mas nao altera a que existe. Coluna nova em tabela
antiga exigiria ALTER na mao.
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Anotacao(Base):
    """A anotacao livre de um assunto.

    A chave e o NOME do assunto (o mesmo elo do conteudo com o plano), nao o id
    da linha em `assuntos`: reimportar um edital apaga e recria os assuntos, e
    a anotacao tem de sobreviver a isso. Dois conteudos do mesmo assunto (o
    escrito aqui e o de pacote) mostram a mesma anotacao.
    """

    __tablename__ = "anotacoes"

    id: Mapped[int] = mapped_column(primary_key=True)
    assunto: Mapped[str] = mapped_column(String(200), unique=True, index=True)
    texto: Mapped[str] = mapped_column(Text, default="")
    atualizada_em: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class AulaConteudo(Base):
    """Uma aula do curso do usuario ligada a um conteudo de estudo.

    Mora no banco e nao em app/conteudo porque o link e do Drive pessoal e o
    repositorio e publico. Quem carrega e scripts/importar_aulas.py.
    """

    __tablename__ = "aulas_conteudo"

    id: Mapped[int] = mapped_column(primary_key=True)
    conteudo_chave: Mapped[str] = mapped_column(String(120), index=True)
    ordem: Mapped[int] = mapped_column(Integer, default=0)
    aula: Mapped[str] = mapped_column(String(200))
    o_que_ler: Mapped[str] = mapped_column(Text, default="")
    url: Mapped[str] = mapped_column(String(600), default="")


class VideoConteudo(Base):
    """Uma videoaula do YouTube que o usuario ligou a um conteudo de estudo.

    Varias por conteudo: um pacote cobre mais de um assunto, e cada assunto
    pode pedir a sua aula. Guarda so o id do video (11 caracteres), nunca o
    link colado: o player e montado a partir dele, entao nada que venha no
    link chega ao HTML.
    """

    __tablename__ = "videos_conteudo"
    __table_args__ = (UniqueConstraint("conteudo_chave", "video_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    conteudo_chave: Mapped[str] = mapped_column(String(120), index=True)
    video_id: Mapped[str] = mapped_column(String(20))
    titulo: Mapped[str] = mapped_column(String(200), default="")
    atualizado_em: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class PosicaoVideo(Base):
    """Onde o usuario parou em cada videoaula.

    Mora no banco e nao no navegador para o video continuar do mesmo ponto em
    outro aparelho. A chave e o id do video: a mesma aula ligada a duas telas
    tem uma posicao so.
    """

    __tablename__ = "videos_posicao"

    id: Mapped[int] = mapped_column(primary_key=True)
    video_id: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    segundos: Mapped[int] = mapped_column(Integer, default=0)
    duracao: Mapped[int] = mapped_column(Integer, default=0)
    atualizado_em: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
