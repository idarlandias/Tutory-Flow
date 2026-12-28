"""O menu Mais so oferece "Sair" quando o app pede login."""
from __future__ import annotations

from app.routers.deps import templates


def _menu(tem_saida: bool) -> str:
    modelo = templates.env.get_template("visual_base.html")
    return modelo.render(tem_saida=tem_saida)


def test_com_login_o_menu_mais_termina_em_sair():
    html = _menu(True)
    assert '<a class="sair" href="/sair">Sair</a>' in html
    assert html.index('href="/plano/novo"') < html.index('href="/sair"')  # fica por ultimo


def test_sem_login_o_menu_mais_nao_mostra_sair():
    assert "/sair" not in _menu(False)


def test_o_app_liga_o_sair_pela_mesma_regra_da_senha():
    from app.config import settings

    assert templates.env.globals["tem_saida"] is settings.protegido
