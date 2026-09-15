"""Cronograma do concurso e a regra de urgencia.

O que importa testar nao e a data em si — e a regra que decide a cor. Errar
a cor e pior que nao ter a tela: um prazo pintado de cinza e um prazo perdido.
"""
from __future__ import annotations

from datetime import date, datetime

import pytest
from fastapi.testclient import TestClient

from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import Edital, EventoCronograma, ItemChecklist
from app.services import cronograma as motor

HOJE = date(2026, 9, 15)


def _evento(**kw):
    base = dict(item=1, titulo="Teste", inicio=HOJE, fim=None, acao=False)
    base.update(kw)
    return EventoCronograma(**base)


def test_prazo_aberto_que_fecha_logo_fica_critico():
    e = _evento(titulo="Inscricao", inicio=date(2026, 9, 4), fim=date(2026, 9, 21), acao=True)
    l = motor.linha(e, HOJE)
    assert l.situacao == "aberto"
    assert l.dias == 6
    assert l.nivel == "critico"
    assert "fecha em 6 dias" in l.frase


def test_divulgacao_nunca_alarma_por_mais_perto_que_esteja():
    """Nao ha prazo a perder numa divulgacao de resultado — chegar um dia
    depois nao custa nada. Pintar de vermelho gastaria a atencao a toa."""
    e = _evento(titulo="Resultado preliminar", inicio=date(2026, 9, 16), acao=False)
    l = motor.linha(e, HOJE)
    assert l.dias == 1
    assert l.nivel == "aguardando"
    assert l.frase == "amanha"


def test_acao_futura_proxima_fica_critica_e_distante_nao():
    perto = motor.linha(_evento(inicio=date(2026, 9, 20), acao=True), HOJE)
    medio = motor.linha(_evento(inicio=date(2026, 10, 1), acao=True), HOJE)
    longe = motor.linha(_evento(inicio=date(2026, 11, 29), acao=True), HOJE)
    assert perto.nivel == "critico"
    assert medio.nivel == "atencao"
    assert longe.nivel == "aguardando"


def test_ultimo_dia_da_janela_avisa_em_maiuscula():
    e = _evento(inicio=date(2026, 9, 1), fim=HOJE, acao=True)
    assert motor.linha(e, HOJE).frase == "ULTIMO DIA"


def test_encerrado_quando_a_janela_ja_fechou():
    e = _evento(inicio=date(2026, 9, 1), fim=date(2026, 9, 10), acao=True)
    l = motor.linha(e, HOJE)
    assert l.situacao == "encerrado"
    assert l.nivel == "encerrado"


def test_urgentes_saem_do_mais_apertado_para_o_menos():
    ed = Edital(nome="x")
    ed.cronograma = [
        _evento(item=1, titulo="Documentos", inicio=date(2026, 9, 4), fim=date(2026, 9, 25), acao=True),
        _evento(item=2, titulo="Inscricao", inicio=date(2026, 9, 4), fim=date(2026, 9, 21), acao=True),
        _evento(item=3, titulo="Divulgacao", inicio=date(2026, 9, 18), acao=False),
    ]
    a = motor.agenda(ed, HOJE)
    assert [x.evento.titulo for x in a["urgentes"]] == ["Inscricao", "Documentos"]
    # a divulgacao nao entra em urgentes nem sendo mais proxima que os 25/09
    assert all(x.evento.acao for x in a["urgentes"])
    assert a["acoes_restantes"] == 2


@pytest.fixture(scope="module")
def cliente():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with TestClient(app) as c:
        with SessionLocal() as db:
            ed = db.query(Edital).filter(Edital.nome.like("%Jaguaribe%")).first()
            edital_id = (ed or db.query(Edital).first()).id
        c.post(
            "/planos",
            data={
                "edital_id": edital_id,
                "nome": "Plano Cronograma",
                "data_inicio": date.today().isoformat(),
                "minutos_seg": 120, "minutos_ter": 120, "minutos_qua": 120,
                "minutos_qui": 120, "minutos_sex": 120, "minutos_sab": 120,
                "minutos_dom": 0,
            },
            follow_redirects=False,
        )
        yield c


def test_seed_carrega_os_30_itens_do_edital(cliente):
    with SessionLocal() as db:
        ed = db.query(Edital).filter(Edital.nome.like("%Jaguaribe%")).first()
        assert len(ed.cronograma) == 30
        itens = sorted(e.item for e in ed.cronograma)
        assert itens == list(range(1, 31))
        # a prova e a inscricao tem que estar marcadas como acao do candidato
        prova = next(e for e in ed.cronograma if "PROVA OBJETIVA" in e.titulo)
        assert prova.acao and prova.inicio == date(2026, 11, 29)
        insc = next(e for e in ed.cronograma if "INSCRICAO" in e.titulo.upper())
        assert insc.acao and insc.fim == date(2026, 9, 21)


def test_pagina_cronograma_responde(cliente):
    r = cliente.get("/cronograma")
    assert r.status_code == 200
    assert "Cronograma do concurso" in r.text
    # o aviso de que as datas podem mudar nao pode sumir
    assert "provaveis" in r.text or "prováveis" in r.text


