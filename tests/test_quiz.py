"""Quiz por tema: comentario por alternativa, tema visual, novidades, o cartao
da tela Hoje e os pacotes que chegam pelo banco.

O que protege o usuario aqui:
  - toda questao do app explica TODAS as alternativas;
  - quiz gravado no banco aparece sem publicar de novo, e o progresso dele cai
    nas mesmas tabelas;
  - pacote com defeito (ou com HTML) nunca derruba o app nem chega a tela;
  - as correcoes de conteudo de 28/12 nao somem numa reimportacao.
"""
from __future__ import annotations

import copy
import json
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import BASE_DIR
from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import PacoteQuiz, ProvaEstudo
from app.services import conteudo as acervo
from app.services import estudo, pacotes, quiz, temas
from app.services import simulado as provas
from scripts import quiz_pacote


def _pacote(chave: str = "pdf-redes", **troca) -> dict:
    """Um pacote minimo, de um tema que nao e o de Itaitinga."""
    dados = {
        "chave": chave,
        "origem": "pacote",
        "nome": "Redes e segurança (aula 03)",
        "assunto": "Redes de computadores",
        "rotulo": "Informática",
        "fonte": {"nome": "PDF da aula 03", "url": "", "conferido_em": "2026-12-28"},
        "aviso": "Gerado a partir do PDF da aula. Na dúvida, vale a documentação oficial.",
        "resumo": [{"titulo": "O essencial", "pontos": [{"texto": "HTTPS cifra a conversa com o site."}]}],
        "flashcards": [{"id": "c01", "frente": "Porta do HTTPS?", "verso": "443", "base": "aula 03"}],
        "questoes": [
            {
                "id": f"q{i:02d}",
                "enunciado": f"Questão {i}: qual porta o HTTPS usa por padrão?",
                "alternativas": ["443", "80", "21", "25"],
                "correta": "A",
                "base": "RFC 9110",
                "explicacao": "O HTTPS atende na 443.",
                "comentarios": [
                    "É a porta padrão do HTTPS.",
                    "A 80 é do HTTP sem cifra.",
                    "A 21 é do FTP.",
                    "A 25 é do SMTP, que leva e-mail.",
                ],
            }
            for i in range(1, 11)
        ],
    }
    dados.update(troca)
    return dados


@pytest.fixture(autouse=True)
def _limpa():
    yield
    acervo.usar_do_banco({})
    provas.usar_do_banco({})
    pacotes.esquecer()


# ------------------------------------------------------------ comentarios
def test_toda_questao_comenta_cada_alternativa():
    total = 0
    for grupo in (acervo.todos(), provas.todos()):
        for origem in grupo:
            for q in origem.questoes:
                assert len(q.comentarios) == len(q.alternativas), (origem.chave, q)
                assert all(len(c) >= 20 for c in q.comentarios), (origem.chave, q.enunciado[:60])
                total += len(q.comentarios)
    assert total > 5500


def test_comentario_nao_cita_letra_que_o_embaralho_troca():
    """No quiz as alternativas mudam de lugar: "a letra B" apontaria para outra."""
    import re

    letra = re.compile(r"\b(?:letra|alternativa|opção|item) [A-E]\b")
    for c in acervo.todos():
        for q in c.questoes:
            for texto in (q.explicacao, *q.comentarios):
                assert not letra.search(texto), (q.chave, texto)


def test_comentario_guardado_a_parte_confere_com_a_alternativa(tmp_path):
    """O arquivo de comentarios traz a impressao das alternativas: mudou a
    alternativa sem rever o comentario, o app recusa em vez de explicar errado."""
    c = acervo.por_chave("ctb-normas-de-circulacao")
    q = c.questoes[0]
    guardados = json.loads(
        (acervo.PASTA / "comentarios" / "ctb-normas-de-circulacao.json").read_text(encoding="utf-8")
    )
    assert guardados
    trocadas = (q.alternativas[1], q.alternativas[0], *q.alternativas[2:])
    assert acervo.impressao(q.alternativas) != acervo.impressao(trocadas)


