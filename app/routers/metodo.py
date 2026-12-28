"""O metodo de estudo: a sessao do dia, as licoes, as voltas e a dose.
A regra mora em app/services/metodo.py, voltas.py e licoes.py."""
from __future__ import annotations

import random
from datetime import date

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import OpcoesPlano, Plano, ProvaEstudo, RegrasPlano, RespostaMetodo, SessaoMetodo, Volta
from app.routers.deps import plano_ativo, templates
from app.services import conteudo as acervo
from app.exatas import catalogo
from app.services import exatas, licoes, metodo, temas, voltas
from app.services.conteudo import LETRAS
from app.services.licoes import Licao

router = APIRouter(tags=["metodo"])


def _ir(destino: str) -> RedirectResponse:
    return RedirectResponse(destino, status_code=303)


def _plano(db: Session) -> Plano:
    plano = plano_ativo(db)
    if plano is None:
        raise HTTPException(409, "Crie um plano antes de começar a sessão")
    return plano


def _ordem(chave: str, item) -> list[int]:
    """Ordem das alternativas na tela. Sorteada pela chave e pelo dia, para nao
    decorar a posicao; Certo e Errado ficam sempre no lugar."""
    ordem = list(range(len(item.alternativas)))
    if set(item.alternativas) != {"Certo", "Errado"}:
        random.Random(f"{chave}|{item.enunciado}|{date.today()}").shuffle(ordem)
    return ordem


def _tela_da_questao(request: Request, item, *, acao: str, sair: str, titulo: str, r: int | None, c: int | None,
                     seguir: str = "", rotulo: str = "Próxima", quando: str = "", passos=(), ordem=None, ocultos=None):
    if r is not None and not 0 <= r < len(item.alternativas):
        raise HTTPException(422, "Alternativa inválida")
    ordem = ordem if ordem is not None else _ordem(item.chave, item)
    alternativas = [
        {"posicao": p, "letra": LETRAS[i], "texto": item.alternativas[p], "comentario": item.comentarios[p],
         "pegadinha": item.pegadinhas[p] if item.pegadinhas else "",
         "certa": p == item.correta, "marcada": p == r}
        for i, p in enumerate(ordem)
    ]
    return templates.TemplateResponse(request, "metodo_questao.html", {
        "item": item, "tema": temas.TEMAS.get(item.tema, temas.PADRAO), "alternativas": alternativas,
        "letra_certa": next(a["letra"] for a in alternativas if a["certa"]),
        "respondida": r is not None, "certa": r == item.correta, "certeza": c, "certezas": voltas.CERTEZAS,
        "acao": acao, "sair": sair, "titulo": titulo, "seguir": seguir, "rotulo_seguir": rotulo, "quando": quando,
        "passos": passos, "ocultos": ocultos or {},
    })


# ------------------------------------------------------------------ licoes
def _licao(chave: str) -> Licao:
    licao = licoes.por_chave(chave)
    if licao is None:
        raise HTTPException(404, "Lição não encontrada")
    return licao


def _na_sessao(db: Session, tipo: str, chave: str = "") -> tuple[SessaoMetodo, int] | None:
    """A sessao aberta de hoje, se o passo da vez for este."""
    sessao = metodo.aberta(db)
    atual = metodo.passo_atual(sessao) if sessao else None
    if atual and atual[1]["tipo"] == tipo and (not chave or atual[1].get("chave") == chave):
        return sessao, atual[0]
    return None


def _por_materia(itens: list[dict]) -> list[tuple[str, list[dict]]]:
    """A lista em blocos, na ordem em que a materia aparece."""
    grupos: dict[str, list[dict]] = {}
    for i in itens:
        grupos.setdefault(i["licao"].tema, []).append(i)
    return [(temas.TEMAS[t].nome, x) for t, x in grupos.items()]


@router.get("/licoes", response_class=HTMLResponse)
def indice(request: Request, db: Session = Depends(get_db)):
    """A licao de agora com o motivo, o que vem depois e a lista inteira. Quem
    decide e a fila do metodo, a mesma da sessao e da tela Hoje."""
    plano, s = plano_ativo(db), metodo.situacao(db)
    itens = [{"licao": x, "feita": x.chave in s.licoes_feitas} for x in metodo.licoes_em_ordem(plano)]
    indicado = metodo.comece_por_aqui(db, plano, s)
    return templates.TemplateResponse(request, "licoes.html", {
        "itens": itens, "grupos": _por_materia(itens), "feitas": sum(i["feita"] for i in itens),
        "tema": temas.TEMAS[indicado["agora"]["tema"] if indicado["agora"] else "transito"], "plano": plano, **indicado,
    })


