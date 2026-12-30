"""Concursos lado a lado, heranca de progresso e as telas novas.

Roda contra os seeds de verdade: e neles que moram as fichas, as etiquetas
[J+T+G] e os nomes iguais que permitem levar o estudo de Jaguaribe para a
trilha.
"""
from __future__ import annotations

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import BASE_DIR
from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import Edital, Erro, FichaConcurso, Meta, MotivoErro, Plano, StatusMeta, TipoMeta
from app.services import concursos
from app.services import hoje as painel_hoje
from app.services.planner import (
    MODO_TRILHA,
    REVISAO_ENXUTA,
    eh_minimo,
    gerar_plano,
    minutos_por_semana,
)
from app.services.seed import importar_edital

SEMANA = {
    "minutos_seg": 120, "minutos_ter": 120, "minutos_qua": 120, "minutos_qui": 120,
    "minutos_sex": 120, "minutos_sab": 180, "minutos_dom": 0,
}


@pytest.fixture(scope="module")
def cliente():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with TestClient(app) as c:
        yield c


def _edital(db, trecho: str) -> Edital:
    return db.scalars(select(Edital).where(Edital.nome.like(f"%{trecho}%"))).one()


def _ativo(db) -> Plano:
    return db.scalars(select(Plano).where(Plano.ativo.is_(True))).one()


# ------------------------------------------------------------- etiquetas
def test_etiqueta_e_lida_do_comeco_da_nota():
    assert concursos.etiquetas("[J+T+G] aula 01") == ["J", "T", "G"]
    assert concursos.etiquetas("[T] sem material") == ["T"]
    assert concursos.etiquetas("aula 01 [J]") == [], "etiqueta so vale no comeco"
    assert concursos.etiquetas("") == [] and concursos.etiquetas(None) == []
    assert concursos.nota_sem_etiqueta("[J+T] aula 01 — Normas") == "aula 01 — Normas"


# ---------------------------------------------------------------- fichas
def test_os_tres_concursos_tem_ficha_em_ordem_de_prova(cliente):
    with SessionLocal() as db:
        cartoes = concursos.painel(db, hoje=date(2026, 12, 24))
    assert [c["ficha"].sigla for c in cartoes] == ["J", "T", "G"]
    assert [c["dias"] for c in cartoes] == [79, 86, 86]
    transito = cartoes[1]
    assert transito["ficha"].vagas == 10 and transito["ficha"].cadastro_reserva == 20
    assert transito["dias_inscricao"] == 32


def test_minimo_por_disciplina_do_idib_e_metade_dos_pontos(cliente):
    """8 de 15, 3 de 5 e 10 de 20: e a regra que elimina, tem de estar certa."""
    with SessionLocal() as db:
        do_idib = [f for f in db.scalars(select(FichaConcurso)).all() if f.sigla in ("T", "G")]
        assert len(do_idib) == 2
        for ficha in do_idib:
            linhas = ficha.estrutura
            assert [linha["minimo"] for linha in linhas] == [8, 3, 3, 3, 10]
            for linha in linhas:
                # o minimo e o menor numero de acertos que da 50% dos pontos
                assert linha["minimo"] * 2 >= linha["questoes"]
                assert (linha["minimo"] - 1) * 2 < linha["questoes"]
            assert sum(linha["questoes"] for linha in linhas) == ficha.edital.total_questoes == 50
            assert sum(linha["pontos"] for linha in linhas) == ficha.edital.total_pontos == 70
            assert ficha.minimo_disciplina == 0.5


def test_jaguaribe_nao_inventa_vaga_nem_salario(cliente):
    with SessionLocal() as db:
        ficha = _edital(db, "Jaguaribe").ficha
    assert ficha is not None and ficha.sigla == "J"
    assert ficha.vagas == 0 and ficha.salario == 0, "o que o seed nao traz fica vazio"


def test_ficha_chega_em_edital_que_ja_existia_sem_reimportar(cliente):
    """O edital de Jaguaribe ja esta no banco da nuvem, sem ficha. Importar
    de novo nao pode recriar o edital (apagaria o plano), mas tem de gravar
    a ficha."""
    with SessionLocal() as db:
        edital = _edital(db, "Jaguaribe")
        edital_id = edital.id
        db.delete(edital.ficha)
        db.commit()
        db.expire_all()
        assert db.get(Edital, edital_id).ficha is None

        de_novo = importar_edital(db, BASE_DIR / "seeds" / "consulpam-2026-jaguaribe-amt.yaml")
        assert de_novo.id == edital_id, "o edital foi recriado"
        assert de_novo.ficha is not None and de_novo.ficha.sigla == "J"


