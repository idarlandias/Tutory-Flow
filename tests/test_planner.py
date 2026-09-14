from datetime import date, timedelta

from app.models import TipoMeta
from app.services.planner import blocos_do_assunto, fila_ponderada, gerar_plano


def test_assunto_vira_blocos_de_teoria_mais_exercicio(edital):
    assunto = edital.disciplinas[0].assuntos[0]  # 2h de teoria
    blocos = blocos_do_assunto(assunto)

    teoria = [b for b in blocos if b.tipo == TipoMeta.TEORIA]
    exercicio = [b for b in blocos if b.tipo == TipoMeta.EXERCICIO]

    assert sum(b.minutos for b in teoria) == 120
    assert all(b.minutos <= 60 for b in teoria)
    assert len(exercicio) == 1


def test_disciplina_com_peso_2_aparece_mais_cedo_e_mais_vezes(edital):
    fila = fila_ponderada(edital.disciplinas)
    nomes = [b.assunto.disciplina.nome for b in fila]

    # peso 2 x peso 1 com 2 assuntos vs 1: a pesada domina a primeira metade
    metade = nomes[: len(nomes) // 2]
    assert metade.count("Pesada") > metade.count("Leve")
    assert nomes[0] == "Pesada"


def test_plano_respeita_capacidade_diaria(db, plano):
    metas, sobra = gerar_plano(plano)

    assert metas
    assert not sobra  # edital pequeno cabe folgado ate a prova

    por_dia: dict[date, int] = {}
    for meta in metas:
        por_dia[meta.data] = por_dia.get(meta.data, 0) + meta.minutos

    capacidade = plano.capacidade
    for dia, minutos in por_dia.items():
        assert minutos <= capacidade[dia.weekday()], f"{dia} estourou a capacidade"


def test_plano_nao_agenda_em_dia_sem_tempo(db, plano):
    metas, _ = gerar_plano(plano)
    # domingo tem 0 minuto disponivel
    assert all(m.data.weekday() != 6 for m in metas)


def test_plano_comeca_na_data_de_inicio(db, plano):
    metas, _ = gerar_plano(plano)
    assert min(m.data for m in metas) == plano.data_inicio


def test_lei_seca_reserva_tempo_do_dia(db, plano):
    plano.incluir_lei_seca = True
    db.commit()

    metas, _ = gerar_plano(plano)
    lei_seca = [m for m in metas if m.tipo == TipoMeta.LEI_SECA]
    assert lei_seca

    por_dia: dict[date, int] = {}
    for meta in metas:
        por_dia[meta.data] = por_dia.get(meta.data, 0) + meta.minutos

    capacidade = plano.capacidade
    for dia, minutos in por_dia.items():
        assert minutos <= capacidade[dia.weekday()]


def test_edital_sem_data_de_prova_usa_horizonte_padrao(db, plano):
    """Consulpam ainda nao tem edital publicado — o plano nao pode sair vazio."""
    from app.services.planner import HORIZONTE_PADRAO_DIAS, horizonte

    plano.edital.data_prova = None
    db.commit()

    assert horizonte(plano) == plano.data_inicio + timedelta(days=HORIZONTE_PADRAO_DIAS)

    metas, sobra = gerar_plano(plano)
    assert metas
    assert not sobra


def test_data_de_prova_no_passado_nao_gera_plano_vazio(db, plano):
    """PPRN 2026 ja aconteceu: cair no horizonte padrao em vez de zerar o plano."""
    plano.edital.data_prova = plano.data_inicio - timedelta(days=30)
    db.commit()

    metas, _ = gerar_plano(plano)
    assert metas


def test_blocos_que_nao_cabem_ate_a_prova_voltam_como_sobra(db, plano):
    metas, sobra = gerar_plano(plano, limite=plano.data_inicio + timedelta(days=1))
    assert sobra
    assert all(m.data <= plano.data_inicio + timedelta(days=1) for m in metas)
