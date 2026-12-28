"""Telas que sairam da base antiga (telas*.css): sem Tailwind, com contraste,
sem depender de JavaScript, e o flashcard que vira."""
from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from app.config import BASE_DIR
from app.database import Base, engine
from app.main import app
from app.services import conteudo as acervo
from app.services import temas
from tests.test_visual import CLARO, ESCURO, _contraste

ESTATICO = BASE_DIR / "app" / "static"
MOLDES = BASE_DIR / "app" / "templates"
FOLHAS = sorted(ESTATICO.glob("telas*.css"))
NOVAS = ["estudo_cartoes.html", "lei_seca.html", "lei_seca_bloco.html", "lei_seca_infracoes.html",
         "dashboard.html", "agenda.html", "trilha.html", "erros.html",
         "desempenho.html", "cobertura.html", "apostas.html", "cronograma.html", "concursos.html", "plano_novo.html",
         "simulados.html", "mapa.html", "materiais.html",
         "licao.html", "licoes.html", "metodo.html", "metodo_questao.html", "sessao.html", "sessao_fim.html",
         "sessao_nota.html", "sessao_resumo.html", "voltas_vazio.html"]
CTB = "ctb-normas-de-circulacao"


@pytest.fixture(scope="module")
def cliente():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with TestClient(app) as c:
        yield c


@pytest.mark.parametrize("nome", NOVAS)
def test_tela_nova_usa_a_base_nova_e_nenhuma_classe_de_tailwind(nome):
    fonte = (MOLDES / nome).read_text(encoding="utf-8")
    assert '{% extends "visual_base.html" %}' in fonte and "telas.css" in fonte
    assert "ouvir.html" not in fonte and "icones.html" not in fonte, "peca da base antiga"
    assert not re.search(r'class="[^"]*\b(?:text|bg|border)-(?:slate|sky|rose|amber|emerald)-', fonte)


@pytest.mark.parametrize("folha", FOLHAS, ids=lambda f: f.name)
def test_movimento_so_para_quem_nao_pediu_menos_e_nada_de_fora(folha):
    css = folha.read_text(encoding="utf-8")
    antes, _, _ = css.partition("@media (prefers-reduced-motion: no-preference)")
    assert "animation:" not in antes and "transition:" not in antes and "@keyframes" not in antes
    assert "http://" not in css and "https://" not in css
    # cor solta fora da paleta da base e cor sem par no tema claro
    corpo = re.sub(r"(?m)^(?::root|html\[data-tema=\"claro\"\]) \{ --.*$", "", css)
    assert set(re.findall(r"#[0-9a-fA-F]{3,6}\b", corpo)) <= {"#12303a", "#fff", "#ffffff"}


@pytest.mark.parametrize("folha", FOLHAS, ids=lambda f: f.name)
def test_toda_variavel_de_cor_existe(folha):
    """Nome errado em var() nao da erro: a cor some e ninguem ve no teste."""
    visual = (ESTATICO / "visual.css").read_text(encoding="utf-8")
    css = folha.read_text(encoding="utf-8")
    # as do cenario vem no style do elemento
    existe = set(re.findall(r"(--[\w-]+):", visual + css)) | {"--dia", "--noite", "--dia-larga", "--noite-larga"}
    assert set(re.findall(r"var\((--[\w-]+)", css)) <= existe


def test_marcas_da_lei_passam_de_4_5_nos_dois_temas():
    css = (ESTATICO / "telas.css").read_text(encoding="utf-8")
    escuro, claro = (
        dict(re.findall(r"(--l-\w+): (#[0-9a-f]{6})", re.search(p + r" \{ (--l-verbo.*?)\}", css).group(1)))
        for p in (":root", r'html\[data-tema="claro"\]')
    )
    assert set(escuro) == set(claro) and len(escuro) == 5
    for marcas, base in ((escuro, ESCURO), (claro, CLARO)):
        for nome, cor in marcas.items():
            for fundo in ("--fundo", "--caixa", "--caixa2"):
                assert _contraste(cor, base[fundo]) >= 4.5, (nome, fundo)


