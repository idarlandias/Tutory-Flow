from datetime import date, timedelta

from app.models import Meta, Sessao, StatusMeta, TipoMeta
from app.services.revisao import (
    INTERVALOS_FORTE,
    INTERVALOS_FRACO,
    INTERVALOS_PADRAO,
    agendar_revisoes,
    intervalos_por_desempenho,
)

HOJE = date(2026, 1, 5)


def _meta_concluida(db, plano, acertos=None, total=None, minutos=60):
    assunto = plano.edital.disciplinas[0].assuntos[0]
    meta = Meta(
        plano_id=plano.id,
        plano=plano,
        assunto_id=assunto.id,
        tipo=TipoMeta.EXERCICIO,
        status=StatusMeta.CONCLUIDA,
        data=HOJE,
        minutos=minutos,
    )
    db.add(meta)
    db.flush()
    if total:
        db.add(Sessao(meta_id=meta.id, minutos=minutos, acertos=acertos, total_questoes=total))
    db.flush()
    db.refresh(meta)
    return meta


def test_intervalo_encurta_quando_desempenho_e_ruim():
    assert intervalos_por_desempenho(0.4) == INTERVALOS_FRACO
    assert intervalos_por_desempenho(0.7) == INTERVALOS_PADRAO
    assert intervalos_por_desempenho(0.9) == INTERVALOS_FORTE
    assert intervalos_por_desempenho(None) == INTERVALOS_PADRAO


def test_conclusao_gera_tres_revisoes(db, plano):
    meta = _meta_concluida(db, plano, acertos=7, total=10)
    revisoes = agendar_revisoes(db, meta, hoje=HOJE)

    assert len(revisoes) == 3
    assert all(r.tipo == TipoMeta.REVISAO for r in revisoes)
    assert [r.ciclo for r in revisoes] == [1, 2, 3]
    assert all(r.origem_id == meta.id for r in revisoes)


def test_revisao_de_desempenho_ruim_vem_antes(db, plano):
    ruim = agendar_revisoes(db, _meta_concluida(db, plano, 3, 10), hoje=HOJE)
    bom = agendar_revisoes(db, _meta_concluida(db, plano, 9, 10), hoje=HOJE)

    assert ruim[0].data <= bom[0].data
    assert ruim[-1].data < bom[-1].data


def test_nao_duplica_revisoes(db, plano):
    meta = _meta_concluida(db, plano, 7, 10)
    agendar_revisoes(db, meta, hoje=HOJE)
    db.commit()
    assert agendar_revisoes(db, meta, hoje=HOJE) == []


def test_revisao_nao_passa_da_data_da_prova(db, plano):
    plano.edital.data_prova = HOJE + timedelta(days=3)
    db.commit()

    revisoes = agendar_revisoes(db, _meta_concluida(db, plano, 7, 10), hoje=HOJE)
    assert revisoes
    assert all(r.data <= plano.edital.data_prova for r in revisoes)


def test_lei_seca_nao_gera_revisao(db, plano):
    meta = Meta(
        plano_id=plano.id,
        plano=plano,
        titulo="Lei seca: Lei X",
        tipo=TipoMeta.LEI_SECA,
        status=StatusMeta.CONCLUIDA,
        data=HOJE,
        minutos=15,
    )
    db.add(meta)
    db.flush()
    assert agendar_revisoes(db, meta, hoje=HOJE) == []
