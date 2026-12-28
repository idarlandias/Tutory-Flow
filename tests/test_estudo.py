"""Estudo ativo: flashcards com repeticao espacada e mini-simulado.

O que protege o usuario aqui:
  - o cartao volta no dia certo (errou: hoje; acertou: cada vez mais longe);
  - a alternativa marcada na tela e a que vale, mesmo embaralhada;
  - "dominado" so vem com 80% no ULTIMO mini-simulado;
  - questao errada vai para o caderno com a resposta certa e a base, sem
    duplicar quando se erra de novo.
"""
from __future__ import annotations

import random
from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from markupsafe import escape
from sqlalchemy import select

from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import (
    Assunto,
    CartaoEstudo,
    Disciplina,
    Edital,
    Erro,
    Meta,
    Plano,
    ProvaEstudo,
    StatusMeta,
    TipoMeta,
)
from app.services import conteudo as acervo
from app.services import estudo, trilha
from app.services.conteudo import LETRAS

CTB = "ctb-normas-de-circulacao"
HOJE = date(2027, 1, 4)


@pytest.fixture()
def ctb():
    return acervo.por_chave(CTB)


@pytest.fixture()
def plano_ctb(db, ctb):
    """Plano minimo cujo edital tem o assunto do conteudo, com o mesmo nome."""
    ed = Edital(nome="Edital Estudo", banca="B", data_prova=date(2027, 3, 20))
    disciplina = Disciplina(edital=ed, nome="CTB", peso=1, ordem=0)
    assunto = Assunto(disciplina=disciplina, nome=ctb.assunto, ordem=0, horas_teoria=1)
    outro = Assunto(disciplina=disciplina, nome="Assunto sem conteudo", ordem=1, horas_teoria=1)
    plano = Plano(edital=ed, nome="Plano Estudo", data_inicio=HOJE, ativo=True,
                  minutos_seg=120, minutos_ter=120, minutos_qua=120, minutos_qui=120,
                  minutos_sex=120, minutos_sab=120, minutos_dom=0)
    db.add_all([ed, disciplina, assunto, outro, plano])
    db.flush()
    teoria = Meta(plano_id=plano.id, assunto_id=assunto.id, tipo=TipoMeta.TEORIA,
                  data=HOJE, minutos=60)
    exercicio = Meta(plano_id=plano.id, assunto_id=assunto.id, tipo=TipoMeta.EXERCICIO,
                     data=HOJE, minutos=30)
    db.add_all([teoria, exercicio])
    db.commit()
    return {"plano": plano, "assunto": assunto, "teoria": teoria, "exercicio": exercicio}


def _responder_tudo(db, prova: ProvaEstudo, erradas: int = 0) -> None:
    """Marca a certa em todas, menos nas `erradas` primeiras."""
    for r in prova.respostas:
        certa = acervo.questao(r.questao_chave).correta
        if r.ordem <= erradas:
            letra = next(outra for outra in LETRAS if outra != certa)
        else:
            letra = certa
        estudo.marcar(db, prova, r.ordem, r.embaralho.index(letra))


# -------------------------------------------------------------- flashcards
def test_cartao_novo_entra_na_fila_e_some_quando_acerta(db, ctb):
    fila = estudo.fila_de_cartoes(db, [ctb], HOJE)
    assert [c.chave for c in fila] == [c.chave for c in ctb.cartoes], "novos na ordem do arquivo"

    estado = estudo.responder_cartao(db, fila[0].chave, estudo.ACERTEI, HOJE)
    assert (estado.caixa, estado.proxima) == (1, HOJE + timedelta(days=1))
    assert fila[0].chave not in {c.chave for c in estudo.fila_de_cartoes(db, [ctb], HOJE)}
    # no dia seguinte ele vence e vem ANTES dos novos
    amanha = estudo.fila_de_cartoes(db, [ctb], HOJE + timedelta(days=1))
    assert amanha[0].chave == fila[0].chave


