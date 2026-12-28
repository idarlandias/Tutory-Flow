"""O metodo de ponta a ponta: a dose, a sessao, a licao e as telas."""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import replace
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import Edital, Meta, Plano, ProvaEstudo, RespostaMetodo, SessaoMetodo, StatusMeta, Volta
from app.services import conteudo as acervo
from app.services import licoes, metodo, pacotes, voltas
from app.services.metodo_fontes import evidencias

MINUTOS = {"seg": 90, "ter": 90, "qua": 90, "qui": 90, "sex": 90, "sab": 180, "dom": 30}


@pytest.fixture()
def cliente():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    pacotes.esquecer()
    with TestClient(app) as c:
        with SessionLocal() as db:
            edital = db.scalar(select(Edital).where(Edital.nome.like("%Trilha%"))).id
        c.post("/planos", data={
            "edital_id": edital, "nome": "Trilha", "data_inicio": date.today().isoformat(), "ordem": "trilha",
            "minimo_semanal": "true", "revisao": "enxuta", **{f"minutos_{d}": m for d, m in MINUTOS.items()}})
        yield c


@pytest.fixture()
def banco(cliente):
    with SessionLocal() as db:
        yield db


def _plano(db) -> Plano:
    return db.scalar(select(Plano).where(Plano.ativo.is_(True)))


# -------------------------------------------------------------------- dose
def test_a_dose_segue_os_pontos_e_nao_zera_ninguem(banco):
    plano = _plano(banco)
    ordem = metodo.fila(plano.edital, metodo.situacao(banco), 180)
    blocos = Counter(a.disciplina.nome for a in ordem)
    assert set(blocos) == {d.nome for d in plano.edital.disciplinas if metodo._pontos(d)}
    apoio = sum(n for nome, n in blocos.items() if nome.startswith("Minimo"))
    assert 0.12 <= apoio / 180 <= 0.25, "80% no nucleo, 20% no resto"
    # todo assunto entra uma vez antes de qualquer um ganhar rodada extra alem da quota
    assert {a.id for a in ordem} == {a.id for d in plano.edital.disciplinas for a in d.assuntos}


def test_quem_esta_abaixo_do_corte_ganha_bloco_e_o_dominado_sai(banco):
    plano = _plano(banco)
    s = metodo.situacao(banco)
    info = next(d for d in plano.edital.disciplinas if "Informatica" in d.nome)
    antes = Counter(a.disciplina_id for a in metodo.fila(plano.edital, s, 60))[info.id]
    s.taxas.update({a.nome: 0.3 for a in info.assuntos[:2]})
    assert Counter(a.disciplina_id for a in metodo.fila(plano.edital, s, 60))[info.id] > antes
    feito = info.assuntos[0]
    s.taxas[feito.nome], s.quizzes[feito.nome] = 0.9, metodo.quota(feito)
    assert feito.id not in {a.id for a in metodo.fila(plano.edital, s, 200)}


def test_sessao_abre_pela_fila_e_tem_no_maximo_um_de_apoio(banco):
    plano = _plano(banco)
    s = metodo.situacao(banco)
    for minutos in metodo.MINUTOS:
        passos = metodo.montar(banco, plano, minutos)
        assert metodo.total(passos) <= minutos + metodo.FOLGA
        nomes = [p["disciplina"] for p in passos if p["tipo"] == "quiz"]
        apoio = [i for i, n in enumerate(nomes) if n.startswith("Minimo")]
        assert len(apoio) <= 1
        assert passos[0]["assunto"] == metodo.fila(plano.edital, s, 1)[0].nome
        assert minutos == 25 or passos[-1]["tipo"] == metodo.MISTO
    for p in passos:  # sem licao, o quiz ensina primeiro e a leitura tapa o que faltou
        if p["tipo"] == "resumo":
            assert passos[passos.index(p) - 1]["tipo"] == "quiz"
    assert any(p["tipo"] == "licao" for p in passos) and s.licoes_feitas == set()