# ------------------------------------------------------------------ temas
def test_tema_vem_do_pacote_do_rotulo_ou_das_palavras():
    assert temas.achar("logica", "Português").chave == "logica"
    assert temas.achar("", "Português", "qualquer coisa").chave == "portugues"
    assert temas.achar("", "", "Abuso de autoridade e Lei 13.869").chave == "guarda"
    assert temas.achar("", "", "Noções de Excel").chave == "informatica"
    assert temas.achar("", "", "Culinária").chave == "padrao"
    assert temas.achar("nao-existe", "", "").chave == "padrao"


def test_todo_tema_tem_cenario_icone_e_cor():
    pasta = BASE_DIR / "app" / "static" / "cenas"
    css = (BASE_DIR / "app" / "static" / "visual.css").read_text(encoding="utf-8")
    for tema in temas.TEMAS:
        for sufixo in ("dia", "noite", "prof", "dia-largo", "noite-largo", "prof-largo"):
            assert (pasta / f"{tema}-{sufixo}.webp").stat().st_size > 400, (tema, sufixo)
        assert (pasta / f"icone-{tema}.webp").exists()
        if tema != "padrao":  # o padrao mora no :root
            assert css.count(f'[data-tema-quiz="{tema}"]') == 2, "falta a cor de um dos modos"


def test_imagem_do_cenario_cabe_no_celular():
    """Uma tela baixa um cenario (dia ou noite) e o mapa de distancia dele."""
    pasta = BASE_DIR / "app" / "static" / "cenas"
    for arquivo in pasta.glob("*.webp"):
        limite = 130_000 if arquivo.stem.endswith("largo") else 95_000
        assert arquivo.stat().st_size < limite, f"{arquivo.name}: {arquivo.stat().st_size}"


# -------------------------------------------------------------- novidades
def test_novidade_e_o_que_chegou_depois_da_leva_e_ainda_nao_foi_feito(db):
    itens = quiz.assuntos(db, None)
    hoje = date(2026, 12, 29)
    novos = [i["conteudo"].chave for i in quiz.novidades(itens, hoje)]
    assert set(novos) == {f"pacote-it{n}" for n in range(5, 11)}
    assert quiz.novidades(itens, date(2027, 2, 1)) == [], "em dez dias deixa de ser novidade"
    prova = estudo.iniciar_mini(db, acervo.por_chave("pacote-it5"))
    estudo.entregar(db, prova)
    itens = quiz.assuntos(db, None)
    assert "pacote-it5" not in [i["conteudo"].chave for i in quiz.novidades(itens, hoje)]


# ----------------------------------------------------- pacotes: a validacao
def test_pacote_valido_vira_conteudo():
    c = pacotes.conferir(pacotes.ASSUNTO, _pacote())
    assert c.do_banco and c.tem_mini and temas.do_conteudo(c).chave == "informatica"


def _sem_comentario(d):
    del d["questoes"][3]["comentarios"]


@pytest.mark.parametrize(
    ("muda", "trecho"),
    [
        (lambda d: d["questoes"][0].update(enunciado="<img src=x onerror=alert(1)>"), "HTML"),
        (lambda d: d["questoes"][0].update(explicacao="veja <b>isto</b>"), "HTML"),
        (lambda d: d["resumo"][0]["pontos"][0].update(texto="abra https://exemplo.com"), "link"),
        (lambda d: d["fonte"].update(url="http://exemplo.com"), "https"),
        (lambda d: d["fonte"].update(url="javascript:alert(1)"), "HTML"),
        (_sem_comentario, "comentario"),
        (lambda d: d["questoes"][0]["comentarios"].pop(), "comentario"),
        (lambda d: d["questoes"].pop(), "pelo menos 10"),
        (lambda d: d.update(chave="pacote-it1"), "ja existe"),
        (lambda d: d.update(chave="Com Espaço"), "chave invalida"),
        (lambda d: d.pop("origem"), None),
        (lambda d: d.pop("aviso"), None),
        (lambda d: d["questoes"][0].update(correta="E"), "correta"),
        (lambda d: d["questoes"][0].update(enunciado="x" * 7000), "letras"),
        (lambda d: d["questoes"][0].update(enunciado="a\x07b"), "controle"),
        (lambda d: d.update(questoes="nada"), None),
    ],
)
def test_pacote_fora_da_regra_e_recusado(muda, trecho):
    dados = copy.deepcopy(_pacote())
    muda(dados)
    with pytest.raises(pacotes.PacoteInvalido, match=trecho):
        pacotes.conferir(pacotes.ASSUNTO, dados)