def test_acertos_seguidos_espacam_1_3_7_14_30_dias(db, ctb):
    chave = ctb.cartoes[0].chave
    dia = HOJE
    for esperado in (1, 3, 7, 14, 30, 30):  # a ultima caixa e o teto
        estado = estudo.responder_cartao(db, chave, estudo.ACERTEI, dia)
        assert estado.proxima == dia + timedelta(days=esperado)
        dia = estado.proxima
    assert estado.caixa == 5 and estado.acertos == 6 and estado.vistas == 6


def test_errar_devolve_o_cartao_para_hoje_e_dificil_nao_avanca(db, ctb):
    chave = ctb.cartoes[0].chave
    for _ in range(3):
        estudo.responder_cartao(db, chave, estudo.ACERTEI, HOJE)  # caixa 3
    dificil = estudo.responder_cartao(db, chave, estudo.DIFICIL, HOJE)
    assert (dificil.caixa, dificil.proxima) == (3, HOJE + timedelta(days=7))

    errou = estudo.responder_cartao(db, chave, estudo.ERREI, HOJE)
    assert (errou.caixa, errou.proxima) == (0, HOJE)
    # cartao novo marcado como dificil nao fica preso em "hoje"
    novo = estudo.responder_cartao(db, ctb.cartoes[1].chave, estudo.DIFICIL, HOJE)
    assert (novo.caixa, novo.proxima) == (1, HOJE + timedelta(days=1))


def test_cartao_errado_hoje_volta_no_fim_da_rodada(db, ctb):
    """Errou agora: o cartao nao reaparece em seguida, e sim depois dos que
    ainda faltam."""
    primeiro = ctb.cartoes[0].chave
    estudo.responder_cartao(db, primeiro, estudo.ERREI, date.today())
    fila = estudo.fila_de_cartoes(db, [ctb], date.today())
    assert fila[0].chave == ctb.cartoes[1].chave
    assert fila[-1].chave == primeiro
    assert len(fila) == len(ctb.cartoes)


def test_revisao_geral_so_traz_cartao_vencido(db, ctb):
    assert estudo.fila_de_cartoes(db, acervo.todos(), HOJE, com_novos=False) == []
    assert estudo.cartoes_para_hoje(db, HOJE) == 0
    estudo.responder_cartao(db, ctb.cartoes[0].chave, estudo.ACERTEI, HOJE)
    assert estudo.cartoes_para_hoje(db, HOJE) == 0
    assert estudo.cartoes_para_hoje(db, HOJE + timedelta(days=1)) == 1
    # chave que saiu do acervo nao conta nem quebra
    db.add(CartaoEstudo(chave="assunto-apagado/c01", caixa=1, proxima=HOJE))
    db.flush()
    assert estudo.cartoes_para_hoje(db, HOJE + timedelta(days=1)) == 1


def test_resposta_invalida_ou_cartao_inexistente_sao_recusados(db, ctb):
    with pytest.raises(ValueError):
        estudo.responder_cartao(db, ctb.cartoes[0].chave, "talvez", HOJE)
    with pytest.raises(KeyError):
        estudo.responder_cartao(db, "nao-existe/c01", estudo.ACERTEI, HOJE)


def test_situacao_dos_cartoes_conta_novos_vencidos_e_aprendidos(db, ctb):
    total = len(ctb.cartoes)
    assert estudo.situacao_dos_cartoes(db, ctb, HOJE) == {
        "total": total, "novos": total, "para_hoje": 0, "aprendidos": 0,
    }
    chave = ctb.cartoes[0].chave
    for _ in range(3):
        estudo.responder_cartao(db, chave, estudo.ACERTEI, HOJE)
    estudo.responder_cartao(db, ctb.cartoes[1].chave, estudo.ERREI, HOJE)
    assert estudo.situacao_dos_cartoes(db, ctb, HOJE) == {
        "total": total, "novos": total - 2, "para_hoje": 1, "aprendidos": 1,
    }


# ----------------------------------------------------------- mini-simulado
def test_mini_sorteia_10_questoes_diferentes_com_alternativas_embaralhadas(db, ctb):
    prova = estudo.iniciar_mini(db, ctb, sorteio=random.Random(7))
    assert len(prova.respostas) == 10 == prova.total
    assert len({r.questao_chave for r in prova.respostas}) == 10
    assert all(sorted(r.embaralho) == list(LETRAS) for r in prova.respostas)
    assert any(r.embaralho != LETRAS for r in prova.respostas), "nada foi embaralhado"
    outra = estudo.iniciar_mini(db, ctb, sorteio=random.Random(8))
    assert [r.questao_chave for r in outra.respostas] != [r.questao_chave for r in prova.respostas]