@router.get("/licao/{chave}", response_class=HTMLResponse)
def abrir_licao(chave: str):
    return _ir(f"/licao/{_licao(chave).chave}/ideia/1")


@router.get("/licao/{chave}/ideia/{n}", response_class=HTMLResponse)
def ideia(chave: str, n: int, request: Request, r: int | None = Query(None, ge=0)):
    licao = _licao(chave)
    if not 1 <= n <= len(licao.ideias):
        raise HTTPException(404, "Ideia não encontrada")
    atual = licao.ideias[n - 1]
    if r is not None and r >= len(atual.tente.alternativas):
        raise HTTPException(422, "Alternativa inválida")
    fim = n == len(licao.ideias)
    return templates.TemplateResponse(request, "licao.html", {
        "licao": licao, "tema": temas.TEMAS[licao.tema], "ideia": atual, "n": n, "r": r,
        "ordem": _ordem(f"{licao.chave}/{atual.ident}", atual.tente),
        "tela": "entenda" if r is not None else "tente",
        "seguir": f"/licao/{licao.chave}/mapa" if fim else f"/licao/{licao.chave}/ideia/{n + 1}",
        "rotulo_seguir": "Ver o mapa" if fim else "Próxima ideia",
    })


@router.post("/licao/{chave}/ideia/{n}")
def tentar(chave: str, n: int, posicao: int = Form(..., ge=0), db: Session = Depends(get_db)):
    licao = _licao(chave)
    if not 1 <= n <= len(licao.ideias) or posicao >= len(licao.ideias[n - 1].tente.alternativas):
        raise HTTPException(422, "Resposta inválida")
    atual = licao.ideias[n - 1]
    # chute antes da aula: fica no registro, mas nao marca volta nem conta nota
    db.add(RespostaMetodo(chave=voltas.chave_da_ideia(licao, atual.ident), momento="tente",
                          certa=posicao == atual.tente.correta))
    db.commit()
    return _ir(f"/licao/{licao.chave}/ideia/{n}?r={posicao}")


@router.get("/licao/{chave}/mapa", response_class=HTMLResponse)
def mapa_da_licao(chave: str, request: Request, lacunas: bool = False):
    licao = _licao(chave)
    return templates.TemplateResponse(request, "licao.html", {
        "licao": licao, "tema": temas.TEMAS[licao.tema], "tela": "completar" if lacunas else "mapa", "n": len(licao.ideias) + 1,
        "seguir": f"/licao/{licao.chave}/lembre/1", "rotulo_seguir": "Agora sem olhar",
        "acao": f"/licao/{licao.chave}/mapa", "volta_id": 0,
    })


@router.post("/licao/{chave}/mapa")
def completar_mapa(chave: str, erradas: list[str] = Form([]), volta_id: int = Form(0), db: Session = Depends(get_db)):
    licao = _licao(chave)
    posicoes = {p for p, _ in licao.lacunas}
    if not set(erradas) <= posicoes:
        raise HTTPException(422, "Palavra que não é deste mapa")
    certa = (len(posicoes) - len(set(erradas))) / len(posicoes) >= metodo.DOMINIO
    na = _na_sessao(db, "voltas") if volta_id else None
    volta = voltas.registrar(db, voltas.chave_do_mapa(licao), certa, None, "volta",
                             na[0].id if na else None, sempre=True)
    if na:
        _contar_volta(db, *na)
    db.commit()
    return _ir(f"/licao/{licao.chave}/mapa/feito?erradas={len(set(erradas))}&id={volta.id}{'&v=1' if volta_id else ''}")


@router.get("/licao/{chave}/mapa/feito", response_class=HTMLResponse)
def mapa_feito(chave: str, request: Request, erradas: int = 0, id: int = 0, v: int = 0, db: Session = Depends(get_db)):
    licao = _licao(chave)
    total = len(licao.lacunas)
    return templates.TemplateResponse(request, "licao.html", {
        "licao": licao, "tema": temas.TEMAS[licao.tema], "tela": "mapa_feito", "n": len(licao.ideias) + 1,
        "acertos": max(0, total - erradas), "total": total, "quando": voltas.quando(db.get(Volta, id)),
        "seguir": "/voltas" if v else "/licoes", "rotulo_seguir": "Próxima volta" if v else "Voltar às lições",
    })


