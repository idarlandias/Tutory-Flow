"""Licoes de Portugues: regra no lugar da lei, desenhos proprios e os pacotes
de pacotes/licoes-portugues, que entram pelo banco."""
from __future__ import annotations

import copy
import json
import re

import pytest
from fastapi.testclient import TestClient

from app.config import BASE_DIR
from app.database import Base, engine
from app.main import app
from app.routers.deps import templates
from app.services import conteudo as acervo
from app.services import licoes, pacotes, voltas
from app.services.licoes import LicaoInvalida

ARQUIVOS = sorted((BASE_DIR / "pacotes" / "licoes-portugues").glob("*.json"))
DESENHOS_NOVOS = {"texto", "frase", "soma", "decisao"}


def _bruta(nome: str) -> dict:
    return json.loads((BASE_DIR / "pacotes" / "licoes-portugues" / f"{nome}.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def cliente():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with TestClient(app) as c:
        licoes.usar_do_banco({a.stem: licoes.montar(json.loads(a.read_text(encoding="utf-8")), a.stem, True) for a in ARQUIVOS})
        yield c
    licoes.usar_do_banco({})


@pytest.mark.parametrize("arquivo", ARQUIVOS, ids=lambda a: a.stem)
def test_pacote_entra_no_banco(arquivo):
    x = pacotes.conferir(pacotes.LICAO, json.loads(arquivo.read_text(encoding="utf-8")))
    assert x.chave == arquivo.stem and x.materia == "portugues" and x.tema == "portugues"
    seeds = (BASE_DIR / "seeds" / "trilha-2027-jaguaribe-itaitinga.yaml").read_text(encoding="utf-8")
    assert x.assunto in seeds and acervo.do_assunto(x.assunto)
    tipos = {i.desenho["tipo"] for i in x.ideias if i.desenho}
    assert len(tipos) >= 2 or "interpretacao" in x.chave
    for i in x.ideias:
        assert i.desenho, f"{i.ident}: toda ideia tem desenho"
        assert i.troca, f"{i.ident}: a troca da banca"
        assert all(t.nome in licoes.NOMES_DA_REGRA for t in i.lei)


def test_os_desenhos_novos_saem_na_tela_e_tem_fala():
    molde = templates.env.get_template("partials/desenhos.html").module
    vistos = set()
    for a in ARQUIVOS:
        for i in licoes.montar(json.loads(a.read_text(encoding="utf-8")), a.stem).ideias:
            for d in filter(None, (i.desenho, *(q.desenho for q in (i.tente, *i.perguntas)))):
                html = str(molde.desenho(d))
                vistos.add(d["tipo"])
                assert 'aria-label="' in html and len(d["descricao"]) > 15, (a.stem, i.ident)
                assert "href" not in html and "url(" not in html
    assert vistos >= DESENHOS_NOVOS


def test_texto_marcado_numera_o_trecho_e_carimba_a_frase():
    d = licoes.por_chave("pt-interpretacao-1") or licoes.montar(_bruta("pt-interpretacao-1"), "x")
    desenho = d.ideia("extrapola").desenho
    assert [p["marca"] for p in desenho["partes"] if p["marca"]] == [1, 2, 3]
    assert "".join(p["texto"] for p in desenho["partes"]) == desenho["trecho"], "marcar nao muda o texto"
    html = str(templates.env.get_template("partials/desenhos.html").module.desenho(desenho))
    assert html.count("<mark") == 3 and "Foi além do texto" in html and "Está no texto" in html
    assert "Foi além do texto: " in desenho["descricao"], "o Ouvir le o carimbo"
    # como apoio de uma pergunta, o texto sai limpo: marca entregaria a resposta
    apoio = d.ideia("extrapola").perguntas[0].desenho
    assert not apoio["julga"] and all(not p["marca"] for p in apoio["partes"])


def test_texto_de_apoio_nunca_vem_marcado_antes_da_resposta():
    for a in ARQUIVOS:
        for i in licoes.montar(json.loads(a.read_text(encoding="utf-8")), a.stem).ideias:
            for q in (i.tente, *i.perguntas):
                if q.desenho and q.desenho["tipo"] == "texto":
                    assert not q.desenho["julga"], (a.stem, i.ident, q.ident)


def _desenho(nome, ideia, **muda):
    def estraga(d):
        next(i for i in d["ideias"] if i["id"] == ideia)["entenda"]["desenho"].update(muda)
    return nome, estraga


@pytest.mark.parametrize("nome, estraga, parte", [
    ("pt-crase", lambda d: d["ideias"][0]["entenda"].update(lei=[{"texto": "x", "base": "y"}]), "nao tem lei; use regra"),
    ("pt-crase", lambda d: d.update(materia="latim"), "materia"),
    ("pt-crase", lambda d: d["ideias"][0]["entenda"]["regra"][0].update(nome="Na letra da lei"), "nao existe"),
    ("pt-crase", lambda d: d["ideias"][0]["entenda"]["regra"][0].update(marcar=["zebra"]), "nao esta no texto da regra"),
    ("pt-crase", lambda d: d["ideias"][0]["entenda"]["troca"].update(de="zebra"), "nao esta na regra, no desenho nem no caso"),
    ("pt-crase", lambda d: d["ideias"][0]["entenda"]["desenho"].update(parcelas=[{"valor": "a", "nome": "x"}]), "de 2 a 3 itens"),
    ("pt-crase", lambda d: d["ideias"][1]["entenda"]["desenho"].update(saidas=[]), "de 2 a 4 itens"),
    (*_desenho("pt-interpretacao-1", "reduz", marcas=[{"palavra": "zebra"}]), "nao esta no trecho"),
    (*_desenho("pt-interpretacao-1", "reduz", julga=[{"como": "chuta", "frase": "x"}]), "nao existe"),
    (*_desenho("pt-interpretacao-1", "reduz", julga=[{"como": "dito", "frase": "x", "marca": 9}]), "nao existe no trecho"),
    ("pt-interpretacao-1", lambda d: d["ideias"][1]["entenda"].pop("desenho"), "precisa de regra ou de desenho"),
])
def test_defeito_e_recusado_e_diz_onde(nome, estraga, parte):
    dados = _bruta(nome)
    estraga(dados)
    with pytest.raises(LicaoInvalida, match=re.escape(parte)):
        licoes.montar(dados, "teste")


def test_a_liga_aponta_para_blocos_que_existem():
    base = {"tipo": "frase", "descricao": "d", "blocos": [{"texto": "Os carros"}, {"texto": "pararam"}]}
    d = licoes._desenho(copy.deepcopy(base) | {"liga": {"de": 1, "para": 2, "nome": "manda em"}}, "x")
    assert d["liga"] == {"de": "Os carros", "para": "pararam", "nome": "manda em"}
    for ruim in ({"de": 1, "para": 3, "nome": "n"}, {"de": 1, "para": 1, "nome": "n"}, {"de": "1", "para": 2, "nome": "n"}):
        with pytest.raises(LicaoInvalida, match="blocos diferentes"):
            licoes._desenho(copy.deepcopy(base) | {"liga": ruim}, "x")


def test_a_tela_nao_chama_gramatica_de_lei(cliente):
    for chave in ("pt-crase", "pt-interpretacao-1"):
        for n in range(1, len(licoes.por_chave(chave).ideias) + 1):
            html = cliente.get(f"/licao/{chave}/ideia/{n}?r=0").text
            assert "letra da lei" not in html.lower() and "Texto da lei" not in html
    html = cliente.get("/licao/pt-crase/ideia/1?r=0").text
    assert '<p class="olho">Exemplos</p>' in html and "conta-soma" in html
    # interpretacao sem regra escrita: a caixa some, e nao fica vazia
    assert "letra-lei" not in cliente.get("/licao/pt-interpretacao-1/ideia/2?r=0").text


def test_as_licoes_de_lei_continuam_com_a_letra_da_lei(cliente):
    html = cliente.get("/licao/quem-passa-primeiro/ideia/1?r=0").text
    assert "Na letra da lei: CTB, art. 29" in html


def test_licao_inteira_do_comeco_ao_fim(cliente):
    x = licoes.por_chave("pt-interpretacao-1")
    for n in range(1, len(x.ideias) + 1):
        assert cliente.get(f"/licao/{x.chave}/ideia/{n}").status_code == 200
        assert cliente.post(f"/licao/{x.chave}/ideia/{n}", data={"posicao": 0}).status_code == 200
        pagina = cliente.get(f"/licao/{x.chave}/lembre/{n}")
        assert pagina.status_code == 200 and x.ideias[n - 1].perguntas[0].desenho["trecho"][:40] in pagina.text
    assert cliente.get(f"/licao/{x.chave}/mapa").status_code == 200


def test_a_volta_de_uma_ideia_sem_regra_tem_base():
    x = licoes.montar(_bruta("pt-interpretacao-1"), "x")
    item = voltas.da_ideia(x, "extrapola", x.ideia("extrapola").perguntas[0])
    assert item.base == x.fonte_nome and item.trecho == ""
    crase = licoes.montar(_bruta("pt-crase"), "x")
    assert "Obedeça" in voltas.da_ideia(crase, "conta", crase.ideia("conta").perguntas[0]).trecho


def test_a_lista_separa_por_materia(cliente):
    html = cliente.get("/licoes").text
    assert "<h1>Lições</h1>" in html and "Lições de lei" not in html
    ids = re.findall(r'<h2 class="materia-licoes" id="(m-\d+)">([^<]+)', html)
    assert ("Português" in {nome.strip() for _, nome in ids}) and len(ids) >= 3
    for ident, _ in ids:
        assert f'href="#{ident}"' in html
