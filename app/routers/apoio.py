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


def video_de(db: Session, chave: str) -> VideoConteudo | None:
    return db.scalar(select(VideoConteudo).where(VideoConteudo.conteudo_chave == chave))


@router.post("/{chave}/video", response_class=HTMLResponse)
def salvar_video(
    chave: str, request: Request, link: str = Form(""), db: Session = Depends(get_db)
):
    """Liga, troca ou tira a videoaula do assunto. Link vazio tira; link que
    nao e do YouTube nao mexe no que ja estava e avisa."""
    conteudo = _conteudo(chave)
    video = video_de(db, chave)
    link = link.strip()
    aviso = ""
    if not link:
        if video is not None:
            db.delete(video)
            video = None
    else:
        achado = id_do_youtube(link)
        if achado is None:
            aviso = "Não reconheci um link do YouTube. Cole o endereço do vídeo."
        elif video is None:
            video = VideoConteudo(conteudo_chave=chave, video_id=achado, atualizado_em=datetime.now())
            db.add(video)
        else:
            video.video_id, video.atualizado_em = achado, datetime.now()
    db.commit()
    return templates.TemplateResponse(
        request, "partials/video.html", {"conteudo": conteudo, "video": video, "aviso_video": aviso}
    )
