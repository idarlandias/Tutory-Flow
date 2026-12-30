"""O botao "Fiz" do bot: registra como a tela, uma vez so, e nao alcanca mais nada."""
from __future__ import annotations

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import Assunto, Disciplina, Edital, Meta, Plano, Sessao, StatusMeta, TipoMeta
from app.services import para_bot

ROTA = "/tarefas/concluir"
CHAVE = {"X-Tutory-Token": "a-do-bot"}


@pytest.fixture()
def cliente(monkeypatch):
    monkeypatch.setattr(settings, "bot_token", "a-do-bot")
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with TestClient(app) as c:
        with SessionLocal() as db:
            ed = Edital(nome="Prova T", banca="X", data_prova=date.today() + timedelta(days=90))
            assunto = Assunto(disciplina=Disciplina(edital=ed, nome="Leis", ordem=0), nome="Circulacao", ordem=0, horas_teoria=2)
            db.add_all([ed, assunto])
            db.flush()
            for nome, ativo in [("Velho", False), ("Atual", True)]:
                db.add(Plano(edital_id=ed.id, nome=nome, ativo=ativo, data_inicio=date.today()))
            db.commit()
        yield c


def _meta(dias=0, plano="Atual", status=StatusMeta.PENDENTE):
    with SessionLocal() as db:
        p = db.query(Plano).filter_by(nome=plano).one()
        m = Meta(plano_id=p.id, assunto_id=db.query(Assunto).filter_by(nome="Circulacao").one().id,
                 tipo=TipoMeta.EXERCICIO, status=status, data=date.today() + timedelta(days=dias), minutos=60)
        db.add(m)
        db.commit()
        return m.id


def _estado(meta_id):
    with SessionLocal() as db:
        m = db.get(Meta, meta_id)
        return m.status, [s.minutos for s in m.sessoes], db.query(Meta).filter_by(origem_id=meta_id).count()


def test_registra_o_tempo_e_agenda_revisao_igual_a_tela(cliente):
    pelo_bot, pela_tela = _meta(-2), _meta(-2)
    r = cliente.post(ROTA, headers=CHAVE, json={"id": pelo_bot, "minutos": 45})
    assert r.status_code == 200, r.text
    assert cliente.post(f"/metas/{pela_tela}/concluir", data={"minutos": 45}).status_code == 200
    assert _estado(pelo_bot) == _estado(pela_tela)
    status, minutos, revisoes = _estado(pelo_bot)
    assert status == StatusMeta.CONCLUIDA and minutos == [45] and revisoes > 0
    assert r.json() == {"situacao": "concluida", "assunto": para_bot.acentuar("Circulacao"), "minutos": 45, "revisoes": revisoes}
    estudo = cliente.get("/tarefas/estudo", headers=CHAVE).json()
    assert estudo["estudo"]["minutos_hoje"] == 90 and estudo["estudo"]["sequencia"] == 1


def test_repetir_nao_conta_duas_vezes(cliente):
    m = _meta()
    assert cliente.post(ROTA, headers=CHAVE, json={"id": m}).json()["minutos"] == 60
    antes = _estado(m)
    r = cliente.post(ROTA, headers=CHAVE, json={"id": m, "minutos": 30})
    assert r.status_code == 200 and r.json()["situacao"] == "ja_concluida" and r.json()["minutos"] == 60
    assert _estado(m) == antes


def test_perde_a_corrida_quem_leu_pendente_mas_chegou_depois(cliente):
    from app.services import conclusao

    m = _meta()
    with SessionLocal() as db:
        lida = db.get(Meta, m)
        assert lida.status == StatusMeta.PENDENTE
        db.commit()
        cliente.post(ROTA, headers=CHAVE, json={"id": m})
        assert conclusao.concluir_uma_vez(db, lida, 30) is None
    assert _estado(m)[1] == [60]


def test_nao_alcanca_o_futuro_nem_outro_plano_nem_a_pulada(cliente):
    casos = [(_meta(1), 404), (_meta(-1, plano="Velho"), 404), (999999, 404), (_meta(status=StatusMeta.PULADA), 409)]
    for m, esperado in casos:
        assert cliente.post(ROTA, headers=CHAVE, json={"id": m}).status_code == esperado
    with SessionLocal() as db:
        assert db.query(Sessao).count() == 0
        assert db.query(Meta).filter_by(status=StatusMeta.CONCLUIDA).count() == 0


@pytest.mark.parametrize("corpo", [{}, {"id": "x"}, {"id": 0}, {"id": 2**40}, {"id": 1, "minutos": 0},
                                   {"id": 1, "minutos": 601}, {"id": 1, "minutos": -5}])
def test_dado_invalido_e_422(cliente, corpo):
    assert cliente.post(ROTA, headers=CHAVE, json=corpo).status_code == 422


def test_a_porta(cliente, monkeypatch):
    m = _meta()
    monkeypatch.setattr(settings, "cron_token", "a-do-cron")
    for cabecalho in [{}, {"X-Tutory-Token": "errada"}, {"X-Tutory-Token": "a-do-cron"}, {"X-Tutory-Cron": "a-do-bot"}]:
        # com corpo invalido tambem: sem a chave nao se descobre o formato
        assert cliente.post(ROTA, headers=cabecalho, json={"id": m}).status_code == 401
        assert cliente.post(ROTA, headers=cabecalho, json={}).status_code == 401
    monkeypatch.setattr(settings, "bot_token", "")
    assert cliente.post(ROTA, headers={"X-Tutory-Token": ""}, json={"id": m}).status_code == 404
    assert _estado(m)[0] == StatusMeta.PENDENTE