# --------------------------------------------------------------- flashcard
def test_carta_vira_sem_javascript_e_traz_o_cenario_da_materia(cliente):
    html = cliente.get(f"/estudo/{CTB}/cartoes").text
    cartao = acervo.por_chave(CTB).cartoes[0]
    assert re.search(r'<input type="checkbox" id="virar"[^>]*aria-label="Virar', html)
    assert html.count('for="virar"') == 3, "a frente, o botao e o caminho de volta"
    assert 'data-tema-quiz="transito"' in html and "/static/cenas/transito-dia.webp?v=" in html
    # a resposta esta na pagina, so que na face de tras
    i = html.index('class="face verso"')
    assert html.index(cartao.frente) < i < html.index(cartao.verso)
    css = (ESTATICO / "telas.css").read_text(encoding="utf-8")
    assert ".verso { visibility: hidden;" in css, "leitor de tela leria a resposta antes da hora"
    assert "#virar:checked ~ .mesa .verso { visibility: visible; }" in css
    # as tres notas sao botoes de um formulario comum
    assert re.findall(r'name="resultado" value="(\w+)"', html) == ["errei", "dificil", "acertei"]


def test_na_revisao_geral_o_cenario_acompanha_o_cartao(cliente):
    chave = next(c.chave for c in acervo.todos() if temas.do_conteudo(c).chave == "portugues")
    primeiro = acervo.por_chave(chave).cartoes[0]
    cliente.post("/estudo/cartoes/responder", data={"chave": primeiro.chave, "resultado": "errei", "escopo": chave})
    html = cliente.get("/estudo/revisar").text
    assert primeiro.frente in html and 'data-tema-quiz="portugues"' in html
    cliente.post("/estudo/cartoes/responder", data={"chave": primeiro.chave, "resultado": "acertei"})
    assert "Nenhum cartão para agora" in cliente.get("/estudo/revisar").text


def test_controles_de_voz_em_toda_tela_que_le(cliente):
    for rota in (f"/estudo/{CTB}/cartoes", "/lei-seca/normas-1?passo=2"):
        html = cliente.get(rota).text
        assert html.count("data-ouvir-velocidade") == 1 and '<option value="2">2x</option>' in html, rota
        assert html.count("data-ouvir-voz>") == 1 and "data-ouvir-vozes hidden" in html, rota


# ---------------------------------------------------------------- Lei seca
def test_passos_da_lei_seca_tem_um_botao_que_segue_na_folha(cliente):
    for passo in (1, 2, 3, 4):
        html = cliente.get(f"/lei-seca/normas-1?passo={passo}").text
        assert html.count('class="folha"') == 1 and html.count('aria-current="step"') == 1, passo
        assert html.count('id="ver-historico"') == 1, "sem a caixa, as notas de alteracao aparecem sempre"
    # o que o lei-seca.js procura
    html = cliente.get("/lei-seca/normas-1?passo=3").text
    form = html[html.index("data-lembrar"):html.index("</form>", html.index("data-lembrar"))]
    assert "data-placar" in form and "data-enviar disabled" in form and "data-nao-sei" in form
    assert "data-lacuna=" in html and "data-palavra=" in html


def test_tabela_de_infracoes_vira_cartao_no_celular_sem_perder_coluna(cliente):
    html = cliente.get("/lei-seca/infracoes?natureza=leve").text
    linhas = html.count("<tr>") - 1
    for coluna in ("conduta", "natureza", "penalidade", "medida"):
        assert html.count(f'<td data-c="{coluna}"') == linhas, coluna
        assert f'data-esconder="{coluna}"' in html
    for rotulo in ("Natureza", "Penalidade", "Medida"):
        assert html.count(f'data-r="{rotulo}"') == linhas, "no celular o cabecalho some e o rotulo entra"


def test_telas_do_grupo_estudo_acendem_a_aba_estudo(cliente):
    for rota in ("/lei-seca", "/lei-seca/infracoes"):
        html = cliente.get(rota).text
        barra = html[html.index('class="barra-baixo'):]
        assert re.search(r'<a href="/estudo" aria-current="page"', barra), rota
        assert barra[:barra.index("</nav>")].count('aria-current="page"') == 1


# ------------------------------------------------- Hoje, Agenda, Trilha, Erros
@pytest.fixture(scope="module")
def com_plano(cliente):
    from datetime import date

    from app.database import SessionLocal
    from app.models import Edital

    with SessionLocal() as db:
        edital = db.query(Edital).filter(Edital.nome.like("%Trilha%")).first().id
    cliente.post("/planos", data={
        "edital_id": edital, "nome": "Plano Telas", "data_inicio": date.today().isoformat(), "ordem": "trilha",
        "minimo_semanal": "true", "revisao": "enxuta",
        **{f"minutos_{d}": 120 for d in ("seg", "ter", "qua", "qui", "sex", "sab", "dom")},
    })
    return cliente