@router.get("/licao/{chave}/lembre/{n}", response_class=HTMLResponse)
def lembre(chave: str, n: int, request: Request, r: int | None = Query(None, ge=0), c: int | None = Query(None, ge=0, le=2),
           db: Session = Depends(get_db)):
    licao = _licao(chave)
    if not 1 <= n <= len(licao.ideias):
        raise HTTPException(404, "Pergunta não encontrada")
    atual = licao.ideias[n - 1]
    item = voltas.da_ideia(licao, atual.ident, atual.perguntas[0])
    fim = n == len(licao.ideias)
    volta = db.scalar(select(Volta).where(Volta.chave == item.chave)) if r is not None else None
    return _tela_da_questao(
        request, item, acao=f"/licao/{licao.chave}/lembre/{n}", sair="/licoes", titulo=licao.nome, r=r, c=c,
        seguir=f"/licao/{licao.chave}/fim" if fim else f"/licao/{licao.chave}/lembre/{n + 1}",
        rotulo="Terminar" if fim else "Próxima", quando=voltas.quando(volta) if volta else "",
        passos=["certa" if i < n else "agora" if i == n else "" for i in range(1, len(licao.ideias) + 1)],
    )


@router.post("/licao/{chave}/lembre/{n}")
def responder_lembre(chave: str, n: int, posicao: int = Form(..., ge=0), certeza: int = Form(..., ge=0, le=2),
                     db: Session = Depends(get_db)):
    licao = _licao(chave)
    if not 1 <= n <= len(licao.ideias):
        raise HTTPException(404, "Pergunta não encontrada")
    atual = licao.ideias[n - 1]
    pergunta = atual.perguntas[0]
    if posicao >= len(pergunta.alternativas):
        raise HTTPException(422, "Resposta inválida")
    na = _na_sessao(db, "licao", licao.chave)
    voltas.registrar(db, voltas.chave_da_ideia(licao, atual.ident), posicao == pergunta.correta, certeza, "lembre",
                     na[0].id if na else None, sempre=True)
    db.commit()
    return _ir(f"/licao/{licao.chave}/lembre/{n}?r={posicao}&c={certeza}")


@router.get("/licao/{chave}/fim", response_class=HTMLResponse)
def fim_da_licao(chave: str, request: Request, db: Session = Depends(get_db)):
    """Fecha a licao: marca como feita e poe o mapa, com buracos, para voltar."""
    licao = _licao(chave)
    chaves = [voltas.chave_da_ideia(licao, i.ident) for i in licao.ideias]
    marcadas = {v.chave: v for v in db.scalars(select(Volta).where(Volta.chave.in_(chaves)))}
    if len(marcadas) < len(chaves):  # chegou aqui pelo endereco, sem responder
        falta = next(i for i, k in enumerate(chaves, 1) if k not in marcadas)
        return _ir(f"/licao/{licao.chave}/lembre/{falta}")
    if not db.scalar(select(RespostaMetodo.id).where(RespostaMetodo.chave == f"fim:{licao.chave}").limit(1)):
        db.add(RespostaMetodo(chave=f"fim:{licao.chave}", momento="lembre", certa=True))
        voltas.registrar(db, voltas.chave_do_mapa(licao), True, None, "mapa", sempre=True)
    na = _na_sessao(db, "licao", licao.chave)
    if na:
        metodo.concluir_passo(db, *na, plano_ativo(db))
    db.commit()
    linhas = [{"ideia": i, "volta": marcadas[k], "quando": voltas.quando(marcadas[k])} for i, k in zip(licao.ideias, chaves)]
    return templates.TemplateResponse(request, "licao.html", {
        "licao": licao, "tema": temas.TEMAS[licao.tema], "tela": "fim", "linhas": linhas, "n": 0,
        "firmes": sum(x["volta"].etapa > 0 for x in linhas), "na_sessao": bool(na),
    })


