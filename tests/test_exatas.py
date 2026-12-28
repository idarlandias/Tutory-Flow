""" "Matematica na mao": o caminho da pessoa (niveis, tropeco, dominio) e as telas."""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import BASE_DIR
from app.database import Base, SessionLocal, engine
from app.exatas import catalogo
from app.exatas.nucleo import LETRAS, gerar, numero
from app.main import app
from app.models import TreinoExatas
from app.services import conteudo as acervo
from app.services import exatas as motor
from tests.test_visual import CLARO, ESCURO, _contraste

HABS = [h.chave for h in catalogo.TODAS]
ESTATICO = BASE_DIR / "app" / "static"
MOLDES = BASE_DIR / "app" / "templates"


def _hab(chave):
    return catalogo.POR_CHAVE[chave]


def _certa(passo) -> list[str]:
    if passo.tipo == "numero":
        return [numero(passo.resposta)]
    return [passo.resposta] if passo.tipo == "escolha" else sorted(passo.resposta)


def _errada(passo) -> list[str]:
    if passo.tipo == "numero":
        return [numero(passo.resposta + 1)]
    certas = set(_certa(passo))
    return [next(o.chave for o in passo.opcoes if o.chave not in certas)]


def _fazer(db, chave, nivel, erros=0, certo=True, quando=None):
    """Um treino inteiro. `erros`: quantas vezes erra o primeiro passo que e seu."""
    t = motor.abrir(db, _hab(chave), nivel)
    p = motor.problema(t)
    if t.nivel == 1:
        while t.terminado_em is None:
            motor.avancar(t, p)
    elif t.nivel == motor.PROVA:
        i = LETRAS.index(p.certa)
        motor.marcar(t, p, p.certa if certo else LETRAS[(i + 1) % 5])
    else:
        for _ in range(erros):
            motor.responder(t, p, _errada(p.passos[t.passo]))
        while t.terminado_em is None:
            motor.responder(t, p, _certa(p.passos[t.passo]))
    t.terminado_em = quando or t.terminado_em
    db.flush()
    return t


def _sit(db, chave, agora=None):
    return next(s for s in motor.situacoes(db, agora) if s.habilidade.chave == chave)


# ----------------------------------------------------------------- caminho
@pytest.mark.parametrize("chave", HABS)
def test_quem_acerta_perde_a_ajuda_degrau_por_degrau(db, chave):
    vistos = []
    while (nivel := _sit(db, chave).nivel) not in vistos:
        t = _fazer(db, chave, nivel)
        vistos.append(t.nivel)
    # com dois passos, "os dois ultimos" ja e "todos": o degrau 3 some
    assert vistos in ([1, 2, 3, 4, 5], [1, 2, 4, 5])


def test_errar_uma_vez_repete_o_degrau_e_abrir_o_passo_volta_um(db):
    _fazer(db, "desconto", 4, erros=1)
    assert _sit(db, "desconto").nivel == 4
    _fazer(db, "desconto", 4, erros=2)
    assert _sit(db, "desconto").nivel == 3
    _fazer(db, "desconto", 5, certo=False)
    assert _sit(db, "desconto").nivel == 4, "errou na prova: volta a fazer os passos"


def test_o_erro_diz_em_que_passo_e_por_que(db):
    t = motor.abrir(db, _hab("desconto"), 4)
    p = motor.problema(t)
    passo = p.passos[0]
    valor, motivo = next(iter(passo.erros.items()))
    motor.responder(t, p, [numero(valor)])
    assert t.passo == 0 and motor.tropecos(t) == [
        {"passo": 0, "disse": passo.unidade(valor), "motivo": motivo, "abriu": False}]
    motor.responder(t, p, [numero(passo.resposta + 1)])
    assert t.passo == 1 and motor.tropecos(t)[1]["abriu"], "no segundo erro o passo se abre"


def test_responder_vazio_nao_conta_como_erro(db):
    for chave, vazio in (("desconto", [""]), ("nega-se", []), ("todo-algum", ["nada"])):
        t = motor.abrir(db, _hab(chave), 4)
        with pytest.raises(ValueError):
            motor.responder(t, motor.problema(t), vazio)
        assert motor.tropecos(t) == []


