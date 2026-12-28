"""Pegadinha, dica e macete: a leitura dos campos, a hora em que cada um
aparece e a soma "O que mais te derruba".

O que protege o usuario aqui:
  - o tipo da pegadinha acompanha a alternativa, mesmo embaralhada;
  - a dica some depois da resposta, e durante a prova nada disso aparece;
  - a soma conta a primeira resposta e nao entrega gabarito de prova aberta;
  - questao antiga, sem os campos, continua com a tela de antes.
"""
from __future__ import annotations

import copy
import random
import re
from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import Edital, ProvaEstudo, SimuladoFeito
from app.services import conteudo as acervo
from app.services import estudo, pacotes, pegadinhas
from app.services import simulado as provas
from tests.test_visual import CLARO, ESCURO, _contraste

DICA = "Pense na porta que cifra a conversa"
MACETE = "Quatro, quatro, três: cadeado outra vez"
TIPOS = [None, "numero", "conceito", None]
CHAVE, SIM = "pdf-tipos", "sim-tipos"


def _questao(i: int) -> dict:
    return {
        "id": f"q{i:02d}",
        "enunciado": f"Questão {i}: qual porta o HTTPS usa por padrão?",
        "alternativas": ["443", "80", "21", "25"],
        "correta": "A",
        "base": "RFC 9110",
        "explicacao": "O HTTPS atende na 443.",
        "comentarios": ["A do HTTPS.", "A 80 é do HTTP.", "A 21 é do FTP.", "A 25 é do SMTP."],
        "pegadinhas": list(TIPOS),
        "dica": DICA,
        "macete": MACETE,
    }


def _pacote() -> dict:
    return {
        "chave": CHAVE,
        "origem": "pacote",
        "nome": "Portas de rede",
        "assunto": "Redes de computadores",
        "rotulo": "Informática",
        "fonte": {"nome": "Aula 03", "conferido_em": "2026-12-28"},
        "aviso": "Na dúvida, vale a documentação oficial.",
        "resumo": [{"titulo": "O essencial", "pontos": [{"texto": "HTTPS cifra a conversa."}]}],
        "questoes": [_questao(i) for i in range(1, 11)],
    }


def _simulado(**troca) -> dict:
    questoes = []
    for n in range(1, 6):
        q = _questao(n)
        questoes.append({
            "numero": n, "materia": "Informática", "gabarito": "A", "comentario": q["explicacao"],
            "fonte": q["base"],
            **{c: q[c] for c in ("enunciado", "alternativas", "comentarios", "pegadinhas", "dica", "macete")},
        })
    return {
        "chave": SIM, "nome": "Redes, simulado 1", "banca": "IDIB", "alternativas": 4,
        "duracao_minutos": 20, "total_de_pontos": 5, "minimo_total": 3, "conferido_em": "2026-12-28",
        "regra": [{"materia": "Informática", "questoes": 5, "pontos_cada": 1, "minimo_de_acertos": 3}],
        "questoes": questoes, **troca,
    }


@pytest.fixture()
def no_acervo():
    """O quiz e a prova de teste no acervo, sem passar pelo banco."""
    acervo.usar_do_banco({CHAVE: acervo.montar(_pacote(), CHAVE, do_banco=True)})
    provas.usar_do_banco({SIM: provas.montar(_simulado(), SIM, do_banco=True)})
    yield
    acervo.usar_do_banco({})
    provas.usar_do_banco({})
    pacotes.esquecer()


@pytest.fixture(scope="module")
def cliente():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with TestClient(app) as c:
        with SessionLocal() as db:
            pacotes.gravar(db, pacotes.ASSUNTO, _pacote())
            pacotes.gravar(db, pacotes.SIMULADO, _simulado())
            edital = db.query(Edital).first().id
            db.commit()
        c.post("/planos", data={
            "edital_id": edital, "nome": "Plano", "data_inicio": date.today().isoformat(),
            **{f"minutos_{d}": 120 for d in ("seg", "ter", "qua", "qui", "sex", "sab", "dom")},
        })
        yield c
    acervo.usar_do_banco({})
    provas.usar_do_banco({})
    pacotes.esquecer()


