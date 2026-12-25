"""Ultimo dia, meia teoria e reta final: valem ao criar, replanejar e revisar."""
from __future__ import annotations

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import (
    Assunto, Disciplina, Edital, LeiSecaTexto, Meta, OpcoesPlano, Plano, RegrasPlano,
    StatusMeta, TipoMeta,
)
from app.services.planner import (
    MODO_TRILHA, REVISAO_ENXUTA, blocos_do_assunto, gerar_plano, provas_do_assunto,
)
from app.services.revisao import agendar_revisoes
from app.services.scheduler import replanejar
from app.services.trilha import panorama

INICIO, PROVA = date(2027, 2, 22), date(2027, 3, 13)
FOCO, FIM = date(2027, 3, 14), date(2027, 3, 19)


@pytest.fixture()
def plano(db):
    ed = Edital(nome="Tres provas", banca="X", data_prova=PROVA)
    a = Disciplina(edital=ed, nome="1. Geral", peso=6, ordem=0)
    b = Disciplina(edital=ed, nome="Minimo - Cidade", peso=1, ordem=1)
    notas = ["[J+T+G] x", "[J] x", "[G] x", "[J+T] x"]
    for i in range(40):
        db.add(Assunto(disciplina=a, nome=f"A{i}", ordem=i, horas_teoria=2, material_nota=notas[i % 4]))
    for i in range(8):
        db.add(Assunto(disciplina=b, nome=f"C{i}", ordem=i, horas_teoria=2, material_nota="[T+G] x"))
    db.add(LeiSecaTexto(edital=ed, texto="Lei X", minutos=15, ordem=0))
    p = Plano(
        edital=ed, nome="P", data_inicio=INICIO, incluir_lei_seca=True, minutos_seg=90,
        minutos_ter=90, minutos_qua=90, minutos_qui=90, minutos_sex=90, minutos_sab=180, minutos_dom=30,
    )
    p.opcoes = OpcoesPlano(ordem=MODO_TRILHA, minimo_semanal=True, revisao=REVISAO_ENXUTA)
    p.regras = RegrasPlano(data_fim=FIM, fator_teoria=0.5, foco_desde=FOCO, foco_siglas="T+G")
    db.add_all([ed, p])
    db.commit()
    metas, _ = gerar_plano(p, modo=MODO_TRILHA)
    db.add_all(metas)
    db.commit()
    return p


def _confere(metas):
    vivas = [m for m in metas if m.status == StatusMeta.PENDENTE]
    materia = [m for m in vivas if m.tipo != TipoMeta.LEI_SECA]
    assert materia and max(m.data for m in vivas) <= FIM
    assert not [m for m in materia if m.data == PROVA], "dia de prova nao tem materia"
    semana = [m for m in materia if m.data >= FOCO]
    assert semana and all(provas_do_assunto(m.assunto) & {"T", "G"} for m in semana)
    return vivas, semana


def test_plano_novo_respeita_ultimo_dia_dia_de_prova_e_reta_final(plano):
    vivas, semana = _confere(plano.metas)
    # a disciplina que so existe nas provas da reta final vem primeiro
    primeira = min(semana, key=lambda m: (m.data, m.ordem))
    assert primeira.assunto.disciplina.nome == "Minimo - Cidade"
    leis = {m.data for m in vivas if m.tipo == TipoMeta.LEI_SECA}
    assert leis == {INICIO + timedelta(k) for k in range((FIM - INICIO).days + 1)}
    por_dia: dict[date, int] = {}
    for m in vivas:
        por_dia[m.data] = por_dia.get(m.data, 0) + m.minutos
    assert all(minutos <= plano.capacidade[d.weekday()] for d, minutos in por_dia.items())


def test_replanejar_mantem_as_regras_e_dispensa_o_que_nao_cabe(db, plano):
    antes = len([m for m in plano.metas if m.tipo != TipoMeta.LEI_SECA])
    r = replanejar(db, plano, hoje=date(2027, 3, 8))
    db.commit()
    db.refresh(plano)
    _confere(plano.metas)
    puladas = [m for m in plano.metas if m.status == StatusMeta.PULADA]
    assert r.dispensadas == len(puladas) > 0
    assert len([m for m in plano.metas if m.tipo != TipoMeta.LEI_SECA]) == antes, "nada se perde"
    assert all(m.data >= date(2027, 3, 8) for m in plano.metas if m.status == StatusMeta.PENDENTE)