def test_mini_com_quatro_alternativas_embaralha_e_marca_so_as_quatro(db, ctb):
    """Questao A-D (prova de Jaguaribe): o embaralho tem quatro letras e a
    quinta posicao nao existe na tela, entao nao pode ser marcada."""
    from dataclasses import replace

    def quatro(q):
        erradas = [a for a in q.alternativas if a != q.certa][:3]
        return replace(q, alternativas=(*erradas, q.certa), correta="D")

    curto = replace(ctb, questoes=tuple(quatro(q) for q in ctb.questoes))
    prova = estudo.iniciar_mini(db, curto, sorteio=random.Random(7))
    assert all(sorted(r.embaralho) == list("ABCD") for r in prova.respostas)
    r = prova.respostas[0]
    estudo.marcar(db, prova, r.ordem, 3)
    assert r.marcada == r.embaralho[3]
    with pytest.raises(ValueError):
        estudo.marcar(db, prova, r.ordem, 4)


def test_alternativa_marcada_na_tela_e_a_que_vale(db, ctb):
    """A tela mostra as alternativas na ordem sorteada; o que se grava e a
    letra original. Trocar as duas coisas daria gabarito errado em silencio."""
    prova = estudo.iniciar_mini(db, ctb, sorteio=random.Random(3))
    r = prova.respostas[0]
    questao = acervo.questao(r.questao_chave)
    for posicao, letra in enumerate(r.embaralho):
        estudo.marcar(db, prova, r.ordem, posicao)
        assert r.marcada == letra
        assert questao.alternativas[LETRAS.index(r.marcada)] == questao.alternativas[LETRAS.index(letra)]
    with pytest.raises(ValueError):
        estudo.marcar(db, prova, r.ordem, 5)
    with pytest.raises(ValueError):
        estudo.marcar(db, prova, 99, 0)


def test_entregar_corrige_e_80_por_cento_passa(db, ctb):
    oito = estudo.iniciar_mini(db, ctb, sorteio=random.Random(1))
    _responder_tudo(db, oito, erradas=2)
    estudo.entregar(db, oito)
    assert (oito.acertos, oito.total) == (8, 10) and estudo.passou(oito)

    sete = estudo.iniciar_mini(db, ctb, sorteio=random.Random(2))
    _responder_tudo(db, sete, erradas=3)
    estudo.entregar(db, sete)
    assert sete.acertos == 7 and not estudo.passou(sete)
    # depois de entregue nao muda mais
    with pytest.raises(ValueError):
        estudo.marcar(db, sete, 1, 0)
    assert estudo.entregar(db, sete) == 0 and sete.acertos == 7


def test_em_branco_conta_como_erro(db, ctb):
    prova = estudo.iniciar_mini(db, ctb, sorteio=random.Random(4))
    estudo.entregar(db, prova)
    assert prova.acertos == 0 and all(r.correta is False for r in prova.respostas)


def test_erros_vao_para_o_caderno_com_a_certa_e_a_base_sem_duplicar(db, ctb, plano_ctb):
    plano, assunto = plano_ctb["plano"], plano_ctb["assunto"]
    prova = estudo.iniciar_mini(db, ctb, meta_id=plano_ctb["exercicio"].id, sorteio=random.Random(5))
    _responder_tudo(db, prova, erradas=3)
    assert estudo.entregar(db, prova, plano) == 3

    erros = db.scalars(select(Erro).where(Erro.plano_id == plano.id)).all()
    assert len(erros) == 3 and {e.assunto_id for e in erros} == {assunto.id}
    assert {e.meta_id for e in erros} == {plano_ctb["exercicio"].id}
    primeira = acervo.questao(prova.respostas[0].questao_chave)
    erro = next(e for e in erros if e.questao == primeira.enunciado[:300])
    assert primeira.certa in erro.anotacao and primeira.base in erro.anotacao

    # mesma prova (mesmo sorteio), mesmos erros: o caderno nao duplica
    de_novo = estudo.iniciar_mini(db, ctb, sorteio=random.Random(5))
    _responder_tudo(db, de_novo, erradas=3)
    assert estudo.entregar(db, de_novo, plano) == 0
    assert db.query(Erro).count() == 3
    # erro ja revisto pode voltar ao caderno se errar outra vez
    erro.revisado_em = datetime.now()
    db.flush()
    terceira = estudo.iniciar_mini(db, ctb, sorteio=random.Random(5))
    _responder_tudo(db, terceira, erradas=3)
    assert estudo.entregar(db, terceira, plano) == 1