# ----------------------------------------------------------- a validacao
def test_os_campos_chegam_na_ordem_do_arquivo():
    q = acervo.montar(_pacote(), CHAVE).questoes[0]
    assert q.pegadinhas == ("", "numero", "conceito", "") and (q.dica, q.macete) == (DICA, MACETE)
    assert [q.pegadinha(letra) for letra in "ABCD"] == ["", "numero", "conceito", ""]
    assert q.pegadinha("E") == q.pegadinha("") == "", "letra que nao existe nao derruba a tela"
    p = provas.montar(_simulado(), SIM).questoes[0]
    assert p.pegadinha("B") == "numero" and (p.dica, p.macete) == (DICA, MACETE)


def test_campo_ausente_fica_vazio():
    dados, prova = _pacote(), _simulado()
    for q in (*dados["questoes"], *prova["questoes"]):
        for campo in ("pegadinhas", "dica", "macete"):
            del q[campo]
    q = acervo.montar(dados, CHAVE).questoes[0]
    p = provas.montar(prova, SIM).questoes[0]
    for questao in (q, p):
        assert (questao.pegadinhas, questao.dica, questao.macete) == ((), "", "")
        assert questao.pegadinha("B") == ""


@pytest.mark.parametrize(
    ("lista", "trecho"),
    [
        ([None, "numero"], r"um item por alternativa \(4\)"),
        ([None, "numero", None, None, None], "um item por alternativa"),
        ("numero", "um item por alternativa"),
        ([None, "prazo", None, None], r"pegadinhas\[1\] desconhecida \('prazo'\)"),
        ([None, "", None, None], "desconhecida"),
        ([None, ["numero"], None, None], "desconhecida"),
        (["verbo", None, None, None], r"alternativa certa e deve ser null"),
    ],
)
def test_lista_errada_e_recusada_no_quiz_e_na_prova(lista, trecho):
    dados, prova = copy.deepcopy(_pacote()), _simulado()
    dados["questoes"][2]["pegadinhas"] = prova["questoes"][2]["pegadinhas"] = lista
    with pytest.raises(acervo.ConteudoInvalido, match=trecho) as erro:
        acervo.montar(dados, CHAVE)
    assert "questoes[2]" in str(erro.value)
    with pytest.raises(provas.SimuladoInvalido, match=trecho) as erro:
        provas.montar(prova, SIM)
    assert "questao 3" in str(erro.value)
    with pytest.raises(pacotes.PacoteInvalido, match=trecho):
        pacotes.conferir(pacotes.ASSUNTO, dados)


@pytest.mark.parametrize("campo", ["dica", "macete"])
def test_dica_e_macete_sao_texto(campo):
    dados, prova = _pacote(), _simulado()
    dados["questoes"][0][campo] = prova["questoes"][0][campo] = ["lista"]
    with pytest.raises(acervo.ConteudoInvalido, match=campo):
        acervo.montar(dados, CHAVE)
    with pytest.raises(provas.SimuladoInvalido, match=campo):
        provas.montar(prova, SIM)


def test_todo_tipo_tem_nome_e_defesa():
    assert list(pegadinhas.DEFESA) == list(acervo.PEGADINHAS)
    for texto in (*pegadinhas.DEFESA.values(), *acervo.PEGADINHAS.values()):
        assert "—" not in texto


# ------------------------------------------------------- na tela do quiz
def _abrir_quiz(cliente) -> tuple[str, int]:
    """Um quiz novo: o que outro teste deixou aberto seria retomado."""
    with SessionLocal() as db:
        for aberta in db.query(ProvaEstudo).filter(ProvaEstudo.concluida_em.is_(None)):
            db.delete(aberta)
        db.commit()
    destino = cliente.post(f"/estudo/{CHAVE}/mini", follow_redirects=False).headers["location"]
    return destino, int(destino.rsplit("/", 1)[1])


def _posicao(prova_id: int, ordem: int, letra: str) -> int:
    """Onde a alternativa `letra` do arquivo caiu na tela."""
    with SessionLocal() as db:
        return db.get(ProvaEstudo, prova_id).respostas[ordem - 1].embaralho.index(letra)


def _alternativas(html: str) -> list[str]:
    return re.findall(r'<li class="alt fim.*?</li>', html, re.S)


