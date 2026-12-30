"""O que o bot do Telegram le do app: conteudo certo, porta fechada e so leitura."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.database import Base, engine
from app.main import app
from app.models import Meta, Sessao, StatusMeta, TipoMeta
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