def test_sem_plano_ou_sem_o_assunto_no_plano_corrige_e_nao_quebra(db, ctb, plano):
    """`plano` (do conftest) nao tem o assunto do conteudo: a prova e
    corrigida e nada vai para o caderno."""
    for alvo in (None, plano):
        prova = estudo.iniciar_mini(db, ctb, sorteio=random.Random(6))
        _responder_tudo(db, prova, erradas=4)
        assert estudo.entregar(db, prova, alvo) == 0
        assert prova.acertos == 6
    assert db.query(Erro).count() == 0


# ------------------------------------------------------- trilha: dominado
def test_estado_do_assunto_obedece_ao_ultimo_mini():
    E = trilha.estado_do_assunto
    # teoria completa: o mini manda, mesmo contra a soma de questoes antigas
    assert E(60, 60, 0, 0, mini=True) == trilha.DOMINADO
    assert E(60, 60, 50, 50, mini=False) == trilha.REFORCAR
    # sem mini entregue, vale a regra das questoes registradas (historico)
    assert E(60, 60, 9, 10) == trilha.DOMINADO
    assert E(60, 60, 0, 0) == trilha.FALTA_TREINAR
    # teoria incompleta nunca e dominado, nem com mini perfeito
    assert E(30, 60, 0, 0, mini=True) == trilha.EM_ESTUDO
    assert E(0, 60, 0, 0, mini=False) == trilha.EM_ESTUDO
    assert E(0, 60, 0, 0) == trilha.NAO_INICIADO


def test_trilha_marca_dominado_so_depois_do_mini_com_80(db, ctb, plano_ctb):
    plano = plano_ctb["plano"]

    def estado() -> str:
        itens = trilha.panorama(db, plano, HOJE)["etapas"][0]["itens"]
        return next(i for i in itens if i["assunto"].nome == ctb.assunto)["estado"]

    assert estado() == trilha.NAO_INICIADO
    plano_ctb["teoria"].status = StatusMeta.CONCLUIDA
    db.flush()
    assert estado() == trilha.FALTA_TREINAR, "so ler nao domina"

    ruim = estudo.iniciar_mini(db, ctb, sorteio=random.Random(1))
    _responder_tudo(db, ruim, erradas=3)
    estudo.entregar(db, ruim, plano)
    assert estado() == trilha.REFORCAR

    aberta = estudo.iniciar_mini(db, ctb, sorteio=random.Random(2))  # nao entregue
    assert estado() == trilha.REFORCAR, "prova em aberto nao conta"
    _responder_tudo(db, aberta, erradas=2)
    estudo.entregar(db, aberta, plano)
    assert estado() == trilha.DOMINADO

    pior = estudo.iniciar_mini(db, ctb, sorteio=random.Random(3))
    _responder_tudo(db, pior, erradas=5)
    estudo.entregar(db, pior, plano)
    assert estado() == trilha.REFORCAR, "vale o ultimo, nao o melhor"

    item = trilha.panorama(db, plano, HOJE)["etapas"][0]["itens"]
    sem = next(i for i in item if i["assunto"].nome == "Assunto sem conteudo")
    assert sem["conteudo"] is None and sem["mini"] is None


# -------------------------------------------------------------------- HTTP
@pytest.fixture(scope="module")
def cliente():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with TestClient(app) as c:
        yield c


