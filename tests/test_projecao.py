"""Projecao de nota: so projeta com amostra que sustente a conta.

O comportamento antigo (pontos x taxa, sem piso) projetava 20 pontos para quem
acertou 1 de 1 questao — confianca falsa justamente onde mais pesa.
"""
from __future__ import annotations

from app.services.stats import MINIMO_QUESTOES, projecao_disciplina


def test_sem_questoes_nao_projeta_nada():
    r = projecao_disciplina(pontos=20, acertos=0, questoes=0)
    assert r["pontos"] == 0.0
    assert r["confiavel"] is False
    assert r["taxa"] is None


def test_uma_questao_certa_nao_vale_a_disciplina_inteira():
    """O bug que motivou a mudanca."""
    r = projecao_disciplina(pontos=20, acertos=1, questoes=1)

    assert r["taxa"] == 1.0  # a taxa existe e continua sendo mostrada
    assert r["pontos"] == 0.0  # mas nao vira projecao
    assert r["confiavel"] is False
    assert r["faltam"] == MINIMO_QUESTOES - 1


def test_amostra_suficiente_projeta_proporcional():
    r = projecao_disciplina(pontos=20, acertos=15, questoes=MINIMO_QUESTOES)

    assert r["confiavel"] is True
    assert r["pontos"] == round(20 * (15 / MINIMO_QUESTOES), 1)
    assert r["faltam"] == 0


def test_margem_encolhe_conforme_a_amostra_cresce():
    poucas = projecao_disciplina(20, 15, 20)
    muitas = projecao_disciplina(20, 150, 200)

    assert poucas["pontos"] == muitas["pontos"]  # mesma taxa
    assert muitas["margem"] < poucas["margem"]  # mais questoes, menos incerteza


def test_desempenho_perfeito_nao_tem_margem():
    r = projecao_disciplina(20, 40, 40)
    assert r["pontos"] == 20.0
    assert r["margem"] == 0.0


def test_resumo_conta_disciplinas_sem_base(db, plano):
    from app.models import Meta, Sessao, StatusMeta
    from app.services import stats
    from app.services.planner import gerar_plano

    metas, _ = gerar_plano(plano)
    for m in metas:
        m.plano_id = plano.id
        db.add(m)
    db.commit()

    # uma unica questao respondida: nao pode virar projecao
    meta = db.query(Meta).filter(Meta.plano_id == plano.id).first()
    meta.status = StatusMeta.CONCLUIDA
    db.add(Sessao(meta_id=meta.id, minutos=60, acertos=1, total_questoes=1))
    db.commit()

    resumo = stats.resumo(db, plano)
    assert resumo["taxa_geral"] == 1.0
    assert resumo["projecao_pontos"] == 0.0
    assert resumo["disciplinas_sem_base"] >= 1
    assert resumo["pontos_sem_base"] > 0
