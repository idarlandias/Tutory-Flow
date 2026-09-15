"""Cobertura do edital.

O risco desta tela e ela mentir para cima: dizer 40% quando o sujeito mal
comecou. Os testes travam as tres regras que evitam isso — contar minuto e nao
assunto, so dar assunto por concluido quando TODOS os blocos dele estao feitos,
e nao projetar data de termino com amostra curta.
"""
from __future__ import annotations

from datetime import date, timedelta

import pytest

from app.models import (
    Assunto,
    Disciplina,
    Edital,
    Meta,
    Plano,
    StatusMeta,
    TipoMeta,
)
from app.services import cobertura as motor

INICIO = date(2026, 9, 15)
PROVA = date(2026, 11, 29)


@pytest.fixture()
def cenario(db):
    """Duas disciplinas: uma de 6h/30 pontos e uma de 1h/10 pontos."""
    ed = Edital(nome="Teste", data_prova=PROVA, total_questoes=40,
                total_pontos=40, nota_minima=20)
    grande = Disciplina(edital=ed, nome="Grande", peso=3, questoes=30, pontos=30.0, ordem=0)
    pequena = Disciplina(edital=ed, nome="Pequena", peso=1, questoes=10, pontos=10.0, ordem=1)
    # a "grande" tem um assunto de 6h (6 blocos) — e o caso que expoe a
    # diferenca entre contar assunto e contar minuto
    a_longo = Assunto(disciplina=grande, nome="Longo", ordem=0, horas_teoria=6)
    a_curto = Assunto(disciplina=pequena, nome="Curto", ordem=0, horas_teoria=1)
    db.add_all([ed, grande, pequena, a_longo, a_curto])
    db.commit()

    plano = Plano(edital_id=ed.id, edital=ed, nome="P", data_inicio=INICIO)
    db.add(plano)
    db.commit()

    for i in range(6):
        db.add(Meta(plano_id=plano.id, assunto_id=a_longo.id, tipo=TipoMeta.TEORIA,
                    data=INICIO + timedelta(days=i), minutos=60, ordem=i))
    db.add(Meta(plano_id=plano.id, assunto_id=a_longo.id, tipo=TipoMeta.EXERCICIO,
                data=INICIO + timedelta(days=6), minutos=45, ordem=0))
    db.add(Meta(plano_id=plano.id, assunto_id=a_curto.id, tipo=TipoMeta.TEORIA,
                data=INICIO, minutos=60, ordem=0))
    db.add(Meta(plano_id=plano.id, assunto_id=a_curto.id, tipo=TipoMeta.EXERCICIO,
                data=INICIO, minutos=45, ordem=1))
    db.commit()
    return db, plano, a_longo, a_curto


def _concluir(db, plano, assunto_id, quantos, tipo=TipoMeta.TEORIA):
    metas = [m for m in db.query(Meta).filter(
        Meta.plano_id == plano.id, Meta.assunto_id == assunto_id, Meta.tipo == tipo
    ).all()][:quantos]
    for m in metas:
        m.status = StatusMeta.CONCLUIDA
    db.commit()


def test_conta_minuto_e_nao_assunto(cenario):
    """Concluir o assunto curto (1h) e 1 bloco do longo (1h de 6) da 2h de 7."""
    db, plano, longo, curto = cenario
    _concluir(db, plano, curto.id, 1)
    _concluir(db, plano, longo.id, 1)

    p = motor.panorama(db, plano, hoje=INICIO)
    assert p["minutos"] == 420          # 6h + 1h
    assert p["feitos"] == 120           # 2h
    assert round(p["fracao"], 3) == round(120 / 420, 3)
    # contando ASSUNTO daria 50% (1 de 2) — muito mais generoso que a verdade
    assert p["fracao"] < 0.30


def test_assunto_so_conta_concluido_com_todos_os_blocos(cenario):
    db, plano, longo, curto = cenario
    _concluir(db, plano, longo.id, 5)   # 5 de 6 blocos

    p = motor.panorama(db, plano, hoje=INICIO)
    assert p["concluidos"] == 0, "5 de 6 blocos nao e assunto concluido"
    nomes = [i.assunto.nome for i in p["faltando"]]
    assert "Longo" in nomes

    _concluir(db, plano, longo.id, 6)
    p = motor.panorama(db, plano, hoje=INICIO)
    assert p["concluidos"] == 1
    assert "Longo" not in [i.assunto.nome for i in p["faltando"]]