def test_dica_so_antes_e_macete_so_depois(cliente):
    destino, prova_id = _abrir_quiz(cliente)
    antes = cliente.get(destino).text
    # <details> nativo, fechado: abre com um toque, sem recarregar e sem script
    assert re.search(r'<details class="ver-dica">\s*<summary>.*?Ver dica</summary>', antes, re.S)
    assert antes.count(DICA) == 1
    for cedo in (MACETE, "Para decorar", *acervo.PEGADINHAS.values()):
        assert cedo not in antes, f"{cedo!r} apareceu antes da resposta"
    depois = cliente.post(
        f"{destino}/responder", data={"ordem": 1, "posicao": _posicao(prova_id, 1, "B")}
    ).text
    assert "Ver dica" not in depois and DICA not in depois
    comentario = depois[depois.index('id="comentario"'):depois.index('class="fonte"')]
    assert "Para decorar" in comentario and MACETE in comentario, "o Ouvir le o macete junto"
    assert DICA in cliente.get(f"{destino}?q=2").text


def test_tipo_acompanha_a_alternativa_no_embaralho(cliente):
    destino, prova_id = _abrir_quiz(cliente)
    with SessionLocal() as db:  # uma ordem conhecida, longe da do arquivo
        respostas = db.get(ProvaEstudo, prova_id).respostas
        respostas[0].embaralho, respostas[1].embaralho = "CDAB", "BADC"
        db.commit()
    # marcou a 21 (C do arquivo), que esta na primeira posicao
    html = cliente.post(f"{destino}/responder", data={"ordem": 1, "posicao": 0}).text
    a21, a25, a443, a80 = _alternativas(html)
    assert "a que você marcou" in a21 and '<p class="tipo">Conceito trocado</p>' in a21
    assert "<b>Número ou prazo trocado.</b> A 80 é do HTTP." in a80 and 'class="tipo"' not in a80
    for sem_tipo in (a25, a443):
        assert "trocado" not in sem_tipo
    # acertou: nenhuma etiqueta, e o tipo das erradas dentro do comentario
    html = cliente.post(f"{destino}/responder", data={"ordem": 2, "posicao": 1}).text
    a80, a443, a25, a21 = _alternativas(html)
    assert 'class="tipo"' not in html and "você acertou" in a443
    assert "Número ou prazo trocado" in a80 and "Conceito trocado" in a21


def test_resultado_do_quiz_soma_so_a_tentativa(cliente):
    destino, prova_id = _abrir_quiz(cliente)
    marcas = "BBBCAAAAAD"  # 3 de numero, 1 de conceito, 5 certas, 1 sem tipo
    for ordem, letra in enumerate(marcas, start=1):
        cliente.post(f"{destino}/responder", data={"ordem": ordem, "posicao": _posicao(prova_id, ordem, letra)})
    html = cliente.post(f"{destino}/entregar").text
    quadro = html[html.index('id="o-que-derruba"'):]
    assert "O que mais te derruba" in quadro and quadro.count("<li>") == 2
    assert quadro.index("Número ou prazo trocado") < quadro.index("Conceito trocado")
    assert "<span>3 erros</span>" in quadro and "<span>1 erro</span>" in quadro
    assert pegadinhas.DEFESA["numero"] in quadro and f'href="/estudo/{CHAVE}"' in quadro
    assert html.index("Gabarito comentado") < html.index("O que mais te derruba"), "fecha a tela"
    assert html.count("Para decorar") == 10 and DICA not in html


def test_quiz_sem_erro_com_tipo_nao_mostra_o_quadro(cliente):
    destino, prova_id = _abrir_quiz(cliente)
    for ordem in range(1, 11):
        letra = "D" if ordem == 1 else "A"
        cliente.post(f"{destino}/responder", data={"ordem": ordem, "posicao": _posicao(prova_id, ordem, letra)})
    html = cliente.post(f"{destino}/entregar").text
    assert "Errou" in html and "O que mais te derruba" not in html and "pegadinhas.css" not in html


def test_questao_antiga_fica_como_era(cliente):
    chave = "ctb-normas-de-circulacao"
    destino = cliente.post(f"/estudo/{chave}/mini", follow_redirects=False).headers["location"]
    telas = [cliente.get(destino).text]
    telas.append(cliente.post(f"{destino}/responder", data={"ordem": 1, "posicao": 0}).text)
    telas.append(cliente.post(f"{destino}/entregar").text)
    for html in telas:
        for novo in ("ver-dica", "Para decorar", 'class="tipo"', "O que mais te derruba"):
            assert novo not in html
    assert telas[1].count('class="porque"') == 5 and '<p class="porque"><b>' not in telas[1]


