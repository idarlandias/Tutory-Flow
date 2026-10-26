from datetime import date, timedelta

from sqlalchemy import select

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


def test_reorganizar_nao_deixa_nada_atrasado_mesmo_sem_caber(db, plano):
    """Reorganizar nao pode devolver meta pendente com data no passado.

    Quando a fila nao cabe ate a prova, as metas sobrando ficavam com a data
    ANTIGA — que e justamente uma data atrasada. O usuario clicava
    "reorganizar", via "x metas nao cabem" e continuava com o vermelho de
    atraso na tela de Hoje, sem nada que ele pudesse fazer a respeito.
    """
    _materializar(db, plano)
    plano.edital.data_prova = HOJE + timedelta(days=1)
    db.commit()

    resultado = replanejar(db, plano, hoje=HOJE)
    db.commit()

    assert resultado.nao_couberam > 0, "cenario precisa estourar o horizonte"
    atrasadas = [
        m for m in plano.metas if m.status == StatusMeta.PENDENTE and m.data < HOJE
    ]
    assert not atrasadas, (
        f"{len(atrasadas)} metas pendentes continuam atrasadas depois de reorganizar"
    )


def test_bloco_maior_que_o_dia_nao_trava_o_reorganizar(db, plano):
    """Meta maior que a capacidade de qualquer dia nao pode travar o laco.

    Antes o laco so parava ao passar da data da prova. Sem esse limite (ou com
    um bloco que nao cabe em dia nenhum) ele giraria procurando um dia que
    nunca chega. A meta vai sozinha no dia, estourando a capacidade — visivel
    e corrigivel, ao contrario de um servidor pendurado.
    """
    _materializar(db, plano)
    gigante = next(m for m in plano.metas if m.tipo != TipoMeta.LEI_SECA)
    gigante.minutos = max(plano.capacidade) * 5
    gigante.data = HOJE - timedelta(days=3)
    db.commit()

    resultado = replanejar(db, plano, hoje=HOJE)
    db.commit()

    assert gigante.data >= HOJE, "o bloco gigante ficou preso no passado"
    pendentes = [m for m in plano.metas if m.status == StatusMeta.PENDENTE]
    assert all(m.data >= HOJE for m in pendentes)
    assert resultado.movidas > 0


def test_reorganizar_nao_deixa_lei_seca_atrasada(db, plano):
    """Lembrete diario nao se acumula: lei seca atrasada tem que sumir.

    A lei seca fica fora do rodizio de metas, e a reemissao so apagava as
    pendentes de hoje em diante. As atrasadas ficavam para tras e mantinham o
    contador de atraso aceso depois de cada reorganizar — 25 delas, no plano
    real, de 01/10 a 25/10. Nao ha o que "quitar" num lembrete de tres semanas
    atras: ele e descartado e a serie renasce a partir de hoje.
    """
    plano.incluir_lei_seca = True
    db.commit()
    _materializar(db, plano)

    antes = [
        m for m in plano.metas
        if m.tipo == TipoMeta.LEI_SECA and m.status == StatusMeta.PENDENTE and m.data < HOJE
    ]
    assert antes, "cenario precisa ter lei seca atrasada"

    replanejar(db, plano, hoje=HOJE)
    db.commit()

    sobraram = db.scalars(
        select(Meta).where(
            Meta.plano_id == plano.id,
            Meta.status == StatusMeta.PENDENTE,
            Meta.data < HOJE,
        )
    ).all()
    assert not sobraram, (
        f"{len(sobraram)} pendentes atrasadas, tipos "
        f"{sorted({str(m.tipo) for m in sobraram})}"
    )