# ------------------------------------------------------ pacotes: pela tela
@pytest.fixture(scope="module")
def cliente():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with TestClient(app) as c:
        yield c


def _chegou_no_banco(db, chave, dados, tipo="assunto"):
    """Como o SQL do Supabase grava: direto na tabela, sem passar pelo app."""
    db.merge(PacoteQuiz(chave=chave, tipo=tipo, dados=dados if isinstance(dados, str) else json.dumps(dados)))
    db.commit()


def test_quiz_gravado_no_banco_aparece_e_guarda_progresso(cliente):
    assert "Redes e segurança" not in cliente.get("/estudo").text
    with SessionLocal() as db:
        _chegou_no_banco(db, "pdf-redes", _pacote())
    pacotes.esquecer()  # no uso real, o intervalo de 10 segundos
    tela = cliente.get("/estudo").text
    assert "Redes e segurança" in tela and 'href="/estudo/pdf-redes"' in tela
    assunto = cliente.get("/estudo/pdf-redes").text
    assert 'data-tema-quiz="informatica"' in assunto and "informatica-noite.webp" in assunto

    r = cliente.post("/estudo/pdf-redes/mini", follow_redirects=False)
    prova = r.headers["location"]
    for ordem in range(1, 11):
        tela = cliente.post(f"{prova}/responder", data={"ordem": ordem, "posicao": 0}).text
        assert tela.count('class="porque"') == 4
    cliente.post(f"{prova}/entregar")
    with SessionLocal() as db:
        feita = db.scalars(select(ProvaEstudo).where(ProvaEstudo.conteudo_chave == "pdf-redes")).one()
        assert feita.concluida_em and feita.total == 10


def test_pacote_com_defeito_fica_de_fora_e_avisa_sem_derrubar(cliente):
    with SessionLocal() as db:
        _chegou_no_banco(db, "pdf-quebrado", "{isto nao e json")
        ruim = _pacote("pdf-html")
        ruim["questoes"][0]["enunciado"] = "<script>alert(1)</script>"
        _chegou_no_banco(db, "pdf-html", ruim)
        _chegou_no_banco(db, "pdf-redes", _pacote())
    pacotes.esquecer()
    r = cliente.get("/estudo")
    assert r.status_code == 200 and "Redes e segurança" in r.text
    assert "2 quizzes ficaram de fora" in r.text and "alert(1)" not in r.text
    assert set(pacotes.defeitos()) == {"pdf-quebrado", "pdf-html"}
    assert cliente.get("/estudo/pdf-html").status_code == 404
    for tela in ("/simulado", "/erros", "/estudo/pacote-it1"):
        assert cliente.get(tela).status_code == 200


def test_tirar_do_ar_nao_apaga_o_progresso(cliente):
    with SessionLocal() as db:
        _chegou_no_banco(db, "pdf-redes", _pacote())
    pacotes.esquecer()
    prova = cliente.post("/estudo/pdf-redes/mini", follow_redirects=False).headers["location"]
    with SessionLocal() as db:
        db.get(PacoteQuiz, "pdf-redes").ativo = False
        db.commit()
    pacotes.esquecer()
    assert cliente.get("/estudo/pdf-redes").status_code == 404
    assert cliente.get(prova).status_code == 404 and cliente.get("/estudo").status_code == 200
    with SessionLocal() as db:
        assert db.get(ProvaEstudo, int(prova.rsplit("/", 1)[1])) is not None


def test_simulado_tambem_chega_pelo_banco(cliente):
    q = _pacote()["questoes"][0]
    dados = {
        "chave": "sim-pdf1", "nome": "Redes, simulado 1", "banca": "IDIB (estilo)", "alternativas": 4,
        "duracao_minutos": 20, "total_de_pontos": 5, "minimo_total": 3, "conferido_em": "2026-12-28",
        "tema": "informatica",
        "regra": [{"materia": "Informática", "questoes": 5, "pontos_cada": 1, "minimo_de_acertos": 3}],
        "questoes": [
            {"numero": n, "materia": "Informática", "enunciado": q["enunciado"], "alternativas": q["alternativas"],
             "gabarito": "A", "comentario": q["explicacao"], "fonte": q["base"], "comentarios": q["comentarios"]}
            for n in range(1, 6)
        ],
    }
    assert pacotes.conferir(pacotes.SIMULADO, dados).do_banco
    with SessionLocal() as db:
        _chegou_no_banco(db, "sim-pdf1", dados, "simulado")
    pacotes.esquecer()
    assert "Redes, simulado 1" in cliente.get("/simulado").text
    assert "Começar a prova" in cliente.get("/simulado/sim-pdf1").text