def test_hoje_tem_um_botao_principal_que_liga_o_cronometro_da_meta(com_plano):
    html = com_plano.get("/").text
    # hoje o botao grande e a sessao, e a meta fica logo abaixo com o cronometro
    from datetime import date, timedelta

    assert html.count('class="grande"') == 1 and 'class="grande" href="/sessao"' in html
    for pagina, classe in ((html, "linha-quiz"), (com_plano.get(f"/?dia={date.today() + timedelta(days=1)}").text, "grande")):
        i = pagina.index(f'class="{classe}" href="#meta-')
        botao = pagina[i:pagina.index("</a>", i)]
        alvo = re.search(r'href="#(meta-\d+)"', botao).group(1)
        assert "iniciar-meta" in botao and f'id="{alvo}"' in pagina
        assert pagina.count('class="grande"') == 1
    # o cronometro precisa existir antes de o Alpine procurar por ele, e o
    # fragmento recarrega sozinho quando uma meta e concluida
    ordem = [html.index(s) for s in ("htmx.min.js", "/static/app.js?v=", "alpinejs")]
    assert ordem == sorted(ordem)
    assert html.count('hx-trigger="metaConcluida from:body"') == 2
    assert "cartao-quiz" in com_plano.get("/fragmentos/agora").text, "o quiz sumiria ao concluir uma meta"


def test_agenda_guarda_os_ganchos_do_arrastar(com_plano):
    html = com_plano.get("/agenda").text
    assert html.count('class="coluna-dia" data-dia="') == 7 and 'id="agenda-dias"' in html
    assert re.search(r'class="bloco-meta" data-meta-id="\d+"', html) and 'id="agenda-status"' in html
    ordem = [html.index(s) for s in ("Sortable.min.js", "/static/app.js?v=")]
    assert ordem == sorted(ordem)
    # as classes que o app.js poe tem que existir na folha
    js = (ESTATICO / "app.js").read_text(encoding="utf-8")
    css = (ESTATICO / "telas-dia.css").read_text(encoding="utf-8")
    for classe in ("fantasma", "pego", "estado", "bloco-travado"):
        assert classe in js and f".{classe} {{" in css, classe


def test_trilha_e_uma_estrada_com_a_etapa_da_vez_aberta(com_plano):
    html = com_plano.get("/trilha").text
    assert html.count('<details class="etapa" open>') == 1 and html.count("você está aqui") == 1
    assert html.count('class="placa"') == html.count('<li class="parada') >= 3
    assert "Chegada" in html
    for tema in ("dia", "noite"):
        r = com_plano.get(f"/static/estrada-{tema}.svg")
        assert r.status_code == 200 and "svg" in r.headers["content-type"]


def test_caderno_de_erros_esconde_a_anotacao_e_o_farol_muda(com_plano):
    vazio = com_plano.get("/erros").text
    assert "Caderno vazio" in vazio and "semaforo-a" in vazio and '<details id="registrar" class="bloco secao resto" open>' in vazio
    assunto = re.search(r'<option value="(\d+)"', vazio).group(1)
    dado = {"assunto_id": assunto, "motivo": "confundi", "questao": "Pergunta X", "anotacao": "Resposta Y"}
    com_plano.post("/erros", data={**dado, "data_erro": "2026-01-01"})
    html = com_plano.get("/erros").text
    assert "semaforo-r" in html and 'href="#rever"' in html
    i = html.index('class="resto lembrete"')
    assert html.index("Pergunta X") < i < html.index("Resposta Y"), "a resposta entregue antes de lembrar"
    assert 'data-confirmar="Tirar este erro do caderno?"' in html
    com_plano.post(re.search(r'action="(/erros/\d+/revisado)"', html).group(1))
    assert "semaforo-g" in com_plano.get("/erros").text


@pytest.mark.parametrize("nome, tema", [
    ("1. CTB - Codigo de Transito Brasileiro", "transito"), ("3. Resolucoes do CONTRAN", "sinalizacao"),
    ("4. Guarda Municipal - leis e processo penal", "guarda"), ("Paralelo - Lingua Portuguesa", "portugues"),
    ("Minimo - Conhecimentos de Itaitinga", "itaitinga"), ("Minimo - Raciocinio Logico e Matematica", "logica"),
    ("Minimo - Informatica", "informatica"), ("2. Direito - comum as tres provas", "direito"),
])
def test_cada_disciplina_do_plano_tem_o_seu_tema(nome, tema):
    assert temas.da_disciplina(nome).chave == tema