def test_pontos_cobertos_pesam_a_disciplina(cenario):
    """Terminar a disciplina de 30 pontos vale 3x terminar a de 10."""
    db, plano, longo, curto = cenario
    _concluir(db, plano, longo.id, 6)

    p = motor.panorama(db, plano, hoje=INICIO)
    assert round(p["pontos_cobertos"], 1) == 30.0
    assert round(p["fracao_pontos"], 2) == 0.75   # 30 de 40


def test_situacao_separa_teoria_de_exercicio(cenario):
    db, plano, longo, curto = cenario
    _concluir(db, plano, curto.id, 1)

    p = motor.panorama(db, plano, hoje=INICIO)
    item = next(i for d in p["disciplinas"] for i in d["itens"] if i.assunto.nome == "Curto")
    assert item.situacao == "teoria", "teoria feita sem exercicio nao e 'completo'"

    _concluir(db, plano, curto.id, 1, tipo=TipoMeta.EXERCICIO)
    p = motor.panorama(db, plano, hoje=INICIO)
    item = next(i for d in p["disciplinas"] for i in d["itens"] if i.assunto.nome == "Curto")
    assert item.situacao == "completo"
    assert p["completos"] == 1


def test_nao_projeta_termino_com_amostra_curta(cenario):
    """No primeiro dia, um dia bom daria 'termina em outubro' — chute."""
    db, plano, longo, curto = cenario
    _concluir(db, plano, longo.id, 3)

    p = motor.panorama(db, plano, hoje=INICIO + timedelta(days=1))
    assert p["ritmo"]["confiavel"] is False
    assert "7 dias" in p["ritmo"]["motivo"]


def test_projeta_termino_depois_de_uma_semana(cenario):
    db, plano, longo, curto = cenario
    _concluir(db, plano, longo.id, 6)     # 360 min em 10 dias = 36 min/dia
    hoje = INICIO + timedelta(days=9)

    r = motor.panorama(db, plano, hoje=hoje)["ritmo"]
    assert r["confiavel"] is True
    assert r["dias_corridos"] == 10
    assert round(r["minutos_por_dia"], 1) == 36.0
    assert r["termino"] is not None
    assert r["no_ritmo"] is True          # faltam 60 min, sobra tempo de sobra


def test_ritmo_lento_demais_aponta_atraso(cenario):
    db, plano, longo, curto = cenario
    _concluir(db, plano, longo.id, 1)     # 60 min em 60 dias = 1 min/dia
    hoje = INICIO + timedelta(days=59)

    r = motor.panorama(db, plano, hoje=hoje)["ritmo"]
    assert r["confiavel"] is True
    assert r["no_ritmo"] is False
    assert r["folga"] < 0


def test_nada_feito_nao_estoura_e_nao_projeta(cenario):
    db, plano, longo, curto = cenario
    p = motor.panorama(db, plano, hoje=INICIO + timedelta(days=30))
    assert p["fracao"] == 0.0
    assert p["pontos_cobertos"] == 0.0
    assert p["ritmo"]["confiavel"] is False
    assert len(p["faltando"]) == 2


def test_o_que_falta_ordena_por_ponto_e_nao_por_incidencia(cenario):
    """60% de uma disciplina de 10 pontos vale menos que 30% de uma de 30.
    Ordenar pela incidencia crua poria o assunto errado no topo da lista."""
    db, plano, longo, curto = cenario
    longo.incidencia = 30      # 30% de 30 pontos = 9,0
    curto.incidencia = 60      # 60% de 10 pontos = 6,0
    db.commit()

    faltando = motor.panorama(db, plano, hoje=INICIO)["faltando"]
    assert [i.assunto.nome for i in faltando] == ["Longo", "Curto"]
    assert faltando[0].assunto.pontos_previstos > faltando[1].assunto.pontos_previstos
    # e a incidencia sozinha diria o contrario
    assert faltando[0].assunto.incidencia < faltando[1].assunto.incidencia
