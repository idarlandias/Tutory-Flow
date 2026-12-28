"""Telas do modo Lei seca. A regra toda mora em app/services/lei_seca.py."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.leis.infracoes import NATUREZAS, tabela
from app.leis.texto import ler_fonte
from app.models import LeiSecaTexto
from app.routers import metas
from app.routers.deps import plano_ativo, templates
from app.services import lei_seca as motor
from app.services import temas

router = APIRouter(prefix="/lei-seca", tags=["lei seca"])
FONTE_DAS_INFRACOES = "ctb-art-161-a-255.txt"


def _bloco(chave: str) -> motor.Bloco:
    b = motor.bloco(chave)
    if b is None:
        raise HTTPException(404, "Bloco não encontrado")
    return b


def _artigo(b: motor.Bloco, chave: str):
    a = next((a for a in b.artigos if a.chave == chave), None)
    if a is None:
        raise HTTPException(404, "Artigo não é deste bloco")
    return a


@router.get("", response_class=HTMLResponse)
def indice(request: Request, db: Session = Depends(get_db)):
    s = motor.situacao(db)
    plano = plano_ativo(db)
    lembretes = []
    if plano:
        lembretes = db.scalars(
            select(LeiSecaTexto.texto)
            .where(LeiSecaTexto.edital_id == plano.edital_id)
            .order_by(LeiSecaTexto.ordem)
        ).all()
    contam = {a for a in motor.artigos() if motor.tem_exercicio(a)}
    do_dia = motor.bloco_do_dia(s)
    return templates.TemplateResponse(
        request,
        "lei_seca.html",
        {
            "plano": plano,
            "do_dia": do_dia,
            "tema": temas.da_lei_seca(do_dia.tema),
            "s": s,
            "grupos": [
                {
                    "titulo": titulo,
                    "tema": temas.da_lei_seca(tema),
                    "blocos": [b for b in motor.blocos() if b.tema == tema],
                    "aberto": tema == do_dia.tema,
                }
                for tema, titulo, _ in motor.TEMAS
            ],
            "dominados": sum(s.dominado(a) for a in contam),
            "total": len(contam),
            "fontes": [ler_fonte(arq) for _, _, arq in motor.TEMAS if arq],
            "nao_conferidos": [(t, motor.aviso(t)) for t in lembretes if not motor.coberto(t)],
        },
    )


@router.get("/hoje")
def hoje(db: Session = Depends(get_db)):
    b = motor.bloco_do_dia(motor.situacao(db))
    return RedirectResponse(f"/lei-seca/{b.chave}", status_code=303)


@router.get("/infracoes", response_class=HTMLResponse)
def infracoes(request: Request, natureza: str = "", db: Session = Depends(get_db)):
    if natureza and natureza not in NATUREZAS:
        raise HTTPException(422, "Natureza inválida")
    linhas = tabela()
    return templates.TemplateResponse(
        request,
        "lei_seca_infracoes.html",
        {
            "plano": plano_ativo(db),
            "tema": temas.da_lei_seca("infracoes"),
            "linhas": [x for x in linhas if not natureza or x.grau == natureza],
            "natureza": natureza,
            "naturezas": [(n, sum(x.grau == n for x in linhas)) for n in NATUREZAS],
            "total": len(linhas),
            "fonte": ler_fonte(FONTE_DAS_INFRACOES),
        },
    )


def _tela(request: Request, db: Session, b: motor.Bloco, passo: int, i: int = 0, **extra):
    s = motor.situacao(db)
    contexto = {
        "plano": plano_ativo(db),
        "b": b,
        "tema": temas.da_lei_seca(b.tema),
        "passo": passo,
        "i": i,
        "s": s,
        "fontes": list({a.fonte: ler_fonte(a.fonte) for a in b.artigos}.values()),
        "chave_do_cartao": motor.chave_do_cartao,
        "acima": motor.acima,
    }
    if passo == 1 and "correcao" not in extra:
        contexto["rodada"] = motor.rodada_tentar(s, b)
        contexto["afirmacoes"] = motor.afirmacoes(b, contexto["rodada"])
    elif passo == 3:
        artigo, parte = b.lembrar[i]
        contexto |= {
            "artigo": artigo, "parte": parte, "telas": len(b.lembrar),
            "partes": len(motor.partes(artigo.chave)),
            "dispositivos": motor.partes(artigo.chave)[parte - 1],
        }
    elif passo == 4:
        artigo = b.cacar[i]
        rodada = s.rodadas.get((artigo.chave, motor.CACAR), 0)
        contexto |= {
            "artigo": artigo, "telas": len(b.cacar), "rodada": rodada,
            "caca": extra.get("caca") or motor.caca(artigo, rodada),
        }
    elif passo == 5:
        contexto["meta"] = motor.meta_de_hoje(db, contexto["plano"])
        contexto["resumo"] = s.do_bloco(b)
        ordem = motor.blocos()
        k = ordem.index(b)
        contexto["proximo"] = ordem[k + 1] if k + 1 < len(ordem) else None
    return templates.TemplateResponse(request, "lei_seca_bloco.html", contexto | extra)


@router.get("/{chave}", response_class=HTMLResponse)
def bloco(chave: str, request: Request, passo: int = 1, i: int = 0, db: Session = Depends(get_db)):
    b = _bloco(chave)
    telas = {1: 1, 2: 1, 3: len(b.lembrar), 4: len(b.cacar), 5: 1}
    if passo not in telas or not 0 <= i < telas[passo]:
        raise HTTPException(404, "Tela não encontrada")
    return _tela(request, db, b, passo, i)


@router.post("/{chave}/tentar", response_class=HTMLResponse)
def tentar(
    chave: str, request: Request,
    rodada: int = Form(..., ge=0),
    q0: str = Form(...), q1: str = Form(...), q2: str = Form(...),
    db: Session = Depends(get_db),
):
    b = _bloco(chave)
    if not {q0, q1, q2} <= {"certo", "errado"}:
        raise HTTPException(422, "Resposta inválida")
    correcao = motor.corrigir_tentar(db, b, rodada, [q == "certo" for q in (q0, q1, q2)])
    db.commit()
    return _tela(request, db, b, 1, correcao=correcao)


@router.post("/{chave}/lembrar")
def lembrar(
    chave: str,
    i: int = Form(...),
    erradas: list[str] = Form([]),
    db: Session = Depends(get_db),
):
    b = _bloco(chave)
    if not 0 <= i < len(b.lembrar):
        raise HTTPException(404, "Tela não encontrada")
    artigo, parte = b.lembrar[i]
    try:
        motor.corrigir_lembrar(db, artigo, parte, set(erradas))
    except KeyError as erro:
        raise HTTPException(422, "Palavra que não é desta tela") from erro
    db.commit()
    destino = f"passo=3&i={i + 1}" if i + 1 < len(b.lembrar) else "passo=4"
    return RedirectResponse(f"/lei-seca/{b.chave}?{destino}", status_code=303)


@router.post("/{chave}/cacar", response_class=HTMLResponse)
def cacar(
    chave: str, request: Request,
    artigo: str = Form(...), rodada: int = Form(..., ge=0), posicao: str = Form(...),
    db: Session = Depends(get_db),
):
    b = _bloco(chave)
    a = _artigo(b, artigo)
    if a not in b.cacar:
        raise HTTPException(404, "Artigo sem este passo")
    caca, acertou = motor.corrigir_caca(db, a, rodada, posicao)
    db.commit()
    return _tela(request, db, b, 4, b.cacar.index(a), caca=caca, acertou=acertou, respondida=True)


@router.post("/{chave}/concluir")
def concluir(chave: str, request: Request, db: Session = Depends(get_db)):
    """Fecha a meta de lei seca de hoje, pelo mesmo caminho do botao da tela Hoje."""
    _bloco(chave)
    meta = motor.meta_de_hoje(db, plano_ativo(db))
    if meta is not None:
        metas.concluir(meta.id, request, minutos=0, acertos=0, total_questoes=0, nota="", db=db)
    return RedirectResponse("/", status_code=303)
