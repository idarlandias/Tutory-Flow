"""O ritmo do plano na pratica, e nao no papel.

O plano gerado so agenda materia nova. As revisoes entram depois, a cada
meta concluida, e disputam o mesmo tempo. Uma simulacao de 79 dias com o
edital de verdade mostrou que, com tres revisoes por bloco, quase metade do
tempo de estudo vira revisao — e a "1h por semana" das disciplinas paralelas
saia pela metade. Estes testes estudam o plano dia a dia, com as regras
reais do app, e cobram o que a tela promete.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta

import pytest
from sqlalchemy import select

from app.models import (
    Assunto,
    Disciplina,
    Edital,
    Meta,
    OpcoesPlano,
    Plano,
    Sessao,
    StatusMeta,
    TipoMeta,
)
from app.services.planner import (
    MODO_TRILHA,
    REVISAO_COMPLETA,
    REVISAO_ENXUTA,
    eh_minimo,
    gerar_plano,
    minutos_por_semana,
)
from app.services.revisao import agendar_revisoes, modo_de_revisao
from app.services.scheduler import replanejar

INICIO = date(2026, 1, 5)  # segunda-feira
MINUTOS_DIA = 120
SEMANAS = 4


def _edital_grande(db) -> Edital:
    """Materia de sobra: nenhuma disciplina acaba dentro da simulacao."""
    ed = Edital(nome="Ritmo", banca="X", data_prova=date(2026, 12, 31))
    disciplinas = [
        Disciplina(edital=ed, nome="1. Principal", peso=6, ordem=0),
        Disciplina(edital=ed, nome="2. Segunda", peso=3, ordem=1),
        Disciplina(edital=ed, nome="Minimo - Logica", peso=1, ordem=2),
        Disciplina(edital=ed, nome="Minimo - Informatica", peso=1, ordem=3),
    ]
    for disc in disciplinas:
        horas = 1 if eh_minimo(disc) else 2
        for i in range(14):
            db.add(Assunto(disciplina=disc, nome=f"{disc.nome} {i}", ordem=i, horas_teoria=horas))
    db.add_all([ed, *disciplinas])
    db.commit()
    return ed


def _plano(db, edital: Edital, revisao: str) -> Plano:
    plano = Plano(
        edital_id=edital.id, edital=edital, nome=f"Ritmo {revisao}", data_inicio=INICIO,
        incluir_lei_seca=False,
        **{f"minutos_{d}": MINUTOS_DIA for d in ("seg", "ter", "qua", "qui", "sex", "sab", "dom")},
    )
    plano.opcoes = OpcoesPlano(ordem=MODO_TRILHA, minimo_semanal=True, revisao=revisao)
    db.add(plano)
    db.flush()
    metas, _ = gerar_plano(plano, modo=MODO_TRILHA, minimo_semanal=True, revisao=revisao)
    db.add_all(metas)
    db.commit()
    return plano


def _pendentes_ate(db, plano: Plano, dia: date) -> list[Meta]:
    return list(
        db.scalars(
            select(Meta)
            .where(Meta.plano_id == plano.id, Meta.status == StatusMeta.PENDENTE, Meta.data <= dia)
            .order_by(Meta.data, Meta.ordem, Meta.id)
        )
    )


def _estudar(db, plano: Plano, dias: int, a_partir: int = 0, atrasos: list | None = None) -> list[Meta]:
    """Estuda o plano dia a dia como o app manda: conclui as metas na ordem
    ate acabar o tempo do dia, agenda as revisoes e replaneja quando ha
    atraso (anotando o dia em `atrasos`). Devolve as metas concluidas."""
    for n in range(a_partir, a_partir + dias):
        dia = INICIO + timedelta(days=n)
        fila = _pendentes_ate(db, plano, dia)
        if any(m.data < dia for m in fila):
            if atrasos is not None:
                atrasos.append(dia)
            replanejar(db, plano, hoje=dia)
            db.flush()
            fila = _pendentes_ate(db, plano, dia)
        tempo = MINUTOS_DIA
        for meta in fila:
            if meta.minutos > tempo:
                break
            meta.status = StatusMeta.CONCLUIDA
            meta.concluida_em = datetime.combine(dia, time(21, 0))
            db.add(Sessao(meta_id=meta.id, minutos=meta.minutos))
            db.flush()
            agendar_revisoes(db, meta, hoje=dia)
            tempo -= meta.minutos
        db.commit()
    return list(
        db.scalars(
            select(Meta).where(Meta.plano_id == plano.id, Meta.status == StatusMeta.CONCLUIDA)
        )
    )


def _minutos_novos(feitas: list[Meta], nome_disciplina: str) -> int:
    return sum(
        m.minutos
        for m in feitas
        if m.assunto
        and m.assunto.disciplina.nome == nome_disciplina
        and m.tipo in (TipoMeta.TEORIA, TipoMeta.EXERCICIO)
    )


@pytest.mark.parametrize("revisao", [REVISAO_COMPLETA, REVISAO_ENXUTA])
def test_disciplina_paralela_recebe_cerca_de_uma_hora_por_semana_de_verdade(db, revisao):
    """A promessa da tela e "1h por semana". Com as revisoes disputando o
    tempo, a cota so se cumpre se o plano ja contar com elas."""
    plano = _plano(db, _edital_grande(db), revisao)
    feitas = _estudar(db, plano, dias=7 * SEMANAS)

    for nome in ("Minimo - Logica", "Minimo - Informatica"):
        por_semana = _minutos_novos(feitas, nome) / SEMANAS
        assert 45 <= por_semana <= 100, (
            f"{nome} recebeu {por_semana:.0f} min por semana com revisao {revisao}; "
            "o prometido e cerca de 60"
        )
    # e a trilha principal continua sendo a maior parte da materia nova
    principal = _minutos_novos(feitas, "1. Principal")
    paralelas = sum(_minutos_novos(feitas, n) for n in ("Minimo - Logica", "Minimo - Informatica"))
    assert principal > paralelas
    # trilha: a segunda disciplina so abre depois de a primeira fechar
    assert _minutos_novos(feitas, "2. Segunda") == 0


def test_revisao_enxuta_devolve_tempo_para_materia_nova(db):
    edital = _edital_grande(db)
    resultado = {}
    for revisao in (REVISAO_COMPLETA, REVISAO_ENXUTA):
        feitas = _estudar(db, _plano(db, edital, revisao), dias=7 * SEMANAS)
        total = sum(m.minutos for m in feitas)
        de_revisao = sum(m.minutos for m in feitas if m.tipo == TipoMeta.REVISAO)
        resultado[revisao] = (de_revisao / total, total - de_revisao)

    fatia_completa, novo_completa = resultado[REVISAO_COMPLETA]
    fatia_enxuta, novo_enxuta = resultado[REVISAO_ENXUTA]
    assert fatia_completa > 0.35, f"revisao completa tomou so {fatia_completa:.0%}"
    assert fatia_enxuta < 0.25, f"revisao enxuta tomou {fatia_enxuta:.0%}"
    assert novo_enxuta > novo_completa * 1.3, "a enxuta deveria render bem mais materia nova"


def test_na_enxuta_so_o_exercicio_gera_revisao(db):
    plano = _plano(db, _edital_grande(db), REVISAO_ENXUTA)
    assert modo_de_revisao(plano) == REVISAO_ENXUTA

    assunto = plano.edital.disciplinas[0].assuntos[0]
    do_assunto = sorted(
        (m for m in plano.metas if m.assunto_id == assunto.id), key=lambda m: (m.data, m.ordem, m.id)
    )
    teoria = [m for m in do_assunto if m.tipo == TipoMeta.TEORIA]
    exercicio = next(m for m in do_assunto if m.tipo == TipoMeta.EXERCICIO)

    for meta in teoria:
        meta.status = StatusMeta.CONCLUIDA
        assert agendar_revisoes(db, meta, hoje=INICIO) == [], "teoria nao gera revisao na enxuta"

    exercicio.status = StatusMeta.CONCLUIDA
    revisoes = agendar_revisoes(db, exercicio, hoje=INICIO)
    assert [r.ciclo for r in revisoes] == [1, 2, 3]
    assert all(r.assunto_id == assunto.id and r.tipo == TipoMeta.REVISAO for r in revisoes)


def test_plano_sem_opcoes_continua_com_revisao_completa(db, plano):
    """Plano criado antes desta opcao existir nao tem linha em opcoes_plano."""
    assert plano.opcoes is None
    assert modo_de_revisao(plano) == REVISAO_COMPLETA

    metas, _ = gerar_plano(plano)
    db.add_all(metas)
    db.commit()
    teoria = next(m for m in metas if m.tipo == TipoMeta.TEORIA)
    teoria.status = StatusMeta.CONCLUIDA
    assert len(agendar_revisoes(db, teoria, hoje=plano.data_inicio)) == 3


def test_cota_da_paralela_e_o_peso_em_horas(db):
    ed = Edital(nome="Cotas", banca="X", data_prova=date(2026, 12, 31))
    portugues = Disciplina(edital=ed, nome="Paralelo - Lingua Portuguesa", peso=4, ordem=0)
    logica = Disciplina(edital=ed, nome="Minimo - Logica", peso=1, ordem=1)
    comum = Disciplina(edital=ed, nome="1. CTB", peso=6, ordem=2)
    db.add_all([ed, portugues, logica, comum])
    db.commit()
    assert eh_minimo(portugues) and eh_minimo(logica) and not eh_minimo(comum)
    assert minutos_por_semana(portugues) == 240
    assert minutos_por_semana(logica) == 60



# ------------------------------------------- lugar guardado para as revisoes
def _plano_antigo(db, edital: Edital) -> Plano:
    """Como os planos criados antes de `opcoes_plano` existir."""
    plano = Plano(
        edital_id=edital.id, edital=edital, nome="Antigo", data_inicio=INICIO,
        incluir_lei_seca=False,
        **{f"minutos_{d}": MINUTOS_DIA for d in ("seg", "ter", "qua", "qui", "sex", "sab", "dom")},
    )
    db.add(plano)
    db.flush()
    metas, _ = gerar_plano(plano)
    db.add_all(metas)
    db.commit()
    return plano


@pytest.mark.parametrize("revisao", [REVISAO_COMPLETA, REVISAO_ENXUTA])
def test_quem_estuda_o_combinado_nunca_aparece_em_atraso(db, revisao):
    """O plano guarda lugar para as revisoes que ainda vao nascer. Sem isso
    o dia estourava e o painel "Em atraso" acendia para quem fez tudo certo."""
    plano = _plano(db, _edital_grande(db), revisao)
    atrasos: list[date] = []
    _estudar(db, plano, dias=7 * SEMANAS, atrasos=atrasos)
    assert atrasos == [], f"ficou em atraso sem faltar um dia: {atrasos[:5]}"


def test_plano_antigo_estoura_e_o_novo_nao(db):
    """O contraste que justifica a mudanca, e a garantia de que plano antigo
    (sem opcoes) continua exatamente como era."""
    edital = _edital_grande(db)
    antigo = _plano_antigo(db, edital)
    atrasos: list[date] = []
    _estudar(db, antigo, dias=14, atrasos=atrasos)
    assert atrasos, "o plano antigo enche o dia de materia nova: a revisao estoura"

    # no papel: o primeiro dia e cheio nos dois; depois o novo deixa folga
    novo = _plano(db, edital, REVISAO_COMPLETA)

    def novo_no_dia(plano: Plano, n: int) -> int:
        dia = INICIO + timedelta(days=n)
        return sum(
            m.minutos
            for m in db.scalars(select(Meta).where(Meta.plano_id == plano.id, Meta.data == dia))
            if m.tipo in (TipoMeta.TEORIA, TipoMeta.EXERCICIO)
        )

    assert novo_no_dia(novo, 0) == MINUTOS_DIA, "sem revisao pendente, o 1o dia e todo de materia nova"
    assert novo_no_dia(novo, 1) < MINUTOS_DIA, "o 2o dia ja guarda lugar para a revisao de D+1"
    # com tres revisoes por bloco, perto de metade do tempo fica guardado
    fatia = sum(novo_no_dia(novo, n) for n in range(14)) / (14 * MINUTOS_DIA)
    assert 0.4 < fatia < 0.7, f"materia nova ocupou {fatia:.0%} das duas primeiras semanas"


def test_replanejar_mantem_o_lugar_das_revisoes(db):
    """Tres dias sem estudar, replaneja, e dali em diante o combinado volta a
    caber. Se o replanejamento enchesse os dias, o atraso voltava sozinho."""
    plano = _plano(db, _edital_grande(db), REVISAO_ENXUTA)
    _estudar(db, plano, dias=7)

    atrasos: list[date] = []
    _estudar(db, plano, dias=21, a_partir=10, atrasos=atrasos)  # pulou os dias 7, 8 e 9
    assert atrasos == [INICIO + timedelta(days=10)], (
        f"so o dia da volta deveria ter atraso; teve em {atrasos}"
    )
    assert not _pendentes_ate(db, plano, INICIO + timedelta(days=30)), "nada ficou para tras"
