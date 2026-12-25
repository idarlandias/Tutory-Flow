"""Modo Lei seca: o texto e literal, o exercicio e corrigivel, o erro volta."""
from __future__ import annotations

import hashlib
import re
from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.database import Base, SessionLocal, engine
from app.leis.infracoes import tabela
from app.leis.texto import FONTES, NOTA, ler_fonte, trocas
from app.main import app
from app.models import CartaoEstudo, Edital, Meta, StatusMeta, TentativaLeiSeca, TipoMeta
from app.services import estudo
from app.services import lei_seca as motor

HOJE = date.today()
ARQUIVOS = [arq for _, _, arq in motor.TEMAS if arq]


# ------------------------------------------------------------ texto literal
@pytest.mark.parametrize("arquivo", ARQUIVOS)
def test_texto_na_tela_e_pedaco_exato_da_fonte(arquivo):
    cru = " ".join((FONTES / arquivo).read_text(encoding="utf-8").split())
    for a in ler_fonte(arquivo).artigos:
        assert a.texto in cru
        assert " ".join(d.texto for d in a.dispositivos) == a.texto
        for d in a.dispositivos:
            assert "".join(t.texto for t in d.trechos) == d.texto
            for t in d.trechos:
                assert d.texto[t.inicio:].startswith(t.texto)


def test_medidas_administrativas_batem_com_a_impressao_digital_da_pagina():
    """O sha256 foi calculado na propria pagina do Planalto, no navegador."""
    linhas = (FONTES / "ctb-art-269-a-279.txt").read_text(encoding="utf-8").splitlines()
    sha = next(x for x in linhas if "sha256" in x).split()[-1]
    texto = "\n".join(x for x in linhas if not x.startswith("#"))
    assert hashlib.sha256(texto.encode()).hexdigest() == sha


def test_artigo_colado_e_titulo_de_capitulo_saem_do_artigo_anterior():
    por = {a.numero: a for a in ler_fonte("ctb-art-26-a-67.txt").artigos}
    assert por["67"].texto.endswith("contrato de seguro.")
    assert por["67-B"].vetado and "67-B" not in por["67-A"].texto


def test_avisos_de_alterado_e_sem_vigor():
    por = motor.artigos()
    assert por["ctb-40"].alteracoes == ["Lei 14.071/2020"]
    assert por["ctb-40"].sem_vigor == ["IV"]
    assert por["ctb-28"].alteracoes == [] and por["ctb-28"].sem_vigor == []
    assert "II" in por["ctb-187"].sem_vigor
    # vetado inteiro nao vira estudo
    assert "56" not in {a.numero for b in motor.blocos() for a in b.artigos}


# ------------------------------------------------------------ infracoes
def test_nenhuma_infracao_ficou_escondida_ou_no_inciso_errado():
    """A fonte mistura "-" e "–": o art. 231, VIII ja herdou a natureza do IX."""
    por = {(x.artigo, x.inciso): x for x in tabela()}
    assert por["231", "VIII"].grau == "gravíssima"
    assert por["231", "IX"].grau == "média"
    assert por["165-B", ""].grau == "gravíssima"
    assert por["230", "I"].grau == por["230", "VI"].grau == "gravíssima"
    assert por["218", "III"].penalidade.startswith("multa (três vezes)")
    assert por["252", "V"].ressalvas == ["parágrafo único"]  # celular na mao: gravissima
    assert ("187", "II") not in por and ("244", "IV") not in por
    for x in tabela():
        assert x.conduta and x.natureza and x.penalidade, x
        for celula in (x.conduta, x.natureza, x.penalidade, x.medida):
            assert not re.search(r"(Infração|Penalidade|Medida [Aa]dministrativa) ?[-–]", celula), x


def test_celulas_da_tabela_sao_texto_do_artigo():
    por = {
        a.numero: " ".join(NOTA.sub(" ", a.texto).split()).replace(" ;", ";")
        for a in ler_fonte("ctb-art-161-a-255.txt").artigos
    }
    for x in tabela():
        for celula in (x.natureza, x.penalidade, x.medida):
            assert celula in por[x.artigo], x


# ------------------------------------------------------------ blocos e exercicios
def test_blocos_tem_de_5_a_10_artigos_sem_repetir_e_na_ordem_pedida():
    vistos = [a.chave for b in motor.blocos() for a in b.artigos]
    assert len(vistos) == len(set(vistos))
    assert set(vistos) == {k for k, a in motor.artigos().items() if not a.vetado}
    for b in motor.blocos():
        assert 5 <= len(b.artigos) <= 10 and b.minutos <= 18, b.chave
    temas = list(dict.fromkeys(b.tema for b in motor.blocos()))
    assert temas == ["normas", "infracoes", "medidas", "vias"]


def test_troca_muda_um_detalhe_so_e_nunca_uma_nota_da_fonte():
    for artigo in motor.artigos().values():
        for d in artigo.dispositivos:
            for t in trocas(d):
                assert t.texto != d.texto and t.certo.lower() != t.errado.lower()
                assert d.texto[t.inicio:].startswith(t.certo)
                assert NOTA.findall(t.texto) == NOTA.findall(d.texto)


