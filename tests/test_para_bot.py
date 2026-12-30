"""O que o bot do Telegram le do app: conteudo certo, porta fechada e so leitura."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.database import Base, engine
from app.main import app
from app.models import EventoCronograma, FichaConcurso, Meta, Sessao, StatusMeta, TipoMeta
from app.services import para_bot

HOJE = date(2026, 1, 12)
ROTA = "/tarefas/estudo"


def _meta(db, plano, dias, assunto=0, **kw):
    a = plano.edital.disciplinas[0].assuntos[assunto] if kw.get("tipo") != TipoMeta.LEI_SECA else None
    base = dict(plano_id=plano.id, assunto=a, data=HOJE + timedelta(days=dias), minutos=60)
    base.update(kw)
    m = Meta(**base)
    db.add(m)
    db.commit()
    return m


def _montar(db, plano):
    from app.routers.deps import metas_atrasadas, metas_do_dia

    return para_bot.montar(
        db, plano, metas_do_dia(db, plano, HOJE), metas_atrasadas(db, plano, HOJE), HOJE
    )


def test_diz_o_assunto_atrasado_e_ha_quantos_dias(db, plano):
    _meta(db, plano, -3)
    _meta(db, plano, 0, assunto=1)
    r = _montar(db, plano)
    assert r["atrasadas"]["total"] == 1 and r["atrasadas"]["minutos"] == 60
    item = r["atrasadas"]["itens"][0]
    assert (item["assunto"], item["desde"], item["dias"]) == ("Pesada 0", "2026-01-09", 3)
    # atraso vem antes do dia, como na tela Hoje
    assert r["agora"]["assunto"] == "Pesada 0" and r["agora"]["atrasada"] is True


def test_conta_o_feito_do_dia_e_ignora_a_pulada(db, plano):
    feita = _meta(db, plano, 0, status=StatusMeta.CONCLUIDA)
    _meta(db, plano, 0, assunto=1, minutos=30)
    _meta(db, plano, 0, status=StatusMeta.PULADA)
    db.add(Sessao(meta_id=feita.id, minutos=50, registrada_em=datetime(2026, 1, 12, 9)))
    db.commit()
    r = _montar(db, plano)
    assert (r["hoje"]["metas"], r["hoje"]["feitas"]) == (2, 1)
    assert (r["hoje"]["minutos"], r["hoje"]["minutos_feitos"]) == (90, 60)
    assert r["agora"]["assunto"] == "Pesada 1" and r["ultimo_estudo"] == "2026-01-12"


def test_estudo_soma_a_atrasada_feita_hoje_e_so_os_ultimos_7_dias(db, plano):
    assert _montar(db, plano)["estudo"] == {"minutos_hoje": 0, "minutos_7_dias": 0, "sequencia": 0}
    # a de 3 dias atras, concluida hoje: nao esta nas metas do dia, mas conta
    atrasada = _meta(db, plano, -3, status=StatusMeta.CONCLUIDA)
    antiga = _meta(db, plano, -7, assunto=1, status=StatusMeta.CONCLUIDA)
    for meta, dia, minutos in [(atrasada, 12, 45), (atrasada, 11, 30), (atrasada, 6, 20), (antiga, 5, 99)]:
        db.add(Sessao(meta_id=meta.id, minutos=minutos, registrada_em=datetime(2026, 1, dia, 23, 30)))
    db.commit()
    r = _montar(db, plano)
    assert r["hoje"]["minutos_feitos"] == 0
    assert r["estudo"] == {"minutos_hoje": 45, "minutos_7_dias": 95, "sequencia": 2}


@pytest.mark.parametrize("texto, esperado", [
    ("9h as 12h (portoes fecham 08h40)", ("09:00", "12:00", "08:40")),
    ("8h as 12h", ("08:00", "12:00", None)),
    ("14h30 às 18h", ("14:30", "18:00", None)),
    ("", (None, None, None)),
    ("a confirmar", (None, None, None)),
])
def test_hora_da_prova_sai_da_ficha_e_nunca_e_inventada(texto, esperado):
    assert tuple(para_bot._horas(texto).values()) == esperado


def test_manda_a_hora_da_prova_e_so_os_prazos_que_exigem_acao(db, plano):
    prova = plano.edital.data_prova = HOJE + timedelta(days=60)
    db.add(FichaConcurso(edital_id=plano.edital_id, apelido="Jaguaribe", horario="9h as 12h (portoes fecham 08h40)"))
    for titulo, ini, fim, acao in [
        ("INSCRICOES", -5, 3, True), ("Recurso vencido", -5, -4, True), ("Gabarito", 2, None, False),
        ("Pagar a taxa", 4, None, True), ("PROVA OBJETIVA", 60, None, True),
    ]:
        db.add(EventoCronograma(
            edital_id=plano.edital_id, titulo=titulo, inicio=HOJE + timedelta(days=ini),
            fim=HOJE + timedelta(days=fim) if fim is not None else None, acao=acao,
        ))
    db.commit()
    r = _montar(db, plano)
    assert r["provas"] == [{
        "nome": "Jaguaribe", "data": prova.isoformat(), "faltam_dias": 60,
        "inicio": "09:00", "fim": "12:00", "portoes_fecham": "08:40",
    }]
    assert [(p["faltam_dias"], p["aberto"], p["concursos"]) for p in r["prazos"]] == [
        (3, True, ["Jaguaribe"]), (4, False, ["Jaguaribe"]),
    ]
    assert (r["prazos"][0]["inicio"], r["prazos"][0]["fim"]) == ("2026-01-07", "2026-01-15")


def test_semana_vai_de_segunda_a_domingo_e_a_proxima_traz_o_foco(db, plano):
    # HOJE e segunda; o domingo da semana e o dia +6
    feita = _meta(db, plano, 0, status=StatusMeta.CONCLUIDA)
    _meta(db, plano, 6, assunto=1, minutos=30)
    _meta(db, plano, 2, status=StatusMeta.PULADA)
    _meta(db, plano, -1)
    _meta(db, plano, 7, minutos=40)
    _meta(db, plano, 13, tipo=TipoMeta.LEI_SECA, titulo="Lei X", minutos=15)
    _meta(db, plano, 14)
    db.add(Sessao(meta_id=feita.id, minutos=50, registrada_em=datetime(2026, 1, 12, 9)))
    db.add(Sessao(meta_id=feita.id, minutos=70, registrada_em=datetime(2026, 1, 11, 9)))
    db.commit()
    r = _montar(db, plano)
    assert r["semana"] == {
        "inicio": "2026-01-12", "fim": "2026-01-18", "metas": 2, "feitas": 1,
        "minutos_previstos": 90, "minutos_estudados": 50,
    }
    assert r["proxima_semana"] == {"metas": 2, "minutos": 55, "foco": [{"disciplina": "Pesada", "minutos": 40}]}
    assert r["revisoes"] == {"vencidas": 0, "link": "/voltas"}
    assert r["hoje"]["itens"][0]["id"] == feita.id


def test_lei_seca_nao_vira_atraso(db, plano):
    _meta(db, plano, -1, tipo=TipoMeta.LEI_SECA, titulo="Lei X")
    r = _montar(db, plano)
    assert r["atrasadas"] == {"total": 0, "minutos": 0, "itens": []} and r["agora"] is None


def test_lista_longa_e_cortada_mas_o_total_nao_mente(db, plano):
    for i in range(para_bot.LIMITE + 4):
        _meta(db, plano, -1 - i)
    r = _montar(db, plano)
    assert r["atrasadas"]["total"] == para_bot.LIMITE + 4
    assert len(r["atrasadas"]["itens"]) == para_bot.LIMITE


def test_sem_plano_responde_sem_inventar(db):
    r = para_bot.montar(db, None, [], [], HOJE)
    assert set(r) == {"versao", "gerado_em", "data", "plano"}
    assert r["plano"] is None and r["versao"] == 1
    assert datetime.fromisoformat(r["gerado_em"]).utcoffset() == timedelta(hours=-3)


def test_atrasadas_vem_da_mais_antiga_para_a_mais_nova_e_sem_numero_da_trilha(db, plano):
    plano.edital.disciplinas[0].nome = "1. Pesada"
    _meta(db, plano, -1)
    _meta(db, plano, -5, assunto=1)
    itens = _montar(db, plano)["atrasadas"]["itens"]
    assert [i["dias"] for i in itens] == [5, 1]
    assert {i["disciplina"] for i in itens} == {"Pesada"}


def test_de_noite_o_dia_ainda_e_o_do_ceara_e_nao_o_do_servidor():
    # 23h de 12/01 em Fortaleza ja e 02h de 13/01 em UTC
    assert para_bot.dia_local(datetime(2026, 1, 13, 2, tzinfo=timezone.utc)) == HOJE


# ------------------------------------------------------------- a porta
@pytest.fixture(scope="module")
def cliente():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with TestClient(app) as c:
        yield c


def test_sem_chave_configurada_a_rota_nao_existe(cliente, monkeypatch):
    monkeypatch.setattr(settings, "bot_token", "")
    assert cliente.get(ROTA, headers={"X-Tutory-Token": ""}).status_code == 404


@pytest.mark.parametrize("cabecalho", [{}, {"X-Tutory-Token": "errada"}, {"X-Tutory-Token": b"\xe7"},
                                       {"X-Tutory-Token": "a-do-cron"}, {"X-Tutory-Cron": "a-do-bot"}])
def test_chave_errada_e_recusada_e_as_duas_nao_se_misturam(cliente, monkeypatch, cabecalho):
    monkeypatch.setattr(settings, "bot_token", "a-do-bot")
    monkeypatch.setattr(settings, "cron_token", "a-do-cron")
    assert cliente.get(ROTA, headers=cabecalho).status_code == 401


def test_chave_do_bot_le_mas_nao_dispara_cobranca_nem_escreve(cliente, monkeypatch):
    monkeypatch.setattr(settings, "bot_token", "a-do-bot")
    monkeypatch.setattr(settings, "cron_token", "a-do-cron")
    chave = {"X-Tutory-Token": "a-do-bot", "X-Tutory-Cron": "a-do-bot"}
    r = cliente.get(ROTA, headers=chave)
    assert r.status_code == 200 and "data" in r.json()
    assert r.headers["cache-control"] == "no-store"
    assert cliente.post(ROTA, headers=chave).status_code == 405
    assert cliente.post("/tarefas/cobranca", headers=chave).status_code == 403


def test_banco_fora_do_ar_e_503_e_nunca_lista_vazia(cliente, monkeypatch):
    from sqlalchemy.exc import OperationalError

    from app.routers import tarefas

    def cai(_db):
        raise OperationalError("select", {}, Exception("fora do ar"))

    monkeypatch.setattr(settings, "bot_token", "a-do-bot")
    monkeypatch.setattr(tarefas, "plano_ativo", cai)
    r = cliente.get(ROTA, headers={"X-Tutory-Token": "a-do-bot"})
    assert r.status_code == 503 and "atrasadas" not in r.text
