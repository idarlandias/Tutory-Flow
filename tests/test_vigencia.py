"""Lei em vigor no edital: aula com norma posterior tem de avisar."""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from app.database import Base, engine
from app.leis import vigencia
from app.main import app
from app.services import conteudo as servico

RAIZ = Path(__file__).resolve().parent.parent / "app"
NORMA_2026 = re.compile(
    r"\b(?:(EC|Emenda(?: Constitucional)?) (?:n[º°] )?(\d{2,3})|Leis? (?:n[º°] )?(\d{1,2}\.\d{3}))/2026"
)


def _normas(texto: str) -> set[str]:
    return {f"EC {ec}/2026" if ec else f"Lei {lei}/2026" for _, ec, lei in NORMA_2026.findall(texto)}


def _itens():
    """(chave do aviso, texto) de cada cartao e questao de aula e simulado."""
    for c in servico.todos():
        for x in (*c.cartoes, *c.questoes):
            yield x.chave, " ".join(str(v) for v in vars(x).values())
    for arq in sorted((RAIZ / "simulados").glob("*.yaml")):
        d = yaml.safe_load(arq.read_text(encoding="utf-8"))
        for q in d["questoes"]:
            yield f"{d['chave']}/{q['numero']}", " ".join(str(v) for v in q.values())


@pytest.fixture()
def cliente():
    Base.metadata.create_all(engine)
    with TestClient(app) as c:
        yield c


def test_datas_batem_com_o_corte_de_cada_lista():
    d = vigencia.dados()
    corte = date.fromisoformat(vigencia.provas()["jaguaribe"].edital)
    assert all(date.fromisoformat(x) > corte for x in d["posteriores"].values())
    assert all(date.fromisoformat(x) <= corte for x in d["anteriores"].values())


def test_norma_posterior_a_jaguaribe_ja_valia_no_edital_de_itaitinga():
    """O aviso manda estudar o texto novo para Itaitinga: so vale se for assim."""
    provas = vigencia.provas()
    assert all(p.regra for p in provas.values())
    corte = date.fromisoformat(provas["itaitinga"].edital)
    assert all(date.fromisoformat(x) <= corte for x in vigencia.dados()["posteriores"].values())


def test_toda_norma_de_2026_citada_tem_data_conferida():
    d = vigencia.dados()
    datadas = {*d["posteriores"], *d["anteriores"], *d["futuras"], *d["municipais"]}
    citadas = set()
    for pasta in ("conteudo", "simulados"):
        for arq in (RAIZ / pasta).glob("*.yaml"):
            citadas |= _normas(" ".join(arq.read_text(encoding="utf-8").split()))
    assert citadas - datadas == set()


def test_lei_municipal_de_itaitinga_so_aparece_no_conteudo_de_itaitinga():
    municipais = set(vigencia.dados()["municipais"])
    for c in servico.todos():
        texto = " ".join(str(v) for x in (*c.cartoes, *c.questoes) for v in vars(x).values())
        if _normas(texto) & municipais:
            assert c.rotulo == "Itaitinga", c.chave


def test_item_que_cita_norma_posterior_tem_aviso():
    posteriores = set(vigencia.dados()["posteriores"])
    # simulado de Itaitinga cobra o texto novo; so o de Jaguaribe precisa avisar
    sem_aviso = [
        chave for chave, texto in _itens()
        if _normas(texto) & posteriores and not chave.startswith(("sim-g/", "sim-t/"))
        and vigencia.do_item(chave) is None
    ]
    assert sem_aviso == []


def test_aula_que_cita_norma_posterior_tem_aviso():
    posteriores = set(vigencia.dados()["posteriores"])
    for arq in (RAIZ / "conteudo").glob("*.yaml"):
        texto = " ".join(arq.read_text(encoding="utf-8").split())
        avisadas = {a.norma for a in vigencia.da_aula(arq.stem)}
        assert _normas(texto) & posteriores <= avisadas, arq.name


def test_aviso_aponta_para_item_que_existe():
    existentes = {chave for chave, _ in _itens()}
    pedidos = {f"{a.conteudo}/{i}" for a in vigencia.avisos() for i in a.itens}
    assert pedidos - existentes == set()


def test_aula_mostra_o_texto_que_vale_em_jaguaribe(cliente):
    pagina = cliente.get("/estudo/pacote-gu8").text
    assert "Jaguaribe não cobra" in pagina and "28/09/2026" in pagina
    assert "oito horas diárias e quarenta e quatro semanais" in pagina
    assert "Jaguaribe não cobra" not in cliente.get("/estudo/pacote-habilitacao").text


def test_etiqueta_da_pergunta_nao_entrega_a_resposta():
    from app.routers.deps import templates

    vig = templates.env.get_template("partials/vigencia.html").make_module({})
    antes = str(vig.etiqueta("pacote-gu8/q04"))
    assert "Não cai em Jaguaribe" in antes and "quarenta e quatro" not in antes
    assert "quarenta e quatro" in str(vig.resposta("pacote-gu8/q04"))
    assert str(vig.etiqueta("pacote-gu8/q01")).strip() == ""


def test_lei_seca_diz_a_data_e_recolhe_o_historico(cliente):
    from app.services import lei_seca

    chave = lei_seca.blocos()[0].chave
    pagina = cliente.get(f"/lei-seca/{chave}?passo=2").text
    assert "Texto em vigor em 28/09/2026 e em 24/12/2026" in pagina
    assert 'id="ver-historico"' in pagina and "Texto em vigor no edital" in pagina
