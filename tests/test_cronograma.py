"""Cronograma do concurso e a regra de urgencia.

O que importa testar nao e a data em si — e a regra que decide a cor. Errar
a cor e pior que nao ter a tela: um prazo pintado de cinza e um prazo perdido.
"""
from __future__ import annotations

from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import Edital, EventoCronograma
from app.services import cronograma as motor

HOJE = date(2026, 9, 15)


def _evento(**kw):
    base = dict(item=1, titulo="Teste", inicio=HOJE, fim=None, acao=False)
    base.update(kw)
    return EventoCronograma(**base)


def test_prazo_aberto_que_fecha_logo_fica_critico():
    e = _evento(titulo="Inscricao", inicio=date(2026, 9, 4), fim=date(2026, 9, 21), acao=True)
    l = motor.linha(e, HOJE)
    assert l.situacao == "aberto"
    assert l.dias == 6
    assert l.nivel == "critico"
    assert "fecha em 6 dias" in l.frase


def test_divulgacao_nunca_alarma_por_mais_perto_que_esteja():
    """Nao ha prazo a perder numa divulgacao de resultado — chegar um dia
    depois nao custa nada. Pintar de vermelho gastaria a atencao a toa."""
    e = _evento(titulo="Resultado preliminar", inicio=date(2026, 9, 16), acao=False)
    l = motor.linha(e, HOJE)
    assert l.dias == 1
    assert l.nivel == "aguardando"
    assert l.frase == "amanha"


def test_acao_futura_proxima_fica_critica_e_distante_nao():
    perto = motor.linha(_evento(inicio=date(2026, 9, 20), acao=True), HOJE)
    medio = motor.linha(_evento(inicio=date(2026, 10, 1), acao=True), HOJE)
    longe = motor.linha(_evento(inicio=date(2026, 11, 29), acao=True), HOJE)
    assert perto.nivel == "critico"
    assert medio.nivel == "atencao"
    assert longe.nivel == "aguardando"


def test_ultimo_dia_da_janela_avisa_em_maiuscula():
    e = _evento(inicio=date(2026, 9, 1), fim=HOJE, acao=True)
    assert motor.linha(e, HOJE).frase == "ULTIMO DIA"


def test_encerrado_quando_a_janela_ja_fechou():
    e = _evento(inicio=date(2026, 9, 1), fim=date(2026, 9, 10), acao=True)
    l = motor.linha(e, HOJE)
    assert l.situacao == "encerrado"
    assert l.nivel == "encerrado"


def test_urgentes_saem_do_mais_apertado_para_o_menos():
    ed = Edital(nome="x")
    ed.cronograma = [
        _evento(item=1, titulo="Documentos", inicio=date(2026, 9, 4), fim=date(2026, 9, 25), acao=True),
        _evento(item=2, titulo="Inscricao", inicio=date(2026, 9, 4), fim=date(2026, 9, 21), acao=True),
        _evento(item=3, titulo="Divulgacao", inicio=date(2026, 9, 18), acao=False),
    ]
    a = motor.agenda(ed, HOJE)
    assert [x.evento.titulo for x in a["urgentes"]] == ["Inscricao", "Documentos"]
    # a divulgacao nao entra em urgentes nem sendo mais proxima que os 25/09
    assert all(x.evento.acao for x in a["urgentes"])
    assert a["acoes_restantes"] == 2


@pytest.fixture(scope="module")
def cliente():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with TestClient(app) as c:
        with SessionLocal() as db:
            ed = db.query(Edital).filter(Edital.nome.like("%Jaguaribe%")).first()
            edital_id = (ed or db.query(Edital).first()).id
        c.post(
            "/planos",
            data={
                "edital_id": edital_id,
                "nome": "Plano Cronograma",
                "data_inicio": date.today().isoformat(),
                "minutos_seg": 120, "minutos_ter": 120, "minutos_qua": 120,
                "minutos_qui": 120, "minutos_sex": 120, "minutos_sab": 120,
                "minutos_dom": 0,
            },
            follow_redirects=False,
        )
        yield c


def test_seed_carrega_os_30_itens_do_edital(cliente):
    with SessionLocal() as db:
        ed = db.query(Edital).filter(Edital.nome.like("%Jaguaribe%")).first()
        assert len(ed.cronograma) == 30
        itens = sorted(e.item for e in ed.cronograma)
        assert itens == list(range(1, 31))
        # a prova e a inscricao tem que estar marcadas como acao do candidato
        prova = next(e for e in ed.cronograma if "PROVA OBJETIVA" in e.titulo)
        assert prova.acao and prova.inicio == date(2026, 11, 29)
        insc = next(e for e in ed.cronograma if "INSCRICAO" in e.titulo.upper())
        assert insc.acao and insc.fim == date(2026, 9, 21)


def test_pagina_cronograma_responde(cliente):
    r = cliente.get("/cronograma")
    assert r.status_code == 200
    assert "Cronograma do concurso" in r.text
    # o aviso de que as datas podem mudar nao pode sumir
    assert "provaveis" in r.text or "prováveis" in r.text