# ------------------------------------------------------------------- licao
def test_licao_inteira_do_palpite_ao_fim(cliente, banco):
    x = licoes.por_chave("quem-passa-primeiro")
    html = cliente.get(f"/licao/{x.chave}").text
    assert x.ideias[0].tente.enunciado in html and x.ideias[0].titulo not in html, "o titulo entrega a resposta"
    assert "1 de 6" in html and html.count('class="folha"') == 0
    for n, ideia in enumerate(x.ideias, 1):
        html = cliente.post(f"/licao/{x.chave}/ideia/{n}", data={"posicao": ideia.tente.correta}).text
        assert ideia.titulo in html and "Era isso" in html and "Na letra da lei" in html and "Como a banca troca" in html
    assert banco.scalar(select(Volta.id).limit(1)) is None, "palpite antes de ler nao marca volta"
    assert "Ouvir o mapa" in cliente.get(f"/licao/{x.chave}/mapa").text
    # pelo endereco, sem responder: volta para a primeira pergunta
    assert "Marque e diga sua certeza" in cliente.get(f"/licao/{x.chave}/fim").text
    for n, ideia in enumerate(x.ideias, 1):
        certa = ideia.perguntas[0].correta
        html = cliente.post(f"/licao/{x.chave}/lembre/{n}", data={
            "posicao": certa if n > 1 else (certa + 1) % len(ideia.perguntas[0].alternativas), "certeza": 2}).text
        assert ("Volta amanhã." if n == 1 else "Volta em 3 dias") in html
    assert "Você tinha certeza e errou" in cliente.get(f"/licao/{x.chave}/lembre/1?r=0&c=2").text
    fim = cliente.get(f"/licao/{x.chave}/fim").text
    assert "4<small> de 5" in fim and fim.count("Volta em 3 dias") == 4
    assert {v.chave for v in banco.scalars(select(Volta))} == (
        {f"l:{x.chave}/{i.ident}" for i in x.ideias} | {f"m:{x.chave}"})
    assert "1 de 7 feitas" in cliente.get("/licoes").text


def test_mapa_com_buracos_guarda_e_marca_a_volta(cliente, banco):
    x = licoes.por_chave("quem-passa-primeiro")
    html = cliente.get(f"/licao/{x.chave}/mapa?lacunas=true").text
    form = html[html.index("data-lembrar"):]
    assert "data-placar" in form and "data-enviar disabled" in form and "data-nao-sei" in form and "lei-seca.js" in html
    posicoes = [p for p, _ in x.lacunas]
    assert "8<small> de 10" in cliente.post(f"/licao/{x.chave}/mapa", data={"erradas": posicoes[:2]}).text
    assert banco.scalar(select(Volta)).etapa == 1
    assert cliente.post(f"/licao/{x.chave}/mapa", data={"erradas": "9.9.9"}).status_code == 422


# ------------------------------------------------------------------ sessao
def _responder(cliente, banco, url: str, errar: int = 0) -> int:
    """Responde a prova da sessao; devolve quantas errou."""
    prova = banco.get(ProvaEstudo, int(url.rsplit("/", 1)[1]))
    for i, r in enumerate(prova.respostas):
        q = acervo.questao(r.questao_chave)
        certa = q.letras.index(q.correta)
        html = cliente.post(url, data={
            "ordem": r.ordem, "posicao": certa if i >= errar else (certa + 1) % len(q.letras), "certeza": 2}).text
        assert ("Certa!" if i >= errar else "Errada") in html
    assert "Ver a nota" in html
    return errar