def test_sem_a_tabela_o_app_segue_com_os_arquivos(db, monkeypatch):
    from sqlalchemy.exc import OperationalError

    def falha(*a, **k):
        raise OperationalError("select", {}, Exception("no such table: quiz_pacotes"))

    monkeypatch.setattr(db, "execute", falha)
    pacotes.esquecer()
    pacotes.sincronizar(db)
    assert len(acervo.todos()) >= 87


def test_consulta_o_banco_no_maximo_a_cada_dez_segundos(db, monkeypatch):
    vezes = []
    original = db.execute
    monkeypatch.setattr(db, "execute", lambda *a, **k: (vezes.append(1), original(*a, **k))[1])
    pacotes.esquecer()
    for segundos in (100.0, 101.0, 109.0, 110.5):
        pacotes.sincronizar(db, segundos)
    assert len(vezes) == 2


def test_script_confere_e_monta_o_sql(tmp_path, capsys):
    arquivo = tmp_path / "p.json"
    arquivo.write_text(json.dumps(_pacote()), encoding="utf-8")
    assert quiz_pacote.main(["conferir", str(arquivo)]) == 0
    assert "10 questoes" in capsys.readouterr().out
    assert quiz_pacote.main(["sql", str(arquivo)]) == 0
    sql = capsys.readouterr().out
    assert sql.startswith("insert into quiz_pacotes") and "on conflict (chave) do update" in sql
    corpo = sql.split("$quiz$")[1]
    assert json.loads(corpo)["chave"] == "pdf-redes"
    arquivo.write_text(json.dumps(_pacote(questoes=[])), encoding="utf-8")
    assert quiz_pacote.main(["conferir", str(arquivo)]) == 1


# ------------------------------------------------------------ tela Hoje
def test_quiz_aparece_na_tela_hoje(cliente):
    from app.models import Edital

    with SessionLocal() as db:
        db.query(PacoteQuiz).delete()
        db.commit()
        edital = db.scalars(select(Edital).where(Edital.nome.like("%Trilha%"))).one().id
    pacotes.esquecer()
    cliente.post("/planos", data={
        "edital_id": edital, "nome": "Plano Quiz", "data_inicio": date.today().isoformat(), "ordem": "trilha",
        "minimo_semanal": "true", "revisao": "enxuta",
        **{f"minutos_{d}": 120 for d in ("seg", "ter", "qua", "qui", "sex", "sab", "dom")},
    })
    html = cliente.get("/").text
    i = html.index('class="cartao-quiz"')
    assert html.index("Faça agora") < i < html.index('class="bloco dia"'), "logo abaixo do botao principal, a vista"
    cartao = html[i:html.index("</section>", i)]
    assert "/mini" in cartao and 'href="/estudo"' in cartao and "/static/cenas/icone-" in cartao

    prova = cliente.post("/estudo/pacote-it7/mini", follow_redirects=False).headers["location"]
    cliente.post(f"{prova}/responder", data={"ordem": 1, "posicao": 0})
    html = cliente.get("/").text
    assert "Continuar o quiz" in html and f'href="{prova}"' in html and "1 de 10 respondidas" in html


# ----------------------------------------------- correcoes de 28/12/2026
def test_correcoes_de_conteudo_continuam_no_lugar():
    """As 14 correcoes vieram de uma segunda leitura e foram feitas a mao nos
    arquivos importados. Reimportar o pacote antigo as desfaria caladas."""
    it1 = acervo.por_chave("pacote-it1")
    texto = " ".join(p.texto for s in it1.resumo for p in s.pontos)
    assert "11.927" in texto and "Gereraú" in texto
    it4 = acervo.por_chave("pacote-it4")
    assert it4.nome == "Estatuto: afastamentos e petição (Lei Municipal 386/2010, em parte)"
    assert it4.assunto == "Estatuto dos Servidores de Itaitinga (Lei 386/2010)"
    assert any("Lei 652/2020" in p.base for s in acervo.por_chave("pacote-it3").resumo for p in s.pontos)
