"""Testes da projecao de apostas.

O ponto sensivel nao e a formula — e a honestidade dela: assunto sem medicao
nao pode virar aposta, e frequencia tem que pesar mais que percentual.
"""
from __future__ import annotations

from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import Assunto, Disciplina, Edital
from app.services import apostas as motor


@pytest.fixture(scope="module")
def cliente_com_plano():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with TestClient(app) as c:
        with SessionLocal() as db:
            # o lifespan importa os seeds; pega o de Jaguaribe, que tem
            # incidencia preenchida — sem ela a tela nao teria o que projetar
            ed = db.query(Edital).filter(Edital.nome.like("%Jaguaribe%")).first()
            edital_id = (ed or db.query(Edital).first()).id
        c.post(
            "/planos",
            data={
                "edital_id": edital_id,
                "nome": "Plano Apostas",
                "data_inicio": date.today().isoformat(),
                "minutos_seg": 120, "minutos_ter": 120, "minutos_qua": 120,
                "minutos_qui": 120, "minutos_sex": 120, "minutos_sab": 120,
                "minutos_dom": 0,
            },
            follow_redirects=False,
        )
        yield c


def _edital():
    ed = Edital(nome="teste", total_questoes=40, total_pontos=100, nota_minima=50)
    disc = Disciplina(edital=ed, nome="Transito", peso=3, questoes=12, pontos=30.0)
    ed.disciplinas = [disc]
    disc.assuntos = [
        Assunto(disciplina=disc, nome="Normas de circulacao", incidencia=20, provas="4/4"),
        Assunto(disciplina=disc, nome="Sinalizacao", incidencia=6, provas="2/4", tendencia="alta"),
        Assunto(disciplina=disc, nome="Resolucoes", incidencia=10, provas="1/4", tendencia="baixa"),
        Assunto(disciplina=disc, nome="Engenharia", incidencia=0, provas="0/4"),
        Assunto(disciplina=disc, nome="Sem medicao", incidencia=0, provas=""),
    ]
    return ed, disc


def test_questoes_previstas_regra_de_tres():
    ed, disc = _edital()
    normas = disc.assuntos[0]
    # 20% de 12 questoes = 2,4
    assert round(normas.questoes_previstas, 2) == 2.4
    # 12 questoes valem 30 pontos, entao 2,5 por questao
    assert round(normas.pontos_previstos, 2) == 6.0


def test_assunto_sem_medicao_nao_vira_aposta_cheia():
    ed, _ = _edital()
    cheias = [a for a in motor.apostas_do_edital(ed) if a.questoes >= motor.CORTE_APOSTA]
    nomes = {a.assunto.nome for a in cheias}
    assert "Sem medicao" not in nomes
    assert "Engenharia" not in nomes


def test_frequencia_pesa_mais_que_percentual():
    """Sinalizacao tem 6% e Resolucoes 10%, mas Sinalizacao esta em alta e
    aparece no dobro das provas — tem que sair com confianca maior."""
    ed, _ = _edital()
    por_nome = {a.assunto.nome: a for a in motor.apostas_do_edital(ed)}
    assert por_nome["Sinalizacao"].confianca == "alta"
    assert por_nome["Resolucoes"].confianca == "media"
    assert por_nome["Normas de circulacao"].confianca == "alta"


def test_tendencia_aparece_no_motivo():
    ed, _ = _edital()
    por_nome = {a.assunto.nome: a for a in motor.apostas_do_edital(ed)}
    assert "subindo" in por_nome["Sinalizacao"].motivo
    assert "queda" in por_nome["Resolucoes"].motivo
    assert "nao apareceu" in por_nome["Engenharia"].motivo


def test_ordenacao_da_maior_para_a_menor():
    ed, _ = _edital()
    q = [a.questoes for a in motor.apostas_do_edital(ed)]
    assert q == sorted(q, reverse=True)


def test_cartao_nao_promete_o_que_nao_mede():
    ed, _ = _edital()
    c = motor.cartao(ed)
    assert c["total_questoes"] == 40
    # a cobertura nunca pode passar de 100% da prova
    assert 0 <= c["cobertura"] <= 1
    assert c["questoes_cobertas"] <= c["total_questoes"]


def test_pagina_apostas_responde(cliente_com_plano):
    r = cliente_com_plano.get("/apostas")
    assert r.status_code == 200
    assert "aposta" in r.text.lower()
    # o aviso de que isto e previsao nao pode sumir da tela
    assert "nao gabarito" in r.text.lower() or "não gabarito" in r.text.lower()