def test_toda_caca_tem_resposta_e_so_a_palavra_trocada_vale():
    for b in motor.blocos():
        for rodada in range(4):
            assert {a.certa for a in motor.afirmacoes(b, rodada)} == {True, False}
            for artigo in b.cacar:
                c = motor.caca(artigo, rodada)
                certas = [
                    p.texto for linha in c.linhas for p in linha["palavras"] if c.acertou(p.posicao)
                ]
                assert certas and c.troca.errado in " ".join(certas), (artigo.numero, rodada)
    assert not c.acertou("0:99999") and not c.acertou("x")


def test_partes_do_passo_3_cobrem_o_artigo_inteiro():
    for artigo in motor.artigos().values():
        telas = motor.partes(artigo.chave)
        if telas:
            assert [d for t in telas for d in t] == list(artigo.dispositivos)


# ------------------------------------------------------------ nota e cartoes
def _lembrar(db, artigo, erros=0):
    for i, tela in enumerate(motor.partes(artigo.chave), 1):
        chaves = [
            motor.chave_do_cartao(artigo, d, t.inicio)
            for d in tela if not d.sem_vigor for t in d.palavras
        ]
        motor.corrigir_lembrar(db, artigo, i, set(chaves[:erros]))


def _cacar(db, artigo, acerta=True):
    rodada = motor.situacao(db).rodadas.get((artigo.chave, "cacar"), 0)
    c = motor.caca(artigo, rodada)
    certa = next(p.posicao for x in c.linhas for p in x["palavras"] if c.acertou(p.posicao))
    return motor.corrigir_caca(db, artigo, rodada, certa if acerta else "0:0")


def test_so_domina_com_80_por_cento_e_vale_a_ultima_rodada(db):
    artigo = motor.artigos()["ctb-165"]
    _lembrar(db, artigo)
    assert motor.situacao(db).nota("ctb-165") is None, "faltou o passo 4"
    _cacar(db, artigo, acerta=False)
    assert motor.situacao(db).nota("ctb-165") == 0.5
    assert not motor.situacao(db).dominado("ctb-165")
    _cacar(db, artigo)
    assert motor.situacao(db).dominado("ctb-165")
    _lembrar(db, artigo, erros=4)
    assert not motor.situacao(db).dominado("ctb-165"), "vale a ultima, nao a melhor"


def test_erro_vira_cartao_em_1_3_7_14_e_30_dias(db):
    artigo = motor.artigos()["ctb-61"]
    _lembrar(db, artigo, erros=1)
    estado = db.scalars(select(CartaoEstudo)).first()
    dia, esperas = HOJE, []
    for _ in range(5):
        esperas.append((estado.proxima - dia).days)
        dia = estado.proxima
        estudo.responder_cartao(db, estado.chave, "acertei", hoje=dia)
    assert esperas == [1, 3, 7, 14, 30]


def test_cartao_mostra_a_lacuna_e_a_palavra_da_lei(db):
    _lembrar(db, motor.artigos()["ctb-61"], erros=2)
    for c in motor.cartoes_em_uso(db).cartoes:
        assert c.frente.startswith("Complete o art. 61:") and "______" in c.frente
        assert c.verso in motor.artigos()["ctb-61"].texto and c.base.startswith("CTB, art. 61")
    amanha = HOJE + timedelta(days=1)
    assert estudo.cartoes_para_hoje(db, HOJE) == 0
    assert estudo.cartoes_para_hoje(db, amanha) == len(motor.cartoes_em_uso(db).cartoes) > 0
    assert motor.cartao("lei-seca/ctb-61/naoexiste") is None


def test_reenviar_a_mesma_tela_nao_conta_duas_vezes(db):
    b = motor.blocos()[0]
    for _ in range(2):
        motor.corrigir_tentar(db, b, 0, [True, True, True])
    assert len(db.scalars(select(TentativaLeiSeca)).all()) == 3
    artigo = b.cacar[0]
    for _ in range(2):
        motor.corrigir_caca(db, artigo, 0, "0:0")
    assert len(db.scalars(select(TentativaLeiSeca).where(TentativaLeiSeca.passo == "cacar")).all()) == 1


def test_bloco_do_dia_avanca_quando_domina(db):
    primeiro, segundo = motor.blocos()[:2]
    assert motor.bloco_do_dia(motor.situacao(db)) == primeiro
    for artigo in primeiro.artigos:
        _lembrar(db, artigo)
        if artigo in primeiro.cacar:
            _cacar(db, artigo)
    assert motor.situacao(db).do_bloco(primeiro)["dominado"]
    assert motor.bloco_do_dia(motor.situacao(db)) == primeiro, "no mesmo dia fica nele"
    for t in db.scalars(select(TentativaLeiSeca)):
        t.em = datetime.now() - timedelta(days=1)
    db.flush()
    assert motor.bloco_do_dia(motor.situacao(db)) == segundo


