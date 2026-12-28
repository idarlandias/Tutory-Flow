"""Matematica na mao: resolver mexendo no desenho, um passo por vez."""
from __future__ import annotations

from fractions import Fraction

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.exatas import catalogo
from app.exatas.nucleo import LETRAS
from app.models import TreinoExatas
from app.routers.deps import plano_ativo, templates
from app.services import exatas as motor
from app.services import metodo

router = APIRouter(prefix="/exatas", tags=["exatas"])


def _ir(treino: TreinoExatas) -> RedirectResponse:
    return RedirectResponse(f"/exatas/treino/{treino.id}", status_code=303)


def _treino(db: Session, treino_id: int):
    treino = db.get(TreinoExatas, treino_id)
    if treino is None:
        raise HTTPException(404, "Treino não encontrado")
    return treino, motor.problema(treino)


@router.get("", response_class=HTMLResponse)
def inicio(request: Request, db: Session = Depends(get_db)):
    lista = motor.situacoes(db)
    aberto = motor.aberto(db)
    return templates.TemplateResponse(request, "exatas.html", {
        "situacoes": lista, "grupos": catalogo.GRUPOS, "vez": motor.seguinte(lista), "NIVEIS": motor.NIVEIS,
        "dominadas": sum(s.dominada for s in lista), "aberto": aberto,
        "aberta_em": catalogo.POR_CHAVE.get(aberto.habilidade) if aberto else None,
        "mistura": len({s.habilidade.maquina.chave for s in motor.para_misturar(lista)}) >= 2,
    })


@router.post("/misturar")
def misturar(db: Session = Depends(get_db)):
    treino = motor.abrir_misto(db, motor.situacoes(db))
    if treino is None:
        return RedirectResponse("/exatas", status_code=303)
    db.commit()
    return _ir(treino)


@router.post("/{chave}/treinar")
def treinar(chave: str, do_zero: str = Form(""), db: Session = Depends(get_db)):
    hab = catalogo.POR_CHAVE.get(chave)
    if hab is None:
        raise HTTPException(404, "Habilidade não encontrada")
    nivel = next(s.nivel for s in motor.situacoes(db) if s.habilidade is hab)
    treino = motor.abrir(db, hab, 1 if do_zero else nivel)
    db.commit()
    return _ir(treino)


def _tela(request: Request, db: Session, treino: TreinoExatas, p, aviso: str = ""):
    erros = motor.tropecos(treino)
    fim = treino.terminado_em is not None
    maquina = catalogo.POR_CHAVE[treino.habilidade].maquina
    chute = Fraction(treino.palpite) if treino.palpite else None
    return templates.TemplateResponse(request, "exatas_treino.html", {
        "sessao": metodo.treino_na_sessao(db, treino.habilidade) if treino.modo != "misto" else None,
        "treino": treino, "p": p, "hab": catalogo.POR_CHAVE[treino.habilidade], "maquina": maquina, "fim": fim,
        "prova": treino.nivel == motor.PROVA, "titulo_nivel": motor.NIVEIS[treino.nivel],
        "palpitar": motor.falta_palpite(treino, p), "chute": chute,
        "chute_foi": p.palpite.distancia(chute) if chute is not None and p.palpite else "",
        "desenho": p.desenho(treino.passo), "passo": p.passos[treino.passo] if treino.passo < len(p.passos) else None,
        "erros": erros, "agora": [e for e in erros if e["passo"] == treino.passo], "aviso": aviso,
        "abertos": {e["passo"] for e in erros if e["abriu"]}, "tropecados": {e["passo"] for e in erros},
        "prontos": motor.prontos(treino.nivel, len(p.passos)),
        "escolher": treino.modo == "misto" and treino.maquina is None and not fim,
        "maquinas": list(catalogo.MAQUINAS.values()), "dita": catalogo.MAQUINAS.get(treino.maquina or ""),
        "alternativas": [
            {"letra": LETRAS[i], "texto": a.texto, "certa": a.certa, "marcada": LETRAS[i] == treino.marcada,
             "comentario": a.porque, "cortada": i in p.cortadas}
            for i, a in enumerate(p.alternativas)],
    })


@router.get("/treino/{treino_id}", response_class=HTMLResponse)
def treino(treino_id: int, request: Request, vazio: bool = False, db: Session = Depends(get_db)):
    t, p = _treino(db, treino_id)
    if p is None:  # o app mudou e a conta ja nao e a mesma: comeca outra
        return RedirectResponse("/exatas", status_code=303)
    aviso = ""
    if vazio and t.passo < len(p.passos):
        aviso = "Escreva um número." if p.passos[t.passo].tipo == "numero" else "Toque em uma opção."
    return _tela(request, db, t, p, aviso)


@router.post("/treino/{treino_id}/{acao}")
def agir(
    treino_id: int, acao: str, resposta: list[str] = Form([]), db: Session = Depends(get_db),
):
    t, p = _treino(db, treino_id)
    if p is None:
        return RedirectResponse("/exatas", status_code=303)
    dito = resposta[0] if resposta else ""
    aberto = t.terminado_em is None
    if acao == "palpite":
        motor.palpitar(t, p, dito)
    elif acao == "avancar":
        motor.avancar(t, p)
    elif acao == "marcar":
        motor.marcar(t, p, dito)
    elif acao == "maquina":
        motor.escolher_maquina(t, dito)
    elif acao == "passo":
        try:
            motor.responder(t, p, resposta)
        except ValueError:  # vazio: avisa, e nao conta como erro
            return RedirectResponse(f"/exatas/treino/{t.id}?vazio=1", status_code=303)
    else:
        raise HTTPException(404, "Ação desconhecida")
    if aberto and t.terminado_em is not None and t.modo != "misto":
        metodo.contar_treino(db, t.habilidade, plano_ativo(db))
    db.commit()
    return _ir(t)