def test_dominar_e_quatro_em_cinco_e_volta_em_uma_semana(db):
    ontem = datetime.now() - timedelta(days=1)
    for certo in (True, True, False, True):
        _fazer(db, "parte", 5, certo=certo, quando=ontem)
    assert not _sit(db, "parte").dominada
    _fazer(db, "parte", 5, quando=ontem)
    s = _sit(db, "parte")
    assert s.dominada and not s.rever and (s.certas, s.na_prova) == (4, 5)
    assert motor.seguinte(motor.situacoes(db)).habilidade.chave == "conjuntos", "segue na ordem do que rende ponto"
    depois = motor.situacoes(db, datetime.now() + timedelta(days=7))
    assert motor.seguinte(depois).habilidade.chave == "parte" and motor.seguinte(depois).rever
    _fazer(db, "parte", 5, certo=False)
    assert not _sit(db, "parte").dominada, "errou a ultima: ainda nao esta firme"


def test_a_conta_nao_se_repete_e_treino_largado_nao_conta(db):
    enunciados = [motor.problema(_fazer(db, "parte", 1)).enunciado for _ in range(12)]
    assert len(set(enunciados)) == 12
    motor.abrir(db, _hab("parte"), 2)
    motor.abrir(db, _hab("parte"), 2)
    abertos = db.scalars(select(TreinoExatas).where(TreinoExatas.terminado_em.is_(None))).all()
    assert len(abertos) == 1 and _sit(db, "parte").feitos == 12


def test_gerador_que_mudou_nao_reabre_a_conta_errada(db):
    t = motor.abrir(db, _hab("parte"), 1)
    t.impressao = "outra"
    assert motor.problema(t) is None
    t.habilidade = "sumiu"
    assert motor.problema(t) is None


def test_misturar_so_com_duas_ferramentas_aprendidas(db):
    _fazer(db, "parte", 4)
    _fazer(db, "desconto", 4)
    assert motor.abrir_misto(db, motor.situacoes(db)) is None, "parte e desconto sao a mesma barra"
    _fazer(db, "conjuntos", 4)
    t = motor.abrir_misto(db, motor.situacoes(db))
    assert t.modo == "misto" and t.nivel == 5 and t.habilidade != "conjuntos"
    motor.escolher_maquina(t, "invalida")
    assert t.maquina is None
    motor.escolher_maquina(t, "circulos")
    motor.escolher_maquina(t, "barra")
    assert t.maquina == "circulos", "vale a primeira escolha"


def test_chute_so_onde_ajuda_e_sempre_dentro_da_escala(db):
    for nivel, tem in ((1, True), (2, False), (4, False), (5, True)):
        t = motor.abrir(db, _hab("desconto"), nivel)
        p = motor.problema(t)
        assert motor.falta_palpite(t, p) is tem, nivel
        motor.palpitar(t, p, "999999")
        assert t.palpite == (str(p.palpite.maximo) if tem else None)


# ------------------------------------------------------------------- telas
@pytest.fixture(scope="module")
def cliente():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with TestClient(app) as c:
        yield c


def _limpa():
    with SessionLocal() as s:
        s.query(TreinoExatas).delete()
        s.commit()


def _abre(chave, nivel, semente, modo="trilha"):
    with SessionLocal() as s:
        t = motor.abrir(s, _hab(chave), nivel, modo, semente)
        s.commit()
        return t.id


def _forms(html):
    return re.findall(r'<form[^>]*action="([^"]+)"', html)


@pytest.mark.parametrize("chave", HABS)
def test_do_ver_pronto_ate_a_prova_pela_tela_sem_javascript(cliente, chave):
    """Cada toque e um formulario comum: post, redireciona, tela inteira."""
    _limpa()
    for nivel in (1, 2, 4, 5):
        tid = _abre(chave, nivel, 77)
        p = gerar(_hab(chave).gerador, 77)
        url = f"/exatas/treino/{tid}"
        html = cliente.get(url).text
        if f"{url}/palpite" in _forms(html):
            assert 'type="range"' in html
            assert 'class="alt' not in html, 'primeiro o chute, depois as alternativas'
            html = cliente.post(f"{url}/palpite", data={"resposta": numero(p.palpite.certo)}).text
        if nivel == 1:
            for i, passo in enumerate(p.passos):
                assert p.passos[-1].conta not in html or i == len(p.passos) - 1 and p.passos[-1].conta == p.passos[i - 1].conta
                html = cliente.post(f"{url}/avancar").text
        elif nivel == 5:
            assert html.count('class="alt"') == 5 and "certa" not in re.findall(r'class="alt[^"]*"', html)
            html = cliente.post(f"{url}/marcar", data={"resposta": p.certa}).text
            assert "Certa!" in html and "alt fim certa" in html.replace("  ", " ")
        else:
            for passo in p.passos[motor.prontos(nivel, len(p.passos)):]:
                assert "<svg" in html
                html = cliente.post(f"{url}/passo", data={"resposta": _certa(passo)}).text
        assert "Leve para a prova" in html and "/exatas/" + chave + "/treinar" in _forms(html), (chave, nivel)
        assert "None" not in html and "Fraction" not in html and "Undefined" not in html