# ---------------------------------------------------------- no simulado
def test_nada_aparece_durante_a_prova(cliente):
    destino = cliente.post(f"/simulado/{SIM}/iniciar", follow_redirects=False).headers["location"]
    vistas = [cliente.get(f"/simulado/{SIM}").text]
    for numero in range(1, 6):
        vistas.append(cliente.get(f"{destino}?q={numero}").text)
        vistas.append(cliente.post(f"{destino}/responder", data={"numero": numero, "letra": "B", "fica": 1}).text)
    vistas.append(cliente.get(f"{destino}?confirma=1").text)
    vistas.append(cliente.post(f"{destino}/pausar").text)
    vistas.append(cliente.post(f"{destino}/retomar").text)
    assert "qual porta o HTTPS usa" in vistas[2]
    for html in vistas:
        for cedo in (DICA, MACETE, "Ver dica", "Para decorar", *acervo.PEGADINHAS.values()):
            assert cedo not in html, f"{cedo!r} apareceu durante a prova"
    html = cliente.post(f"{destino}/entregar").text
    assert html.count(DICA) == html.count(MACETE) == 5
    assert html.count('<p class="tipo">Número ou prazo trocado</p>') == 5
    assert html.count("<b>Conceito trocado.</b>") == 5


def test_prova_antiga_mantem_a_dica_dela_so_na_correcao(cliente):
    dica = provas.por_chave("sim-t").questao(1).dica
    assert dica
    destino = cliente.post("/simulado/sim-t/iniciar", follow_redirects=False).headers["location"]
    assert '<p class="dica">' not in cliente.get(destino).text
    html = cliente.post(f"{destino}/entregar").text
    assert '<p class="dica"><b>Dica</b>' in html and "Para decorar" not in html


# --------------------------------------------------------------- a soma
def _quiz(db, marcas: dict[str, str], quando: datetime, tipo: str = estudo.MINI) -> ProvaEstudo:
    """Uma prova com as questoes de `marcas` (id -> letra do arquivo)."""
    prova = estudo._abrir(
        db, tipo, CHAVE, [acervo.questao(f"{CHAVE}/{i}") for i in marcas], random.Random(1)
    )
    prova.criada_em = quando
    por_chave = {r.questao_chave.split("/")[1]: r for r in prova.respostas}
    for ident, letra in marcas.items():
        por_chave[ident].marcada = letra
    db.flush()
    return prova


def _contagem(db) -> dict[str, int]:
    return {q.tipo: q.erros for q in pegadinhas.somar(db)}


T0 = datetime(2027, 1, 4, 8, 0)


def test_soma_conta_a_primeira_resposta_e_ignora_o_refazer(db, no_acervo):
    assert pegadinhas.somar(db) == []
    _quiz(db, {"q01": "B", "q02": "B", "q03": "C", "q04": "A", "q05": "D", "q06": ""}, T0)
    assert _contagem(db) == {"numero": 2, "conceito": 1}
    # de novo: q01 errada outra vez, q04 (que tinha acertado) errada, q07 nova
    _quiz(db, {"q01": "C", "q04": "B", "q07": "C"}, T0 + timedelta(days=1))
    assert _contagem(db) == {"numero": 2, "conceito": 2}
    # em branco nao gasta a vez: a primeira resposta da q06 e esta
    _quiz(db, {"q06": "B"}, T0 + timedelta(days=2))
    assert _contagem(db) == {"numero": 3, "conceito": 2}
    _quiz(db, {"q08": "B", "q09": "C"}, T0 + timedelta(days=3), tipo=estudo.ERROS)
    assert _contagem(db) == {"numero": 3, "conceito": 2}
    primeira = pegadinhas.somar(db)[0]
    assert (primeira.tipo, primeira.nome) == ("numero", "Número ou prazo trocado")
    assert primeira.exemplo.enunciado.startswith("Questão 6:"), "o exemplo e o mais recente"
    assert primeira.exemplo.marcada == "80" and primeira.exemplo.destino == f"/estudo/{CHAVE}"


def test_simulado_so_soma_depois_de_entregue(db, no_acervo):
    feito = provas.iniciar(db, provas.por_chave(SIM), T0)
    provas.marcar(db, feito, 1, "B", T0)
    provas.marcar(db, feito, 2, "C", T0)
    provas.marcar(db, feito, 3, "A", T0)
    assert pegadinhas.somar(db) == [], "prova aberta entregaria o gabarito"
    provas.entregar(db, feito, None, T0 + timedelta(minutes=5))
    assert _contagem(db) == {"numero": 1, "conceito": 1}
    # sem assunto no acervo, o exemplo leva a correcao da prova
    assert pegadinhas.somar(db)[0].exemplo.destino == f"/simulado/prova/{feito.id}?ver=erradas"
    outra = provas.iniciar(db, provas.por_chave(SIM), T0 + timedelta(days=1))
    provas.marcar(db, outra, 1, "C", T0 + timedelta(days=1))
    provas.marcar(db, outra, 4, "C", T0 + timedelta(days=1))
    provas.entregar(db, outra, None, T0 + timedelta(days=1, minutes=5))
    assert _contagem(db) == {"numero": 1, "conceito": 2}


