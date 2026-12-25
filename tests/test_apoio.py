"""Anotacoes por assunto e aulas do curso ligadas ao conteudo."""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.models.apoio import Anotacao, AulaConteudo
from scripts.importar_aulas import aulas_do_pacote, gravar

RAIZ = Path(__file__).resolve().parent.parent
CHAVE = "pacote-normas"
LINK = "https://drive.google.com/file/d/abc/view"


@pytest.fixture()
def cliente():
    from app.database import SessionLocal
    from app.main import app

    with TestClient(app) as c:
        yield c
    with SessionLocal() as sessao:  # o banco do app e um arquivo: nao deixa resto
        sessao.execute(delete(Anotacao))
        sessao.execute(delete(AulaConteudo))
        sessao.commit()


def _anotacoes():
    from app.database import SessionLocal

    with SessionLocal() as sessao:
        return list(sessao.scalars(select(Anotacao)))


def test_tela_do_assunto_carrega_o_apoio(cliente):
    html = cliente.get(f"/estudo/{CHAVE}").text
    assert f'hx-get="/apoio/{CHAVE}"' in html


def test_anotacao_salva_reaparece_e_apaga_quando_fica_vazia(cliente):
    vazio = cliente.get(f"/apoio/{CHAVE}").text
    assert "Minhas anotações" in vazio and "Aulas do curso" not in vazio

    salvo = cliente.post(f"/apoio/{CHAVE}/anotacao", data={"texto": "  art. 29 <b>cai</b> sempre \r\n"})
    assert salvo.status_code == 200 and "Anotação salva" in salvo.text
    assert [n.texto for n in _anotacoes()] == ["art. 29 <b>cai</b> sempre"]

    de_novo = cliente.get(f"/apoio/{CHAVE}").text
    assert "art. 29 &lt;b&gt;cai&lt;/b&gt; sempre" in de_novo, "texto do usuario sai escapado"

    cliente.post(f"/apoio/{CHAVE}/anotacao", data={"texto": "segunda versão"})
    assert [n.texto for n in _anotacoes()] == ["segunda versão"], "uma linha por assunto"

    apagado = cliente.post(f"/apoio/{CHAVE}/anotacao", data={"texto": "   "})
    assert "Anotação apagada" in apagado.text and _anotacoes() == []


def test_anotacao_e_do_assunto_nao_do_arquivo(cliente):
    """Conteudo escrito aqui e conteudo de pacote do mesmo assunto mostram a
    mesma anotacao: a chave e o nome do assunto do edital."""
    from app.services import conteudo as acervo

    por_assunto: dict[str, list] = {}
    for c in acervo.todos():
        por_assunto.setdefault(c.assunto, []).append(c)
    dupla = next((cs for cs in por_assunto.values() if len(cs) > 1), None)
    if dupla is None:
        pytest.skip("nenhum assunto com dois conteudos")
    cliente.post(f"/apoio/{dupla[0].chave}/anotacao", data={"texto": "vale para os dois"})
    assert "vale para os dois" in cliente.get(f"/apoio/{dupla[1].chave}").text


def test_apoio_de_conteudo_que_nao_existe_da_404(cliente):
    assert cliente.get("/apoio/nao-existe").status_code == 404
    assert cliente.post("/apoio/nao-existe/anotacao", data={"texto": "x"}).status_code == 404


PACOTE = {
    "assuntos": [
        {
            "id": "normas",
            "aulas_estrategia": [
                {"aula": "CTB, aula 01", "o_que_ler": "circulação e <b>conduta</b>", "arquivo_no_drive": LINK},
                {"aula": "CTB, aula 02", "o_que_ler": "", "arquivo_no_drive": None},
            ],
        },
        {"id": "snt", "aulas_estrategia": []},
    ]
}


def test_aulas_do_pacote_viram_linhas_sem_html():
    linhas = aulas_do_pacote(PACOTE)
    assert [(l["conteudo_chave"], l["ordem"], l["aula"]) for l in linhas] == [
        ("pacote-normas", 0, "CTB, aula 01"),
        ("pacote-normas", 1, "CTB, aula 02"),
    ]
    assert linhas[0]["o_que_ler"] == "circulação e conduta" and linhas[0]["url"] == LINK
    assert linhas[1]["url"] == ""


def test_importar_de_novo_troca_as_aulas_sem_duplicar(db):
    assert gravar(db, aulas_do_pacote(PACOTE)) == 2
    assert gravar(db, aulas_do_pacote(PACOTE)) == 2
    assert len(list(db.scalars(select(AulaConteudo)))) == 2


def test_aula_aparece_na_tela_com_o_link_que_esta_no_banco(cliente):
    from app.database import SessionLocal

    with SessionLocal() as sessao:
        gravar(sessao, aulas_do_pacote(PACOTE))
    html = cliente.get(f"/apoio/{CHAVE}").text
    assert "Aulas do curso" in html and "CTB, aula 01" in html and LINK in html
    assert 'rel="noopener"' in html
    assert "CTB, aula 02" in html, "aula sem link aparece como texto"


def test_conteudo_e_scripts_nao_levam_link_do_drive():
    """O repositorio e publico: as aulas do pacote vao para o banco, nao para
    o git. (Os seeds ja traziam `material_url` do Drive antes disto; nao sao
    cobertos aqui.)"""
    achados = subprocess.run(
        ["git", "-c", f"safe.directory={RAIZ.as_posix()}", "grep", "-lI", "-e", "drive.google.com", "-e", "docs.google.com", "--", "app", "scripts"],
        cwd=RAIZ, capture_output=True, text=True,
    ).stdout.split()
    assert achados == [], f"link do Drive em arquivo versionado: {achados}"