# ------------------------------------------------------------------ voltas
def _contar_volta(db: Session, sessao: SessaoMetodo, i: int) -> None:
    passos = sessao.passos
    passos[i]["feitas"] = passos[i].get("feitas", 0) + 1
    sessao.passos = passos
    if passos[i]["feitas"] >= passos[i]["quantas"]:
        metodo.concluir_passo(db, sessao, i)


@router.get("/voltas", response_class=HTMLResponse)
def ver_voltas(request: Request, db: Session = Depends(get_db)):
    na = _na_sessao(db, "voltas")
    fila = voltas.vencidas(db)
    if not fila:
        if na:  # a fila acabou antes da conta: segue a sessao
            metodo.concluir_passo(db, *na)
            db.commit()
            return _ir("/sessao/agora")
        return templates.TemplateResponse(request, "voltas_vazio.html", {
            "resumo": voltas.resumo(db), "tema": temas.PADRAO, "proxima": db.scalar(
                select(Volta.proxima).where(Volta.proxima.is_not(None)).order_by(Volta.proxima).limit(1))})
    volta = fila[0]
    mapa = voltas.mapa(volta)
    if mapa:
        return templates.TemplateResponse(request, "licao.html", {
            "licao": mapa, "tema": temas.TEMAS[mapa.tema], "tela": "completar", "n": len(mapa.ideias) + 1,
            "acao": f"/licao/{mapa.chave}/mapa", "volta_id": volta.id, "faltam": len(fila)})
    item = voltas.item(volta)
    passos = ()
    if na:
        p = na[0].passos[na[1]]
        passos = ["certa" if i < p["feitas"] else "agora" if i == p["feitas"] else "" for i in range(p["quantas"])]
    return _tela_da_questao(
        request, item, acao=f"/voltas/{volta.id}", sair="/sessao" if na else "/", r=None, c=None, passos=passos,
        titulo=f"Volta de {item.origem}", ocultos={"vista": volta.vistas},
    )


@router.post("/voltas/{volta_id}")
def responder_volta(volta_id: int, posicao: int = Form(..., ge=0), certeza: int = Form(..., ge=0, le=2),
                    vista: int = Form(0), db: Session = Depends(get_db)):
    volta = db.get(Volta, volta_id)
    item = voltas.item(volta) if volta else None
    if item is None:
        raise HTTPException(404, "Volta não encontrada")
    if vista != volta.vistas:  # ja respondida em outra aba
        return _ir("/voltas")
    if posicao >= len(item.alternativas):
        raise HTTPException(422, "Resposta inválida")
    na = _na_sessao(db, "voltas")
    voltas.registrar(db, volta.chave, posicao == item.correta, certeza, "volta", na[0].id if na else None)
    if na:
        _contar_volta(db, *na)
    db.commit()
    return _ir(f"/voltas/{volta.id}?r={posicao}&c={certeza}&vista={vista}")


@router.get("/voltas/{volta_id}", response_class=HTMLResponse)
def volta_corrigida(volta_id: int, request: Request, r: int = Query(..., ge=0), c: int = Query(..., ge=0, le=2),
                    vista: int = 0, db: Session = Depends(get_db)):
    volta = db.get(Volta, volta_id)
    if volta is None or voltas.item(volta) is None:
        raise HTTPException(404, "Volta não encontrada")
    # a pergunta mostrada foi a da vista anterior
    agora, volta.vistas = volta.vistas, vista
    item = voltas.item(volta)
    volta.vistas = agora
    db.rollback()
    sessao = metodo.aberta(db)
    acabou = sessao is not None and _na_sessao(db, "voltas") is None and any(
        p["tipo"] == "voltas" and p.get("feito") for p in sessao.passos)
    return _tela_da_questao(
        request, item, acao="", sair="/sessao" if sessao else "/", titulo=f"Volta de {item.origem}", r=r, c=c,
        seguir="/sessao/agora" if acabou else "/voltas", rotulo="Seguir a sessão" if acabou else "Próxima",
        quando=voltas.quando(db.get(Volta, volta_id)),
    )


# ------------------------------------------------------------------ sessao
PORQUES = {
    "voltas": "O que você errou ou acertou sem certeza volta em outro dia. É o que mais segura na memória.",
    "licao": "Um caso, uma tentativa, a regra em português claro e o desenho.",
    "exatas": "Três contas com desenho: uma pronta, e você assume o resto aos poucos.",
    "resumo": "Agora sim, leia ou ouça só para tapar o que você errou.",
    "quiz": "Dez questões sem consultar, com o porquê de cada alternativa.",
    "misto": "Dez questões de matérias misturadas, como na prova.",
}