# ---------------------------------------------------- a trilha de verdade
def test_trilha_poe_portugues_e_logica_em_paralelo_desde_a_primeira_semana(cliente):
    """Portugues e Logica sao o ponto fraco de quem vai fazer a prova e
    eliminam em Itaitinga: nao podem ficar para o fim da fila."""
    with SessionLocal() as db:
        edital = _edital(db, "Trilha")
        cotas = {d.nome: minutos_por_semana(d) for d in edital.disciplinas if eh_minimo(d)}
        assert cotas == {
            "Paralelo - Lingua Portuguesa": 180,
            "Minimo - Conhecimentos de Itaitinga": 60,
            "Minimo - Raciocinio Logico e Matematica": 120,
            "Minimo - Informatica": 60,
        }
        fila_principal = [d for d in edital.disciplinas if not eh_minimo(d)]
        nomes = [d.nome for d in fila_principal]
        assert [n.split(" ")[0] for n in nomes] == ["1.", "2.", "3.", "4.", "5."]
        assert nomes[0].startswith("1. CTB")
        # logo depois do CTB vem o Direito que cai nas TRES provas, e so ele:
        # cada hora ali vale tres vezes. As Resolucoes ficam em seguida.
        comum = fila_principal[1]
        assert comum.nome.startswith("2. Direito") and len(comum.assuntos) == 7
        assert all(
            concursos.etiquetas(a.material_nota) == ["J", "T", "G"] for a in comum.assuntos
        )
        assert "Resolucoes" in nomes[2] and "Guarda" in nomes[3] and nomes[4].startswith("5. Direito")
        # nenhum assunto das tres provas ficou para tras no Direito do fim da fila
        assert not any(
            concursos.etiquetas(a.material_nota) == ["J", "T", "G"]
            for a in fila_principal[4].assuntos
        )
        # dividir o Direito em duas disciplinas nao muda o total de questoes e pontos
        assert comum.questoes + fila_principal[4].questoes == 25
        assert comum.pontos + fila_principal[4].pontos == 55.5
        assert sum(d.questoes for d in edital.disciplinas) == edital.total_questoes == 140
        # mexer na ordem nao pode perder nem duplicar assunto
        assert sum(len(d.assuntos) for d in edital.disciplinas) == 131

        inicio = date(2026, 12, 28)  # segunda-feira
        plano = Plano(
            edital_id=edital.id, edital=edital, nome="rascunho", data_inicio=inicio,
            incluir_lei_seca=True, **{chave: 180 for chave in SEMANA},
        )
        metas, _ = gerar_plano(plano, modo=MODO_TRILHA, minimo_semanal=True, revisao=REVISAO_ENXUTA)
        db.rollback()

        def minutos(semana: int) -> dict[str, int]:
            de, ate = inicio + timedelta(days=7 * semana), inicio + timedelta(days=7 * semana + 7)
            soma: dict[str, int] = {}
            for m in metas:
                if m.assunto is not None and de <= m.data < ate:
                    nome = m.assunto.disciplina.nome
                    soma[nome] = soma.get(nome, 0) + m.minutos
            return soma

        for semana in range(4):
            feito = minutos(semana)
            assert set(feito) == {"1. CTB - Codigo de Transito Brasileiro", *cotas}, (
                f"semana {semana + 1}: a fila principal ainda esta no CTB e as quatro paralelas aparecem"
            )
            ctb = feito["1. CTB - Codigo de Transito Brasileiro"]
            assert all(ctb > v for n, v in feito.items() if not n.startswith("1.")), "CTB e o maior bloco"

        # media de quatro semanas perto da cota: Portugues 3h, Logica 2h
        media = lambda nome: sum(minutos(s).get(nome, 0) for s in range(4)) / 4  # noqa: E731
        assert 150 <= media("Paralelo - Lingua Portuguesa") <= 240
        assert 100 <= media("Minimo - Raciocinio Logico e Matematica") <= 170
        assert media("Paralelo - Lingua Portuguesa") > media("Minimo - Raciocinio Logico e Matematica")
        assert media("Minimo - Raciocinio Logico e Matematica") > media("Minimo - Informatica")