def test_sessao_inteira_leva_de_um_passo_ao_outro(cliente, banco):
    html = cliente.get("/").text
    grande = html[html.index('class="grande"'):]
    assert 'href="/sessao"' in grande[:grande.index("</a>")]
    assert "Começar" in cliente.get("/sessao?minutos=50").text
    destino = cliente.post("/sessao", data={"minutos": 50}).url.path
    erradas = 0
    for _ in range(40):
        banco.expire_all()
        sessao = banco.scalar(select(SessaoMetodo))
        if sessao.concluida_em:
            break
        if destino.startswith("/sessao/prova/"):
            erradas += _responder(cliente, banco, destino, errar=1)
            nota = cliente.get(destino + "/nota").text
            assert "9<small> de 10" in nota and "Esta volta amanhã" in nota
        elif destino == "/sessao/resumo":
            assert "O que você errou" in cliente.get(destino).text
            cliente.post(destino)
        elif destino.startswith("/licao/"):
            x = licoes.por_chave(destino.split("/")[2])
            for n, i in enumerate(x.ideias, 1):
                cliente.post(f"/licao/{x.chave}/lembre/{n}", data={"posicao": i.perguntas[0].correta, "certeza": 2})
            assert "Seguir a sessão" in cliente.get(f"/licao/{x.chave}/fim").text
        assert "Continuar" in cliente.get("/sessao").text or banco.scalar(select(SessaoMetodo.concluida_em))
        destino = cliente.get("/sessao/agora").url.path
    fim = cliente.get("/sessao/fim").text
    assert "Sessão feita" in fim and "Quando tinha certeza" in fim and "certeza. Na prova" in fim
    assert banco.scalar(select(SessaoMetodo)).concluida_em and erradas >= 2
    assert "Sessão feita hoje" in cliente.get("/").text
    # amanha a sessao abre pelas voltas
    amanha = metodo.montar(banco, _plano(banco), 50, date.today() + timedelta(days=1))
    assert amanha[0]["tipo"] == "voltas" and amanha[0]["quantas"] >= erradas


def test_voltas_respondidas_uma_vez_mesmo_com_duas_abas(cliente, banco):
    chave = acervo.por_chave("ctb-normas-de-circulacao").questoes[0]
    voltas.registrar(banco, f"q:{chave.chave}", False, 1, "quiz", hoje=date.today() - timedelta(days=1))
    banco.commit()
    html = cliente.get("/voltas").text
    alvo = re.search(r'action="(/voltas/\d+)"', html).group(1)
    vista = re.search(r'name="vista" value="(\d+)"', html).group(1)
    dado = {"posicao": chave.letras.index(chave.correta), "certeza": 2, "vista": vista}
    assert "Certa!" in cliente.post(alvo, data=dado).text
    cliente.post(alvo, data=dado)
    banco.expire_all()
    assert banco.scalar(select(Volta)).vistas == 2 and "Nenhuma volta para hoje" in cliente.get("/voltas").text


def test_erro_no_quiz_comum_tambem_volta(cliente, banco):
    url = cliente.post("/estudo/ctb-normas-de-circulacao/mini").url.path
    prova = banco.get(ProvaEstudo, int(url.rsplit("/", 1)[1]))
    for r in prova.respostas:
        q = acervo.questao(r.questao_chave)
        cliente.post(f"{url}/responder", data={
            "ordem": r.ordem, "posicao": (r.embaralho.index(q.correta) + (r.ordem <= 2)) % len(r.embaralho)})
    cliente.post(f"{url}/entregar")
    assert len(voltas.vencidas(banco, date.today() + timedelta(days=1))) == 2


# ------------------------------------------------------------- como funciona
def test_fontes_tem_endereco_e_limite():
    lista = evidencias()
    assert len(lista) >= 7
    for e in lista:
        assert all(f["url"].startswith("https://") for f in e["fontes"]), e["afirma"]


def test_trocar_para_o_metodo_guarda_o_plano_antigo(cliente, banco):
    html = cliente.get("/metodo").text
    assert "data-confirmar=" in html and "Passar meu plano para o método" in html
    antigo = _plano(banco)
    com_meta = {m.assunto_id for m in antigo.metas if m.assunto_id}
    banco.expire_all()
    cliente.post("/metodo/plano")
    banco.expire_all()
    novo = _plano(banco)
    assert novo.id != antigo.id and banco.get(Plano, antigo.id).metas, "o plano antigo fica guardado"
    assert novo.capacidade == antigo.capacidade and novo.opcoes.ordem == metodo.ORDEM
    cobertos = {m.assunto_id for m in novo.metas}
    if (novo.edital.data_prova or date.max) - date.today() > timedelta(days=70):
        assert len(cobertos) > len(com_meta)
    for dia, minutos in Counter({m.data: 0 for m in novo.metas}).items():
        assert sum(m.minutos for m in novo.metas if m.data == dia) <= novo.capacidade[dia.weekday()]
    assert "Seu plano já segue o método" in cliente.get("/metodo").text
    for rota in ("/", "/agenda", "/trilha", "/desempenho", "/cobertura"):
        assert cliente.get(rota).status_code == 200, rota