def test_revisao_nao_invade_a_reta_final_nem_o_dia_da_prova(db, plano):
    nomes = {a.nome: a for d in plano.edital.disciplinas for a in d.assuntos}
    def conclui(assunto, dia):
        m = Meta(plano_id=plano.id, plano=plano, assunto=assunto, tipo=TipoMeta.EXERCICIO,
                 status=StatusMeta.CONCLUIDA, data=dia, minutos=45, ordem=0, titulo="")
        db.add(m)
        db.flush()
        return [r.data for r in agendar_revisoes(db, m, hoje=dia)]
    so_jaguaribe = conclui(nomes["A1"], date(2027, 3, 12))
    assert all(d < PROVA for d in so_jaguaribe)
    itaitinga = conclui(nomes["C0"], date(2027, 3, 12))
    assert itaitinga and all(FOCO <= d <= FIM for d in itaitinga)


def test_meia_teoria_corta_so_a_teoria_e_a_trilha_conta_a_metade(db, plano):
    a = plano.edital.disciplinas[0].assuntos[0]
    def soma(blocos, tipo):
        return sum(b.minutos for b in blocos if b.tipo == tipo)
    inteiro, meio = blocos_do_assunto(a), blocos_do_assunto(a, 0.5)
    assert soma(meio, TipoMeta.TEORIA) * 2 == soma(inteiro, TipoMeta.TEORIA) == 120
    assert soma(meio, TipoMeta.EXERCICIO) == soma(inteiro, TipoMeta.EXERCICIO)
    for m in plano.metas:
        if m.assunto_id == a.id and m.tipo == TipoMeta.TEORIA:
            m.status = StatusMeta.CONCLUIDA
    db.commit()
    texto = str(panorama(db, plano, INICIO))
    assert "falta_treinar" in texto, "meia teoria feita precisa contar como teoria completa"


def test_formulario_cria_com_regras_e_recusa_dado_errado():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with TestClient(app) as c:
        with SessionLocal() as s:
            edital = s.query(Edital).filter(Edital.nome.like("Trilha 2027%")).one()
            ed = edital.id
            direito = next(d.id for d in edital.disciplinas if d.nome.startswith("2. Direito"))
            alheia = next(d.id for e in s.query(Edital) if e.id != ed for d in e.disciplinas)
        assert 'name="data_fim"' in c.get("/plano/novo").text
        base = {"edital_id": ed, "data_inicio": "2026-12-28", "ordem": "trilha"}
        for ruim in (
            {"data_fim": "2026-12-01"}, {"data_fim": "abc"}, {"foco_desde": "2027-03-14"},
            {"foco_siglas": "T+G"}, {"foco_desde": "2027-03-14", "foco_siglas": "T-G"},
            {"paralela_id": str(alheia)}, {"paralela_id": "x"},
            {"paralela_id": str(direito)},  # sem marcar a cota das paralelas
        ):
            assert c.post("/planos", data=base | ruim).status_code == 422, ruim
        with SessionLocal() as s:
            assert s.query(Plano).count() == 0, "dado errado nao pode mexer nos planos"
        r = c.post("/planos", follow_redirects=False, data=base | {
            "data_fim": "2027-03-19", "meia_teoria": "true",
            "foco_desde": "2027-03-14", "foco_siglas": "t, g",
            "paralela_id": str(direito), "paralela_horas": "1", "minimo_semanal": "true",
            "incluir_lei_seca": "true", "revisao": "enxuta",
        })
        assert r.status_code == 303
        with SessionLocal() as s:
            p = s.query(Plano).one()
            assert (p.regras.foco_siglas, p.regras.fator_teoria) == ("T+G", 0.5)
            assert max(m.data for m in p.metas) == date(2027, 3, 19)
            # Direito corre ao lado do CTB: aparece ja nas primeiras semanas
            datas = [m.data for m in p.metas if m.assunto and m.assunto.disciplina_id == direito]
            assert datas and min(datas) < date(2027, 1, 18)
            pid = p.id
        assert c.post(f"/planos/{pid}/replanejar").status_code == 200
        for tela in ("/", "/trilha", "/agenda", "/cobertura", "/desempenho"):
            assert c.get(tela).status_code == 200