# ------------------------------------------------------------ HTTP
@pytest.fixture(scope="module")
def cliente():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with TestClient(app) as c:
        with SessionLocal() as db:
            edital = db.scalars(select(Edital).where(Edital.nome.like("%Trilha%"))).one().id
        c.post("/planos", data={
            "edital_id": edital, "nome": "Trilha", "data_inicio": HOJE.isoformat(),
            "ordem": "trilha", "incluir_lei_seca": "true",
            **{f"minutos_{d}": 180 for d in ("seg", "ter", "qua", "qui", "sex", "sab", "dom")},
        })
        yield c


def test_todas_as_telas_de_todos_os_blocos_abrem(cliente):
    for b in motor.blocos():
        telas = [(1, 0), (2, 0), (5, 0)]
        telas += [(3, i) for i in range(len(b.lembrar))] + [(4, i) for i in range(len(b.cacar))]
        for passo, i in telas:
            r = cliente.get(f"/lei-seca/{b.chave}?passo={passo}&i={i}")
            assert r.status_code == 200, (b.chave, passo, i)
    assert cliente.get("/lei-seca/nada").status_code == 404
    assert cliente.get("/lei-seca/normas-1?passo=3&i=99").status_code == 404
    assert cliente.get("/lei-seca/normas-1?passo=9").status_code == 404


def test_indice_mostra_o_que_nao_foi_conferido(cliente):
    html = cliente.get("/lei-seca").text
    assert "Não conferido" in html and "CF/88 - Art. 144" in html and "arts. 256 a 268" in html
    assert 'href="/lei-seca/infracoes"' in html


def test_tabela_filtra_por_natureza(cliente):
    todas = cliente.get("/lei-seca/infracoes").text.count('data-c="conduta"')
    leves = cliente.get("/lei-seca/infracoes?natureza=leve").text.count('data-c="conduta"')
    assert todas == len(tabela()) and 0 < leves < todas
    assert cliente.get("/lei-seca/infracoes?natureza=x").status_code == 422


def test_fluxo_completo_fecha_a_meta_do_dia(cliente):
    with SessionLocal() as db:
        meta = db.scalars(
            select(Meta).where(Meta.tipo == TipoMeta.LEI_SECA, Meta.data == HOJE)
        ).first()
        assert meta and meta.status == StatusMeta.PENDENTE
        meta_id = meta.id
    hoje = cliente.get("/").text
    assert 'href="/lei-seca/normas-1"' in hoje
    assert "Lei seca: CTB, arts. 26 a 34" in hoje
    assert "Lei seca: CTB - Normas" not in hoje
    r = cliente.post("/lei-seca/normas-1/tentar",
                     data={"rodada": 0, "q0": "certo", "q1": "certo", "q2": "certo"})
    assert r.status_code == 200 and "Você acertou" in r.text
    r = cliente.post("/lei-seca/normas-1/lembrar", data={"i": 0}, follow_redirects=False)
    assert r.headers["location"] == "/lei-seca/normas-1?passo=3&i=1"
    r = cliente.post("/lei-seca/normas-1/lembrar", data={"i": 0, "erradas": "inventada"})
    assert r.status_code == 422
    r = cliente.post("/lei-seca/normas-1/cacar",
                     data={"artigo": "ctb-26", "rodada": 0, "posicao": "0:0"})
    assert "Virou flashcard" in r.text and "Trocaram" in r.text
    assert cliente.post("/lei-seca/normas-1/cacar",
                        data={"artigo": "ctb-165", "rodada": 0, "posicao": "0:0"}).status_code == 404
    assert "Concluir a meta de hoje" in cliente.get("/lei-seca/normas-1?passo=5").text
    cliente.post("/lei-seca/normas-1/concluir")
    with SessionLocal() as db:
        assert db.get(Meta, meta_id).status == StatusMeta.CONCLUIDA
        for estado in db.scalars(select(CartaoEstudo)):
            estado.proxima = HOJE
        db.commit()
    assert "Complete o art." in cliente.get("/estudo/revisar").text


ABRIR_JUNTO = """
import sys, threading
sys.setswitchinterval(1e-5)
from app.services import lei_seca as motor
erros, largada = [], threading.Barrier(4)
def abrir():
    largada.wait()
    try:
        b = motor.blocos()[0]
        motor.afirmacoes(b, 0)
        for artigo in b.cacar:
            motor.caca(artigo, 0)
    except BaseException as erro:
        erros.append(repr(erro))
telas = [threading.Thread(target=abrir) for _ in range(4)]
[t.start() for t in telas]; [t.join() for t in telas]
print(erros)
sys.exit(bool(erros))
"""


def test_abrir_varias_telas_juntas_com_o_app_recem_ligado():
    """Duas telas ao mesmo tempo carregavam a lei duas vezes; uma copia nao
    achava a outra e o bloco dava erro 500 ate o app reiniciar. Processo novo,
    porque o defeito so existe na primeira carga."""
    import subprocess
    import sys

    from app.config import BASE_DIR

    r = subprocess.run(
        [sys.executable, "-c", ABRIR_JUNTO], cwd=BASE_DIR, capture_output=True, text=True, timeout=60
    )
    assert r.returncode == 0, r.stdout + r.stderr[-800:]