def _plano_da_trilha(cliente) -> None:
    with SessionLocal() as db:
        edital = db.scalars(select(Edital).where(Edital.nome.like("%Trilha%"))).one().id
    r = cliente.post(
        "/planos",
        data={
            "edital_id": edital, "nome": "Tres provas", "data_inicio": date.today().isoformat(),
            "ordem": "trilha", "minimo_semanal": "true", "revisao": "enxuta",
            **{f"minutos_{d}": 180 for d in ("seg", "ter", "qua", "qui", "sex", "sab", "dom")},
        },
        follow_redirects=False,
    )
    assert r.status_code == 303


def test_telas_de_estudo_abrem_sem_plano(cliente):
    r = cliente.get("/estudo")
    assert r.status_code == 200
    for c in acervo.todos():
        assert f'href="/estudo/{c.chave}"' in r.text
        assert cliente.get(f"/estudo/{c.chave}").status_code == 200
        assert cliente.get(f"/estudo/{c.chave}/cartoes").status_code == 200
    assert cliente.get("/estudo/revisar").status_code == 200
    assert cliente.get("/estudo/nao-existe").status_code == 404
    assert cliente.get("/estudo/nao-existe/cartoes").status_code == 404
    assert cliente.post("/estudo/nao-existe/mini").status_code == 404
    assert cliente.get("/estudo/prova/999").status_code == 404


def test_resumo_mostra_a_base_de_cada_ponto_e_a_fonte(cliente, ctb):
    html = cliente.get(f"/estudo/{CTB}").text
    assert "art. 29, III" in html and "art. 61, § 1º, I" in html
    assert ctb.fonte_url in html and "Conferido em" in html
    portugues = cliente.get("/estudo/portugues-interpretacao-de-textos").text
    assert "Extrapolação" in portugues


def test_flashcard_pelo_navegador_com_e_sem_htmx(cliente, ctb):
    primeira = ctb.cartoes[0]
    html = cliente.get(f"/estudo/{CTB}/cartoes").text
    assert primeira.frente in html and "Mostrar resposta" in html

    # com HTMX: devolve so o cartao seguinte
    r = cliente.post(
        "/estudo/cartoes/responder",
        data={"chave": primeira.chave, "resultado": "acertei", "escopo": CTB},
        headers={"HX-Request": "true"},
    )
    assert r.status_code == 200 and "<html" not in r.text
    assert ctb.cartoes[1].frente in r.text and 'id="cartao-da-vez"' in r.text

    # sem HTMX: redireciona para a mesma tela
    r = cliente.post(
        "/estudo/cartoes/responder",
        data={"chave": ctb.cartoes[1].chave, "resultado": "errei", "escopo": CTB},
        follow_redirects=False,
    )
    assert r.status_code == 303 and r.headers["location"] == f"/estudo/{CTB}/cartoes"

    assert cliente.post(
        "/estudo/cartoes/responder",
        data={"chave": primeira.chave, "resultado": "talvez", "escopo": CTB},
    ).status_code == 422
    assert cliente.post(
        "/estudo/cartoes/responder",
        data={"chave": "nao-existe/c01", "resultado": "errei", "escopo": CTB},
    ).status_code == 404
    with SessionLocal() as db:
        assert db.query(CartaoEstudo).count() == 2
    # o que errou hoje aparece na revisao do dia e no aviso da tela Estudo
    assert ctb.cartoes[1].frente in cliente.get("/estudo/revisar").text
    assert "1 cartão vence hoje" in cliente.get("/estudo").text