@router.get("/sessao", response_class=HTMLResponse)
def ver_sessao(request: Request, minutos: int = 0, db: Session = Depends(get_db)):
    plano = _plano(db)
    sessao = metodo.aberta(db)
    if sessao:
        minutos, passos = sessao.minutos, sessao.passos
    else:
        minutos = minutos if minutos in metodo.MINUTOS else metodo.sugestao_de_minutos(plano)
        passos = metodo.montar(db, plano, minutos)
    atual = metodo.passo_atual(sessao) if sessao else (0, passos[0])
    tema = next((p["tema"] for p in passos if p.get("tema")), "padrao")
    prova = voltas.data_da_prova(db)
    return templates.TemplateResponse(request, "sessao.html", {
        "sessao": sessao, "passos": passos, "atual": atual[0] if atual else None, "minutos": minutos,
        "opcoes": metodo.MINUTOS, "total": metodo.total(passos), "tema": temas.TEMAS[tema], "porques": PORQUES,
        "faltam": (prova - date.today()).days if prova else None, "voltas": voltas.resumo(db),
    })


@router.post("/sessao")
def comecar(minutos: int = Form(50), db: Session = Depends(get_db)):
    if minutos not in metodo.MINUTOS:
        raise HTTPException(422, "Duração inválida")
    metodo.comecar(db, _plano(db), minutos)
    db.commit()
    return _ir("/sessao/agora")


@router.get("/sessao/agora")
def seguir_sessao(db: Session = Depends(get_db)):
    """Leva ao passo da vez. E o unico botao que o usuario precisa conhecer."""
    sessao = metodo.aberta(db)
    if sessao is None:
        return _ir("/sessao/fim" if _ultima(db) else "/sessao")
    i, passo = metodo.passo_atual(sessao)
    tipo = passo["tipo"]
    if tipo == "voltas":
        return _ir("/voltas")
    if tipo == "licao":
        if licoes.por_chave(passo["chave"]) is None:  # saiu do acervo no meio
            metodo.concluir_passo(db, sessao, i)
            db.commit()
            return _ir("/sessao/agora")
        return _ir(f"/licao/{passo['chave']}/ideia/1")
    if tipo == "resumo":
        return _ir("/sessao/resumo")
    if tipo == "exatas":
        hab = catalogo.POR_CHAVE.get(passo["chave"])
        if hab is None:
            metodo.concluir_passo(db, sessao, i)
            db.commit()
            return _ir("/sessao/agora")
        treino = exatas.continuar(db, hab)
        db.commit()
        return _ir(f"/exatas/treino/{treino.id}")
    prova = db.get(ProvaEstudo, passo["prova"]) if passo.get("prova") else None
    if prova is None:
        try:
            prova = metodo.abrir_misto(db, sessao, _plano(db)) if tipo == metodo.MISTO else metodo.abrir_quiz(db, passo)
        except KeyError:
            metodo.concluir_passo(db, sessao, i)
            db.commit()
            return _ir("/sessao/agora")
        passos = sessao.passos
        passos[i]["prova"] = prova.id
        sessao.passos = passos
        db.commit()
    return _ir(f"/sessao/prova/{prova.id}")


@router.get("/sessao/resumo", response_class=HTMLResponse)
def resumo_da_sessao(request: Request, db: Session = Depends(get_db)):
    na = _na_sessao(db, "resumo")
    conteudo = acervo.por_chave(na[0].passos[na[1]]["chave"]) if na else None
    if conteudo is None:
        return _ir("/sessao")
    quiz = next((p for p in na[0].passos if p["tipo"] == "quiz" and p["chave"] == conteudo.chave and p.get("prova")), None)
    prova = db.get(ProvaEstudo, quiz["prova"]) if quiz else None
    return templates.TemplateResponse(request, "sessao_resumo.html", {
        "conteudo": conteudo, "tema": temas.do_conteudo(conteudo), "erradas": _erradas(prova) if prova else []})


def _erradas(prova: ProvaEstudo) -> list:
    return [voltas.da_questao(q) for r in prova.respostas if not r.correta and (q := acervo.questao(r.questao_chave))]


