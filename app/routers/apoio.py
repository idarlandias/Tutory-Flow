"""Apoio ao conteudo de estudo: anotacoes do usuario e aulas ligadas ao assunto.

Um fragmento so, carregado por HTMX dentro da tela do assunto. Fica fora do
arquivo de conteudo porque e dado do usuario, guardado no banco.
"""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.apoio import Anotacao, AulaConteudo, VideoConteudo
from app.routers.deps import templates
from app.services import conteudo as acervo
from app.services.video import id_do_youtube

router = APIRouter(prefix="/apoio", tags=["apoio"])

LIMITE = 20_000  # caracteres: anotacao e lembrete, nao apostila


def _conteudo(chave: str):
    conteudo = acervo.por_chave(chave)
    if conteudo is None:
        raise HTTPException(404, "Assunto sem conteúdo de estudo")
    return conteudo


def _anotacao(db: Session, assunto: str) -> Anotacao | None:
    return db.scalar(select(Anotacao).where(Anotacao.assunto == assunto))


def aulas_de(db: Session, chave: str) -> list[AulaConteudo]:
    return list(
        db.scalars(
            select(AulaConteudo)
            .where(AulaConteudo.conteudo_chave == chave)
            .order_by(AulaConteudo.ordem, AulaConteudo.id)
        )
    )


@router.get("/{chave}", response_class=HTMLResponse)
def apoio(chave: str, request: Request, db: Session = Depends(get_db)):
    conteudo = _conteudo(chave)
    nota = _anotacao(db, conteudo.assunto)
    return templates.TemplateResponse(
        request,
        "partials/apoio.html",
        {"conteudo": conteudo, "nota": nota, "aulas": aulas_de(db, chave), "salvo": False},
    )


@router.post("/{chave}/anotacao", response_class=HTMLResponse)
def salvar_anotacao(
    chave: str, request: Request, texto: str = Form(""), db: Session = Depends(get_db)
):
    """Salva (ou apaga, se vier vazia) e devolve so a linha de estado: trocar
    o campo inteiro tiraria o cursor de quem ainda esta digitando."""
    conteudo = _conteudo(chave)
    texto = texto.replace("\r\n", "\n").strip()[:LIMITE]
    nota = _anotacao(db, conteudo.assunto)
    if not texto:
        if nota is not None:
            db.delete(nota)
    elif nota is None:
        nota = Anotacao(assunto=conteudo.assunto, texto=texto, atualizada_em=datetime.now())
        db.add(nota)
    else:
        nota.texto, nota.atualizada_em = texto, datetime.now()
    db.commit()
    return templates.TemplateResponse(
        request, "partials/anotacao_estado.html", {"nota": nota if texto else None, "salvo": True}
    )


def videos_de(db: Session, chave: str) -> list[VideoConteudo]:
    return list(
        db.scalars(
            select(VideoConteudo).where(VideoConteudo.conteudo_chave == chave).order_by(VideoConteudo.id)
        )
    )


def _pedaco_video(request: Request, db: Session, conteudo, aviso: str = ""):
    return templates.TemplateResponse(
        request,
        "partials/video.html",
        {"conteudo": conteudo, "videos": videos_de(db, conteudo.chave), "aviso_video": aviso},
    )


@router.post("/{chave}/video", response_class=HTMLResponse)
def salvar_video(
    chave: str,
    request: Request,
    link: str = Form(""),
    titulo: str = Form(""),
    db: Session = Depends(get_db),
):
    """Liga mais uma videoaula ao conteudo. Colar de novo um video que ja
    esta la so atualiza o nome dele; link que nao e do YouTube avisa."""
    conteudo = _conteudo(chave)
    achado = id_do_youtube(link)
    if achado is None:
        return _pedaco_video(request, db, conteudo, "Não reconheci um link do YouTube. Cole o endereço do vídeo.")
    titulo = " ".join(titulo.split())[:200]
    video = db.scalar(
        select(VideoConteudo).where(VideoConteudo.conteudo_chave == chave, VideoConteudo.video_id == achado)
    )
    if video is None:
        db.add(VideoConteudo(conteudo_chave=chave, video_id=achado, titulo=titulo, atualizado_em=datetime.now()))
    elif titulo:
        video.titulo, video.atualizado_em = titulo, datetime.now()
    db.commit()
    return _pedaco_video(request, db, conteudo)


@router.post("/{chave}/video/{video_id}/tirar", response_class=HTMLResponse)
def tirar_video(chave: str, video_id: int, request: Request, db: Session = Depends(get_db)):
    conteudo = _conteudo(chave)
    video = db.get(VideoConteudo, video_id)
    if video is not None and video.conteudo_chave == chave:
        db.delete(video)
        db.commit()
    return _pedaco_video(request, db, conteudo)
