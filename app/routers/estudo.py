"""Estudo ativo: resumo, flashcards e mini-simulado por assunto."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Meta, ProvaEstudo, StatusMeta
from app.routers.deps import plano_ativo, templates
from app.services import conteudo as acervo
from app.services import estudo as motor
from app.services import lei_seca
from app.services.conteudo import LETRAS

router = APIRouter(prefix="/estudo", tags=["estudo"])

TODOS = "todos"  # escopo da revisao geral: cartoes vencidos de todos os assuntos


def _conteudo(chave: str):
    conteudo = acervo.por_chave(chave)
    if conteudo is None:
        raise HTTPException(404, "Assunto sem conteúdo de estudo")
    return conteudo


def _prova(db: Session, prova_id: int) -> ProvaEstudo:
    prova = db.get(ProvaEstudo, prova_id)
    if prova is None or acervo.por_chave(prova.conteudo_chave) is None:
        raise HTTPException(404, "Prova não encontrada")
    return prova


def _cartao_da_vez(db: Session, escopo: str) -> dict:
    """O proximo cartao do escopo e quantos faltam. Na revisao geral entram
    so os vencidos; dentro de um assunto entram tambem os novos."""
    if escopo == TODOS:
        fila = motor.fila_de_cartoes(
            db, [*acervo.todos(), lei_seca.cartoes_em_uso(db)], com_novos=False
        )
    else:
        fila = motor.fila_de_cartoes(db, [_conteudo(escopo)])
    return {"cartao": fila[0] if fila else None, "faltam": len(fila), "escopo": escopo}


# ------------------------------------------------------------------ indice
@router.get("", response_class=HTMLResponse)
def indice(request: Request, db: Session = Depends(get_db)):
    ultimas = motor.ultimas_provas(db)
    itens = [
        {
            "conteudo": c,
            "cartoes": motor.situacao_dos_cartoes(db, c),
            "prova": ultimas.get(c.chave),
            "passou": bool(ultimas.get(c.chave) and motor.passou(ultimas[c.chave])),
        }
        for c in acervo.todos()
    ]
    plano = plano_ativo(db)
    # quantos assuntos do plano ja tem conteudo: mostra o tamanho real do acervo
    nomes = (
        {a.nome for d in plano.edital.disciplinas for a in d.assuntos} if plano else set()
    )
    # a lista segue a ordem em que o plano manda estudar, agrupada por materia
    posicao = (
        {
            a.nome: (i, j)
            for i, d in enumerate(plano.edital.disciplinas)
            for j, a in enumerate(d.assuntos)
        }
        if plano
        else {}
    )
    fora_do_plano = (len(posicao), 0)
    # conteudo de pacote cobre varios assuntos: vale o que o plano manda estudar antes
    def ordem(item):
        c = item["conteudo"]
        return (min(posicao.get(n, fora_do_plano) for n in c.assuntos), c.pacote, c.titulo)

    itens.sort(key=ordem)
    grupos: dict[str, dict] = {}
    for item in itens:
        grupo = grupos.setdefault(item["conteudo"].rotulo, {"rotulo": item["conteudo"].rotulo, "itens": []})
        grupo["itens"].append(item)
    for grupo in grupos.values():
        grupo["dominados"] = sum(1 for i in grupo["itens"] if i["passou"])
    return templates.TemplateResponse(
        request,
        "estudo.html",
        {
            "plano": plano,
            "itens": itens,
            "grupos": list(grupos.values()),
            "dominados": sum(1 for i in itens if i["passou"]),
            "cartoes_aprendidos": sum(i["cartoes"]["aprendidos"] for i in itens),
            "cartoes_total": sum(i["cartoes"]["total"] for i in itens),
            "para_hoje": motor.cartoes_para_hoje(db),
            "assuntos_do_plano": len(nomes),
            "com_conteudo": len(nomes & {n for c in acervo.todos() for n in c.assuntos}),
        },
    )


# -------------------------------------------------------------- flashcards
@router.get("/revisar", response_class=HTMLResponse)
def revisar(request: Request, db: Session = Depends(get_db)):
    return templates.TemplateResponse(
        request,
        "estudo_cartoes.html",
        {"plano": plano_ativo(db), "conteudo": None, **_cartao_da_vez(db, TODOS)},
    )


@router.post("/cartoes/responder", response_class=HTMLResponse)
def responder_cartao(
    request: Request,
    chave: str = Form(...),
    resultado: str = Form(...),
    escopo: str = Form(TODOS),
    db: Session = Depends(get_db),
):
    if resultado not in motor.RESULTADOS:
        raise HTTPException(422, f"Resultado invalido: {resultado}")
    if acervo.cartao(chave) is None:
        raise HTTPException(404, "Cartão não encontrado")
    if escopo != TODOS:
        _conteudo(escopo)
    motor.responder_cartao(db, chave, resultado)
    db.commit()
    if request.headers.get("HX-Request"):
        return templates.TemplateResponse(
            request, "partials/cartao.html", _cartao_da_vez(db, escopo)
        )
    destino = "/estudo/revisar" if escopo == TODOS else f"/estudo/{escopo}/cartoes"
    return RedirectResponse(destino, status_code=303)


# ----------------------------------------------------------- mini-simulado
@router.get("/prova/{prova_id}", response_class=HTMLResponse)
def ver_prova(prova_id: int, request: Request, q: int = 0, db: Session = Depends(get_db)):
    prova = _prova(db, prova_id)
    conteudo = acervo.por_chave(prova.conteudo_chave)
    plano = plano_ativo(db)

    if prova.concluida_em:
        linhas = []
        for r in prova.respostas:
            questao = acervo.questao(r.questao_chave)
            if questao is None:  # questao retirada do acervo depois da prova
                continue
            linhas.append(
                {
                    "resposta": r,
                    "questao": questao,
                    "alternativas": [
                        {
                            "texto": questao.alternativas[LETRAS.index(letra)],
                            "certa": letra == questao.correta,
                            "marcada": letra == r.marcada,
                        }
                        for letra in r.embaralho
                    ],
                }
            )
        meta = db.get(Meta, prova.meta_id) if prova.meta_id else None
        # prova aberta num dia e entregue em outro marcaria horas que nao
        # foram estudadas: acima do dobro do previsto, vale o previsto
        minutos_meta = 0
        if meta:
            minutos_meta = prova.minutos if prova.minutos <= meta.minutos * 2 else meta.minutos
        return templates.TemplateResponse(
            request,
            "estudo_resultado.html",
            {
                "plano": plano,
                "prova": prova,
                "conteudo": conteudo,
                "linhas": linhas,
                "passou": motor.passou(prova),
                "taxa_para_passar": motor.TAXA_PARA_PASSAR,
                "meta": meta if meta and meta.status == StatusMeta.PENDENTE else None,
                "minutos_meta": minutos_meta,
                "no_caderno": request.query_params.get("caderno"),
            },
        )

    respostas = prova.respostas
    em_branco = [r.ordem for r in respostas if not r.marcada]
    # sem ?q, abre na primeira em branco; com tudo respondido, fica na ultima
    ordem = q if 1 <= q <= len(respostas) else (em_branco[0] if em_branco else len(respostas))
    atual = respostas[ordem - 1]
    questao = acervo.questao(atual.questao_chave)
    if questao is None:
        raise HTTPException(404, "Questão retirada do acervo; inicie outro mini-simulado")
    return templates.TemplateResponse(
        request,
        "estudo_prova.html",
        {
            "plano": plano,
            "prova": prova,
            "conteudo": conteudo,
            "atual": atual,
            "questao": questao,
            "alternativas": [
                {"posicao": i, "texto": questao.alternativas[LETRAS.index(letra)],
                 "marcada": letra == atual.marcada}
                for i, letra in enumerate(atual.embaralho)
            ],
            "respostas": respostas,
            "em_branco": em_branco,
        },
    )


@router.post("/prova/{prova_id}/responder")
def responder_prova(
    prova_id: int,
    ordem: int = Form(...),
    posicao: int = Form(...),
    db: Session = Depends(get_db),
):
    prova = _prova(db, prova_id)
    if prova.concluida_em:
        return RedirectResponse(f"/estudo/prova/{prova.id}", status_code=303)
    try:
        motor.marcar(db, prova, ordem, posicao)
    except ValueError as erro:
        raise HTTPException(422, str(erro)) from erro
    db.commit()
    # segue para a proxima em branco depois desta; se nao houver, a primeira
    # em branco; com tudo respondido, fica nesta, onde aparece o "Entregar"
    em_branco = [r.ordem for r in prova.respostas if not r.marcada]
    proxima = next((o for o in em_branco if o > ordem), em_branco[0] if em_branco else ordem)
    return RedirectResponse(f"/estudo/prova/{prova.id}?q={proxima}", status_code=303)


@router.post("/prova/{prova_id}/entregar")
def entregar_prova(prova_id: int, db: Session = Depends(get_db)):
    prova = _prova(db, prova_id)
    no_caderno = motor.entregar(db, prova, plano_ativo(db))
    db.commit()
    sufixo = f"?caderno={no_caderno}" if no_caderno else ""
    return RedirectResponse(f"/estudo/prova/{prova.id}{sufixo}", status_code=303)


# ---------------------------------------------------------------- assunto
@router.get("/{chave}", response_class=HTMLResponse)
def assunto(chave: str, request: Request, db: Session = Depends(get_db)):
    conteudo = _conteudo(chave)
    ultima = motor.ultimas_provas(db).get(conteudo.chave)
    return templates.TemplateResponse(
        request,
        "estudo_assunto.html",
        {
            "plano": plano_ativo(db),
            "conteudo": conteudo,
            "cartoes": motor.situacao_dos_cartoes(db, conteudo),
            "prova": ultima,
            "passou": bool(ultima and motor.passou(ultima)),
            "em_aberto": motor.prova_em_aberto(db, conteudo),
            "hoje": date.today(),
        },
    )


@router.get("/{chave}/cartoes", response_class=HTMLResponse)
def cartoes(chave: str, request: Request, db: Session = Depends(get_db)):
    conteudo = _conteudo(chave)
    return templates.TemplateResponse(
        request,
        "estudo_cartoes.html",
        {"plano": plano_ativo(db), "conteudo": conteudo, **_cartao_da_vez(db, conteudo.chave)},
    )


@router.post("/{chave}/mini")
def iniciar_mini(chave: str, meta: int | None = Form(None), db: Session = Depends(get_db)):
    conteudo = _conteudo(chave)
    if not conteudo.tem_mini:
        raise HTTPException(422, "Este assunto ainda não tem 10 questões")
    # prova aberta e retomada, e nao abandonada: evita pilha de tentativas vazias
    prova = motor.prova_em_aberto(db, conteudo) or motor.iniciar_mini(db, conteudo, meta_id=meta)
    if meta and prova.meta_id != meta:
        prova.meta_id = meta  # retomada a partir de outra meta: vale a mais recente
    db.commit()
    return RedirectResponse(f"/estudo/prova/{prova.id}", status_code=303)