def test_o_endereco_que_fica_sempre_reabre(cliente):
    """quiz.js grava na barra o endereco final: ele nao pode ser o do envio."""
    _limpa()
    tid = _abre("parte", 4, 9)
    r = cliente.post(f"/exatas/treino/{tid}/passo", data={"resposta": ""})
    assert r.url.path == f"/exatas/treino/{tid}" and cliente.get(str(r.url)).status_code == 200


def test_na_tela_o_erro_aparece_no_passo_com_o_motivo(cliente):
    _limpa()
    tid = _abre("desconto", 4, 683)
    p = gerar(_hab("desconto").gerador, 683)
    valor, motivo = next(iter(p.passos[0].erros.items()))
    html = cliente.post(f"/exatas/treino/{tid}/passo", data={"resposta": numero(valor)}).text
    assert motivo in html and "ainda não" in html and 'role="alert"' in html
    html = cliente.post(f"/exatas/treino/{tid}/passo", data={"resposta": "x"}).text
    assert "Escreva um número." in html and html.count("ainda não.") == 1, "vazio avisa e nao vira erro"
    html = cliente.post(f"/exatas/treino/{tid}/passo", data={"resposta": numero(valor)}).text
    assert "Este passo o app abriu." in html and p.passos[0].porque in html
    assert "Ver uma igual já resolvida" in html


def test_misturado_esconde_o_tipo_ate_a_pessoa_reconhecer(cliente):
    _limpa()
    tid = _abre("inversa", 5, 5, "misto")
    html = cliente.get(f"/exatas/treino/{tid}").text
    assert _hab("inversa").nome not in html and "Qual desenho resolve esta?" in html
    assert html.count("/maquina") == len(catalogo.MAQUINAS)
    html = cliente.post(f"/exatas/treino/{tid}/maquina", data={"resposta": "barra"}).text
    assert "Esta se resolve com retângulo" in html


def test_entrada_continua_segue_e_mostra_o_que_deixar_por_ultimo(cliente):
    _limpa()
    html = cliente.get("/exatas").text
    assert "Começar" in html and "/exatas/parte/treinar" in _forms(html)
    assert all(h.nome in html for h in catalogo.TODAS) and "Geometria, contagem e probabilidade" in html
    assert "/exatas/misturar" not in _forms(html)
    assert cliente.post("/exatas/misturar").url.path == "/exatas"
    r = cliente.post("/exatas/parte/treinar")
    assert r.url.path.startswith("/exatas/treino/")
    html = cliente.get("/exatas").text
    assert "Continuar" in html and r.url.path in html
    assert html.count('aria-current="page"') == 1 and re.search(r'href="/estudo" aria-current="page"', html)


def test_enderecos_errados(cliente):
    assert cliente.get("/exatas/treino/999999").status_code == 404
    assert cliente.post("/exatas/nada/treinar").status_code == 404
    tid = _abre("parte", 2, 3)
    assert cliente.post(f"/exatas/treino/{tid}/voar").status_code == 404
    with SessionLocal() as s:
        s.get(TreinoExatas, tid).impressao = "velha"
        s.commit()
    assert cliente.get(f"/exatas/treino/{tid}").url.path == "/exatas"


