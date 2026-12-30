"""Smoke test de ponta a ponta: cria plano, conclui meta, le o painel."""
from __future__ import annotations

from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import Edital, Meta, StatusMeta
from app.routers.deps import plano_ativo


@pytest.fixture(scope="module")
def client():
    # recria as tabelas em vez de apagar o arquivo: no Windows o .db fica
    # travado enquanto outro modulo de teste ainda tem conexao aberta
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with TestClient(app) as c:
        yield c


def test_app_e_instalavel_no_celular(client):
    """Manifest, icones e service worker precisam responder de verdade."""
    manifesto = client.get("/static/manifest.webmanifest")
    assert manifesto.status_code == 200
    dados = manifesto.json()
    assert dados["display"] == "standalone"
    assert dados["start_url"] == "/"
    tamanhos = {icone["sizes"] for icone in dados["icons"]}
    assert {"192x192", "512x512"} <= tamanhos

    for icone in dados["icons"]:
        assert client.get(icone["src"]).status_code == 200

    assert client.get("/favicon.ico").status_code == 200

    sw = client.get("/sw.js")
    assert sw.status_code == 200
    assert "fetch" in sw.text

    # o HTML precisa apontar para o manifest, senao nada disso e usado
    pagina = client.get("/plano/novo").text
    assert 'rel="manifest"' in pagina
    assert 'rel="apple-touch-icon"' in pagina


def test_editais_do_seed_sao_importados(client):
    resposta = client.get("/plano/novo")
    assert resposta.status_code == 200
    # prova feita em 13/09/2026 e sem plano: importada, mas fora da lista de escolha
    with SessionLocal() as db:
        assert db.query(Edital).filter(Edital.nome.like("PPRN 2026%")).count() == 1
    assert "PPRN 2026" not in resposta.text
    assert "Consulpam 2026 - Agente de Trânsito" in resposta.text
    assert "Consulpam 2026 - Guarda Municipal" in resposta.text
    # edital sem data publicada precisa aparecer rotulado, nao em branco
    assert "sem data definida" in resposta.text


def test_fluxo_completo_criar_plano_concluir_meta_e_ver_painel(client):
    with SessionLocal() as db:
        edital = (
            db.query(Edital)
            .filter(Edital.nome == "Consulpam 2026 - Agente de Transito")
            .one()
        )
        edital_id = edital.id
        assert edital.data_prova is None  # edital ainda nao publicado

    criacao = client.post(
        "/planos",
        data={
            "edital_id": edital_id,
            "nome": "Plano Smoke",
            "data_inicio": date.today().isoformat(),
            "minutos_seg": 120,
            "minutos_ter": 120,
            "minutos_qua": 120,
            "minutos_qui": 120,
            "minutos_sex": 120,
            "minutos_sab": 180,
            "minutos_dom": 0,
            "incluir_lei_seca": "true",
        },
        follow_redirects=False,
    )
    assert criacao.status_code == 303

    # o redirect precisa confirmar a criacao: sem isso a tela fica igual
    # a de antes e parece que nada foi gerado
    confirmacao = client.get(criacao.headers["location"])
    assert confirmacao.status_code == 200
    assert "Plano criado" in confirmacao.text
    assert "metas geradas" in confirmacao.text

    hoje = client.get("/")
    assert hoje.status_code == 200
    assert "Metas do dia" in hoje.text
    # o banner so aparece logo apos criar, nao em toda visita
    assert "Plano criado" not in hoje.text

    with SessionLocal() as db:
        plano = plano_ativo(db)
        assert plano is not None
        meta = (
            db.query(Meta)
            .filter(Meta.plano_id == plano.id, Meta.status == StatusMeta.PENDENTE)
            .order_by(Meta.data, Meta.ordem)
            .first()
        )
        meta_id = meta.id
        plano_id = plano.id

    conclusao = client.post(
        f"/metas/{meta_id}/concluir",
        data={"minutos": 55, "acertos": 8, "total_questoes": 10},
    )
    assert conclusao.status_code == 200
    assert "55min registrados" in conclusao.text
    # o painel de KPIs se recarrega por este cabecalho; sem ele os numeros
    # ficam congelados ate a pagina ser recarregada na mao
    assert conclusao.headers.get("HX-Trigger") == "metaConcluida"

    with SessionLocal() as db:
        atualizada = db.get(Meta, meta_id)
        assert atualizada.status == StatusMeta.CONCLUIDA
        revisoes = db.query(Meta).filter(Meta.origem_id == meta_id).count()
        assert revisoes >= 1

    # a faixa de KPIs precisa refletir a conclusao que acabou de acontecer
    kpis = client.get("/fragmentos/resumo-dia")
    assert kpis.status_code == 200
    assert "Sequência" in kpis.text
    assert "55min" in kpis.text

    painel = client.get("/api/desempenho")
    assert painel.status_code == 200
    dados = painel.json()
    assert dados["resumo"]["questoes"] == 10
    assert dados["resumo"]["acertos"] == 8

    replan = client.post(f"/planos/{plano_id}/replanejar")
    assert replan.status_code == 200
    assert "Plano reorganizado" in replan.text

    agenda = client.get("/agenda")
    assert agenda.status_code == 200
    # a semana inteira aparece de uma vez, com a leitura por disciplina e tipo
    assert "Distribuição por disciplina" in agenda.text
    assert "Tipo de estudo" in agenda.text
    assert "Legislação de Trânsito" in agenda.text
    for abreviacao in ("Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"):
        assert abreviacao in agenda.text

    assert client.get("/desempenho").status_code == 200
