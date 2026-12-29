"""Estudo ativo: resumo, flashcards e mini-simulado por assunto."""
from __future__ import annotations

from datetime import date
from math import ceil

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.exatas import catalogo as exatas
from app.models import Meta, ProvaEstudo, StatusMeta
from app.routers.apoio import videos_e_retomadas
from app.routers.deps import plano_ativo, templates
from app.services import conteudo as acervo
from app.services import estudo as motor
from app.services import lei_seca, pacotes, pegadinhas, quiz, temas
from app.services import simulado as provas
from app.services.conteudo import LETRAS, Questao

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
    cartao = fila[0] if fila else None
    # o cenario e o nome acompanham o cartao: na revisao geral cada um vem de
    # um assunto. O de lei seca nao tem conteudo: a chave e "lei-seca/ctb-29/..."
    dono = acervo.por_chave((cartao.chave if cartao else escopo).split("/")[0])
    return {
        "cartao": cartao,
        "faltam": len(fila),
        "escopo": escopo,
        "assunto": dono.titulo if dono else "Lei seca" if cartao else "Revisão do dia",
        "tema": temas.do_conteudo(dono) if dono else temas.achar("", "", cartao.base) if cartao else temas.PADRAO,
    }


# ------------------------------------------------------------------ indice
@router.get("", response_class=HTMLResponse)
def indice(request: Request, db: Session = Depends(get_db)):
    plano = plano_ativo(db)
    itens = quiz.assuntos(db, plano)
    # quantos assuntos do plano ja tem conteudo: mostra o tamanho real do acervo
    nomes = set(quiz.posicoes(plano))
    grupos: dict[str, dict] = {}
    for item in itens:
        rotulo = item["conteudo"].rotulo
        grupo = grupos.setdefault(
            rotulo, {"rotulo": rotulo, "tema": temas.do_conteudo(item["conteudo"]), "itens": []}
        )
        grupo["itens"].append(item)
    for grupo in grupos.values():
        grupo["dominados"] = sum(1 for i in grupo["itens"] if i["passou"])
    aberta = motor.ultima_aberta(db)
    seguinte = acervo.por_chave(aberta.conteudo_chave) if aberta else quiz.seguinte(itens)
    return templates.TemplateResponse(
        request,
        "estudo.html",
        {
            "plano": plano,
            "itens": itens,
            "grupos": list(grupos.values()),
            "novos": quiz.novidades(itens),
            "aberta": aberta,
            "seguinte": seguinte,
            "tema": temas.do_conteudo(seguinte) if seguinte else temas.PADRAO,
            "defeitos": pacotes.defeitos(),
            "dominados": sum(1 for i in itens if i["passou"]),
            "questoes": sum(len(i["conteudo"].questoes) for i in itens),
            "simulados": len(provas.todos()),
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


# ------------------------------------------------- quiz (o mini-simulado)
def _alternativas(resposta, questao: Questao) -> list[dict]:
    """As alternativas na ordem sorteada para a tela. A letra e a da tela; o
    comentario e o tipo da pegadinha acompanham a alternativa, e nao a posicao."""
    return [
        {
            "posicao": i,
            "letra": LETRAS[i],
            "texto": questao.alternativas[LETRAS.index(letra)],
            "comentario": questao.comentario(letra),
            "pegadinha": acervo.PEGADINHAS.get(questao.pegadinha(letra), ""),
            "certa": letra == questao.correta,
            "marcada": letra == resposta.marcada,
        }
        for i, letra in enumerate(resposta.embaralho)
    ]


def _acertou(resposta) -> bool | None:
    """None enquanto a questao esta em branco."""
    if not resposta.marcada:
        return None
    questao = acervo.questao(resposta.questao_chave)
    return bool(questao and resposta.marcada == questao.correta)


def _sequencia(acertos: list[bool | None]) -> tuple[int, int]:
    """(acertos seguidos no fim da lista, maior sequencia da lista)."""
    atual = maior = 0
    for certo in acertos:
        atual = atual + 1 if certo else 0
        maior = max(maior, atual)
    return atual, maior


@router.get("/prova/{prova_id}", response_class=HTMLResponse)
def ver_prova(prova_id: int, request: Request, q: int = 0, db: Session = Depends(get_db)):
    prova = _prova(db, prova_id)
    conteudo = acervo.por_chave(prova.conteudo_chave)
    comum = {
        "plano": plano_ativo(db),
        "prova": prova,
        "conteudo": conteudo,
        "tema": temas.do_conteudo(conteudo),
    }

    if prova.concluida_em:
        linhas = []
        for r in prova.respostas:
            questao = acervo.questao(r.questao_chave)
            # questao retirada (ou refeita com outro numero de alternativas)
            if questao is None or len(questao.alternativas) != len(r.embaralho):
                continue
            linhas.append(
                {"resposta": r, "questao": questao, "alternativas": _alternativas(r, questao)}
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
                **comum,
                "linhas": linhas,
                "derrubou": pegadinhas.da_prova(prova),
                "passou": motor.passou(prova),
                "faltaram": max(0, ceil(motor.TAXA_PARA_PASSAR * prova.total) - prova.acertos),
                "erradas": len(motor.erradas(prova)),
                "melhor_sequencia": _sequencia([r.correta for r in prova.respostas])[1],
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
    if questao is None or len(questao.alternativas) != len(atual.embaralho):
        raise HTTPException(404, "Questão retirada do acervo; inicie outro quiz")
    acertos = [_acertou(r) for r in respostas]
    alternativas = _alternativas(atual, questao)
    return templates.TemplateResponse(
        request,
        "estudo_prova.html",
        {
            **comum,
            "atual": atual,
            "questao": questao,
            "alternativas": alternativas,
            "letra_certa": next(a["letra"] for a in alternativas if a["certa"]),
            "respostas": respostas,
            "passos": [
                {True: "certa", False: "errada", None: ""}[certo]
                or ("agora" if r.ordem == ordem else "")
                for r, certo in zip(respostas, acertos)
            ],
            "seguidas": _sequencia([a for a in acertos[:ordem] if a is not None])[0],
            # a proxima em branco depois desta; se nao houver, a primeira
            "proxima": next((o for o in em_branco if o > ordem), em_branco[0] if em_branco else 0),
        },
    )


@router.post("/prova/{prova_id}/responder")
def responder_prova(
    prova_id: int,
    ordem: int = Form(...),
    posicao: int = Form(...),
    db: Session = Depends(get_db),
):
    """Grava a resposta e volta para a mesma questao, ja corrigida. A primeira
    resposta e a que vale: depois dela o gabarito esta na tela, e trocar
    faria do 80% um numero sem sentido."""
    prova = _prova(db, prova_id)
    if prova.concluida_em:
        return RedirectResponse(f"/estudo/prova/{prova.id}", status_code=303)
    resposta = next((r for r in prova.respostas if r.ordem == ordem), None)
    if resposta is None or not resposta.marcada or not 0 <= posicao < len(resposta.embaralho):
        try:
            motor.marcar(db, prova, ordem, posicao)
        except ValueError as erro:
            raise HTTPException(422, str(erro)) from erro
        db.commit()
    return RedirectResponse(f"/estudo/prova/{prova.id}?q={ordem}", status_code=303)


@router.post("/prova/{prova_id}/entregar")
def entregar_prova(prova_id: int, db: Session = Depends(get_db)):
    prova = _prova(db, prova_id)
    no_caderno = motor.entregar(db, prova, plano_ativo(db))
    db.commit()
    sufixo = f"?caderno={no_caderno}" if no_caderno else ""
    return RedirectResponse(f"/estudo/prova/{prova.id}{sufixo}", status_code=303)


@router.post("/prova/{prova_id}/refazer")
def refazer_prova(prova_id: int, db: Session = Depends(get_db)):
    """Rodada so com as que errou. Nao mexe no "dominado", que continua vindo
    do ultimo quiz completo do assunto."""
    nova = motor.refazer_erros(db, _prova(db, prova_id))
    db.commit()
    return RedirectResponse(f"/estudo/prova/{nova.id if nova else prova_id}", status_code=303)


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
            "tema": temas.do_conteudo(conteudo),
            "cartoes": motor.situacao_dos_cartoes(db, conteudo),
            "prova": ultima,
            "passou": bool(ultima and motor.passou(ultima)),
            "erradas": len(motor.erradas(ultima)) if ultima else 0,
            "em_aberto": motor.prova_em_aberto(db, conteudo),
            "hoje": date.today(),
            "exatas": [h for h in exatas.TODAS if h.assunto in conteudo.assuntos],
            **videos_e_retomadas(db, conteudo.chave),
            "aviso_video": "",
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