def test_mini_simulado_completo_ate_dominar_na_trilha(cliente, ctb):
    _plano_da_trilha(cliente)
    with SessionLocal() as db:
        plano = db.scalars(select(Plano).where(Plano.ativo.is_(True))).one()
        metas = db.scalars(
            select(Meta).join(Assunto).where(Meta.plano_id == plano.id, Assunto.nome == ctb.assunto)
        ).all()
        teorias = [m.id for m in metas if m.tipo == TipoMeta.TEORIA]
        exercicio = next(m.id for m in metas if m.tipo == TipoMeta.EXERCICIO)
    assert teorias

    # o cartao da meta de exercicio oferece o mini; a trilha oferece "Estudar"
    assert f'href="/estudo/{CTB}"' in cliente.get("/trilha").text

    r = cliente.post(f"/estudo/{CTB}/mini", data={"meta": exercicio}, follow_redirects=False)
    assert r.status_code == 303
    destino = r.headers["location"]
    prova_id = int(destino.rsplit("/", 1)[1])
    # abrir de novo retoma a mesma prova, nao cria outra
    r = cliente.post(f"/estudo/{CTB}/mini", follow_redirects=False)
    assert r.headers["location"] == destino

    tela = cliente.get(destino)
    assert tela.status_code == 200 and "Questão 1 de 10" in tela.text
    assert "Gabarito comentado" not in tela.text, "gabarito só depois da entrega"
    assert "Por quê" not in tela.text and 'class="alt fim' not in tela.text, "sem correcao antes da resposta"

    with SessionLocal() as db:
        prova = db.get(ProvaEstudo, prova_id)
        plano_resposta = [
            (r.ordem, r.embaralho.index(acervo.questao(r.questao_chave).correta), r.embaralho)
            for r in prova.respostas
        ]
    for ordem, posicao_certa, _ in plano_resposta:
        posicao = (posicao_certa + 1) % 5 if ordem <= 2 else posicao_certa  # erra as 2 primeiras
        r = cliente.post(
            f"/estudo/prova/{prova_id}/responder",
            data={"ordem": ordem, "posicao": posicao},
            follow_redirects=False,
        )
        assert r.status_code == 303
    # respondeu a ultima: fica nela, corrigida, com o botao do resultado
    assert r.headers["location"].endswith("?q=10")
    assert "Ver o resultado" in cliente.get(r.headers["location"]).text
    assert cliente.post(
        f"/estudo/prova/{prova_id}/responder", data={"ordem": 1, "posicao": 9}
    ).status_code == 422

    r = cliente.post(f"/estudo/prova/{prova_id}/entregar", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].endswith("?caderno=2")
    resultado = cliente.get(r.headers["location"]).text
    assert "Passou" in resultado and "80%" in resultado and "Gabarito comentado" in resultado
    assert "2 erros foram" in resultado
    assert f'hx-post="/metas/{exercicio}/concluir"' in resultado, "oferece concluir a meta"
    assert 'name="minutos" value="1"' in resultado, "registra o tempo gasto de verdade"
    # prova que ficou aberta por dois dias nao vira 48h de estudo na meta
    with SessionLocal() as db:
        prova = db.get(ProvaEstudo, prova_id)
        prova.criada_em = prova.concluida_em - timedelta(days=2)
        previsto = db.get(Meta, exercicio).minutos
        db.commit()
    assert f'name="minutos" value="{previsto}"' in cliente.get(f"/estudo/prova/{prova_id}").text
    with SessionLocal() as db:
        chaves = [r.questao_chave for r in db.get(ProvaEstudo, prova_id).respostas]
    for chave in chaves:
        q = acervo.questao(chave)
        assert q.base in resultado and q.trecho[:40] in resultado

    # responder ou entregar de novo nao muda prova entregue
    cliente.post(f"/estudo/prova/{prova_id}/responder", data={"ordem": 1, "posicao": 0})
    cliente.post(f"/estudo/prova/{prova_id}/entregar")
    with SessionLocal() as db:
        prova = db.get(ProvaEstudo, prova_id)
        assert (prova.acertos, prova.total) == (8, 10)
        assert db.query(Erro).count() == 2

    # teoria ainda pendente: em estudo. Concluida a teoria: dominado.
    def estado() -> str:
        with SessionLocal() as db:
            plano = db.scalars(select(Plano).where(Plano.ativo.is_(True))).one()
            for etapa in trilha.panorama(db, plano)["etapas"]:
                for item in etapa["itens"]:
                    if item["assunto"].nome == ctb.assunto:
                        return item["estado"]
        raise AssertionError("assunto nao esta na trilha")

    assert estado() == trilha.EM_ESTUDO
    for meta_id in teorias:
        assert cliente.post(f"/metas/{meta_id}/concluir", data={"minutos": 60}).status_code == 200
    assert estado() == trilha.DOMINADO
    assert "mini-simulado 8/10" in cliente.get("/trilha").text

    # concluir a meta de exercicio com o resultado registra as questoes
    r = cliente.post(
        f"/metas/{exercicio}/concluir",
        data={"minutos": 30, "acertos": 8, "total_questoes": 10},
    )
    assert r.status_code == 200 and "8/10" in r.text
    assert f'hx-post="/metas/{exercicio}/concluir"' not in cliente.get(f"/estudo/prova/{prova_id}").text