@router.post("/sessao/resumo")
def resumo_lido(db: Session = Depends(get_db)):
    na = _na_sessao(db, "resumo")
    if na:
        metodo.concluir_passo(db, *na, plano_ativo(db))
        db.commit()
    return _ir("/sessao/agora")


def _prova(db: Session, prova_id: int) -> tuple[ProvaEstudo, SessaoMetodo, int]:
    prova = db.get(ProvaEstudo, prova_id)
    sessao = metodo.aberta(db)
    i = next((i for i, p in enumerate(sessao.passos) if p.get("prova") == prova_id), None) if sessao and prova else None
    if i is None:
        raise HTTPException(404, "Prova não é desta sessão")
    return prova, sessao, i


@router.get("/sessao/prova/{prova_id}", response_class=HTMLResponse)
def ver_prova(prova_id: int, request: Request, q: int = 0, c: int | None = Query(None, ge=0, le=2),
              db: Session = Depends(get_db)):
    prova, sessao, i = _prova(db, prova_id)
    passo = sessao.passos[i]
    respostas = prova.respostas
    brancas = [r.ordem for r in respostas if not r.marcada]
    ordem = q if 1 <= q <= len(respostas) else (brancas[0] if brancas else len(respostas))
    atual = respostas[ordem - 1]
    questao = acervo.questao(atual.questao_chave)
    if questao is None or len(questao.alternativas) != len(atual.embaralho):
        raise HTTPException(404, "Questão retirada do acervo; comece outra sessão")
    item = voltas.da_questao(questao)
    marcada = questao.letras.index(atual.marcada) if atual.marcada else None
    volta = db.scalar(select(Volta).where(Volta.chave == item.chave)) if atual.marcada else None
    proxima = next((o for o in brancas if o > ordem), brancas[0] if brancas else 0)

    def cor(r) -> str:
        if not r.marcada:
            return "agora" if r.ordem == ordem else ""
        dele = acervo.questao(r.questao_chave)
        return "certa" if dele and r.marcada == dele.correta else "errada"

    return _tela_da_questao(
        request, item, acao=f"/sessao/prova/{prova.id}", sair="/sessao", r=marcada, c=c,
        titulo="Mini-simulado misturado" if passo["tipo"] == metodo.MISTO else item.origem,
        ordem=[questao.letras.index(x) for x in atual.embaralho], ocultos={"ordem": ordem},
        passos=[cor(r) for r in respostas], quando=voltas.quando(volta) if marcada is not None else "",
        seguir=f"/sessao/prova/{prova.id}?q={proxima}" if proxima else f"/sessao/prova/{prova.id}/nota",
        rotulo="Próxima" if proxima else "Ver a nota",
    )


@router.post("/sessao/prova/{prova_id}")
def responder_prova(prova_id: int, ordem: int = Form(...), posicao: int = Form(..., ge=0),
                    certeza: int = Form(..., ge=0, le=2), db: Session = Depends(get_db)):
    prova, sessao, i = _prova(db, prova_id)
    resposta = next((r for r in prova.respostas if r.ordem == ordem), None)
    questao = acervo.questao(resposta.questao_chave) if resposta else None
    if questao is None or posicao >= len(questao.alternativas):
        raise HTTPException(422, "Resposta inválida")
    if not resposta.marcada and not prova.concluida_em:
        resposta.marcada = questao.letras[posicao]
        voltas.registrar(db, voltas.chave_da_questao(questao.chave), resposta.marcada == questao.correta, certeza,
                         sessao.passos[i]["tipo"], sessao.id)
        db.commit()
    return _ir(f"/sessao/prova/{prova.id}?q={ordem}&c={certeza}")


@router.get("/sessao/prova/{prova_id}/nota", response_class=HTMLResponse)
def nota(prova_id: int, request: Request, db: Session = Depends(get_db)):
    plano = plano_ativo(db)
    prova = db.get(ProvaEstudo, prova_id)
    sessao = db.scalars(select(SessaoMetodo).order_by(SessaoMetodo.id.desc()).limit(5)).all() if prova else []
    dona = next(((s, i) for s in sessao for i, p in enumerate(s.passos) if p.get("prova") == prova_id), None)
    if dona is None:
        raise HTTPException(404, "Prova não é de uma sessão")
    if not prova.concluida_em:
        if any(not r.marcada for r in prova.respostas):
            return _ir(f"/sessao/prova/{prova.id}")
        metodo.fechar_prova(db, prova, plano)
    metodo.concluir_passo(db, *dona, plano)
    db.commit()
    passo = dona[0].passos[dona[1]]
    return templates.TemplateResponse(request, "sessao_nota.html", {
        "prova": prova, "passo": passo, "erradas": _erradas(prova), "meta": metodo.DOMINIO,
        "tema": temas.TEMAS.get(passo.get("tema", "padrao"), temas.PADRAO), "acabou": dona[0].concluida_em is not None,
    })