# ------------------------------------------------------------ comparativo
def test_comparativo_separa_comum_de_exclusivo_por_banca(cliente):
    with SessionLocal() as db:
        cp = concursos.comparativo(db)
        assert cp is not None and cp["edital"].nome.startswith("Trilha")
        grupos = {g["chave"]: g for g in cp["grupos"]}
        assert set(grupos) == {"comum", "IDIB", "Instituto Consulpam"}
        assert cp["total_assuntos"] == 131
        assert sum(g["assuntos"] for g in cp["grupos"]) == 131

        def nomes(chave):
            return {i["nome"] for d in grupos[chave]["disciplinas"] for i in d["itens"]}

        # so IDIB: nada ali serve a Jaguaribe
        for d in grupos["IDIB"]["disciplinas"]:
            for item in d["itens"]:
                assert "J" not in {f.sigla for f in item["fichas"]}, item["nome"]
        # so Consulpam: so Jaguaribe
        for d in grupos["Instituto Consulpam"]["disciplinas"]:
            for item in d["itens"]:
                assert {f.sigla for f in item["fichas"]} == {"J"}, item["nome"]
        # a Lei das Guardas so cai em Itaitinga
        assert any("13.022" in n for n in nomes("IDIB"))
        assert not any("13.022" in n for n in nomes("comum") | nomes("Instituto Consulpam"))


def test_prazos_juntam_os_dois_cargos_de_itaitinga(cliente):
    with SessionLocal() as db:
        prazos = concursos.proximos_prazos(db, hoje=date(2026, 12, 24), quantos=50)
    assert prazos, "deveria haver prazo futuro"
    assert all((p["fim"] or p["inicio"]) >= date(2026, 12, 24) for p in prazos)
    chaves = [(p["inicio"], p["fim"], p["titulo"]) for p in prazos]
    assert len(chaves) == len(set(chaves)), "evento igual apareceu duas vezes"
    assert any({f.sigla for f in p["fichas"]} == {"T", "G"} for p in prazos)


