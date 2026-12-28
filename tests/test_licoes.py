"""Licoes de lei: formato, texto oficial, desenhos, mapa e a entrada pelo banco."""
from __future__ import annotations

import copy
import json
import re

import pytest
import yaml

from app.config import BASE_DIR
from app.routers.deps import templates
from app.services import conteudo as acervo
from app.services import licoes, pacotes
from app.services.licoes import LicaoInvalida

TODAS = licoes.todas()


def _bruta(nome: str = "quem-passa-primeiro") -> dict:
    return yaml.safe_load((licoes.PASTA / f"{nome}.yaml").read_text(encoding="utf-8"))


@pytest.mark.parametrize("licao", TODAS, ids=lambda x: x.chave)
def test_licao_do_repositorio(licao):
    assert 3 <= len(licao.ideias) <= 7 and licao.lacunas
    assert licao.fonte_url.startswith("https://www.planalto.gov.br/") or "gov.br/" in licao.fonte_url
    # o assunto e o nome exato do edital: e por ele que a sessao acha a licao
    seeds = " ".join(p.read_text(encoding="utf-8") for p in (BASE_DIR / "seeds").glob("*.yaml"))
    assert licao.assunto in seeds
    assert acervo.do_assunto(licao.assunto), "assunto sem quiz: o bloco ficaria pela metade"
    for ideia in licao.ideias:
        assert any(forte for t in ideia.lei for partes, _ in t.linhas for _, forte in partes), ideia.ident
        assert ideia.troca, "a troca da banca e metade do que se aprende"
        for q in (ideia.tente, *ideia.perguntas):
            assert len(q.comentarios) == len(q.alternativas) and all(q.comentarios)


def test_o_texto_da_lei_vem_do_arquivo_oficial_e_nao_da_licao():
    oficial = " ".join(" ".join(p.read_text(encoding="utf-8").split())
                       for p in (BASE_DIR / "app" / "leis" / "fontes").glob("*.txt"))
    trechos = [(partes, t.base) for x in TODAS for i in x.ideias for t in i.lei for partes, _ in t.linhas if t.base.startswith("CTB")]
    assert len(trechos) > 50
    for partes, base in trechos:
        inteiro = "".join(texto for texto, _ in partes)
        assert inteiro[:60] in oficial, base


def test_endereco_curto_do_artigo():
    lei = licoes.por_chave("quem-passa-primeiro").ideia("urgencia").lei[0]
    assert lei.base == "CTB, art. 29, VII, a, d, e, f"
    assert licoes.por_chave("quem-passa-primeiro").ideia("direita").lei[0].base == "CTB, art. 29, III, c"


@pytest.mark.parametrize("estraga, parte", [
    (lambda d: d["ideias"][0]["entenda"]["lei"][0].update(marcar=["pela esquerda do condutor"]), "nao esta no texto da lei"),
    (lambda d: d["ideias"][0]["entenda"]["lei"][0].update(onde=["III, z"]), "nao existe"),
    (lambda d: d["ideias"][0]["entenda"]["troca"].update(de="palavra que nao existe"), "nao esta no texto da lei mostrado"),
    (lambda d: d["ideias"][0]["entenda"].update(claro=["x" * 331]), "o limite e 330"),
    (lambda d: d["ideias"][0]["perguntas"][0].update(correta="E"), "correta deve ser uma letra"),
    (lambda d: d["ideias"][0]["perguntas"][0]["comentarios"].pop(), "comentarios"),
    (lambda d: d["ideias"][0]["tente"]["desenho"].update(tipo="foto"), "nao existe"),
    (lambda d: d["mapa"]["ramos"][0].update(folhas=["sem palavra marcada"]), "marque com **"),
    (lambda d: d["fonte"].pop("conferido_em"), "conferido_em"),
    (lambda d: d.update(ideias=d["ideias"][:2]), "de 3 a 7 itens"),
])
def test_licao_com_defeito_e_recusada_e_diz_onde(estraga, parte):
    dados = _bruta()
    estraga(dados)
    with pytest.raises(LicaoInvalida, match=re.escape(parte)):
        licoes.montar(dados, "teste")


def test_licao_entra_pelo_banco_como_os_quizzes(db):
    dados = _bruta()
    dados["chave"] = "licao-de-pdf"
    assert pacotes.gravar(db, pacotes.LICAO, dados) == "licao-de-pdf"
    db.commit()
    try:
        pacotes.sincronizar(db)
        x = licoes.por_chave("licao-de-pdf")
        assert x and x.do_banco and x in licoes.do_assunto(dados["assunto"])
        repetida = _bruta()
        with pytest.raises(pacotes.PacoteInvalido, match="ja existe um arquivo do app"):
            pacotes.conferir(pacotes.LICAO, repetida)
        com_html = copy.deepcopy(dados)
        com_html["ideias"][0]["titulo"] = "<b>oi</b>"
        with pytest.raises(pacotes.PacoteInvalido, match="HTML"):
            pacotes.conferir(pacotes.LICAO, com_html)
    finally:
        licoes.usar_do_banco({})
        pacotes.esquecer()


def test_script_reconhece_a_licao_e_monta_o_sql(tmp_path, capsys):
    from scripts import quiz_pacote

    dados = _bruta() | {"chave": "licao-de-pdf"}
    assert quiz_pacote.tipo_de(dados) == "licao"
    arquivo = tmp_path / "licao.json"
    arquivo.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
    assert quiz_pacote.main(["conferir", str(arquivo)]) == 0
    assert "licao-de-pdf, 17 questoes, 0 a conferir" in capsys.readouterr().out


def test_todo_tipo_de_desenho_tem_descricao_e_sai_na_tela():
    molde = templates.env.get_template("partials/desenhos.html").module
    vistos = set()
    for x in TODAS:
        for i in x.ideias:
            for d in filter(None, (i.desenho, *(q.desenho for q in (i.tente, *i.perguntas)))):
                html = str(molde.desenho(d))
                vistos.add(d["tipo"])
                assert 'aria-label="' in html and len(d["descricao"]) > 15
                assert "href" not in html and "url(" not in html, "desenho e do app, sem imagem de fora"
    assert vistos >= {"cruzamento", "pista", "placas", "regua", "compara", "ordem", "numero"}


def test_mapa_volta_com_buracos_e_o_texto_inteiro_sai_para_ouvir():
    molde = templates.env.get_template("partials/desenhos.html").module
    x = licoes.por_chave("quem-passa-primeiro")
    cheio, furado, falado = str(molde.mapa(x)), str(molde.mapa(x, True)), str(molde.mapa_falado(x))
    assert "data-lacuna" not in cheio and furado.count("data-lacuna=") == len(x.lacunas) == 10
    for _, palavra in x.lacunas:
        assert f"<b>{palavra}</b>" in cheio and f'data-palavra="{palavra}"' in furado and palavra in falado
