"""Botao "Ouvir": leitura em voz alta com a voz do navegador.

A voz em si nao da para testar aqui (nao ha navegador nem alto-falante). O
que fica protegido:
  - a normalizacao do texto, que e funcao pura e roda no node: sem ela a voz
    le "art." como "arte" e soletra "CTB";
  - o contrato das telas: botao com data-ouvir apontando para um elemento que
    existe, e o script carregado em toda pagina.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import BASE_DIR
from app.database import Base, engine
from app.main import app
from app.services import conteudo as acervo

SCRIPT = Path(BASE_DIR) / "app" / "static" / "ouvir.js"
CSS = (Path(BASE_DIR) / "app" / "static" / "style.css").read_text(encoding="utf-8")
CTB = "ctb-normas-de-circulacao"

CASOS = {
    "art. 165": "artigo 165",
    "Art. 165-A do CTB": "artigo 165-A do Código de Trânsito Brasileiro",
    "arts. 26 a 67": "artigos 26 a 67",
    "art. 61, § 1º, inc. I": "artigo 61, parágrafo primeiro, inciso I",
    "§ 12": "parágrafo 12",
    "Lei nº 9.503/97": "Lei número 9.503/97",
    "art. 302 c/c art. 291": "artigo 302 combinado com artigo 291",
    "CF, art. 144, § 8º": "Constituição Federal, artigo 144, parágrafo oitavo",
    "até 80 km/h": "até 80 quilômetros por hora",
    "60km/h": "60 quilômetros por hora",
    # o que NAO pode mudar: palavra que so termina igual a uma abreviacao
    "Comprou no Walmart. Depois saiu.": "Comprou no Walmart. Depois saiu.",
}


def _node(codigo: str, *argumentos: str) -> str:
    node = shutil.which("node")
    if not node:
        pytest.skip("node nao esta no PATH: a normalizacao so roda em JavaScript")
    saida = subprocess.run(
        [node, "-e", codigo, str(SCRIPT), *argumentos],
        capture_output=True, text=True, encoding="utf-8", timeout=30, check=True,
    )
    return saida.stdout


def test_normalizacao_fala_a_abreviacao_de_lei_por_extenso():
    codigo = (
        "require(process.argv[1]);"
        "const casos = JSON.parse(process.argv[2]);"
        "process.stdout.write(JSON.stringify(casos.map(globalThis.TutoryOuvir.normalizar)));"
    )
    falado = json.loads(_node(codigo, json.dumps(list(CASOS), ensure_ascii=True)))
    assert dict(zip(CASOS, falado)) == CASOS


def test_texto_longo_vira_frases_curtas():
    """O Chrome corta a fala comprida no meio. Cada fala tem que caber no
    limite, e nada do texto pode se perder na quebra."""
    texto = (
        "A Lei número 9.503 vale em todo o país. Segundo ponto; terceiro ponto! "
        + ", ".join(["o condutor deve guardar distância segura"] * 12) + "."
    )
    codigo = (
        "require(process.argv[1]);"
        "process.stdout.write(JSON.stringify(globalThis.TutoryOuvir.frases(process.argv[2], 120)));"
    )
    frases = json.loads(_node(codigo, texto))
    assert frases[0] == "A Lei número 9.503 vale em todo o país.", "ponto de milhar nao e fim de frase"
    assert len(frases) > 4 and all(len(f) <= 120 for f in frases)
    assert " ".join(frases) == texto


def test_o_script_expoe_a_normalizacao_e_usa_so_a_voz_do_navegador():
    fonte = SCRIPT.read_text(encoding="utf-8")
    assert "raiz.TutoryOuvir = { normalizar: normalizar" in fonte
    assert "speechSynthesis" in fonte and "voiceschanged" in fonte and "pt-br" in fonte
    assert "aria-pressed" in fonte and "localStorage" in fonte
    # sem custo de API: o script nao busca nada em servidor nenhum
    for proibido in ("fetch(", "XMLHttpRequest", "http://", "https://"):
        assert proibido not in fonte, f"ouvir.js nao deveria ter {proibido}"
    # navegador sem voz: os botoes somem pelo CSS
    assert "'sem-voz'" in fonte
    assert ".sem-voz [data-ouvir]" in CSS and "display: none" in CSS



VOZES = [
    {"name": "Microsoft Daniel - Portuguese (Brazil)", "lang": "pt-BR", "localService": True},
    {"name": "Google português do Brasil", "lang": "pt-BR", "localService": False},
    {"name": "Microsoft Francisca Online (Natural) - Portuguese (Brazil)", "lang": "pt-BR",
     "localService": False},
    {"name": "Joana", "lang": "pt_PT", "localService": True},
    {"name": "Samantha", "lang": "en-US", "localService": True},
]


def _vozes(expressao: str):
    codigo = (
        "require(process.argv[1]); const T = globalThis.TutoryOuvir;"
        "const vozes = JSON.parse(process.argv[2]);"
        f"console.log(JSON.stringify({expressao}));"
    )
    return json.loads(_node(codigo, json.dumps(VOZES)))


def test_a_voz_que_soa_como_gente_vem_na_frente():
    """A primeira voz do aparelho costuma ser a robotica: a natural e a do
    Google passam na frente, e voz de outro idioma nunca entra."""
    nomes = _vozes("T.vozesEmPortugues(vozes).map(T.nomeDaVoz)")
    assert nomes == ["Francisca Online (Natural)", "Google português do Brasil", "Daniel",
                     "Joana (Portugal)"]
    assert _vozes("T.melhorVoz(vozes, '').name").startswith("Microsoft Francisca")


def test_thalita_ganha_das_outras_naturais_quando_o_aparelho_tem():
    codigo = (
        "require(process.argv[1]); const T = globalThis.TutoryOuvir;"
        "const vozes = JSON.parse(process.argv[2]).concat([{name: 'Microsoft Thalita Online (Natural)"
        " - Portuguese (Brazil)', lang: 'pt-BR', localService: false}]);"
        "console.log(JSON.stringify(T.nomeDaVoz(T.melhorVoz(vozes, ''))));"
    )
    assert json.loads(_node(codigo, json.dumps(VOZES))) == "Thalita Online (Natural)"


def test_a_voz_escolhida_vale_e_a_que_sumiu_cai_na_melhor():
    assert _vozes("T.melhorVoz(vozes, 'Joana').name") == "Joana"
    assert _vozes("T.melhorVoz(vozes, 'Voz que nao existe').name").startswith("Microsoft Francisca")


def test_sem_rede_fica_com_a_voz_do_aparelho():
    assert _vozes("T.melhorVoz(vozes, '', true).name").startswith("Microsoft Daniel")
    assert _vozes("T.melhorVoz([], '')") is None


def test_velocidade_vai_ate_2x_e_ha_troca_de_voz_nas_duas_bases():
    fonte = SCRIPT.read_text(encoding="utf-8")
    assert "1.75, 2]" in fonte and "data-ouvir-voz" in fonte
    for parcial in ("ouvir.html", "quiz.html"):
        html = (Path(BASE_DIR) / "app" / "templates" / "partials" / parcial).read_text(encoding="utf-8")
        assert '<option value="2">2x</option>' in html, parcial
        assert "data-ouvir-vozes hidden" in html and "data-ouvir-voz" in html, parcial
    assert "[data-ouvir-vozes][hidden]" in CSS

# -------------------------------------------------------------------- HTTP
@pytest.fixture(scope="module")
def cliente():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with TestClient(app) as c:
        yield c


def _alvos_existem(html: str) -> list[str]:
    """Todo botao Ouvir aponta para um id que esta na pagina."""
    alvos = re.findall(r'<button type="button" data-ouvir="#([\w-]+)"', html)
    for alvo in alvos:
        assert f'id="{alvo}"' in html, f"botao Ouvir aponta para #{alvo}, que nao existe"
    return alvos


def test_base_carrega_o_script_em_toda_tela(cliente):
    assert '<script src="/static/ouvir.js?v=' in cliente.get("/estudo").text
    r = cliente.get("/static/ouvir.js")
    assert r.status_code == 200 and "TutoryOuvir" in r.text


def test_resumo_tem_um_botao_ouvir_por_secao(cliente):
    html = cliente.get(f"/estudo/{CTB}").text
    alvos = _alvos_existem(html)
    assert len(alvos) == len(acervo.por_chave(CTB).resumo)
    assert html.count("data-ouvir-velocidade") == 1, "um controle de velocidade por tela"
    assert 'aria-pressed="false"' in html
    # alvo de toque de 48px
    visual = (Path(BASE_DIR) / "app" / "static" / "visual.css").read_text(encoding="utf-8")
    assert "min-height: 48px" in visual[visual.index(".ouvir {"):][:200]


def test_flashcard_tem_ouvir_na_frente_e_no_verso(cliente):
    html = cliente.get(f"/estudo/{CTB}/cartoes").text
    assert _alvos_existem(html) == ["cartao-frente", "cartao-verso"]
    assert "data-ouvir-velocidade" in html
    # o cartao trocado por HTMX vem com os botoes; o controle fica fora dele
    primeira = acervo.por_chave(CTB).cartoes[0]
    troca = cliente.post(
        "/estudo/cartoes/responder",
        data={"chave": primeira.chave, "resultado": "errei", "escopo": CTB},
        headers={"HX-Request": "true"},
    ).text
    assert _alvos_existem(troca) == ["cartao-frente", "cartao-verso"]
    assert "data-ouvir-velocidade" not in troca


def test_resultado_do_mini_tem_ouvir_em_cada_comentario(cliente):
    r = cliente.post(f"/estudo/{CTB}/mini", follow_redirects=False)
    prova_id = r.headers["location"].rsplit("/", 1)[1]
    r = cliente.post(f"/estudo/prova/{prova_id}/entregar", follow_redirects=False)
    html = cliente.get(r.headers["location"]).text
    assert "Gabarito comentado" in html
    assert _alvos_existem(html) == [f"comentario-{i}" for i in range(1, 11)]
    assert html.count("Ouvir o comentário") == 10
    assert html.count("data-ouvir-velocidade") == 1


def test_quiz_le_a_pergunta_e_depois_o_comentario(cliente):
    """O texto lido na pergunta e enunciado e alternativas. Fica num bloco
    escondido porque as alternativas da tela sao botoes."""
    destino = cliente.post(f"/estudo/{CTB}/mini", follow_redirects=False).headers["location"]
    html = cliente.get(destino).text
    assert _alvos_existem(html) == ["questao"]
    escondido = html[html.index('<div id="questao" hidden>'):]
    assert all(f"<p>{letra}: " in escondido for letra in "ABCDE")
    r = cliente.post(f"{destino}/responder", data={"ordem": 1, "posicao": 0})
    assert _alvos_existem(r.text) == ["questao", "comentario"]
