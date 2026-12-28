"""O "Comece por aqui": a ordem sai da contagem, e as telas nao se contradizem."""
from __future__ import annotations

import json
import re
from collections import Counter
from datetime import date

import pytest
import yaml
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import BASE_DIR
from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import Disciplina, Edital, Plano, RespostaMetodo
from app.services import licoes, metodo, o_que_cai, pacotes

PORTUGUES = sorted((BASE_DIR / "pacotes" / "licoes-portugues").glob("*.json"))
NORMAS = "Normas gerais de circulacao e conduta (art. 26-67)"
INTERPRETACAO = "Compreensao e interpretacao de textos"


@pytest.fixture()
def cliente():
    """Trilha ativa, zero resposta, licoes do repositorio e as de Portugues."""
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    pacotes.esquecer()
    with TestClient(app) as c:
        with SessionLocal() as db:
            for arquivo in PORTUGUES:
                pacotes.gravar(db, pacotes.LICAO, json.loads(arquivo.read_text(encoding="utf-8")))
            db.commit()
            pacotes.sincronizar(db)
            edital = db.scalar(select(Edital).where(Edital.nome.like("%Trilha%"))).id
        c.post("/planos", data={
            "edital_id": edital, "nome": "Trilha", "data_inicio": date.today().isoformat(), "ordem": "trilha",
            **{f"minutos_{d}": 90 for d in ("seg", "ter", "qua", "qui", "sex", "sab", "dom")}})
        yield c
    licoes.usar_do_banco({})
    pacotes.esquecer()


@pytest.fixture()
def banco(cliente):
    with SessionLocal() as db:
        yield db


def _plano(db) -> Plano:
    return db.scalar(select(Plano).where(Plano.ativo.is_(True)))


def _fazer(db, chave: str) -> None:
    db.add(RespostaMetodo(chave=f"fim:{chave}", momento="lembre", certa=True))
    db.commit()


# ---------------------------------------------------------------- a contagem
def test_contagem_fecha_e_usa_o_nome_do_edital():
    d = yaml.safe_load(o_que_cai.ARQUIVO.read_text(encoding="utf-8"))
    trilha = yaml.safe_load((BASE_DIR / "seeds" / "trilha-2027-jaguaribe-itaitinga.yaml").read_text(encoding="utf-8"))
    nomes = {a["nome"] for x in trilha["disciplinas"] for a in x["assuntos"]}
    assert set(d["assuntos"]) <= nomes, "nome diferente do seed nao acha o assunto"
    soma: Counter = Counter()
    for contagem in d["assuntos"].values():
        soma.update(contagem)
    assert set(soma) == set(d["amostras"])
    for chave, amostra in d["amostras"].items():
        assert 0 < soma[chave] <= amostra["de"], chave
    for x in licoes.todas():
        assert o_que_cai.pontos(x.assunto) > 0, f"{x.chave}: licao de assunto sem contagem"


def test_o_motivo_so_cita_o_que_foi_contado():
    assert o_que_cai.motivo(INTERPRETACAO) == "É o que mais cai em Português: 61 de 230 questões."
    assert o_que_cai.motivo(NORMAS) == "É o que mais cai em trânsito: 16 de 93 questões."
    assert o_que_cai.motivo("Pontuacao") == "Caiu em 17 de 230 questões de Português."
    assert o_que_cai.motivo("Licitacoes e contratos administrativos").startswith("Na Consulpam, foi 30 em cada 100")
    # resolucao sozinha caiu pouco: o numero e o de todas juntas
    assert o_que_cai.motivo("Res. CONTRAN 798/2020 - Fiscalizacao de velocidade") == (
        "As resoluções do Contran foram 18 de 93 questões de trânsito.")
    assert "menos de 3" in o_que_cai.motivo("qualquer", apoio=True)
    for sem_dado in ("Assunto que nao existe", "Fonologia: fonemas, silabas e encontros"):
        assert o_que_cai.motivo(sem_dado) == "Está no edital, mas apareceu pouco nas provas contadas."
    assert o_que_cai.pontos("Assunto que nao existe") == 0


# ------------------------------------------------------------------- a ordem
def test_primeiro_o_que_mais_vale_e_materias_alternadas(banco):
    ordem = metodo.licoes_em_ordem(_plano(banco))
    assert [x.chave for x in ordem[:2]] == ["pt-interpretacao-1", "quem-passa-primeiro"]
    assert {x.chave for x in ordem} == {x.chave for x in licoes.todas()} and len(ordem) == 24
    assert len({x.tema for x in ordem[:5]}) >= 3, "17 de Portugues em fila cansam e ensinam menos"
    posicao = {x.chave: i for i, x in enumerate(ordem)}
    assert posicao["pt-classes"] < posicao["pt-interpretacao-2"] < posicao["pt-pontuacao"] < posicao["pt-vozes"]


