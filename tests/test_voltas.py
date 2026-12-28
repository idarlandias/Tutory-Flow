"""As voltas: quando cada pergunta volta, e em que ordem."""
from __future__ import annotations

from datetime import date, datetime, timedelta

import pytest

from app.models import RespostaMetodo, Volta
from app.services import conteudo as acervo
from app.services import licoes, voltas
from app.services.voltas import CERTEZA, CHUTE, DUVIDA

HOJE = date(2026, 12, 28)
PROVA = date(2027, 3, 13)
QUESTAO = "q:" + acervo.por_chave("ctb-normas-de-circulacao").questoes[0].chave


@pytest.fixture(autouse=True)
def prova(monkeypatch):
    monkeypatch.setattr(voltas, "data_da_prova", lambda db, hoje=None: PROVA)


def _responde(db, certa, certeza, dia=HOJE, chave=QUESTAO, momento="volta", **k):
    v = voltas.registrar(db, chave, certa, certeza, momento, hoje=dia, **k)
    db.commit()
    return v


def test_erro_volta_amanha_e_o_dito_com_certeza_passa_na_frente(db):
    v = _responde(db, False, DUVIDA)
    assert v.proxima == HOJE + timedelta(days=1) and not v.alerta
    outra = "q:" + acervo.por_chave("ctb-normas-de-circulacao").questoes[1].chave
    assert _responde(db, False, CERTEZA, chave=outra).alerta
    assert [x.chave for x in voltas.vencidas(db, HOJE + timedelta(days=1))] == [outra, QUESTAO]
    assert voltas.vencidas(db, HOJE) == []


@pytest.mark.parametrize("certeza", [CHUTE, DUVIDA])
def test_acerto_sem_certeza_volta_em_dois_dias_e_nao_sobe(db, certeza):
    v = _responde(db, True, certeza)
    assert v.etapa == 0 and v.proxima == HOJE + timedelta(days=2)


def test_acerto_com_certeza_de_primeira_nao_ocupa_o_estudo(db):
    assert _responde(db, True, CERTEZA) is None
    assert db.query(Volta).count() == 0 and db.query(RespostaMetodo).count() == 1
    # a ideia da licao e a excecao: aprendida hoje, precisa voltar
    assert _responde(db, True, CERTEZA, chave="l:quem-passa-primeiro/direita", sempre=True).etapa == 1


def test_tres_acertos_em_dias_diferentes_e_a_revisao_final(db):
    v = _responde(db, False, DUVIDA)
    dia, intervalos = HOJE, []
    for _ in range(2):
        dia = v.proxima
        v = _responde(db, True, CERTEZA, dia)
        intervalos.append((v.proxima - dia).days)
    assert intervalos[0] == 3 and 7 <= intervalos[1] <= 14
    v = _responde(db, True, CERTEZA, v.proxima)
    assert v.etapa == 3 and v.proxima == PROVA - timedelta(days=4), "o que ja foi errado volta uma vez perto da prova"


def test_acertar_duas_vezes_no_mesmo_dia_nao_sobe_duas_etapas(db):
    v = _responde(db, True, CERTEZA, sempre=True)
    assert _responde(db, True, CERTEZA, sempre=True).etapa == v.etapa == 1


def test_perto_da_prova_nada_volta_depois_dela():
    for faltam in range(1, 80):
        for etapa in (1, 2):
            assert 1 <= voltas.intervalo(etapa, faltam) <= max(1, min(14, faltam - 1))


def test_primeira_resposta_vale_ao_voltar_no_navegador(db):
    chave = "l:quem-passa-primeiro/direita"
    v = _responde(db, False, CERTEZA, date.today(), chave, "lembre", sempre=True)
    voltas.registrar(db, chave, True, CERTEZA, "lembre", sempre=True)
    assert v.etapa == 0 and db.query(RespostaMetodo).count() == 1


def test_a_ideia_volta_com_outra_pergunta(db):
    x = licoes.por_chave("quem-passa-primeiro")
    v = Volta(chave="l:quem-passa-primeiro/direita", etapa=0, vistas=1, erros=0, alerta=False, ultima_em=datetime.now())
    vistas = set()
    for v.vistas in range(1, 4):
        vistas.add(voltas.item(v).enunciado)
    assert vistas == {p.enunciado for p in x.ideia("direita").perguntas}


def test_volta_de_questao_que_saiu_do_acervo_nao_trava_a_fila(db):
    db.add(Volta(chave="q:nao-existe/q1", proxima=HOJE, etapa=0, vistas=1, erros=1, alerta=False))
    db.add(Volta(chave="m:quem-passa-primeiro", proxima=HOJE, etapa=1, vistas=1, erros=0, alerta=False))
    db.commit()
    assert [v.chave for v in voltas.vencidas(db, HOJE)] == ["m:quem-passa-primeiro"]


def test_certezas_mostram_quanto_se_acerta_em_cada_grau(db):
    for certa, c in ((True, CERTEZA), (True, CERTEZA), (False, CERTEZA), (False, CHUTE)):
        db.add(RespostaMetodo(chave=QUESTAO, momento="quiz", certa=certa, certeza=c))
    db.add(RespostaMetodo(chave=QUESTAO, momento="tente", certa=False))
    db.commit()
    linhas = {x["nivel"]: (x["acertos"], x["total"]) for x in voltas.certezas(db)}
    assert linhas == {CERTEZA: (2, 3), DUVIDA: (0, 0), CHUTE: (0, 1)}