def _abrir(cliente, chave=CTB) -> tuple[int, list[tuple[int, int, str]]]:
    """Abre um quiz: (id, [(ordem, posicao da certa, chave da questao)])."""
    r = cliente.post(f"/estudo/{chave}/mini", follow_redirects=False)
    prova_id = int(r.headers["location"].rsplit("/", 1)[1])
    with SessionLocal() as db:
        return prova_id, [
            (x.ordem, x.embaralho.index(acervo.questao(x.questao_chave).correta), x.questao_chave)
            for x in db.get(ProvaEstudo, prova_id).respostas
        ]


def _marcar(cliente, prova_id, ordem, posicao):
    return cliente.post(f"/estudo/prova/{prova_id}/responder", data={"ordem": ordem, "posicao": posicao})


def test_quiz_corrige_na_hora_e_a_primeira_resposta_e_a_que_vale(cliente):
    prova_id, gabarito = _abrir(cliente)
    ordem, certa, chave = gabarito[0]
    questao = acervo.questao(chave)
    errada = (certa + 1) % len(questao.alternativas)
    tela = _marcar(cliente, prova_id, ordem, errada).text
    assert "Errada" in tela and f"A certa é {LETRAS[certa]}" in tela and "a que você marcou" in tela
    # o comentario de cada alternativa esta la, e o de cada uma junto dela
    for letra, texto in zip(questao.letras, questao.alternativas):
        i = tela.index(f'<p class="diz">{escape(texto)}')
        assert str(escape(questao.comentario(letra))) in tela[i:tela.index("</li>", i)]
    assert str(escape(questao.explicacao)) in tela and f"?q={ordem + 1}" in tela
    assert 'name="posicao"' not in tela, "respondida nao oferece marcar de novo"
    # com o gabarito na tela, trocar nao vale
    _marcar(cliente, prova_id, ordem, certa)
    with SessionLocal() as db:
        marcada = db.get(ProvaEstudo, prova_id).respostas[0]
        assert marcada.embaralho.index(marcada.marcada) == errada
    ordem, certa, _ = gabarito[1]
    assert "Certa!" in _marcar(cliente, prova_id, ordem, certa).text
    # saiu e voltou: abre na primeira em branco
    assert "Questão 3 de 10" in cliente.get(f"/estudo/prova/{prova_id}").text
    assert f'href="/estudo/prova/{prova_id}"' in cliente.get("/estudo").text, "Estudo oferece continuar"
    cliente.post(f"/estudo/prova/{prova_id}/entregar")


def test_refazer_so_as_erradas_nao_mexe_no_dominado(cliente):
    prova_id, gabarito = _abrir(cliente)
    for ordem, certa, _ in gabarito:
        _marcar(cliente, prova_id, ordem, certa if ordem > 4 else (certa + 1) % 5)
    # refazer antes de entregar nao abre nada
    r = cliente.post(f"/estudo/prova/{prova_id}/refazer", follow_redirects=False)
    assert r.headers["location"] == f"/estudo/prova/{prova_id}"
    resultado = cliente.post(f"/estudo/prova/{prova_id}/entregar").text
    assert "Ainda não passou" in resultado and "Refazer as 4 que errei" in resultado
    assert "faltaram 2 acertos" in resultado

    r = cliente.post(f"/estudo/prova/{prova_id}/refazer", follow_redirects=False)
    nova = int(r.headers["location"].rsplit("/", 1)[1])
    with SessionLocal() as db:
        prova = db.get(ProvaEstudo, nova)
        assert prova.tipo == estudo.ERROS and prova.total == 4
        assert {x.questao_chave for x in prova.respostas} == {c for o, _, c in gabarito if o <= 4}
        certas = [(x.ordem, x.embaralho.index(acervo.questao(x.questao_chave).correta)) for x in prova.respostas]
    for ordem, certa in certas:
        _marcar(cliente, nova, ordem, certa)
    assert "Zerou os erros!" in cliente.post(f"/estudo/prova/{nova}/entregar").text
    with SessionLocal() as db:
        # 4 de 4 na rodada de erros nao vira "dominado": vale o quiz de 6 em 10
        ultima = estudo.ultimas_provas(db)[CTB]
        assert ultima.id == prova_id and not estudo.passou(ultima)