def test_disciplina_de_zero_ponto_continua_a_outra(banco):
    """No banco dele, Medidas administrativas mora em "6. CTB - cai menos", que
    vale zero ponto. Sozinha ela so viria depois de tudo."""
    edital = _plano(banco).edital
    ctb = next(d for d in edital.disciplinas if d.nome.startswith("1. CTB"))
    resto = Disciplina(edital=edital, nome="6. CTB - cai menos", peso=2, questoes=0, pontos=0, ordem=99)
    medidas = next(a for a in ctb.assuntos if a.nome.startswith("Medidas administrativas"))
    medidas.disciplina = resto
    banco.commit()
    banco.expire_all()
    edital = _plano(banco).edital
    nomes = [a.nome for a in metodo.fila(edital, metodo.situacao(banco), 160)]
    assert nomes.index(medidas.nome) < 110 and nomes[1] == NORMAS


# ----------------------------------------------------- as telas dizem o mesmo
def _telas(cliente, banco) -> tuple[str, str]:
    """(o que Hoje diz que abre a sessao, o primeiro passo da sessao)"""
    hoje = cliente.get("/").text
    diz = re.search(r"Começa por ([^<]+)</small>", hoje).group(1).strip()
    sessao = cliente.get("/sessao?minutos=50").text
    primeiro = re.search(r'<ol class="roteiro">.*?<b>([^<]+)</b>', sessao, re.S).group(1).strip()
    return diz, primeiro


def test_primeira_vez_as_tres_telas_indicam_a_mesma_licao(cliente, banco):
    html = cliente.get("/licoes").text
    cartao = html[html.index('class="grande"'):]
    cartao = cartao[:cartao.index("</a>")]
    assert "Comece por aqui" in cartao and 'href="/licao/pt-interpretacao-1"' in html
    nome = licoes.por_chave("pt-interpretacao-1").nome
    assert nome in cartao and "61 de 230 questões" in html and ">15</b>" in html
    assert html.count("letra-prova") == 3, "cai nas tres provas"
    assert _telas(cliente, banco) == (nome, f"Lição: {nome}")
    # materia que elimina e nao tem licao aparece desde o primeiro dia
    depois = html[html.index("Depois dela"):html.index("A lista toda")]
    assert "Matemática na mão" in depois and "Quem passa primeiro" in depois and "menos de 3 certas" in depois


def test_a_indicacao_anda_a_cada_licao_e_acaba_nas_voltas(cliente, banco):
    feitas = []
    for _ in range(len(licoes.todas())):
        x = metodo.comece_por_aqui(banco, _plano(banco))
        assert x["agora"]["chave"] not in feitas
        assert x["agora"]["href"] not in {p["href"] for p in x["depois"]} and 1 <= len(x["depois"]) <= 4
        # o que a sessao abre e sempre o primeiro da fila
        passo = metodo.montar(banco, _plano(banco), 50)[0]
        dito = x["sessao"] or x["agora"]
        assert (passo["tipo"], passo["chave"]) == (dito["tipo"], dito["chave"])
        feitas.append(x["agora"]["chave"])
        _fazer(banco, feitas[-1])
        if len(feitas) in (1, 6):
            html = cliente.get("/licoes").text
            assert "Agora é esta" in html and f"{len(feitas)} de 24 feitas" in html
    assert feitas[:2] == ["pt-interpretacao-1", "quem-passa-primeiro"]
    html = cliente.get("/licoes").text
    assert "As 24 lições estão feitas" in html and 'class="grande" href="/sessao"' in html
    assert "24 de 24 feitas" in html and "O que vem agora" in html


def test_licao_por_fora_da_sessao_passa_a_vez_para_outra_materia(banco):
    plano = _plano(banco)
    _fazer(banco, "pt-interpretacao-1")
    s = metodo.situacao(banco)
    fila = [a.nome for a in metodo.fila(plano.edital, s, 40)]
    assert fila[0] == NORMAS and INTERPRETACAO in fila, "o quiz e a segunda licao do assunto continuam na fila"


def test_sem_plano_a_tela_abre_e_indica(cliente, banco):
    for p in banco.scalars(select(Plano)):
        p.ativo = False
    banco.commit()
    html = cliente.get("/licoes").text
    assert "Comece por aqui" in html and "Sessão de hoje</a> segue" not in html


def test_com_o_plano_do_metodo_as_telas_seguem_a_agenda(cliente, banco):
    cliente.post("/metodo/plano")
    banco.expire_all()
    assert metodo.no_metodo(_plano(banco))
    x = metodo.comece_por_aqui(banco, _plano(banco))
    passo = metodo.montar(banco, _plano(banco), 50)[0]
    dito = x["sessao"] or x["agora"]
    assert (passo["tipo"], passo["chave"]) == (dito["tipo"], dito["chave"])
    diz, primeiro = _telas(cliente, banco)
    assert primeiro.endswith(diz)