def test_chega_se_pela_tela_de_estudo_e_pelo_assunto(cliente):
    assert 'href="/exatas"' in cliente.get("/estudo").text
    chave = next(c.chave for c in acervo.todos() if "Regra de tres simples e porcentagem" in c.assuntos)
    assert 'href="/exatas#parte"' in cliente.get(f"/estudo/{chave}").text
    outra = next(c.chave for c in acervo.todos() if c.chave.startswith("ctb"))
    assert "/exatas#" not in cliente.get(f"/estudo/{outra}").text


def test_o_assunto_de_cada_habilidade_existe_no_conteudo():
    nomes = {n for c in acervo.todos() for n in c.assuntos}
    assert {h.assunto for h in catalogo.TODAS} <= nomes


# ------------------------------------------------------------------ visual
def test_folha_de_estilo_sem_cor_solta_nem_variavel_inventada():
    css = (ESTATICO / "exatas.css").read_text(encoding="utf-8")
    visual = (ESTATICO / "visual.css").read_text(encoding="utf-8")
    assert set(re.findall(r"var\((--[\w-]+)", css)) <= set(re.findall(r"(--[\w-]+):", visual))
    assert set(re.findall(r"#[0-9a-fA-F]{3,6}\b", css)) <= {"#12303a", "#fff"}
    assert "animation" not in css and "transition" not in css and "http" not in css
    for nome in ("exatas.html", "exatas_treino.html"):
        assert '{% extends "visual_base.html" %}' in (MOLDES / nome).read_text(encoding="utf-8")


def test_texto_sobre_cada_cor_do_desenho_se_le():
    fonte = (MOLDES / "partials" / "exatas_desenhos.html").read_text(encoding="utf-8")
    cores = re.findall(r"'\w': '(#[0-9a-f]{6})'", fonte)
    assert len(cores) == 4
    for cor in (*cores, "#cfdcdc", "#ffffff"):
        assert _contraste("#12303a", cor) >= 4.5, cor
    for tema in (ESCURO, CLARO):
        assert _contraste(tema["--tinta"], tema["--caixa2"]) >= 4.5


def test_rotulos_da_barra_nao_se_atropelam():
    """Nenhum par de numeros na mesma linha encosta um no outro."""
    from app.routers.deps import templates
    barra = templates.env.get_template("partials/exatas_desenhos.html").module.desenhar
    for hab in (h for h in catalogo.TODAS if h.maquina.chave == "barra"):
        for semente in range(1, 121):
            p = gerar(hab.gerador, semente)
            for k in range(len(p.passos) + 1):
                caixas = {}
                for x, y, tam, onde, texto in re.findall(
                        r'<text x="([\d.]+)" y="([\d.]+)" font-size="(\d+)"[^>]*text-anchor="(\w+)"[^>]*>([^<]*)<', barra(p.desenho(k))):
                    larg = len(texto) * int(tam) * .56
                    x0 = float(x) - (0 if onde == "start" else larg if onde == "end" else larg / 2)
                    assert -4 <= x0 and x0 + larg <= 344, (hab.chave, semente, k, texto)
                    for a, b, outro in caixas.setdefault(float(y), []):
                        assert x0 >= b - 1 or x0 + larg <= a + 1, (hab.chave, semente, k, texto, outro)
                    caixas[float(y)].append((x0, x0 + larg, texto))


def test_frase_comprida_quebra_linha_na_lista_de_cortes(cliente):
    """Numero fica inteiro na pilula; frase de logica nao pode alargar a tela."""
    css = (ESTATICO / "exatas.css").read_text(encoding="utf-8")
    inteiras = re.findall(r"(?m)^([^{]+) \{[^}]*white-space: nowrap", css)
    assert ".cortes .curta" in inteiras and ".cortes li" not in inteiras
    for chave in HABS:
        _limpa()
        tid = _abre(chave, 1, 4)
        for _ in gerar(_hab(chave).gerador, 4).passos:
            html = cliente.post(f"/exatas/treino/{tid}/avancar").text
        for classe, texto in re.findall(r'<li class="(f(?:ora|ica)[^"]*)"><b>\w</b> <span>([^<]+)<', html):
            # 20 letras a 16 px cabem com folga nos 290 px da caixa em tela de 360
            assert ("curta" in classe) == (len(texto) <= 20), (chave, texto)


def test_tropecos_guardam_json_legivel(db):
    t = _fazer(db, "nega-e-ou", 4, erros=1)
    assert json.loads(t.tropecos)[0]["motivo"]
