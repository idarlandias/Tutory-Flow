"""Simulado completo: a prova inteira, com relogio, pausa e gabarito comentado.

A tela "Simulados" (/simulados, em registros.py) continua sendo onde se
REGISTRA o resultado de uma prova feita fora do app. Aqui (/simulado) a prova
e feita dentro dele.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import SimuladoFeito
from app.routers.deps import plano_ativo, templates
from app.services import conteudo as acervo
from app.services import simulado as provas
from app.services import temas

router = APIRouter(prefix="/simulado", tags=["simulado"])

# o navegador avisa que o tempo acabou um pouco antes ou depois do servidor;
# dentro desta folga o aviso vale como fim do tempo
FOLGA_DO_RELOGIO = 5  # segundos
VER = ("todas", "erradas", "branco")


def _pontos(valor: float | None) -> str:
    """70.0 -> "70"; 62.5 -> "62,5"."""
    return f"{float(valor or 0):g}".replace(".", ",")


def _relogio(segundos: int | None) -> str:
    """9000 -> "2:30:00"."""
    segundos = max(0, int(segundos or 0))
    return f"{segundos // 3600}:{segundos % 3600 // 60:02d}:{segundos % 60:02d}"


templates.env.filters["pontos"] = _pontos
templates.env.filters["relogio"] = _relogio


def _simulado(chave: str) -> provas.Simulado:
    simulado = provas.por_chave(chave)
    if simulado is None:
        raise HTTPException(404, "Simulado não encontrado")
    return simulado


def _feito(db: Session, feito_id: int) -> SimuladoFeito:
    feito = db.get(SimuladoFeito, feito_id)
    if feito is None or provas.por_chave(feito.simulado_chave) is None:
        raise HTTPException(404, "Tentativa não encontrada")
    return feito


def _destino(feito: SimuladoFeito, q: int | None = None, caderno: int = 0) -> RedirectResponse:
    url = f"/simulado/prova/{feito.id}"
    if q:
        url += f"?q={q}"
    elif caderno:
        url += f"?caderno={caderno}"
    return RedirectResponse(url, status_code=303)


# ------------------------------------------------------------------- lista
@router.get("", response_class=HTMLResponse)
def lista(request: Request, db: Session = Depends(get_db)):
    plano = plano_ativo(db)
    itens = []
    for simulado in provas.todos():
        aberto = provas.em_aberto(db, simulado)
        # prova esquecida aberta: o tempo acabou, ela se entrega aqui mesmo
        if aberto and provas.conferir_relogio(db, aberto, plano):
            db.commit()
            aberto = None
        feitos = provas.entregues(db, simulado)
        itens.append(
            {
                "simulado": simulado,
                "tema": temas.do_simulado(simulado).chave,
                "aberto": aberto,
                "restante": provas.segundos_restantes(aberto) if aberto else 0,
                "respondidas": len(provas.marcadas(aberto)) if aberto else 0,
                "ultimo": feitos[0] if feitos else None,
                "feitos": feitos[:5],
                "tentativas": len(feitos),
            }
        )
    # a prova aberta vai na frente: o relogio dela esta correndo
    itens.sort(key=lambda i: i["aberto"] is None)
    return templates.TemplateResponse(
        request, "simulado_lista.html", {"plano": plano, "itens": itens}
    )


@router.get("/{chave}", response_class=HTMLResponse)
def largada(chave: str, request: Request, db: Session = Depends(get_db)):
    """A tela antes do relogio: o que vem pela frente e um botao so."""
    simulado = _simulado(chave)
    plano = plano_ativo(db)
    aberto = provas.em_aberto(db, simulado)
    if aberto and provas.conferir_relogio(db, aberto, plano):
        db.commit()
        aberto = None
    feitos = provas.entregues(db, simulado)
    return templates.TemplateResponse(
        request,
        "simulado_largada.html",
        {
            "plano": plano,
            "simulado": simulado,
            "tema": temas.do_simulado(simulado),
            "aberto": aberto,
            "restante": provas.segundos_restantes(aberto) if aberto else 0,
            "respondidas": len(provas.marcadas(aberto)) if aberto else 0,
            "feitos": feitos[:5],
            "tentativas": len(feitos),
        },
    )


@router.post("/{chave}/iniciar")
def iniciar(chave: str, db: Session = Depends(get_db)):
    simulado = _simulado(chave)
    plano = plano_ativo(db)
    # tentativa aberta e retomada, e nao empilhada: uma prova de cada vez
    feito = provas.em_aberto(db, simulado)
    if feito and provas.conferir_relogio(db, feito, plano):
        feito = None
    if feito is None:
        feito = provas.iniciar(db, simulado)
    db.commit()
    return _destino(feito)


# ------------------------------------------------------------------- prova
@router.get("/prova/{feito_id}", response_class=HTMLResponse)
def ver_prova(
    feito_id: int,
    request: Request,
    q: int = 0,
    ver: str = "todas",
    confirma: int = 0,
    db: Session = Depends(get_db),
):
    feito = _feito(db, feito_id)
    simulado = provas.por_chave(feito.simulado_chave)
    plano = plano_ativo(db)
    no_caderno = request.query_params.get("caderno")
    if provas.conferir_relogio(db, feito, plano):
        db.commit()

    if feito.entregue_em:
        ver = ver if ver in VER else "todas"
        linhas = []
        for r in feito.respostas:
            questao = simulado.questao(r.numero)
            if questao is None:  # questao retirada da prova depois da tentativa
                continue
            linhas.append(
                {
                    "resposta": r,
                    "questao": questao,
                    "certo": r.marcada == questao.gabarito,
                    "conteudo": acervo.por_chave(questao.conteudo_chave),
                    "alternativas": [
                        {
                            "letra": letra,
                            "texto": texto,
                            "comentario": questao.comentario_de(letra),
                            "pegadinha": acervo.PEGADINHAS.get(questao.pegadinha(letra), ""),
                            "certa": letra == questao.gabarito,
                            "marcada": letra == r.marcada,
                        }
                        for letra, texto in zip(questao.letras, questao.alternativas)
                    ],
                }
            )
        erradas = [l for l in linhas if not l["certo"] and l["resposta"].marcada]
        em_branco = [l for l in linhas if not l["resposta"].marcada]
        mostradas = {"todas": linhas, "erradas": erradas, "branco": em_branco}[ver]
        return templates.TemplateResponse(
            request,
            "simulado_resultado.html",
            {
                "plano": plano,
                "feito": feito,
                "simulado": simulado,
                "tema": temas.do_simulado(simulado),
                "nota": provas.corrigir(simulado, provas.marcadas(feito)),
                "linhas": mostradas,
                "ver": ver,
                "quantas": {
                    "todas": len(linhas),
                    "erradas": len(erradas),
                    "branco": len(em_branco),
                },
                "no_caderno": no_caderno,
            },
        )

    respostas = feito.respostas
    total = len(respostas)
    em_branco = [r.numero for r in respostas if not r.marcada]
    para_revisar = [r.numero for r in respostas if r.revisar]
    contexto = {
        "plano": plano,
        "feito": feito,
        "simulado": simulado,
        "tema": temas.do_simulado(simulado),
        "respostas": respostas,
        "total": total,
        "em_branco": em_branco,
        "para_revisar": para_revisar,
        "restante": provas.segundos_restantes(feito),
    }
    if feito.pausado:
        # em pausa a questao nem vai para o navegador
        return templates.TemplateResponse(request, "simulado_prova.html", contexto)

    if confirma:  # ultima conferida antes de entregar: o mapa inteiro
        return templates.TemplateResponse(
            request, "simulado_prova.html", {**contexto, "conferindo": True, "voltar_para": q}
        )

    # sem ?q, abre na primeira em branco; com tudo respondido, fica na ultima
    numero = q if 1 <= q <= total else (em_branco[0] if em_branco else total)
    atual = next(r for r in respostas if r.numero == numero)
    questao = simulado.questao(numero)
    if questao is None:
        raise HTTPException(404, "Questão retirada da prova; descarte a tentativa e comece outra")
    return templates.TemplateResponse(
        request,
        "simulado_prova.html",
        {
            **contexto,
            "atual": atual,
            "questao": questao,
            "alternativas": [
                {"letra": letra, "texto": texto, "marcada": letra == atual.marcada}
                for letra, texto in zip(questao.letras, questao.alternativas)
            ],
        },
    )


@router.post("/prova/{feito_id}/responder")
def responder(
    feito_id: int,
    numero: int = Form(...),
    letra: str = Form(""),
    fica: int = Form(0),
    db: Session = Depends(get_db),
):
    """`fica=1` volta para a mesma questao: da para ver o que marcou e trocar
    antes de seguir. Sem ele, vai para a seguinte."""
    feito = _feito(db, feito_id)
    if provas.conferir_relogio(db, feito, plano_ativo(db)):
        db.commit()
        return _destino(feito)
    try:
        provas.marcar(db, feito, numero, letra)
    except provas.ProvaFechada:
        return _destino(feito)  # entregue ou pausada: a tela diz qual
    except ValueError as erro:
        raise HTTPException(422, str(erro)) from erro
    db.commit()
    # prova tem ordem: segue para a questao seguinte; na ultima, fica nela
    return _destino(feito, q=numero if fica else min(numero + 1, len(feito.respostas)))


@router.post("/prova/{feito_id}/revisar")
def revisar(
    feito_id: int,
    numero: int = Form(...),
    letra: str = Form(""),
    db: Session = Depends(get_db),
):
    """Liga ou desliga o "voltar nesta depois". Se uma alternativa veio
    marcada no formulario, ela e gravada junto, para nao se perder."""
    feito = _feito(db, feito_id)
    if provas.conferir_relogio(db, feito, plano_ativo(db)):
        db.commit()
        return _destino(feito)
    try:
        if letra:
            provas.marcar(db, feito, numero, letra)
        provas.marcar_revisar(db, feito, numero)
    except provas.ProvaFechada:
        return _destino(feito)
    except ValueError as erro:
        raise HTTPException(422, str(erro)) from erro
    db.commit()
    return _destino(feito, q=numero)


@router.post("/prova/{feito_id}/pausar")
def pausar(feito_id: int, db: Session = Depends(get_db)):
    feito = _feito(db, feito_id)
    if not provas.conferir_relogio(db, feito, plano_ativo(db)):
        provas.pausar(db, feito)
    db.commit()
    return _destino(feito)


@router.post("/prova/{feito_id}/retomar")
def retomar(feito_id: int, q: int = Form(0), db: Session = Depends(get_db)):
    feito = _feito(db, feito_id)
    provas.retomar(db, feito)
    db.commit()
    return _destino(feito, q=q)


@router.post("/prova/{feito_id}/entregar")
def entregar(feito_id: int, motivo: str = Form(""), db: Session = Depends(get_db)):
    feito = _feito(db, feito_id)
    if feito.entregue_em:
        return _destino(feito)
    automatica = False
    if motivo == "tempo":
        # aviso do relogio do navegador: so vale se o do servidor concorda
        if feito.pausado or provas.segundos_restantes(feito) > FOLGA_DO_RELOGIO:
            return _destino(feito)
        automatica = True
    no_caderno = provas.entregar(db, feito, plano_ativo(db), automatica=automatica)
    db.commit()
    return _destino(feito, caderno=no_caderno)


@router.post("/prova/{feito_id}/descartar")
def descartar(feito_id: int, db: Session = Depends(get_db)):
    feito = _feito(db, feito_id)
    if feito.entregue_em:
        return _destino(feito)
    provas.descartar(db, feito)
    db.commit()
    return RedirectResponse("/simulado", status_code=303)
