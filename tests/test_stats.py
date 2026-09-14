"""KPIs do painel: sequencia, carga da semana, proximos dias e pontos em risco."""
from __future__ import annotations

from datetime import date, datetime, timedelta

from app.models import Meta, Sessao, StatusMeta, TipoMeta
from app.services import stats
from app.services.planner import gerar_plano

HOJE = date(2026, 1, 12)  # segunda


def _materializa(db, plano):
    metas, _ = gerar_plano(plano)
    for meta in metas:
        meta.plano_id = plano.id
        db.add(meta)
    db.commit()
    return metas


def _conclui(db, plano, quando: date, minutos: int = 60):
    """Marca uma meta como concluida com sessao registrada em `quando`."""
    meta = (
        db.query(Meta)
        .filter(Meta.plano_id == plano.id, Meta.status == StatusMeta.PENDENTE)
        .first()
    )
    meta.status = StatusMeta.CONCLUIDA
    db.add(
        Sessao(
            meta_id=meta.id,
            minutos=minutos,
            registrada_em=datetime.combine(quando, datetime.min.time()),
        )
    )
    db.commit()
    return meta


def test_sequencia_conta_dias_seguidos(db, plano):
    _materializa(db, plano)
    hoje = date.today()

    for delta in (0, 1, 2):
        _conclui(db, plano, hoje - timedelta(days=delta))

    assert stats.sequencia(db, plano, hoje) == 3


def test_sequencia_quebra_com_dia_vazio(db, plano):
    _materializa(db, plano)
    hoje = date.today()

    _conclui(db, plano, hoje)
    _conclui(db, plano, hoje - timedelta(days=2))  # pulou ontem

    assert stats.sequencia(db, plano, hoje) == 1


def test_sequencia_nao_quebra_se_hoje_ainda_nao_estudou(db, plano):
    """O dia ainda nao acabou: ter estudado ontem mantem a sequencia viva."""
    _materializa(db, plano)
    hoje = date.today()

    _conclui(db, plano, hoje - timedelta(days=1))
    _conclui(db, plano, hoje - timedelta(days=2))

    assert stats.sequencia(db, plano, hoje) == 2


def test_sequencia_zero_sem_nenhuma_sessao(db, plano):
    _materializa(db, plano)
    assert stats.sequencia(db, plano) == 0


def test_minutos_da_semana_ignora_o_que_e_antigo(db, plano):
    _materializa(db, plano)
    hoje = date.today()

    _conclui(db, plano, hoje, minutos=50)
    _conclui(db, plano, hoje - timedelta(days=3), minutos=30)
    _conclui(db, plano, hoje - timedelta(days=20), minutos=90)  # fora da janela

    assert stats.minutos_ultimos_dias(db, plano, 7) == 80


def test_proximos_dias_lista_a_carga_futura(db, plano):
    # o plano da fixture comeca numa data fixa no passado; para olhar o futuro
    # ele precisa comecar hoje
    plano.data_inicio = date.today()
    db.commit()
    _materializa(db, plano)

    proximos = stats.proximos_dias(db, plano, quantos=3)

    assert proximos
    assert len(proximos) <= 3
    assert all(p["dia"] > date.today() for p in proximos)
    assert all(p["minutos"] > 0 and p["metas"] > 0 for p in proximos)
    # ordenados do mais proximo para o mais distante
    assert [p["dia"] for p in proximos] == sorted(p["dia"] for p in proximos)


def test_pontos_em_risco_prioriza_o_que_a_prova_paga(db, plano):
    """Disciplina de 40 pontos zerada vem antes de uma de 10, nao pela taxa."""
    _materializa(db, plano)

    risco = stats.pontos_em_risco(db, plano)

    assert risco
    assert risco[0]["nome"] == "Pesada"  # peso 2, 40 pontos
    assert risco[0]["risco"] >= risco[-1]["risco"]


def test_cobertura_geral_pondera_pelos_pontos(db, plano):
    _materializa(db, plano)
    resumo = stats.resumo(db, plano)

    assert resumo["cobertura_geral"] == 0.0

    # conclui a teoria de um assunto da disciplina pesada
    meta = (
        db.query(Meta)
        .filter(Meta.plano_id == plano.id, Meta.tipo == TipoMeta.TEORIA)
        .first()
    )
    meta.status = StatusMeta.CONCLUIDA
    db.commit()

    assert stats.resumo(db, plano)["cobertura_geral"] > 0
