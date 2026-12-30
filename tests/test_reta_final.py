"""Reta final: aula nova para, simulado tem dia marcado e a revisao diminui."""
from __future__ import annotations

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import (
    Assunto, Disciplina, Edital, Meta, MetaSimulado, OpcoesPlano, Plano, RegrasPlano, RetaFinal,
    StatusMeta, TipoMeta,
)
from app.services import conclusao, para_bot, simulado as provas
from app.services.planner import REVISAO_ENXUTA, dia_da_meta, so_revisao
from app.services.scheduler import replanejar

SEG = date(2027, 2, 22)
ATE, PROVA, FIM = date(2027, 2, 26), date(2027, 3, 13), date(2027, 3, 19)
CHAVE = provas.todos()[0].chave


def _plano(db, inicio=SEG, ate=ATE, prova=PROVA, fim=FIM, aulas=20):
    ed = Edital(nome="Provas", banca="X", data_prova=prova)
    d = Disciplina(edital=ed, nome="1. Geral", peso=6, ordem=0)
    p = Plano(edital=ed, nome="P", data_inicio=inicio, ativo=True, incluir_lei_seca=False,
              minutos_seg=90, minutos_ter=90, minutos_qua=90, minutos_qui=90, minutos_sex=90,
              minutos_sab=180, minutos_dom=30)
    p.opcoes = OpcoesPlano(ordem="trilha", minimo_semanal=False, revisao=REVISAO_ENXUTA)
    p.regras = RegrasPlano(data_fim=fim, fator_teoria=0.5, foco_desde=prova + timedelta(1), foco_siglas="T+G")
    p.reta = RetaFinal(teoria_ate=ate, revisoes=2)
    db.add_all([ed, p])
    for i in range(aulas):
        a = Assunto(disciplina=d, nome=f"A{i}", ordem=i, horas_teoria=1, material_nota="[J+T+G] x")
        p.metas.append(Meta(assunto=a, titulo=f"A{i}", tipo=TipoMeta.TEORIA, data=inicio, minutos=45, ordem=i))
    db.commit()
    return p


def _simulado(db, p, dia, minutos=180, chave=CHAVE):
    m = Meta(plano_id=p.id, titulo="Simulado", tipo=TipoMeta.EXERCICIO, data=dia, minutos=minutos)
    m.simulado = MetaSimulado(chave=chave)
    db.add(m)
    db.commit()
    return m


def _revisao(db, p, dia):
    m = Meta(plano_id=p.id, assunto=p.metas[0].assunto, titulo="Questoes: A0", tipo=TipoMeta.REVISAO, data=dia, minutos=20)
    db.add(m)
    db.commit()
    return m


def test_aula_nova_nao_entra_na_reta_final(db):
    p = _plano(db)
    replanejar(db, p, SEG)
    vivas = [m for m in p.metas if m.status == StatusMeta.PENDENTE and m.tipo == TipoMeta.TEORIA]
    assert not [m for m in vivas if ATE < m.data <= PROVA]
    assert [m for m in vivas if m.data <= ATE] and [m for m in vivas if m.data > PROVA]
    assert so_revisao(p, ATE + timedelta(1)) and so_revisao(p, PROVA)
    assert not so_revisao(p, ATE) and not so_revisao(p, PROVA + timedelta(1))


def test_revisao_da_reta_final_nao_e_adiantada(db):
    p = _plano(db, aulas=2)
    r = _revisao(db, p, date(2027, 3, 3))
    replanejar(db, p, SEG)
    assert ATE < r.data < PROVA
    assert not dia_da_meta(p, r, SEG)


def test_replanejar_nao_mexe_no_simulado_e_respeita_o_tempo_dele(db):
    p = _plano(db, ate=date(2027, 3, 5))
    s = _simulado(db, p, date(2027, 2, 27))
    replanejar(db, p, SEG)
    assert s.data == date(2027, 2, 27) and s.status == StatusMeta.PENDENTE
    assert [m for m in p.metas if m.data == s.data and m.id != s.id] == []


def test_sobra_do_dia_recebe_o_proximo_bloco_que_cabe(db):
    p = _plano(db, aulas=3)
    a, b, c = p.metas
    a.minutos, b.minutos, c.minutos = 60, 60, 30
    replanejar(db, p, SEG)
    assert (a.data, c.data, b.data) == (SEG, SEG, SEG + timedelta(1))


def test_exercicio_nao_passa_na_frente_da_teoria_do_mesmo_assunto(db):
    p = _plano(db, aulas=2)
    a, b = p.metas
    a.minutos = b.minutos = 60
    ex = Meta(plano_id=p.id, assunto=b.assunto, titulo="Ex", tipo=TipoMeta.EXERCICIO, data=SEG, minutos=30, ordem=9)
    db.add(ex)
    db.commit()
    replanejar(db, p, SEG)
    assert (b.data, b.ordem) < (ex.data, ex.ordem)