# ------------------------------------------------- heranca de progresso
def test_trocar_para_a_trilha_leva_o_estudo_sem_apagar_o_plano_antigo(cliente):
    hoje = date.today()
    with SessionLocal() as db:
        jaguaribe = _edital(db, "Jaguaribe").id
        trilha = _edital(db, "Trilha").id

    cliente.post(
        "/planos",
        # horas de sobra de proposito: com 13h por semana as ultimas resolucoes
        # nem viram meta, e o teste precisa de uma delas
        data={
            "edital_id": jaguaribe, "nome": "Jaguaribe", "data_inicio": hoje.isoformat(),
            **{campo: 600 for campo in SEMANA},
        },
        follow_redirects=False,
    )
    with SessionLocal() as db:
        antigo = _ativo(db)
        nomes_da_trilha = {
            a.nome for d in db.get(Edital, trilha).disciplinas for a in d.assuntos
        }
        # uma meta de teoria de assunto que existe nos dois editais, e uma
        # de assunto que so existe em Jaguaribe (resolucoes agrupadas)
        teoria = [m for m in antigo.metas if m.tipo == TipoMeta.TEORIA]
        com_par = next(m for m in teoria if m.assunto.nome in nomes_da_trilha)
        sem_par = next(m for m in teoria if m.assunto.nome not in nomes_da_trilha)
        ids = (antigo.id, com_par.id, sem_par.id)
        assunto_com_par = com_par.assunto.nome
        minutos_com_par = com_par.minutos

    for meta_id in ids[1:]:
        r = cliente.post(
            f"/metas/{meta_id}/concluir",
            data={"minutos": 50, "acertos": 0, "total_questoes": 0},
        )
        assert r.status_code == 200
    with SessionLocal() as db:
        assunto_id = db.get(Meta, ids[1]).assunto_id
        db.add(Erro(plano_id=ids[0], assunto_id=assunto_id, motivo=MotivoErro.PEGADINHA, questao="Q1"))
        db.commit()
        revisoes_antigas = db.scalars(
            select(Meta).where(Meta.plano_id == ids[0], Meta.origem_id == ids[1])
        ).all()
        assert revisoes_antigas, "concluir deveria ter agendado revisoes"
        metas_antes = len(db.get(Plano, ids[0]).metas)

    r = cliente.post(
        "/planos",
        data={
            "edital_id": trilha, "nome": "Tres provas", "data_inicio": hoje.isoformat(),
            "ordem": "trilha", "minimo_semanal": "true", "trazer_progresso": "true",
            "revisao": "enxuta", **SEMANA,
        },
        follow_redirects=False,
    )
    assert r.status_code == 303
    assert "herdadas=2" not in r.headers["location"], "o assunto sem par nao deveria vir"
    assert "herdadas=1" in r.headers["location"] and "sem_par=1" in r.headers["location"]

    with SessionLocal() as db:
        novo = _ativo(db)
        assert novo.edital_id == trilha and novo.id != ids[0]
        # as escolhas do formulario ficam guardadas no plano
        assert (novo.opcoes.ordem, novo.opcoes.revisao, novo.opcoes.minimo_semanal) == (
            "trilha", "enxuta", True,
        )

        # o plano antigo esta inteiro: arquivado, com as mesmas metas
        velho = db.get(Plano, ids[0])
        assert velho is not None and not velho.ativo
        assert len(velho.metas) == metas_antes
        assert db.get(Meta, ids[1]).status == StatusMeta.CONCLUIDA

        do_assunto = [m for m in novo.metas if m.assunto and m.assunto.nome == assunto_com_par]
        feitas = [m for m in do_assunto if m.status == StatusMeta.CONCLUIDA]
        assert len(feitas) == 1 and feitas[0].minutos == minutos_com_par
        assert [s.minutos for s in feitas[0].sessoes] == [50], "a sessao (tempo estudado) nao veio"

        # o que ja foi feito nao voltou para a fila
        teoria_total = sum(
            m.minutos for m in do_assunto
            if m.tipo == TipoMeta.TEORIA and m.status != StatusMeta.PULADA
        )
        previsto = round(feitas[0].assunto.horas_teoria * 60)
        assert teoria_total <= previsto, "o bloco concluido foi gerado de novo como pendente"

        # as revisoes agendadas vieram junto, apontando para a copia
        revisoes = [m for m in do_assunto if m.tipo == TipoMeta.REVISAO]
        assert len(revisoes) == len(revisoes_antigas)
        assert {m.origem_id for m in revisoes} == {feitas[0].id}

        # e o caderno de erros tambem, sem sair do plano antigo
        assert db.scalar(select(Erro).where(Erro.plano_id == novo.id)).questao == "Q1"
        assert db.scalar(select(Erro).where(Erro.plano_id == ids[0])) is not None

        # trilha: o primeiro bloco pendente e do CTB
        pendentes = sorted(
            (m for m in novo.metas
             if m.status == StatusMeta.PENDENTE and m.tipo in (TipoMeta.TEORIA, TipoMeta.EXERCICIO)),
            key=lambda m: (m.data, m.ordem, m.id),
        )
        assert pendentes[0].assunto.disciplina.nome.startswith("1. CTB")


def test_opcao_invalida_e_recusada_sem_mexer_no_plano_ativo(cliente):
    with SessionLocal() as db:
        antes = _ativo(db).id
        trilha = _edital(db, "Trilha").id
    for campo, valor in (("revisao", "nenhuma"), ("ordem", "aleatoria")):
        r = cliente.post(
            "/planos",
            data={"edital_id": trilha, "data_inicio": date.today().isoformat(), campo: valor, **SEMANA},
            follow_redirects=False,
        )
        assert r.status_code == 422
    with SessionLocal() as db:
        assert _ativo(db).id == antes, "o plano ativo foi arquivado por um pedido invalido"


# ----------------------------------------------------------------- telas
def test_hoje_mostra_o_que_estudar_agora_e_as_tres_provas(cliente):
    html = cliente.get("/").text
    assert "Faça agora" in html and "Sessão de hoje" in html and "Se preferir escolher" in html
    assert "Passos do dia" in html
    for apelido in ("Jaguaribe - Trânsito", "Itaitinga - Trânsito", "Itaitinga - Guarda"):
        assert apelido in html
    assert "Esta semana" in html and "Onde você está na trilha" in html
    assert "você está aqui" in html


