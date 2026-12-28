"""Matematica na mao dentro da Sessao de hoje: tres contas e segue o quiz."""
from __future__ import annotations

from datetime import date

from app.exatas import catalogo
from app.exatas.nucleo import gerar, numero
from app.models import SessaoMetodo, TreinoExatas
from app.services import exatas, metodo
from tests.test_metodo import _plano, banco, cliente  # noqa: F401


def _so_de(monkeypatch, nome):
    """A fila do dia comeca pelo assunto `nome`."""
    da_fila = metodo.proximos

    def primeiro(db, plano, quantos, s=None):
        alvo = next(a for d in plano.edital.disciplinas for a in d.assuntos if a.nome == nome)
        return [alvo, *[a for a in da_fila(db, plano, quantos, s) if a is not alvo]]

    monkeypatch.setattr(metodo, "proximos", primeiro)


def _faz(cliente, banco, treino_id):
    """Resolve um treino pela tela, sem errar, e devolve o HTML final."""
    banco.expire_all()
    t = banco.get(TreinoExatas, treino_id)
    p, url = exatas.problema(t), f"/exatas/treino/{treino_id}"
    if exatas.falta_palpite(t, p):
        cliente.post(f"{url}/palpite", data={"resposta": ""})
    html = ""
    for passo in p.passos[t.passo:]:
        if t.nivel == 1:
            html = cliente.post(f"{url}/avancar").text
        else:
            certo = numero(passo.resposta) if passo.tipo == "numero" else passo.resposta if passo.tipo == "escolha" else sorted(passo.resposta)
            html = cliente.post(f"{url}/passo", data={"resposta": certo}).text
    return html


def test_bloco_de_matematica_tem_tres_contas_e_leva_ao_quiz(cliente, banco, monkeypatch):  # noqa: F811
    _so_de(monkeypatch, catalogo.PORCENTO)
    passos = metodo.montar(banco, _plano(banco), 25)
    assert [p["tipo"] for p in passos[:2]] == ["exatas", "quiz"] and passos[0]["chave"] == "parte"
    assert "Matemática na mão: " in cliente.get("/sessao?minutos=25").text

    r = cliente.post("/sessao", data={"minutos": 25})
    assert r.url.path.startswith("/exatas/treino/")
    # sair e voltar cai na mesma conta
    assert 'href="/sessao"' in r.text and cliente.get("/sessao/agora").url.path == r.url.path
    for n in (1, 2, 3):
        html = _faz(cliente, banco, int(r.url.path.rsplit("/", 1)[1]))
        assert ("Seguir a sessão" in html) is (n == 3), n
        if n < 3:
            r = cliente.get("/sessao/agora")
    assert cliente.get("/sessao/agora").url.path.startswith("/sessao/prova/")
    banco.expire_all()
    sessao = metodo.aberta(banco)
    assert sessao.passos[0]["feito"] and sessao.passos[0]["feitos"] == 3
    assert [t.nivel for t in banco.query(TreinoExatas).order_by(TreinoExatas.id)] == [1, 2, 4]


def test_conta_de_fora_da_sessao_nao_conta_para_ela(cliente, banco, monkeypatch):  # noqa: F811
    _so_de(monkeypatch, catalogo.PORCENTO)
    cliente.post("/sessao", data={"minutos": 25})
    _faz(cliente, banco, int(cliente.post("/exatas/conjuntos/treinar").url.path.rsplit("/", 1)[1]))
    banco.expire_all()
    assert metodo.aberta(banco).passos[0]["feitos"] == 0


def test_conta_que_saiu_do_catalogo_nao_trava_a_sessao(cliente, banco):  # noqa: F811
    sessao = SessaoMetodo(dia=date.today(), minutos=25)
    sessao.passos = [{"tipo": "exatas", "chave": "sumiu", "nome": "x", "quantas": 3, "feitos": 0, "minutos": 9}]
    banco.add(sessao)
    banco.commit()
    assert cliente.get("/sessao/agora").url.path == "/sessao/fim"


def test_assunto_dominado_volta_ao_caminho_comum(db):
    for h in (h for h in catalogo.TODAS if h.assunto == catalogo.SEQUENCIAS):
        for _ in range(4):
            t = exatas.abrir(db, h, 5)
            exatas.marcar(t, exatas.problema(t), gerar(h.gerador, t.semente).certa)
    assert exatas.do_assunto(db, catalogo.SEQUENCIAS) is None
    assert exatas.do_assunto(db, "Crase") is None
    assert exatas.do_assunto(db, catalogo.LOGICA).chave == "conjuntos"


def test_no_plano_real_a_matematica_entra_sozinha_na_sessao(cliente, banco):  # noqa: F811
    """Sem empurrar nada: seguindo a fila da Trilha, chega a vez da matematica."""
    from datetime import timedelta

    plano, hoje = _plano(banco), date.today()
    com_treino = {h.assunto for h in catalogo.TODAS}
    assert com_treino <= {a.nome for d in plano.edital.disciplinas for a in d.assuntos}
    for dia in range(30):
        passos = metodo.montar(banco, plano, 90, hoje + timedelta(days=dia))
        if any(p["tipo"] == "exatas" for p in passos):
            break
        feita = SessaoMetodo(dia=hoje + timedelta(days=dia), minutos=90)
        feita.passos = [p | {"feito": True} for p in passos]
        banco.add(feita)
        banco.flush()
    else:
        raise AssertionError("trinta sessoes sem matematica")
    i = next(i for i, p in enumerate(passos) if p["tipo"] == "exatas")
    assert passos[i + 1]["tipo"] == "quiz" and passos[i]["assunto"] == passos[i + 1]["assunto"]
