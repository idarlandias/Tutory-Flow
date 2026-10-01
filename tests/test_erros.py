"""Caderno de erros.

O risco desta tela não é mostrar número errado — é mostrar o número certo e
inútil. Os testes travam as três decisões que fazem ela servir para alguma
coisa: ordenar por ponto em jogo (e não por quantidade), devolver o erro para
a fila de revisão, e separar motivo de contagem.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

import pytest

from app.models import Assunto, Disciplina, Edital, Erro, MotivoErro, Plano
from app.services import erros as motor


@pytest.fixture()
def cenario(db):
    """Dois assuntos: um que vale muito ponto e um que quase não cai."""
    ed = Edital(nome="Teste", data_prova=date(2027, 3, 13), total_questoes=40,
                total_pontos=100, nota_minima=50)
    grande = Disciplina(edital=ed, nome="Grande", peso=3, questoes=10, pontos=25.0, ordem=0)
    pequena = Disciplina(edital=ed, nome="Pequena", peso=1, questoes=2, pontos=5.0, ordem=1)
    caro = Assunto(disciplina=grande, nome="Caro", ordem=0, horas_teoria=2, incidencia=40)
    barato = Assunto(disciplina=pequena, nome="Barato", ordem=0, horas_teoria=2, incidencia=10)
    db.add_all([ed, grande, pequena, caro, barato])
    db.commit()
    plano = Plano(edital_id=ed.id, nome="P", data_inicio=date(2026, 10, 1))
    db.add(plano)
    db.commit()
    return db, plano, caro, barato


def _erro(db, plano, assunto, dias_atras=0, motivo=MotivoErro.NAO_SABIA, revisado=None):
    e = Erro(
        plano_id=plano.id,
        assunto_id=assunto.id,
        motivo=motivo,
        questao="q",
        data=date.today() - timedelta(days=dias_atras),
        revisado_em=revisado,
    )
    db.add(e)
    db.commit()
    return e


def test_ranking_ordena_por_ponto_em_jogo_e_nao_por_quantidade(cenario):
    """Oito erros num assunto que não cai valem menos que dois que caem.

    É o mesmo erro de peso que a análise das provas já cometeu uma vez: contar
    ocorrência em vez de ponto manda o estudo para o lugar errado.
    """
    db, plano, caro, barato = cenario
    for _ in range(8):
        _erro(db, plano, barato)
    for _ in range(2):
        _erro(db, plano, caro)

    ranking = motor.panorama(db, plano)["ranking"]
    assert [a.assunto.nome for a in ranking] == ["Caro", "Barato"]
    # e a contagem crua diria o contrario
    assert ranking[0].total < ranking[1].total


def test_erro_volta_para_a_fila_depois_do_prazo(cenario):
    db, plano, caro, _ = cenario
    novo = _erro(db, plano, caro, dias_atras=0)
    velho = _erro(db, plano, caro, dias_atras=motor.DIAS_PARA_REVER + 1)

    a_rever = motor.panorama(db, plano)["a_rever"]
    ids = [e.id for e in a_rever]
    assert velho.id in ids
    assert novo.id not in ids, "erro de hoje nao precisa de revisao ainda"


def test_revisar_tira_da_fila_e_o_prazo_recomeca(cenario):
    db, plano, caro, _ = cenario
    e = _erro(db, plano, caro, dias_atras=10)
    assert motor.panorama(db, plano)["a_rever"]

    motor.marcar_revisado(db, e)
    assert motor.panorama(db, plano)["a_rever"] == []
    assert motor.proxima_revisao(e) == date.today() + timedelta(days=motor.DIAS_PARA_REVER)


def test_a_fila_comeca_pelo_mais_antigo(cenario):
    """Quem ficou mais tempo parado é quem mais escapou."""
    db, plano, caro, _ = cenario
    recente = _erro(db, plano, caro, dias_atras=4)
    antigo = _erro(db, plano, caro, dias_atras=40)

    a_rever = motor.panorama(db, plano)["a_rever"]
    assert [e.id for e in a_rever] == [antigo.id, recente.id]


def test_resumo_por_motivo_traz_o_conserto(cenario):
    """Motivo sem conserto é diagnóstico sem receita."""
    db, plano, caro, _ = cenario
    for _ in range(3):
        _erro(db, plano, caro, motivo=MotivoErro.DESATENCAO)
    _erro(db, plano, caro, motivo=MotivoErro.NAO_SABIA)

    por_motivo = motor.panorama(db, plano)["por_motivo"]
    assert por_motivo[0]["motivo"] == MotivoErro.DESATENCAO
    assert por_motivo[0]["quantos"] == 3
    assert round(por_motivo[0]["fatia"], 2) == 0.75
    assert por_motivo[0]["conserto"], "todo motivo precisa dizer o que fazer"
    # motivo sem erro nenhum nao aparece, para nao poluir com zeros
    assert all(m["quantos"] for m in por_motivo)


def test_caderno_vazio_nao_estoura(cenario):
    db, plano, _, _ = cenario
    p = motor.panorama(db, plano)
    assert p["total"] == 0 and p["a_rever"] == [] and p["ranking"] == []
    assert p["desde"] is None


def test_nunca_revisados_conta_so_quem_nunca_voltou(cenario):
    db, plano, caro, _ = cenario
    _erro(db, plano, caro)
    _erro(db, plano, caro, revisado=datetime.now())
    assert motor.panorama(db, plano)["nunca_revisados"] == 1