def test_simulado_com_assunto_leva_ao_conteudo(db, no_acervo):
    dados = _simulado()
    dados["questoes"][0]["assunto"] = "pt1"
    provas.usar_do_banco({SIM: provas.montar(dados, SIM, do_banco=True)})
    feito = provas.iniciar(db, provas.por_chave(SIM), T0)
    provas.marcar(db, feito, 1, "B", T0)
    provas.entregar(db, feito, None, T0 + timedelta(minutes=5))
    assert pegadinhas.somar(db)[0].exemplo.destino == "/estudo/pacote-pt1"


def test_soma_ignora_questao_antiga_e_questao_retirada(db, no_acervo):
    prova = estudo.iniciar_mini(db, acervo.por_chave("ctb-normas-de-circulacao"))
    for r in prova.respostas:
        r.marcada = r.embaralho[0]
    _quiz(db, {"q01": "B"}, T0)
    assert _contagem(db) == {"numero": 1}
    acervo.usar_do_banco({})
    assert pegadinhas.somar(db) == []


def test_desempenho_mostra_a_soma_e_some_sem_erro(cliente):
    with SessionLocal() as db:
        for modelo in (ProvaEstudo, SimuladoFeito):
            for linha in db.query(modelo):
                db.delete(linha)
        db.commit()
    html = cliente.get("/desempenho").text
    assert "Desempenho" in html and "O que mais te derruba" not in html
    destino, prova_id = _abrir_quiz(cliente)
    cliente.post(f"{destino}/responder", data={"ordem": 1, "posicao": _posicao(prova_id, 1, "C")})
    html = cliente.get("/desempenho").text
    quadro = html[html.index('id="o-que-derruba"'):]
    assert "Conceito trocado" in quadro and "Vale a primeira resposta" in quadro
    assert '<link rel="stylesheet" href="/static/pegadinhas.css?v=' in html


# --------------------------------------------------------------- visual
def test_pecas_novas_tem_toque_e_contraste():
    pasta = acervo.BASE_DIR / "app" / "static"
    visual = (pasta / "visual.css").read_text(encoding="utf-8")
    proprio = (pasta / "pegadinhas.css").read_text(encoding="utf-8")
    assert "min-height: 48px" in visual[visual.index(".ver-dica > summary {"):][:160]
    assert "min-height: 48px" in proprio[proprio.index(".derruba a {"):]
    for cores in (ESCURO, CLARO):
        for texto in ("--tinta", "--aviso"):
            assert _contraste(cores[texto], cores["--aviso-leve"]) >= 4.5
    # os valores de reserva, para a base antiga, sao os mesmos de visual.css
    escuro, claro = proprio.split('html[data-tema="claro"] .derruba')
    for trecho, cores in ((escuro, ESCURO), (claro, CLARO)):
        for nome, valor in re.findall(r"var\((--[\w-]+), (#[0-9a-f]{6})\)", trecho):
            assert cores[nome] == valor, nome


# ----------------------------------------- correcoes da auditoria de 28/12
def test_correcoes_da_auditoria_continuam_no_lugar():
    """Feitas a mao nos arquivos importados: reimportar o pacote as desfaria."""
    q01 = acervo.questao("ctb-infracoes-de-transito/q01")
    assert q01.alternativas[3] == "recebe uma orientação do agente de trânsito, mesmo que a cumpra."
    assert "art. 195" in q01.explicacao and "art. 195" in q01.comentario("D")
    assert "As erradas são infrações" not in acervo.questao("pacote-crimes/q09").explicacao
    assert "do meio" not in acervo.questao("pacote-sinalizacao/q03").explicacao

    def resumo(chave):
        return " ".join(p.texto for s in acervo.por_chave(chave).resumo for p in s.pontos)

    assert "parcelas indenizatórias" in resumo("pacote-di2") and "ninguém da adm" not in resumo("pacote-di2")
    assert "manifestação pelo arquivamento" in resumo("pacote-di4")