def test_dia_perdido_nao_vira_pilha_no_plano_do_metodo(cliente, banco):
    cliente.post("/metodo/plano")
    plano = _plano(banco)
    for m in plano.metas[:8]:
        m.data = date.today() - timedelta(days=3)
    banco.commit()
    metodo.comecar(banco, plano, 50)
    banco.commit()
    banco.expire_all()
    datas = [m.data for m in _plano(banco).metas if m.status == StatusMeta.PENDENTE]
    assert min(datas) >= date.today()


def test_resposta_guarda_a_certeza_e_nao_aceita_outra_coisa(cliente, banco):
    x = licoes.por_chave("quem-passa-primeiro")
    assert cliente.post(f"/licao/{x.chave}/lembre/1", data={"posicao": 0}).status_code == 422
    assert cliente.post(f"/licao/{x.chave}/lembre/1", data={"posicao": 0, "certeza": 5}).status_code == 422
    assert cliente.post(f"/licao/{x.chave}/lembre/1", data={"posicao": 9, "certeza": 1}).status_code == 422
    assert banco.scalar(select(RespostaMetodo.id).limit(1)) is None


def test_pergunta_funciona_sem_javascript(cliente):
    html = cliente.get("/licao/quem-passa-primeiro/lembre/1").text
    form = html[html.index("<form"):html.index("</form>")]
    assert form.count('type="radio" name="posicao"') == 4 and form.count("required") == 4
    assert re.findall(r'name="certeza" value="(\d)"', form) == ["0", "1", "2"]


def test_dica_vem_antes_e_a_pegadinha_e_o_macete_depois(cliente, banco, monkeypatch):
    chave = acervo.por_chave("ctb-normas-de-circulacao").questoes[0].chave
    velha = acervo.questao(chave)
    errada = next(i for i in range(len(velha.letras)) if velha.letras[i] != velha.correta)
    nova = replace(velha, dica="Pense em quem já está dentro.", macete="Entrou primeiro, sai primeiro.",
                   pegadinhas=tuple("verbo" if i == errada else "" for i in range(len(velha.letras))))
    monkeypatch.setattr(acervo, "questao", lambda c: nova if c == chave else None)
    voltas.registrar(banco, f"q:{chave}", False, 1, "quiz", hoje=date.today() - timedelta(days=1))
    banco.commit()
    antes = cliente.get("/voltas").text
    assert "Ver dica" in antes and nova.dica in antes and "Para decorar" not in antes and "Verbo trocado" not in antes
    alvo = re.search(r'action="(/voltas/\d+)"', antes).group(1)
    vista = re.search(r'name="vista" value="(\d+)"', antes).group(1)
    depois = cliente.post(alvo, data={"posicao": errada, "certeza": 2, "vista": vista}).text
    assert "Verbo trocado" in depois and nova.macete in depois and "Ver dica" not in depois


def test_hoje_nao_mostra_o_quiz_da_sessao_como_outro_quiz(cliente, banco):
    destino = cliente.post("/sessao", data={"minutos": 50}).url.path
    assert destino.startswith("/sessao/prova/")
    prova = banco.get(ProvaEstudo, int(destino.rsplit("/", 1)[1]))
    cliente.post(destino, data={"ordem": 1, "posicao": 0, "certeza": 2})
    html = cliente.get("/").text
    assert "Continuar o quiz" not in html and f"/estudo/prova/{prova.id}" not in html
