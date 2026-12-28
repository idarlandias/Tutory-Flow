"""Simulado completo: carga das provas, nota, relogio e o caminho pela tela.

O relogio e testado injetando o "agora": nenhum teste dorme.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

import pytest
import yaml
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import Assunto, Disciplina, Edital, Erro, Plano, SimuladoFeito
from app.services import conteudo as acervo
from app.services import simulado as provas

T0 = datetime(2027, 1, 4, 8, 0, 0)
ITAITINGA = ("sim-t", "sim-g")
JAGUARIBE = "sim-j"
TREINO_ITAITINGA = ("sim-it1", "sim-it2", "sim-it3")


def _depois(segundos: int) -> datetime:
    return T0 + timedelta(seconds=segundos)


def _gabarito(simulado, erradas: set[int] = frozenset()) -> dict[int, str]:
    """Marca a certa em todas, menos nas `erradas` (essas levam outra letra)."""
    marcadas = {}
    for q in simulado.questoes:
        if q.numero in erradas:
            marcadas[q.numero] = next(letra for letra in q.letras if letra != q.gabarito)
        else:
            marcadas[q.numero] = q.gabarito
    return marcadas


def _numeros(simulado, materia: str) -> list[int]:
    return [q.numero for q in simulado.questoes if q.materia == materia]


# ------------------------------------------------------------------- carga
def test_as_provas_carregam_com_o_tamanho_do_edital():
    achadas = {s.chave: s for s in provas.todos()}
    assert set(achadas) == {"sim-t", "sim-g", "sim-j", *TREINO_ITAITINGA}
    for chave in TREINO_ITAITINGA:  # so a materia Itaitinga, 15 questoes
        s = achadas[chave]
        assert (len(s.questoes), s.alternativas, s.duracao_minutos) == (15, 5, 30)
        assert (s.total_de_pontos, s.minimo_total) == (15, 8)
    for chave in ITAITINGA:
        s = achadas[chave]
        assert (len(s.questoes), s.alternativas, s.duracao_minutos) == (50, 5, 240)
        assert s.banca == "IDIB" and (s.total_de_pontos, s.minimo_total) == (70, 35)
        assert all(len(q.alternativas) == 5 for q in s.questoes)
        assert not s.sem_conferencia
    j = achadas[JAGUARIBE]
    assert (len(j.questoes), j.alternativas, j.duracao_minutos) == (40, 4, 180)
    assert j.banca == "Consulpam" and (j.total_de_pontos, j.minimo_total) == (100, 50)
    assert all(len(q.alternativas) == 4 and q.gabarito in "ABCD" for q in j.questoes)


def test_cada_questao_conta_numa_materia_da_regra():
    for s in provas.todos():
        for r in s.regra:
            assert len(_numeros(s, r.materia)) == r.questoes, (s.chave, r.materia)
        assert sum(r.questoes for r in s.regra) == len(s.questoes)
        assert sum(r.pontos for r in s.regra) == s.total_de_pontos
    # Jaguaribe: a regra so tem dois grupos; a materia original fica em `area`
    j = provas.por_chave(JAGUARIBE)
    assert [r.materia for r in j.regra] == ["Conhecimentos gerais", "Conhecimentos específicos"]
    especificas = [q for q in j.questoes if q.materia == "Conhecimentos específicos"]
    assert {q.area for q in especificas} == {"Específicos"}
    gerais = {q.area for q in j.questoes if q.materia == "Conhecimentos gerais"}
    assert gerais == {"Português", "Matemática e lógica", "Informática", "Direito"}


def test_questoes_sem_segunda_conferencia_sao_as_cinco_de_jaguaribe():
    assert provas.por_chave(JAGUARIBE).sem_conferencia == (17, 20, 27, 31, 33)


def test_toda_questao_aponta_para_um_conteudo_que_existe():
    for s in provas.todos():
        for q in s.questoes:
            assert acervo.por_chave(q.conteudo_chave) is not None, (s.chave, q.numero)


def test_arquivos_de_simulado_nao_levam_link_para_o_repositorio():
    """O repositorio e publico: link do Drive do usuario nao pode entrar."""
    arquivos = sorted(provas.PASTA.glob("*.yaml"))
    assert len(arquivos) == 6
    for arquivo in arquivos:
        texto = arquivo.read_text(encoding="utf-8").lower()
        for proibido in ("http://", "https://", "drive.google", "docs.google"):
            assert proibido not in texto, f"{arquivo.name} traz {proibido}"


def _copia(tmp_path, muda):
    """sim-j com uma alteracao, gravado em pasta temporaria."""
    dados = yaml.safe_load((provas.PASTA / "sim-j.yaml").read_text(encoding="utf-8"))
    muda(dados)
    destino = tmp_path / "sim-j.yaml"
    destino.write_text(yaml.safe_dump(dados, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return destino


def test_a_copia_sem_alteracao_carrega(tmp_path):
    assert len(provas.ler_arquivo(_copia(tmp_path, lambda d: None)).questoes) == 40


@pytest.mark.parametrize(
    ("muda", "trecho"),
    [
        (lambda d: d["questoes"][0]["alternativas"].append("quinta"), "4 alternativas por questao"),
        (lambda d: d["questoes"][0].update(gabarito="E"), "gabarito deve ser uma letra de A a D"),
        (lambda d: d["questoes"][0].update(gabarito=""), "gabarito"),
        (lambda d: d["questoes"][0].update(materia="Conhecimentos específicos"), "a regra pede 20"),
        (lambda d: d["questoes"][0].update(materia="Outra"), "nao esta na regra"),
        (lambda d: d["questoes"].pop(3), "deveria ser a de numero 4"),
        (lambda d: d.update(total_de_pontos=90), "a regra soma 100 pontos"),
        (lambda d: d.update(minimo_total=120), "minimo_total"),
        (lambda d: d["regra"][0].update(minimo_de_acertos=21), "nao cabe"),
        (lambda d: d.update(alternativas=3), "4 ou 5"),
        (lambda d: d.update(duracao_minutos=0), "duracao_minutos"),
        (lambda d: d["questoes"][0].update(comentario=" "), "texto vazio"),
        (lambda d: d["questoes"][0].update(texto="t9"), "nao existe em `textos`"),
        (lambda d: d["questoes"][1].update(
            alternativas=[d["questoes"][1]["alternativas"][0]] * 4), "alternativas repetidas"),
        (lambda d: d.update(chave="outro"), "deve se chamar outro.yaml"),
    ],
)
def test_arquivo_fora_do_formato_e_recusado(tmp_path, muda, trecho):
    with pytest.raises(provas.SimuladoInvalido, match=trecho):
        provas.ler_arquivo(_copia(tmp_path, muda))


def test_texto_de_prova_guarda_a_quebra_de_linha_e_o_destaque():
    """Enunciado com itens I, II, III e "o termo destacado" dependem disso."""
    t = provas.por_chave("sim-t")
    assert "\nI. " in t.questao(1).enunciado and "\nII. " in t.questao(1).enunciado
    assert "**os cones**" in t.questao(15).enunciado
    assert "**" not in provas.sem_marcas(t.questao(15).enunciado)
    assert "\n" not in provas.sem_marcas(t.questao(1).enunciado)


# -------------------------------------------------------------------- nota
def test_gabaritar_aprova_com_a_nota_cheia():
    for s in provas.todos():
        nota = provas.corrigir(s, _gabarito(s))
        assert nota.aprovado and nota.passou_no_total and not nota.reprovou_em
        assert (nota.acertos, nota.pontos, nota.em_branco) == (len(s.questoes), s.total_de_pontos, 0)


def test_pontos_seguem_o_peso_de_cada_materia():
    t = provas.por_chave("sim-t")
    # erra 3 de Especificos (2 pontos cada) e 1 de Portugues (1 ponto)
    erradas = set(_numeros(t, "Específicos")[:3] + _numeros(t, "Português")[:1])
    nota = provas.corrigir(t, _gabarito(t, erradas))
    assert nota.pontos == 70 - 3 * 2 - 1 and nota.acertos == 46
    por_materia = {m.materia: m for m in nota.materias}
    assert (por_materia["Específicos"].acertos, por_materia["Específicos"].pontos) == (17, 34)
    assert por_materia["Específicos"].pontos_possiveis == 40
    assert nota.aprovado


def test_reprova_por_materia_mesmo_com_nota_alta():
    """Itaitinga pede 3 de 5 em Conhecimentos de Itaitinga: 2 acertos reprovam,
    ainda que o total passe folgado do minimo."""
    t = provas.por_chave("sim-t")
    nota = provas.corrigir(t, _gabarito(t, set(_numeros(t, "Itaitinga")[:3])))
    assert nota.pontos == 67 and nota.passou_no_total
    assert not nota.aprovado and nota.reprovou_em == ("Itaitinga",)
    itaitinga = next(m for m in nota.materias if m.materia == "Itaitinga")
    assert (itaitinga.acertos, itaitinga.minimo, itaitinga.faltaram, itaitinga.passou) == (2, 3, 1, False)


def test_no_limite_do_minimo_da_materia_passa():
    t = provas.por_chave("sim-t")
    nota = provas.corrigir(t, _gabarito(t, set(_numeros(t, "Itaitinga")[:2])))
    assert nota.aprovado and not nota.reprovou_em


def test_reprova_por_total_mesmo_passando_em_cada_materia():
    """Jaguaribe: basta 1 acerto por grupo, mas o total pede 50 de 100."""
    j = provas.por_chave(JAGUARIBE)
    gerais, especificas = (_numeros(j, r.materia) for r in j.regra)
    certas = set(gerais[:5] + especificas[:5])
    marcadas = {n: letra for n, letra in _gabarito(j).items() if n in certas}
    nota = provas.corrigir(j, marcadas)
    assert nota.pontos == 25 and not nota.reprovou_em
    assert not nota.passou_no_total and not nota.aprovado
    assert nota.em_branco == 30

    # 10 + 10 acertos = 50 pontos: exatamente o minimo, passa
    certas = set(gerais[:10] + especificas[:10])
    no_limite = provas.corrigir(j, {n: l for n, l in _gabarito(j).items() if n in certas})
    assert no_limite.pontos == 50 and no_limite.aprovado


def test_zerar_um_grupo_reprova_em_jaguaribe():
    j = provas.por_chave(JAGUARIBE)
    especificas = set(_numeros(j, "Conhecimentos específicos"))
    nota = provas.corrigir(j, {n: l for n, l in _gabarito(j).items() if n in especificas})
    assert nota.pontos == 50 and nota.passou_no_total
    assert not nota.aprovado and nota.reprovou_em == ("Conhecimentos gerais",)


# ----------------------------------------------------------------- relogio
def test_relogio_desconta_a_pausa(db):
    j = provas.por_chave(JAGUARIBE)
    feito = provas.iniciar(db, j, agora=T0)
    assert feito.duracao_segundos == 180 * 60 and len(feito.respostas) == 40
    assert provas.segundos_restantes(feito, T0) == 10800
    assert provas.segundos_usados(feito, _depois(600)) == 600

    provas.pausar(db, feito, _depois(600))
    assert feito.pausado
    # uma hora parado: o relogio nao anda
    assert provas.segundos_usados(feito, _depois(4200)) == 600
    assert provas.segundos_restantes(feito, _depois(4200)) == 10200
    assert not provas.esgotado(feito, _depois(999_999)), "pausada nao esgota"

    provas.retomar(db, feito, _depois(4200))
    assert not feito.pausado and feito.segundos_pausados == 3600
    assert provas.segundos_usados(feito, _depois(4800)) == 1200
    # segunda pausa soma na primeira
    provas.pausar(db, feito, _depois(4800))
    provas.retomar(db, feito, _depois(5100))
    assert feito.segundos_pausados == 3900
    assert provas.segundos_restantes(feito, _depois(5100)) == 10800 - 1200


def test_pausar_duas_vezes_nao_reinicia_a_pausa(db):
    feito = provas.iniciar(db, provas.por_chave(JAGUARIBE), agora=T0)
    provas.pausar(db, feito, _depois(100))
    provas.pausar(db, feito, _depois(900))
    assert feito.pausado_em == _depois(100)
    provas.retomar(db, feito, _depois(1000))
    provas.retomar(db, feito, _depois(5000))  # ja retomada: nao soma de novo
    assert feito.segundos_pausados == 900


def test_prova_pausada_nao_aceita_resposta(db):
    feito = provas.iniciar(db, provas.por_chave(JAGUARIBE), agora=T0)
    provas.marcar(db, feito, 1, "B", _depois(10))
    provas.pausar(db, feito, _depois(20))
    with pytest.raises(provas.ProvaFechada):
        provas.marcar(db, feito, 2, "A", _depois(30))
    with pytest.raises(provas.ProvaFechada):
        provas.marcar_revisar(db, feito, 2, agora=_depois(30))
    provas.retomar(db, feito, _depois(40))
    provas.marcar(db, feito, 2, "A", _depois(50))
    assert provas.marcadas(feito) == {1: "B", 2: "A"}


def test_marcar_recusa_letra_fora_da_prova_e_aceita_apagar(db):
    feito = provas.iniciar(db, provas.por_chave(JAGUARIBE), agora=T0)
    with pytest.raises(ValueError):
        provas.marcar(db, feito, 1, "E", T0)  # Jaguaribe vai de A a D
    with pytest.raises(ValueError):
        provas.marcar(db, feito, 41, "A", T0)
    provas.marcar(db, feito, 1, "d", T0)
    assert provas.marcadas(feito) == {1: "D"}
    provas.marcar(db, feito, 1, "", T0)
    assert provas.marcadas(feito) == {}
    assert provas.marcar_revisar(db, feito, 3, agora=T0).revisar is True
    assert provas.marcar_revisar(db, feito, 3, agora=T0).revisar is False


def test_tempo_esgotado_entrega_sozinho_com_a_hora_do_fim(db):
    j = provas.por_chave(JAGUARIBE)
    feito = provas.iniciar(db, j, agora=T0)
    certas = _gabarito(j)
    for numero in range(1, 31):  # 30 certas = 75 pontos; 10 em branco
        provas.marcar(db, feito, numero, certas[numero], _depois(60))
    provas.pausar(db, feito, _depois(120))
    provas.retomar(db, feito, _depois(420))  # 5 minutos de pausa

    assert not provas.conferir_relogio(db, feito, agora=_depois(10800 + 299))
    assert feito.entregue_em is None

    # o pedido so chega horas depois; vale a hora em que o tempo acabou
    assert provas.conferir_relogio(db, feito, agora=_depois(50_000))
    assert feito.entregue_em == _depois(10800 + 300)
    assert feito.automatica and feito.segundos_usados == 10800
    assert (feito.acertos, feito.total, feito.pontos, feito.aprovado) == (30, 40, 75.0, True)
    assert [r.correta for r in feito.respostas] == [True] * 30 + [False] * 10
    with pytest.raises(provas.ProvaFechada):
        provas.marcar(db, feito, 40, "A", _depois(50_001))
    # entregar de novo nao muda nada
    assert provas.entregar(db, feito, agora=_depois(60_000)) == 0
    assert feito.entregue_em == _depois(10800 + 300)


def test_sem_tempo_nao_aceita_resposta_mesmo_antes_de_conferir(db):
    feito = provas.iniciar(db, provas.por_chave(JAGUARIBE), agora=T0)
    with pytest.raises(provas.ProvaFechada):
        provas.marcar(db, feito, 1, "A", _depois(10800))
    provas.marcar(db, feito, 1, "A", _depois(10799))


def test_entrega_manual_guarda_o_tempo_usado(db):
    j = provas.por_chave(JAGUARIBE)
    feito = provas.iniciar(db, j, agora=T0)
    provas.pausar(db, feito, _depois(1000))
    # entregar em pausa fecha a pausa antes de contar
    provas.entregar(db, feito, agora=_depois(3000))
    assert feito.entregue_em == _depois(3000) and not feito.automatica
    assert feito.segundos_usados == 1000 and feito.pausado_em is None
    assert (feito.acertos, feito.aprovado) == (0, False)
    assert provas.em_aberto(db, j) is None
    assert provas.ultimos(db)[JAGUARIBE].id == feito.id


def test_uma_prova_aberta_de_cada_vez_e_descartar_apaga(db):
    j = provas.por_chave(JAGUARIBE)
    feito = provas.iniciar(db, j, agora=T0)
    assert provas.em_aberto(db, j).id == feito.id
    assert provas.em_aberto(db, provas.por_chave("sim-t")) is None
    provas.descartar(db, feito)
    assert provas.em_aberto(db, j) is None and not provas.ultimos(db)


# --------------------------------------------------------- caderno de erros
@pytest.fixture()
def plano_pt(db):
    """Plano cujo edital tem o assunto principal do conteudo pacote-pt1."""
    nome = acervo.por_chave("pacote-pt1").assunto
    ed = Edital(nome="Edital Simulado", banca="B", data_prova=date(2027, 3, 20))
    disciplina = Disciplina(edital=ed, nome="Portugues", peso=1, ordem=0)
    assunto = Assunto(disciplina=disciplina, nome=nome, ordem=0, horas_teoria=1)
    plano = Plano(edital=ed, nome="Plano Simulado", data_inicio=date(2027, 1, 4), ativo=True,
                  minutos_seg=120, minutos_ter=120, minutos_qua=120, minutos_qui=120,
                  minutos_sex=120, minutos_sab=120, minutos_dom=0)
    db.add_all([ed, disciplina, assunto, plano])
    db.commit()
    return {"plano": plano, "assunto": assunto}


def test_erro_do_simulado_vai_para_o_caderno_quando_o_assunto_esta_no_plano(db, plano_pt):
    j = provas.por_chave(JAGUARIBE)
    do_plano = [q for q in j.questoes if q.assunto == "pt1"]
    de_fora = [q for q in j.questoes if q.assunto != "pt1"]
    assert len(do_plano) >= 2 and de_fora

    feito = provas.iniciar(db, j, agora=T0)
    errada, em_branco = do_plano[0], do_plano[1]
    letra = next(l for l in errada.letras if l != errada.gabarito)
    provas.marcar(db, feito, errada.numero, letra, _depois(10))
    provas.marcar(db, feito, de_fora[0].numero, "A" if de_fora[0].gabarito != "A" else "B", _depois(10))
    no_caderno = provas.entregar(db, feito, plano_pt["plano"], agora=_depois(100))

    erros = list(db.scalars(select(Erro).order_by(Erro.id)))
    # so as de pt1: a errada e as em branco (entrega manual). As de outros
    # assuntos nao tem lugar no plano.
    assert no_caderno == len(erros) == len(do_plano)
    assert {e.assunto_id for e in erros} == {plano_pt["assunto"].id}
    primeiro = next(e for e in erros if f"questão {errada.numero}." in e.anotacao)
    assert primeiro.questao == provas.sem_marcas(errada.enunciado)[:300]
    assert f"Certa: {errada.gabarito}) " in primeiro.anotacao
    assert f"Marquei: {letra}) " in primeiro.anotacao
    assert provas.sem_marcas(errada.comentario) in primeiro.anotacao
    branco = next(e for e in erros if f"questão {em_branco.numero}." in e.anotacao)
    assert "Marquei: em branco" in branco.anotacao

    # errar de novo a mesma questao nao duplica enquanto nao foi revista
    outra = provas.iniciar(db, j, agora=_depois(200))
    provas.marcar(db, outra, errada.numero, letra, _depois(210))
    assert provas.entregar(db, outra, plano_pt["plano"], agora=_depois(300)) == 0


def test_entrega_pelo_relogio_nao_despeja_as_em_branco_no_caderno(db, plano_pt):
    j = provas.por_chave(JAGUARIBE)
    errada = next(q for q in j.questoes if q.assunto == "pt1")
    feito = provas.iniciar(db, j, agora=T0)
    provas.marcar(
        db, feito, errada.numero, next(l for l in errada.letras if l != errada.gabarito), T0
    )
    assert provas.conferir_relogio(db, feito, plano_pt["plano"], agora=_depois(20_000))
    erros = list(db.scalars(select(Erro)))
    assert len(erros) == 1 and f"questão {errada.numero}." in erros[0].anotacao


def test_sem_plano_a_prova_e_corrigida_e_nada_vai_para_o_caderno(db):
    feito = provas.iniciar(db, provas.por_chave(JAGUARIBE), agora=T0)
    assert provas.entregar(db, feito, None, agora=_depois(60)) == 0
    assert db.scalar(select(Erro)) is None and feito.entregue_em


def test_tentativas_moram_em_tabelas_novas():
    """O banco da nuvem so recebe create_all: coluna nova em tabela antiga nao
    nasce sozinha. A tentativa de simulado completo tem tabelas so dela."""
    assert SimuladoFeito.__tablename__ == "simulados_feitos"
    assert {"simulados_feitos", "respostas_simulado"} <= set(Base.metadata.tables)
    colunas = set(Base.metadata.tables["provas_estudo"].columns.keys())
    assert colunas == {
        "id", "tipo", "conteudo_chave", "meta_id", "criada_em", "concluida_em", "acertos", "total",
    }, "provas_estudo ganhou ou perdeu coluna: producao nao recebe ALTER"


# -------------------------------------------------------------------- HTTP
@pytest.fixture(scope="module")
def cliente():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with TestClient(app) as c:
        yield c


def _iniciar(cliente, chave: str) -> int:
    r = cliente.post(f"/simulado/{chave}/iniciar", follow_redirects=False)
    assert r.status_code == 303
    return int(r.headers["location"].rsplit("/", 1)[1])


def _atrasar(feito_id: int, segundos: int) -> None:
    """Faz de conta que a prova comecou `segundos` antes."""
    with SessionLocal() as db:
        feito = db.get(SimuladoFeito, feito_id)
        feito.iniciado_em -= timedelta(seconds=segundos)
        db.commit()


def test_lista_mostra_as_provas_e_a_largada_mostra_a_regra(cliente):
    r = cliente.get("/simulado")
    assert r.status_code == 200
    for s in provas.todos():
        assert s.nome in r.text and f'href="/simulado/{s.chave}"' in r.text
        largada = cliente.get(f"/simulado/{s.chave}").text
        assert f'action="/simulado/{s.chave}/iniciar"' in largada
        for regra in s.regra:
            assert regra.materia in largada and f"mínimo de {regra.minimo_de_acertos} " in largada
    assert "35 de 70 pontos" in r.text and "50 de 100 pontos" in r.text
    assert "4h00 de prova" in r.text and "3h00 de prova" in r.text
    assert "Você ainda não fez esta prova" in r.text
    jaguaribe = cliente.get(f"/simulado/{JAGUARIBE}").text
    assert "5 questões sem segunda conferência" in jaguaribe and "17, 20, 27, 31, 33" in jaguaribe
    assert cliente.get("/simulado/nao-existe").status_code == 404
    # olhar a largada nao liga o relogio
    with SessionLocal() as db:
        assert db.query(SimuladoFeito).count() == 0


def test_simulado_tem_entrada_no_menu_e_na_tela_simulados(cliente):
    html = cliente.get("/simulado").text
    i = html.index('class="menu-mais')
    menu = html[i:html.index("</details>", i)]
    assert 'href="/simulado"' in menu and 'href="/simulados"' in menu
    assert 'href="/simulado"' in cliente.get("/simulados", follow_redirects=True).text


def test_fluxo_da_prova_pela_tela(cliente):
    j = provas.por_chave(JAGUARIBE)
    feito_id = _iniciar(cliente, JAGUARIBE)
    base = f"/simulado/prova/{feito_id}"

    tela = cliente.get(base)
    assert tela.status_code == 200
    assert "Questão 1 de 40" in tela.text and 'id="relogio"' in tela.text
    assert 'role="timer"' in tela.text and "Pausar" in tela.text
    assert tela.text.count('name="letra"') == 4, "Jaguaribe tem quatro alternativas"
    assert "Faltam 40 questões em branco" in tela.text
    assert j.questao(1).alternativas[0] in tela.text
    # a grade tem um link por questao
    for numero in (1, 20, 40):
        assert f'href="{base}?q={numero}"' in tela.text

    # responder leva para a seguinte, na ordem da prova
    r = cliente.post(f"{base}/responder", data={"numero": 1, "letra": j.questao(1).gabarito},
                     follow_redirects=False)
    assert (r.status_code, r.headers["location"]) == (303, f"{base}?q=2")
    assert cliente.post(f"{base}/responder", data={"numero": 2, "letra": "E"}).status_code == 422
    assert cliente.post(f"{base}/responder", data={"numero": 99, "letra": "A"}).status_code == 422

    # com `fica`, a tela nova continua na questao e mostra o que foi marcado
    r = cliente.post(f"{base}/responder", data={"numero": 1, "letra": j.questao(1).gabarito, "fica": 1},
                     follow_redirects=False)
    assert r.headers["location"] == f"{base}?q=1"
    assert cliente.get(f"{base}?q=1").text.count('aria-pressed="true"') == 1
    # antes de entregar: o mapa inteiro e o que falta, sem a questao
    conferindo = cliente.get(f"{base}?confirma=1&q=1").text
    assert "Entregar a prova?" in conferindo and "Faltam 39 questões em branco" in conferindo
    assert "Entregar assim mesmo" in conferindo and 'name="letra"' not in conferindo

    # marcar para revisar grava junto a alternativa escolhida e fica na questao
    r = cliente.post(f"{base}/revisar", data={"numero": 5, "letra": "A"}, follow_redirects=False)
    assert r.headers["location"] == f"{base}?q=5"
    tela = cliente.get(f"{base}?q=5")
    assert "marcada para revisar" in tela.text and "Tirar a marca de revisar" in tela.text
    assert "Faltam 38 questões em branco" in tela.text
    assert "Questão 5: respondida, para revisar" in tela.text

    # iniciar de novo retoma a mesma tentativa
    assert _iniciar(cliente, JAGUARIBE) == feito_id
    lista = cliente.get("/simulado").text
    assert "Prova em andamento" in lista and "2 de 40 respondidas" in lista

    # pausa: a questao some da tela e a resposta nao entra
    assert cliente.post(f"{base}/pausar", follow_redirects=False).status_code == 303
    pausada = cliente.get(f"{base}?q=3")
    assert "Prova pausada" in pausada.text and "Retomar a prova" in pausada.text
    assert j.questao(3).alternativas[0] not in pausada.text
    assert 'name="letra"' not in pausada.text
    assert "Prova em andamento, pausada" in cliente.get("/simulado").text
    r = cliente.post(f"{base}/responder", data={"numero": 3, "letra": "A"}, follow_redirects=False)
    assert r.headers["location"] == base
    with SessionLocal() as db:
        assert set(provas.marcadas(db.get(SimuladoFeito, feito_id))) == {1, 5}
    cliente.post(f"{base}/retomar")
    assert "Questão 2 de 40" in cliente.get(base).text, "volta na primeira em branco"

    # aviso de fim de tempo do navegador com tempo sobrando: nao entrega
    r = cliente.post(f"{base}/entregar", data={"motivo": "tempo"}, follow_redirects=False)
    assert r.headers["location"] == base
    assert "Questão 2 de 40" in cliente.get(base).text

    # entrega
    r = cliente.post(f"{base}/entregar", follow_redirects=False)
    assert r.status_code == 303
    resultado = cliente.get(base)
    assert "Resultado do simulado" in resultado.text and "Não passou" in resultado.text
    assert "Gabarito comentado" in resultado.text and "Por matéria" in resultado.text
    assert "Conhecimentos gerais" in resultado.text and "Conhecimentos específicos" in resultado.text
    assert "faltou em Conhecimentos específicos" in resultado.text
    assert resultado.text.count("Questão sem segunda conferência") == 5
    # o porque de cada alternativa: 40 questoes, 4 alternativas
    assert resultado.text.count('class="porque"') == 160
    assert resultado.text.count("<article") == 40
    # gancho do botao Ouvir e link para o conteudo do assunto
    assert 'data-ouvir="#comentario-1"' in resultado.text and 'id="comentario-1"' in resultado.text
    assert f'href="/estudo/{j.questao(1).conteudo_chave}"' in resultado.text
    assert f"{j.questao(1).gabarito}, você acertou" in resultado.text
    # filtros do gabarito
    assert cliente.get(f"{base}?ver=branco").text.count("<article") == 38
    erradas = cliente.get(f"{base}?ver=erradas").text
    assert erradas.count("<article") == (0 if j.questao(5).gabarito == "A" else 1)
    # prova entregue nao muda mais
    r = cliente.post(f"{base}/responder", data={"numero": 3, "letra": "A"}, follow_redirects=False)
    assert r.headers["location"] == base
    assert cliente.post(f"{base}/descartar", follow_redirects=False).headers["location"] == base
    assert "Última nota" in cliente.get("/simulado").text
    # comecar outra abre tentativa nova
    nova = _iniciar(cliente, JAGUARIBE)
    assert nova != feito_id
    assert cliente.post(f"/simulado/prova/{nova}/descartar",
                        follow_redirects=False).headers["location"] == "/simulado"
    assert cliente.get(f"/simulado/prova/{nova}").status_code == 404


def test_prova_esquecida_aberta_se_entrega_no_proximo_pedido(cliente):
    feito_id = _iniciar(cliente, "sim-t")
    base = f"/simulado/prova/{feito_id}"
    t = provas.por_chave("sim-t")
    cliente.post(f"{base}/responder", data={"numero": 1, "letra": t.questao(1).gabarito})
    assert cliente.get(base).text.count('name="letra"') == 5

    _atrasar(feito_id, 4 * 3600 - 3)  # restam 3 segundos: o aviso do navegador ja vale
    r = cliente.post(f"{base}/entregar", data={"motivo": "tempo"}, follow_redirects=False)
    assert r.status_code == 303
    resultado = cliente.get(base)
    assert "entregue sozinha" in resultado.text and "Resultado do simulado" in resultado.text
    with SessionLocal() as db:
        feito = db.get(SimuladoFeito, feito_id)
        assert feito.automatica and (feito.acertos, feito.total) == (1, 50)

    # outra tentativa, esquecida aberta: a lista ja a entrega
    outra = _iniciar(cliente, "sim-t")
    _atrasar(outra, 5 * 3600)
    lista = cliente.get("/simulado").text
    assert "Prova em andamento" not in lista
    with SessionLocal() as db:
        feito = db.get(SimuladoFeito, outra)
        assert feito.automatica and feito.segundos_usados == 4 * 3600
        assert feito.entregue_em == feito.iniciado_em + timedelta(hours=4)
    # e responder depois do tempo cai no resultado, sem gravar
    terceira = _iniciar(cliente, "sim-t")
    _atrasar(terceira, 5 * 3600)
    r = cliente.post(f"/simulado/prova/{terceira}/responder", data={"numero": 2, "letra": "A"},
                     follow_redirects=False)
    assert r.headers["location"] == f"/simulado/prova/{terceira}"
    with SessionLocal() as db:
        assert not provas.marcadas(db.get(SimuladoFeito, terceira))


def test_destaque_do_enunciado_vira_negrito_e_o_resto_e_escapado(cliente):
    feito_id = _iniciar(cliente, "sim-g")
    tela = cliente.get(f"/simulado/prova/{feito_id}?q=4").text
    assert "**" not in tela
    assert 'class="enunciado' in tela
    t = _iniciar(cliente, "sim-t")
    tela = cliente.get(f"/simulado/prova/{t}?q=15").text
    assert '<strong class="destaque">os cones</strong>' in tela
    for feito in (feito_id, t):
        cliente.post(f"/simulado/prova/{feito}/descartar")


def test_rotas_de_simulado_que_nao_existem_dao_404(cliente):
    assert cliente.post("/simulado/nao-existe/iniciar").status_code == 404
    assert cliente.get("/simulado/prova/999999").status_code == 404
    assert cliente.post("/simulado/prova/999999/entregar").status_code == 404


def test_simulado_entregue_aparece_no_painel_de_desempenho(db):
    """Sem isto o resultado ficava so na tela do proprio simulado."""
    from datetime import datetime, timedelta

    from app.services import simulado as provas

    assert provas.historico(db) == []
    sim = provas.por_chave("sim-j")
    inicio = datetime(2027, 1, 10, 8, 0)
    feito = provas.iniciar(db, sim, agora=inicio)
    assert provas.historico(db) == [], "prova aberta nao entra"
    for q in sim.questoes[:30]:
        provas.marcar(db, feito, q.numero, q.gabarito, agora=inicio)
    provas.entregar(db, feito, agora=inicio + timedelta(minutes=90))

    (linha,) = provas.historico(db)
    assert (linha["chave"], linha["acertos"], linha["total"], linha["em_branco"]) == ("sim-j", 30, 40, 10)
    assert linha["pontos"] == 75 and linha["aprovado"] is True and linha["minutos_usados"] == 90
    assert [m["materia"] for m in linha["materias"]] == [r.materia for r in sim.regra]
    assert sum(m["acertos"] for m in linha["materias"]) == 30