def test_hoje_e_cartao_da_meta_levam_ao_estudo(cliente, ctb):
    """Depende do plano criado no teste anterior."""
    with SessionLocal() as db:
        plano = db.scalars(select(Plano).where(Plano.ativo.is_(True))).one()
        meta = db.scalars(
            select(Meta).join(Assunto)
            .where(Meta.plano_id == plano.id, Assunto.nome.in_([c.assunto for c in acervo.todos()]),
                   Meta.status == StatusMeta.PENDENTE)
            .order_by(Meta.data)
        ).first()
        assert meta is not None
        dia, chave = meta.data, acervo.por_assunto(meta.assunto.nome).chave
    html = cliente.get(f"/?dia={dia}").text
    assert f'href="/estudo/{chave}"' in html
    assert 'href="/estudo/revisar"' in html, "o cartão errado no teste de flashcards vence hoje"

    # meta de exercicio pendente de um assunto com conteudo: o cartao abre o
    # mini ja ligado a meta, para o resultado poder conclui-la
    with SessionLocal() as db:
        plano = db.scalars(select(Plano).where(Plano.ativo.is_(True))).one()
        exercicio = db.scalars(
            select(Meta).join(Assunto)
            .where(Meta.plano_id == plano.id, Meta.tipo == TipoMeta.EXERCICIO,
                   Meta.status == StatusMeta.PENDENTE,
                   Assunto.nome.in_([c.assunto for c in acervo.todos()]))
            .order_by(Meta.data)
        ).first()
        assert exercicio is not None
        dia, meta_id = exercicio.data, exercicio.id
        chave = acervo.por_assunto(exercicio.assunto.nome).chave
    html = cliente.get(f"/?dia={dia}").text
    assert f'action="/estudo/{chave}/mini"' in html
    assert f'name="meta" value="{meta_id}"' in html
    r = cliente.post(f"/estudo/{chave}/mini", data={"meta": meta_id}, follow_redirects=False)
    with SessionLocal() as db:
        assert db.get(ProvaEstudo, int(r.headers["location"].rsplit("/", 1)[1])).meta_id == meta_id


# ------------------------------------------------- conteudo de pacote (varios assuntos)
def test_erro_de_pacote_vai_para_o_assunto_que_o_plano_tem(db):
    """O pacote "infracoes" cobre tres assuntos do edital. Num plano que so
    tem o segundo deles, o erro cai nele — nao se perde por o principal faltar."""
    pacote = acervo.por_chave("pacote-infracoes")
    assert pacote.tambem, "o teste precisa de um conteudo com mais de um assunto"
    ed = Edital(nome="Edital Pacote", banca="B", data_prova=date(2027, 3, 20))
    disciplina = Disciplina(edital=ed, nome="CTB", peso=1, ordem=0)
    assunto = Assunto(disciplina=disciplina, nome=pacote.tambem[0], ordem=0, horas_teoria=1)
    plano = Plano(edital=ed, nome="Plano Pacote", data_inicio=HOJE, ativo=True,
                  minutos_seg=120, minutos_ter=120, minutos_qua=120, minutos_qui=120,
                  minutos_sex=120, minutos_sab=120, minutos_dom=0)
    db.add_all([ed, disciplina, assunto, plano])
    db.commit()
    prova = estudo.iniciar_mini(db, pacote, sorteio=random.Random(1))
    _responder_tudo(db, prova, erradas=2)
    assert estudo.entregar(db, prova, plano) == 2
    erros = db.scalars(select(Erro).where(Erro.plano_id == plano.id)).all()
    assert {e.assunto_id for e in erros} == {assunto.id}
