"""Largura das telas em monitor grande.

O app parava em 1280px (max-w-7xl) e sobrava faixa vazia dos dois lados num
monitor de 1600px ou mais. Acima de 1536px (breakpoint 2xl) o limite sobe.

O que este teste protege NAO e "ser largo" — e a divisao entre as telas que
ganham com largura e as que perdem:

- Hoje, Agenda e Desempenho sao painel, grade e grafico: cada pixel a mais
  mostra mais informacao;
- Cobertura, Apostas, Erros e Cronograma sao telas de LEITURA. Linha de texto
  muito larga cansa e faz o olho perder a linha ao voltar. Alargar essas seria
  piorar em nome de preencher tela.

Alguem com pressa de "usar o monitor inteiro" alargaria tudo. O teste existe
para essa escolha nao se perder.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from app.config import BASE_DIR

TEMPLATES = Path(BASE_DIR) / "app" / "templates"

PAINEL = ["dashboard.html", "agenda.html", "desempenho.html"]
LEITURA = ["cobertura.html", "apostas.html", "erros.html", "cronograma.html"]


def _monitor_grande() -> str:
    css = (Path(BASE_DIR) / "app" / "static" / "telas-dia.css").read_text(encoding="utf-8")
    return css.partition("@media (min-width: 1536px) {")[2].partition("\n}")[0]


def _fonte(nome: str) -> str:
    return (TEMPLATES / nome).read_text(encoding="utf-8")


@pytest.mark.parametrize("arquivo", PAINEL)
def test_telas_de_painel_usam_a_tela_grande(arquivo):
    fonte = _fonte(arquivo)
    assert "{% block largura %} tela{% endblock %}" in fonte, "o topo acompanha o conteudo"
    # sem crescer, sobra faixa vazia dos dois lados em monitor grande
    assert "centro tela" in fonte
    assert ".centro.tela { max-width: 1760px; }" in _monitor_grande()


@pytest.mark.parametrize("arquivo", LEITURA)
def test_telas_de_leitura_nao_sao_alargadas(arquivo):
    assert "2xl:max-w-" not in _fonte(arquivo) and "centro tela" not in _fonte(arquivo), (
        f"{arquivo} e tela de leitura: alargar faz o olho perder a linha ao "
        "voltar. Largura nao e ganho por si."
    )


def test_o_container_ocupa_a_largura_disponivel():
    """Sem w-full, `mx-auto` sozinho nao garante que o bloco estique."""
    base = _fonte("base.html")
    assert base.count("mx-auto w-full") >= 2, (
        "header e main precisam de w-full para o max-w maior valer de fato"
    )


def test_a_lateral_do_hoje_vira_duas_colunas_na_tela_grande():
    """Com 3 metas no dia, a coluna da esquerda acaba cedo e sobra um vazio
    enorme embaixo dela. Em duas colunas a lateral preenche esse vazio."""
    assert '<aside class="lado">' in _fonte("dashboard.html")
    assert ".lado { display: grid; grid-template-columns: 1fr 1fr;" in _monitor_grande()


def test_meta_empilha_cronometro_e_botoes_no_celular():
    """Ao lado do texto, o cronometro e os botoes deixavam o titulo da meta
    com meia tela (quatro linhas num celular de 390px). Eles moram numa linha
    propria, fora da linha do titulo."""
    fonte = _fonte("partials/meta_item.html")
    alto = fonte[fonte.index('<div class="alto">'):fonte.index("{% if meta.atrasada or")]
    assert "<h3>" in alto and "<button" not in alto and "formatado()" not in alto
    assert fonte.index('<div class="pe">') < fonte.index("formatado()")


def test_desempenho_nao_empurra_a_tela_do_celular():
    """Duas causas ja vazaram a largura aqui: a tabela de seis colunas e a
    disciplina (nome comprido) sem poder encolher ao lado do assunto."""
    fonte = _fonte("desempenho.html")
    assert "<table" not in fonte, "tabela larga so cabia rolando para o lado"
    visual = (Path(BASE_DIR) / "app" / "static" / "visual.css").read_text(encoding="utf-8")
    assert "*, *::before, *::after { box-sizing: border-box; min-width: 0; }" in visual
    bloco = fonte[fonte.index("Assuntos mais fracos"):]
    bloco = bloco[:bloco.index("</ul>")]
    assert 'class="cresce"' in bloco and "nowrap" not in bloco
