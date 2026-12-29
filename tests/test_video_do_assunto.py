"""Videoaula do YouTube ligada ao assunto: o link colado vira player na tela."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.models.apoio import VideoConteudo
from app.services.video import id_do_youtube

CHAVE = "pacote-normas"
ID = "dQw4w9WgXcQ"


@pytest.mark.parametrize(
    "link",
    [
        f"https://www.youtube.com/watch?v={ID}",
        f"https://www.youtube.com/watch?v={ID}&t=90s&list=PLabc",
        f"https://m.youtube.com/watch?feature=share&v={ID}",
        f"https://youtu.be/{ID}?si=abcdef",
        f"https://www.youtube.com/embed/{ID}",
        f"https://www.youtube.com/shorts/{ID}",
        f"https://www.youtube.com/live/{ID}?feature=shared",
        f"https://www.youtube-nocookie.com/embed/{ID}",
        f"youtube.com/watch?v={ID}",
        f"  https://youtu.be/{ID}  ",
        ID,
    ],
)
def test_acha_o_id_em_todo_formato_de_link(link):
    assert id_do_youtube(link) == ID


@pytest.mark.parametrize(
    "link",
    [
        "",
        "   ",
        "aula de transito",
        "https://vimeo.com/123456789",
        f"https://youtube.com.exemplo.com/watch?v={ID}",
        f"https://exemplo.com/?u=https://youtu.be/{ID}",
        "https://www.youtube.com/watch?v=curto",
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ\"><script>",
        "https://www.youtube.com/@canal",
        "https://www.youtube.com/playlist?list=PLabc",
        "javascript:alert(1)",
    ],
)
def test_recusa_o_que_nao_e_video_do_youtube(link):
    assert id_do_youtube(link) is None


@pytest.fixture()
def cliente():
    from app.database import SessionLocal
    from app.main import app

    with TestClient(app) as c:
        yield c
    with SessionLocal() as sessao:
        sessao.execute(delete(VideoConteudo))
        sessao.commit()


def _videos():
    from app.database import SessionLocal

    with SessionLocal() as sessao:
        return [(v.conteudo_chave, v.video_id) for v in sessao.scalars(select(VideoConteudo))]


def test_sem_video_a_tela_so_oferece_colar(cliente):
    html = cliente.get(f"/estudo/{CHAVE}").text
    assert 'id="video-aula"' in html
    assert "Colar uma videoaula do YouTube" in html
    assert "<iframe" not in html
    assert f'hx-post="/apoio/{CHAVE}/video"' in html


def test_colar_o_link_mostra_o_player_antes_do_resumo(cliente):
    pedaco = cliente.post(f"/apoio/{CHAVE}/video", data={"link": f"https://youtu.be/{ID}?si=x"}).text
    assert f'src="https://www.youtube-nocookie.com/embed/{ID}?rel=0"' in pedaco
    assert _videos() == [(CHAVE, ID)]

    html = cliente.get(f"/estudo/{CHAVE}").text
    assert html.index("<iframe") < html.index('id="resumo"')
    assert f"https://www.youtube.com/watch?v={ID}" in html  # saida quando o canal bloqueia o player
    assert "Trocar a videoaula" in html


def test_trocar_guarda_um_video_so_por_assunto(cliente):
    cliente.post(f"/apoio/{CHAVE}/video", data={"link": f"https://youtu.be/{ID}"})
    cliente.post(f"/apoio/{CHAVE}/video", data={"link": "https://www.youtube.com/watch?v=AAAAAAAAAAA"})
    assert _videos() == [(CHAVE, "AAAAAAAAAAA")]


def test_link_vazio_tira_o_video(cliente):
    cliente.post(f"/apoio/{CHAVE}/video", data={"link": f"https://youtu.be/{ID}"})
    pedaco = cliente.post(f"/apoio/{CHAVE}/video", data={"link": ""}).text
    assert _videos() == []
    assert "<iframe" not in pedaco


def test_link_que_nao_e_do_youtube_avisa_e_nao_mexe_no_que_estava(cliente):
    cliente.post(f"/apoio/{CHAVE}/video", data={"link": f"https://youtu.be/{ID}"})
    pedaco = cliente.post(f"/apoio/{CHAVE}/video", data={"link": "https://vimeo.com/1"}).text
    assert "Não reconheci um link do YouTube" in pedaco
    assert "<details open" in pedaco
    assert _videos() == [(CHAVE, ID)]


def test_o_link_colado_nunca_vai_para_a_tela(cliente):
    sujo = f'https://www.youtube.com/watch?v={ID}&x="><script>alert(1)</script>'
    pedaco = cliente.post(f"/apoio/{CHAVE}/video", data={"link": sujo}).text
    assert "<script>" not in pedaco
    assert _videos() == [(CHAVE, ID)]


def test_assunto_que_nao_existe_da_404(cliente):
    assert cliente.post("/apoio/nao-existe/video", data={"link": ID}).status_code == 404