def _ultima(db: Session) -> SessaoMetodo | None:
    return db.scalars(
        select(SessaoMetodo).where(SessaoMetodo.dia == date.today(), SessaoMetodo.concluida_em.is_not(None))
        .order_by(SessaoMetodo.id.desc())
    ).first()


@router.get("/sessao/fim", response_class=HTMLResponse)
def fim_da_sessao(request: Request, db: Session = Depends(get_db)):
    sessao = _ultima(db)
    if sessao is None:
        return _ir("/sessao")
    respostas = db.scalars(select(RespostaMetodo).where(RespostaMetodo.sessao_id == sessao.id)).all()
    amanha = db.scalars(select(Volta.proxima).where(Volta.proxima > date.today())).all()
    return templates.TemplateResponse(request, "sessao_fim.html", {
        "sessao": sessao, "certas": sum(r.certa for r in respostas), "total": len(respostas),
        "certezas": voltas.certezas(db, sessao.id), "tema": temas.PADRAO,
        "firmes_erradas": sum(1 for r in respostas if not r.certa and r.certeza == voltas.CERTEZA),
        "voltam": len(amanha), "proxima": min(amanha) if amanha else None,
        "minutos": max(1, round((sessao.concluida_em - sessao.iniciada_em).total_seconds() / 60)),
    })


# ------------------------------------------------------- como funciona e dose
@router.get("/metodo", response_class=HTMLResponse)
def como_funciona(request: Request, db: Session = Depends(get_db)):
    from app.services.metodo_fontes import evidencias

    plano = plano_ativo(db)
    s = metodo.situacao(db)
    return templates.TemplateResponse(request, "metodo.html", {
        "plano": plano, "dose": metodo.dose(plano, s) if plano else None, "certezas": voltas.certezas(db),
        "voltas": voltas.resumo(db), "evidencias": evidencias(), "tema": temas.PADRAO,
        "no_metodo": metodo.no_metodo(plano),
    })


@router.post("/metodo/plano")
def trocar_plano(db: Session = Depends(get_db)):
    """Arquiva o plano ativo e cria um igual (mesmo edital, horas e regras) na
    ordem do metodo. So acontece quando ele toca no botao e confirma."""
    from app.services.migracao import levar_historico

    antigo = _plano(db)
    if metodo.no_metodo(antigo):
        return _ir("/")
    situacao = metodo.situacao(db)
    db.execute(update(Plano).values(ativo=False))
    novo = Plano(
        edital_id=antigo.edital_id, edital=antigo.edital, nome=f"{antigo.nome} - metodo"[:120],
        data_inicio=max(date.today(), antigo.data_inicio), ativo=True, incluir_lei_seca=False,
        **{f"minutos_{d}": getattr(antigo, f"minutos_{d}") for d in ("seg", "ter", "qua", "qui", "sex", "sab", "dom")},
    )
    # as licoes e o quiz ja cobrem a lei seca, e as voltas fazem a revisao
    novo.opcoes = OpcoesPlano(ordem=metodo.ORDEM, minimo_semanal=False, revisao="enxuta")
    if antigo.regras:
        r = antigo.regras
        novo.regras = RegrasPlano(data_fim=r.data_fim, fator_teoria=r.fator_teoria, foco_desde=r.foco_desde,
                                  foco_siglas=r.foco_siglas)
    db.add(novo)
    db.flush()
    herdado = levar_historico(db, antigo, novo)
    metas, sobra = metodo.gerar_metas(novo, situacao)
    db.add_all(metas)
    db.commit()
    destino = f"/?plano_criado={novo.id}&herdadas={herdado.metas}&sem_par={len(herdado.sem_par)}"
    return _ir(destino + (f"&sobra={sobra}" if sobra else ""))