# ------------------------------------------------------ telas de acompanhamento
NUMEROS = {
    "/desempenho": "/", "/cobertura": "/", "/apostas": "/", "/plano/novo": "/", "/cronograma": "/concursos",
    "/concursos": "/concursos", "/simulados": "/estudo", "/mapa": "/estudo", "/materiais": "/estudo",
}


@pytest.mark.parametrize("rota, aba", NUMEROS.items())
def test_tela_de_numeros_abre_sem_cenario_e_com_a_aba_do_grupo(com_plano, rota, aba):
    html = com_plano.get(rota).text
    corpo = html[html.index("<main"):html.index("</main>")]
    assert 'class="cena' not in corpo, "onde o numero manda nao ha cenario"
    assert corpo.count("<h1") == 1
    barra = html[html.index('class="barra-baixo'):]
    assert re.search(r'href="([^"]+)" aria-current="page"', barra).group(1) == aba
    assert "onsubmit=" not in html and "x-data" not in corpo


def test_nenhuma_tela_usa_mais_a_base_antiga():
    antigas = [m.name for m in MOLDES.glob("*.html") if '{% extends "base.html" %}' in m.read_text(encoding="utf-8")]
    assert antigas == []


def test_desempenho_guarda_os_graficos_e_o_traco_do_minimo(com_plano):
    html = com_plano.get("/desempenho").text
    for pedaco in ('id="graficoSerie"', 'id="graficoTipos"', "chart.umd.min.js", "/api/desempenho", "attributeFilter: ['data-tema']"):
        assert pedaco in html, pedaco
    assert html.count('class="ficha-materia"') == html.count('<em style="left: 50') >= 5
    css = "".join((ESTATICO / n).read_text(encoding="utf-8") for n in ("telas-numeros.css", "visual.css"))
    usadas = set(re.findall(r"'(--[\w-]+)'", html))
    assert len(usadas) >= 8 and all(f"{nome}:" in css for nome in usadas), usadas


def test_apostas_diz_quando_o_plano_nao_tem_contagem(com_plano):
    """O plano da Trilha nao traz a contagem das provas: a tela mostrava zero
    em tudo, que le como "nada cai"."""
    html = com_plano.get("/apostas").text
    assert "não tem a contagem das provas anteriores" in html and "pontos para a mínima" not in html
    assert "não gabarito" in html and "Como a banca pergunta" in html


def test_marcar_providencia_devolve_a_linha_e_os_dois_contadores(com_plano):
    html = com_plano.get("/cronograma").text
    alvo = re.search(r'hx-post="(/cronograma/item/\d+)"', html).group(1)
    r = com_plano.post(alvo).text
    assert 'aria-pressed="true"' in r and r.count('hx-swap-oob="true"') == 2 and 'class="feito"' in r
    assert re.search(r'<span id="contador-\d+" hx-swap-oob="true" class="selo2">1/\d', r)
    assert 'aria-pressed="false"' in com_plano.post(alvo).text


def test_formularios_mandam_os_mesmos_campos(com_plano):
    """Nome de campo trocado nao da erro: o servidor usa o padrao, calado."""
    plano = com_plano.get("/plano/novo").text
    for campo in ("edital_id", "data_inicio", "nome", "incluir_lei_seca", "ordem", "minimo_semanal", "revisao", "meia_teoria",
                  "data_fim", "foco_desde", "foco_siglas", "paralela_id", "paralela_horas", "trazer_progresso",
                  *(f"minutos_{d}" for d in ("seg", "ter", "qua", "qui", "sex", "sab", "dom"))):
        assert f'name="{campo}"' in plano, campo
    simulados = com_plano.get("/simulados").text
    for campo in ("disciplina_id", "acertos", "total_questoes", "minutos", "data", "nome"):
        assert f'name="{campo}"' in simulados, campo
    assert re.search(r'name="acertos_\d+"', simulados) and re.search(r'name="total_\d+"', simulados)


@pytest.mark.parametrize("valor, dito", [(55.0, "55"), (38.52, "38,5"), (None, "0"), (1234.0, "1234"), (128.8, "128,8")])
def test_numero_de_tela_em_portugues(valor, dito):
    from app.routers.deps import _num

    assert _num(valor) == dito