# --------------------------------------------------------------- checklist
def test_checklist_carrega_do_seed(cliente):
    with SessionLocal() as db:
        ed = db.query(Edital).filter(Edital.nome.like("%Jaguaribe%")).first()
        por_item = {e.item: e for e in ed.cronograma}
        # 3 certidoes + cobrar FIC + FIC + declaracao + gatilho 22/09 + envio
        assert len(por_item[6].checklist) == 8
        gatilho = next(i for i in por_item[6].checklist if i.titulo.startswith("22/09"))
        assert "boa-fe" in gatilho.detalhe
        titulos = [i.titulo for i in por_item[6].checklist]
        assert any("FIC" in t for t in titulos)
        assert sum(1 for t in titulos if "Certidao negativa" in t) == 3
        # a declaracao de PAD so vale pra quem ja teve cargo publico
        decl = next(i for i in por_item[6].checklist if "PAD" in i.titulo)
        assert decl.condicional
        # o dia da prova tambem tem providencias
        assert len(por_item[15].checklist) == 3


def test_marcar_e_desmarcar_uma_providencia(cliente):
    with SessionLocal() as db:
        ed = db.query(Edital).filter(Edital.nome.like("%Jaguaribe%")).first()
        item = next(
            i for e in ed.cronograma for i in e.checklist if "FIC" in i.titulo
        )
        item_id = item.id
        assert item.feito is False

    r = cliente.post(f"/cronograma/item/{item_id}")
    assert r.status_code == 200
    # a resposta traz o contador fora de banda, para atualizar sem listener
    assert 'id="resumo-checklist"' in r.text
    assert 'hx-swap-oob="true"' in r.text
    with SessionLocal() as db:
        recarregado = db.get(ItemChecklist, item_id)
        assert recarregado.feito is True
        assert recarregado.feito_em is not None

    cliente.post(f"/cronograma/item/{item_id}")
    with SessionLocal() as db:
        recarregado = db.get(ItemChecklist, item_id)
        assert recarregado.feito is False
        # desmarcar limpa a data, senao sobraria "feito em" numa coisa nao feita
        assert recarregado.feito_em is None


def test_providencia_inexistente_devolve_404(cliente):
    assert cliente.post("/cronograma/item/999999").status_code == 404


def test_reimportar_o_edital_nao_apaga_o_que_ja_foi_marcado(cliente):
    """O checklist e a unica coisa do seed que guarda progresso do usuario.
    Reimportar apaga o edital em cascata — o progresso tem que voltar."""
    from pathlib import Path

    from app.config import BASE_DIR
    from app.services.seed import importar_edital

    with SessionLocal() as db:
        ed = db.query(Edital).filter(Edital.nome.like("%Jaguaribe%")).first()
        alvo = next(
            i for e in ed.cronograma if e.item == 6
            for i in e.checklist if "Justica Federal" in i.titulo
        )
        alvo.feito = True
        alvo.feito_em = datetime(2026, 9, 15, 10, 0)
        db.commit()

    caminho = Path(BASE_DIR) / "seeds" / "consulpam-2026-jaguaribe-amt.yaml"
    with SessionLocal() as db:
        importar_edital(db, caminho, sobrescrever=True)

    with SessionLocal() as db:
        ed = db.query(Edital).filter(Edital.nome.like("%Jaguaribe%")).first()
        evento = next(e for e in ed.cronograma if e.item == 6)
        depois = next(i for i in evento.checklist if "Justica Federal" in i.titulo)
        assert depois.feito is True, "o progresso do checklist foi perdido"
        assert depois.feito_em == datetime(2026, 9, 15, 10, 0)
        # e o que NAO estava marcado continua desmarcado
        outro = next(i for i in evento.checklist if "Justica Eleitoral" in i.titulo)
        assert outro.feito is False


def test_progresso_sobrevive_a_insercao_de_item_no_meio(cliente, tmp_path):
    """A chave do restore e o titulo, nao a posicao. Inserir uma providencia
    nova antes das outras nao pode deslocar o que ja estava marcado — esse erro
    seria silencioso e mandaria o progresso para o item errado."""
    from pathlib import Path

    import yaml

    from app.config import BASE_DIR
    from app.services.seed import importar_edital

    original = Path(BASE_DIR) / "seeds" / "consulpam-2026-jaguaribe-amt.yaml"

    with SessionLocal() as db:
        ed = db.query(Edital).filter(Edital.nome.like("%Jaguaribe%")).first()
        evento = next(e for e in ed.cronograma if e.item == 6)
        alvo = next(i for i in evento.checklist if "Justica Eleitoral" in i.titulo)
        alvo.feito = True
        alvo.feito_em = datetime(2026, 9, 15, 9, 0)
        db.commit()

    # mesma seed, com uma providencia extra ANTES das existentes
    dados = yaml.safe_load(original.read_text(encoding="utf-8"))
    ev = next(e for e in dados["cronograma"] if e["item"] == 6)
    ev["checklist"].insert(0, {"titulo": "Providencia inventada no topo"})
    remendada = tmp_path / "seed.yaml"
    remendada.write_text(yaml.safe_dump(dados, allow_unicode=True), encoding="utf-8")

    with SessionLocal() as db:
        importar_edital(db, remendada, sobrescrever=True)

    with SessionLocal() as db:
        ed = db.query(Edital).filter(Edital.nome.like("%Jaguaribe%")).first()
        evento = next(e for e in ed.cronograma if e.item == 6)
        eleitoral = next(i for i in evento.checklist if "Justica Eleitoral" in i.titulo)
        assert eleitoral.feito is True, "o progresso escorregou de item"
        nova = next(i for i in evento.checklist if "inventada" in i.titulo)
        assert nova.feito is False, "a providencia nova herdou uma marcacao alheia"

    # devolve o seed de verdade ao banco
    with SessionLocal() as db:
        importar_edital(db, original, sobrescrever=True)