def test_contagem_das_provas_junta_as_que_caem_no_mesmo_dia(cliente):
    """Itaitinga tem duas provas em 20/03 (manha e tarde): na tela Hoje elas
    dividem uma linha so, e a prova mais proxima vem primeiro."""
    with SessionLocal() as db:
        grupos = painel_hoje.contagem(concursos.painel(db))
        datas = [g["data"] for g in grupos]
        assert datas == sorted(datas), "a prova mais proxima vem primeiro"
        assert len(datas) == len(set(datas)), "uma linha por data"
        por_data = {g["data"]: sorted(f.apelido for f in g["fichas"]) for g in grupos}
    assert por_data[date(2027, 3, 13)] == ["Jaguaribe - Transito"]
    assert por_data[date(2027, 3, 20)] == ["Itaitinga - Guarda", "Itaitinga - Transito"]


def test_o_anel_do_dia_traz_a_contagem_e_e_recarregado_pelo_htmx(cliente):
    """A contagem saiu de uma faixa propria e foi para dentro do cartao do
    anel, que e trocado a cada meta concluida: ela tem de vir no fragmento."""
    fragmento = cliente.get("/fragmentos/agora").text
    for apelido in ("Jaguaribe - Trânsito", "Itaitinga - Trânsito", "Itaitinga - Guarda"):
        assert apelido in fragmento
    assert "do dia" in fragmento and 'href="/concursos"' in fragmento


def test_atraso_aparece_com_tamanho_e_botao_de_replanejar(cliente):
    with SessionLocal() as db:
        plano = _ativo(db)
        alvo = next(
            m for m in sorted(plano.metas, key=lambda m: (m.data, m.ordem, m.id))
            if m.status == StatusMeta.PENDENTE and m.tipo == TipoMeta.TEORIA
        )
        alvo.data = date.today() - timedelta(days=3)
        db.commit()
        plano_id, meta_id, minutos = plano.id, alvo.id, alvo.minutos

    html = cliente.get("/").text
    assert "Em atraso" in html and "Replanejar tudo" in html
    assert f'hx-post="/planos/{plano_id}/replanejar"' in html
    assert "(3 dias)" in html
    # ordem da tela no celular: o que estudar agora, o anel do dia, o atraso
    # logo abaixo, depois a lista de atrasadas e as metas do dia
    ordem = ["Faça agora", "do dia</span>", "Em atraso", 'id="atrasadas"', "Metas do dia",
             "Onde você está na trilha"]
    posicoes = [html.index(trecho) for trecho in ordem]
    assert posicoes == sorted(posicoes), dict(zip(ordem, posicoes))
    # o que esta atrasado e o que vem primeiro em "estude agora"
    assert f'href="#meta-{meta_id}"' in html and f'id="meta-{meta_id}"' in html

    fragmento = cliente.get("/fragmentos/agora")
    assert fragmento.status_code == 200 and "Em atraso" in fragmento.text

    # replanejar zera o atraso, e o painel acompanha
    assert cliente.post(f"/planos/{plano_id}/replanejar").status_code == 200
    depois = cliente.get("/fragmentos/agora").text
    assert "Em atraso" not in depois and "sem atraso" in depois
    assert minutos > 0


def test_tela_da_trilha_mostra_etapas_e_estados(cliente):
    r = cliente.get("/trilha")
    assert r.status_code == 200
    html = r.text
    # o numero da etapa esta na bolinha da linha do tempo, nao no nome
    assert "CTB - Código de Trânsito Brasileiro" in html
    assert "1. CTB - Código" not in html
    # as minimas ficam num bloco a parte, com a cota da semana
    assert "Toda semana, em paralelo" in html
    assert "Informática" in html and "1h por semana" in html
    assert "Ver os outros" in html, "a etapa da vez mostra o foco e guarda o resto"
    assert "você está aqui" in html
    assert "Dominado" in html and "Falta treinar" in html
    assert "fora do prazo" in html, "13h por semana não cabem: a tela tem de avisar"


def test_tela_de_concursos_mostra_as_tres_provas_e_a_regra(cliente):
    r = cliente.get("/concursos")
    assert r.status_code == 200
    html = r.text
    for texto in (
        "Agente Municipal de Trânsito", "Guarda Municipal", "Prefeitura de Itaitinga/CE",
        "R$ 3.928,30", "R$ 2.275,30", "R$ 130,00", "Para não ser eliminado",
        "Comum às bancas", "Só IDIB", "Só Instituto Consulpam", "Próximos prazos",
    ):
        assert texto in html, f"faltou {texto!r}"
    assert html.count("8 acertos") == 2 and html.count("10 acertos") == 2


