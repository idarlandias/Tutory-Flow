from datetime import date, timedelta

from app.models import Meta, StatusMeta, TipoMeta
from app.services.planner import gerar_plano
from app.services.scheduler import replanejar

HOJE = date(2026, 1, 12)  # segunda, uma semana apos o inicio do plano


def _materializar(db, plano):
    metas, _ = gerar_plano(plano)
    for meta in metas:
        meta.plano_id = plano.id
        db.add(meta)
    db.commit()
    return metas


def test_replanejamento_zera_o_atraso(db, plano):
    _materializar(db, plano)

    antes = [m for m in plano.metas if m.data < HOJE and m.status == StatusMeta.PENDENTE]
    assert antes, "cenario precisa ter metas atrasadas"

    resultado = replanejar(db, plano, hoje=HOJE)
    db.commit()

    pendentes = [m for m in plano.metas if m.status == StatusMeta.PENDENTE]
    assert all(m.data >= HOJE for m in pendentes)
    assert resultado.atrasadas == len([m for m in antes if m.tipo != TipoMeta.LEI_SECA])


def test_replanejamento_respeita_capacidade(db, plano):
    _materializar(db, plano)
    replanejar(db, plano, hoje=HOJE)
    db.commit()

    por_dia: dict[date, int] = {}
    for meta in plano.metas:
        if meta.status == StatusMeta.PENDENTE:
            por_dia[meta.data] = por_dia.get(meta.data, 0) + meta.minutos

    capacidade = plano.capacidade
    for dia, minutos in por_dia.items():
        assert minutos <= capacidade[dia.weekday()], f"{dia} estourou"


def test_replanejamento_preserva_ordem_pedagogica(db, plano):
    _materializar(db, plano)

    antes = sorted(
        [m for m in plano.metas if m.status == StatusMeta.PENDENTE and m.tipo != TipoMeta.LEI_SECA],
        key=lambda m: (m.data, m.ordem, m.id),
    )
    sequencia_antes = [m.id for m in antes]

    replanejar(db, plano, hoje=HOJE)
    db.commit()

    depois = sorted(
        [m for m in plano.metas if m.status == StatusMeta.PENDENTE and m.tipo != TipoMeta.LEI_SECA],
        key=lambda m: (m.data, m.ordem, m.id),
    )
    assert [m.id for m in depois] == sequencia_antes


def test_replanejamento_nao_mexe_no_historico(db, plano):
    _materializar(db, plano)

    concluida = plano.metas[0]
    concluida.status = StatusMeta.CONCLUIDA
    data_original = concluida.data
    db.commit()

    replanejar(db, plano, hoje=HOJE)
    db.commit()

    assert concluida.data == data_original
    assert concluida.status == StatusMeta.CONCLUIDA


def test_sinaliza_metas_que_nao_cabem_ate_a_prova(db, plano):
    _materializar(db, plano)
    plano.edital.data_prova = HOJE + timedelta(days=1)
    db.commit()

    resultado = replanejar(db, plano, hoje=HOJE)
    assert resultado.nao_couberam > 0