def test_resumo_da_reta_final_entra_mesmo_com_a_aula_de_fora(db):
    p = _plano(db, ate=SEG - timedelta(1), aulas=1)
    r = _revisao(db, p, SEG)
    replanejar(db, p, SEG)
    assert r.data == SEG and p.metas[0].data > PROVA


def test_simulado_perdido_vai_para_o_mesmo_dia_da_semana_seguinte(db):
    p = _plano(db)
    a, b = _simulado(db, p, date(2027, 2, 20)), _simulado(db, p, date(2027, 2, 27))
    replanejar(db, p, SEG)
    assert (a.data, b.data) == (date(2027, 3, 6), date(2027, 2, 27))


def test_simulado_sem_dia_livre_antes_da_prova_vira_pulado(db):
    p = _plano(db)
    s = _simulado(db, p, date(2027, 3, 6))
    r = replanejar(db, p, date(2027, 3, 8))
    assert s.status == StatusMeta.PULADA and r.dispensadas >= 1


def test_assunto_gera_duas_revisoes_e_simulado_nenhuma(db):
    p = _plano(db, inicio=date.today(), ate=date.today() + timedelta(30),
               prova=date.today() + timedelta(60), fim=date.today() + timedelta(66), aulas=1)
    ex = Meta(plano_id=p.id, assunto=p.metas[0].assunto, titulo="Ex", tipo=TipoMeta.EXERCICIO, data=date.today(), minutos=45)
    db.add(ex)
    db.commit()
    assert len(conclusao.concluir(db, ex)) == 2
    assert conclusao.concluir(db, _simulado(db, p, date.today())) == []


def test_plano_sem_reta_segue_com_tres_revisoes(db):
    p = _plano(db, inicio=date.today(), prova=date.today() + timedelta(60), fim=date.today() + timedelta(66), aulas=1)
    p.reta = None
    ex = Meta(plano_id=p.id, assunto=p.metas[0].assunto, titulo="Ex", tipo=TipoMeta.EXERCICIO, data=date.today(), minutos=45)
    db.add(ex)
    db.commit()
    assert len(conclusao.concluir(db, ex)) == 3


@pytest.mark.parametrize("dias,fecha", [(0, True), (7, True), (30, False)])
def test_entregar_o_simulado_fecha_a_meta_da_vez(db, dias, fecha):
    p = _plano(db, inicio=date.today(), prova=date.today() + timedelta(60), fim=date.today() + timedelta(66))
    s = _simulado(db, p, date.today() + timedelta(dias))
    prova = provas.por_chave(CHAVE)
    feito = provas.iniciar(db, prova)
    provas.marcar(db, feito, prova.questoes[0].numero, prova.questoes[0].letras[0])
    provas.entregar(db, feito, p)
    db.commit()
    assert (s.status == StatusMeta.CONCLUIDA) is fecha
    assert bool(s.sessoes) is fecha and not any(x.total_questoes for x in s.sessoes)


def test_simulado_entregue_em_branco_nao_fecha_a_meta(db):
    p = _plano(db, inicio=date.today(), prova=date.today() + timedelta(60), fim=date.today() + timedelta(66))
    s = _simulado(db, p, date.today())
    provas.entregar(db, provas.iniciar(db, provas.por_chave(CHAVE)), p)
    assert s.status == StatusMeta.PENDENTE


def test_telas_mostram_o_simulado_e_o_bot_recebe_o_link():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with TestClient(app) as c, SessionLocal() as db:
        p = _plano(db, inicio=date.today(), prova=date.today() + timedelta(60), fim=date.today() + timedelta(66), aulas=1)
        p.metas[0].data = date.today() + timedelta(1)
        s = _simulado(db, p, date.today())
        hoje, agenda = c.get("/").text, c.get("/agenda").text
        assert c.get("/cobertura").status_code == c.get("/desempenho").status_code == 200
        assert para_bot._link(s) == f"/simulado/{CHAVE}"
    assert f'href="/simulado/{CHAVE}"' in hoje and "Abrir o simulado" in hoje
    assert "Simulado, 3h" in hoje and "Faça agora" in hoje and '<b>Sessão de hoje</b>' not in hoje
    assert "Simulado, 180 min" in agenda


def test_apagar_a_meta_leva_o_vinculo_junto(db):
    p = _plano(db)
    s = _simulado(db, p, date(2027, 2, 27))
    db.delete(s)
    db.commit()
    assert db.query(MetaSimulado).count() == 0