def test_concluir_teoria_na_enxuta_avisa_que_a_revisao_vem_depois(cliente):
    """O plano da trilha foi criado com revisao enxuta. Sem o aviso, a meta
    concluida sem "3 revisoes agendadas" parece defeito."""
    with SessionLocal() as db:
        plano = _ativo(db)
        assert plano.opcoes.revisao == "enxuta"

        def primeira(tipo):
            return db.scalars(
                select(Meta)
                .where(Meta.plano_id == plano.id, Meta.tipo == tipo, Meta.status == StatusMeta.PENDENTE)
                .order_by(Meta.data, Meta.ordem, Meta.id)
            ).first()

        teoria, exercicio = primeira(TipoMeta.TEORIA).id, primeira(TipoMeta.EXERCICIO).id

    r = cliente.post(f"/metas/{teoria}/concluir", data={"minutos": 60})
    assert r.status_code == 200
    assert "revisões entram depois do exercício" in r.text
    assert "revisões agendadas" not in r.text

    r = cliente.post(
        f"/metas/{exercicio}/concluir", data={"minutos": 45, "acertos": 9, "total_questoes": 10}
    )
    assert r.status_code == 200
    assert "3 revisões agendadas" in r.text
    with SessionLocal() as db:
        revisoes = db.scalars(select(Meta).where(Meta.origem_id == exercicio)).all()
        assert sorted(m.ciclo for m in revisoes) == [1, 2, 3]
        assert db.scalars(select(Meta).where(Meta.origem_id == teoria)).all() == []


def test_concursos_abre_mesmo_sem_plano_ativo(cliente):
    with SessionLocal() as db:
        for plano in db.scalars(select(Plano)).all():
            plano.ativo = False
        db.commit()
    try:
        assert cliente.get("/concursos").status_code == 200
        assert cliente.get("/trilha", follow_redirects=False).status_code == 303
    finally:
        with SessionLocal() as db:
            ultimo = db.scalars(select(Plano).order_by(Plano.id.desc())).first()
            ultimo.ativo = True
            db.commit()


# ------------------------------------------------- horario no cronograma
def _ativar(cliente, trecho: str) -> None:
    with SessionLocal() as db:
        edital = _edital(db, trecho).id
    cliente.post(
        "/planos",
        data={
            "edital_id": edital, "nome": trecho, "data_inicio": date.today().isoformat(),
            **{campo: 120 for campo in SEMANA},
        },
        follow_redirects=False,
    )


def test_cronograma_mostra_o_horario_da_ficha_e_nao_o_do_edital_antigo(cliente):
    """A tela trazia "portoes fecham 14:40, prova das 15:00 as 18:00" escrito
    a mao. O edital de Jaguaribe passou a prova para a manha: quem lesse a
    tela chegaria seis horas depois de os portoes fecharem."""
    _ativar(cliente, "Jaguaribe")
    html = cliente.get("/cronograma").text
    assert "9h às 12h" in html
    assert "08h40" in html
    for velho in ("14:40", "15:00", "18:00"):
        assert velho not in html


def test_cronograma_da_trilha_nao_traz_horario_velho(cliente):
    """A trilha junta tres provas, nao tem ficha propria e nenhum evento dela
    se chama "prova objetiva": o topo fica sem horario, e nao com o antigo."""
    _ativar(cliente, "Trilha")
    resposta = cliente.get("/cronograma")
    assert resposta.status_code == 200
    for velho in ("14:40", "15:00 às 18:00"):
        assert velho not in resposta.text


def test_plano_de_varias_provas_usa_a_ficha_do_dia(cliente):
    with SessionLocal() as db:
        trilha = _edital(db, "Trilha")
        jaguaribe = _edital(db, "Jaguaribe")
        do_dia = concursos.horarios_da_prova(db, trilha, jaguaribe.data_prova)
        assert [f.edital_id for f in do_dia] == [jaguaribe.id]
        assert "08h40" in do_dia[0].horario


def test_sem_ficha_o_cronograma_nao_inventa_horario(cliente):
    with SessionLocal() as db:
        trilha = _edital(db, "Trilha")
        assert concursos.horarios_da_prova(db, trilha, None) == []
        assert concursos.horarios_da_prova(db, trilha, date(1999, 1, 1)) == []
