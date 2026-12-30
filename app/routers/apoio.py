"""Apoio ao conteudo de estudo: anotacoes do usuario e aulas ligadas ao assunto.

Um fragmento so, carregado por HTMX dentro da tela do assunto. Fica fora do
arquivo de conteudo porque e dado do usuario, guardado no banco.
"""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.apoio import Anotacao, AulaConteudo, PosicaoVideo, VideoConteudo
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


COMECO = 30  # antes disso nao vale retomar: e a vinheta
FIM = 60  # nos ultimos segundos a aula acabou: volta do inicio


def retomadas(db: Session, videos: list[VideoConteudo]) -> dict[str, int]:
    """Por video, o segundo de onde ele deve continuar (so os que tem um)."""
    ids = [v.video_id for v in videos]
    if not ids:
        return {}
    onde = {}
    for p in db.scalars(select(PosicaoVideo).where(PosicaoVideo.video_id.in_(ids))):
        acabou = p.duracao and p.segundos >= p.duracao - FIM
        if p.segundos >= COMECO and not acabou:
            onde[p.video_id] = p.segundos - 5  # volta um pouco para retomar o fio
    return onde


def videos_e_retomadas(db: Session, chave: str) -> dict:
    videos = videos_de(db, chave)
    return {"videos": videos, "retomadas": retomadas(db, videos)}


@router.post("/video/{video_id}/posicao")
def guardar_posicao(
    video_id: str, segundos: int = Form(0), duracao: int = Form(0), db: Session = Depends(get_db)
):
    """O player avisa onde esta; o proximo aparelho continua dali."""
    if id_do_youtube(video_id) != video_id:
        raise HTTPException(404, "Vídeo desconhecido")
    conhecido = db.scalar(select(VideoConteudo.id).where(VideoConteudo.video_id == video_id).limit(1))
    if conhecido is None:
        raise HTTPException(404, "Vídeo desconhecido")
    segundos, duracao = max(0, min(segundos, 86_400)), max(0, min(duracao, 86_400))
    posicao = db.scalar(select(PosicaoVideo).where(PosicaoVideo.video_id == video_id))
    if posicao is None:
        db.add(PosicaoVideo(video_id=video_id, segundos=segundos, duracao=duracao, atualizado_em=datetime.now()))
    else:
        posicao.segundos, posicao.atualizado_em = segundos, datetime.now()
        if duracao:
            posicao.duracao = duracao
    db.commit()
    return Response(status_code=204)


def _pedaco_video(request: Request, db: Session, conteudo, aviso: str = ""):
    return templates.TemplateResponse(
        request,
        "partials/video.html",
        {"conteudo": conteudo, "aviso_video": aviso, **videos_e_retomadas(db, conteudo.chave)},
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
