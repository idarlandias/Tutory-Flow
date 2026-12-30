"""Videoaula do YouTube ligada ao assunto: o link colado vira player na tela."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.models.apoio import VideoConteudo
from app.services.video import id_do_youtube

CHAVE = "pacote-normas"
ID = "dQw4w9WgXcQ"
OUTRO = "AAAAAAAAAAA"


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


def _ids_no_banco():
    from app.database import SessionLocal

    with SessionLocal() as sessao:
        return [v.id for v in sessao.scalars(select(VideoConteudo).order_by(VideoConteudo.id))]


def test_sem_video_a_tela_so_oferece_colar(cliente):
    html = cliente.get(f"/estudo/{CHAVE}").text
    assert 'id="video-aula"' in html
    assert "Colar uma videoaula do YouTube" in html
    assert "<iframe" not in html
    assert f'hx-post="/apoio/{CHAVE}/video"' in html


def test_colar_o_link_mostra_o_player_antes_do_resumo(cliente):
    pedaco = cliente.post(
        f"/apoio/{CHAVE}/video", data={"link": f"https://youtu.be/{ID}?si=x", "titulo": "  Preferência   de passagem "}
    ).text
    assert f'src="https://www.youtube-nocookie.com/embed/{ID}?rel=0&amp;enablejsapi=1"' in pedaco
    assert "<h4>Preferência de passagem</h4>" in pedaco
    assert _videos() == [(CHAVE, ID)]

    html = cliente.get(f"/estudo/{CHAVE}").text
    assert html.index("<iframe") < html.index('id="resumo"')
    assert f"https://www.youtube.com/watch?v={ID}" in html  # saida quando o canal bloqueia o player
    assert "Colar mais uma videoaula" in html


def test_um_conteudo_guarda_varias_aulas_na_ordem_em_que_entraram(cliente):
    cliente.post(f"/apoio/{CHAVE}/video", data={"link": f"https://youtu.be/{ID}"})
    pedaco = cliente.post(f"/apoio/{CHAVE}/video", data={"link": f"https://www.youtube.com/watch?v={OUTRO}"}).text
    assert _videos() == [(CHAVE, ID), (CHAVE, OUTRO)]
    assert pedaco.count("<iframe") == 2
    assert pedaco.index(ID) < pedaco.index(OUTRO)
    assert "<h3>Videoaulas</h3>" in pedaco


def test_colar_o_mesmo_video_de_novo_nao_duplica_e_atualiza_o_nome(cliente):
    cliente.post(f"/apoio/{CHAVE}/video", data={"link": f"https://youtu.be/{ID}", "titulo": "Antigo"})
    pedaco = cliente.post(f"/apoio/{CHAVE}/video", data={"link": f"https://www.youtube.com/watch?v={ID}", "titulo": "Novo"}).text
    assert _videos() == [(CHAVE, ID)]
    assert "<h4>Novo</h4>" in pedaco and "Antigo" not in pedaco


def test_tirar_remove_so_aquela_aula(cliente):
    cliente.post(f"/apoio/{CHAVE}/video", data={"link": f"https://youtu.be/{ID}"})
    cliente.post(f"/apoio/{CHAVE}/video", data={"link": f"https://youtu.be/{OUTRO}"})
    primeiro = _ids_no_banco()[0]
    pedaco = cliente.post(f"/apoio/{CHAVE}/video/{primeiro}/tirar").text
    assert _videos() == [(CHAVE, OUTRO)]
    assert pedaco.count("<iframe") == 1


def test_tirar_por_outro_assunto_nao_apaga(cliente):
    cliente.post(f"/apoio/{CHAVE}/video", data={"link": f"https://youtu.be/{ID}"})
    cliente.post(f"/apoio/ctb-normas-de-circulacao/video/{_ids_no_banco()[0]}/tirar")
    assert _videos() == [(CHAVE, ID)]


@pytest.mark.parametrize("link", ["", "https://vimeo.com/1"])
def test_link_que_nao_e_do_youtube_avisa_e_nao_mexe_no_que_estava(cliente, link):
    cliente.post(f"/apoio/{CHAVE}/video", data={"link": f"https://youtu.be/{ID}"})
    pedaco = cliente.post(f"/apoio/{CHAVE}/video", data={"link": link}).text
    assert "Não reconheci um link do YouTube" in pedaco
    assert "<details open" in pedaco
    assert _videos() == [(CHAVE, ID)]


def test_nem_o_link_nem_o_nome_colados_viram_html(cliente):
    sujo = f'https://www.youtube.com/watch?v={ID}&x="><script>alert(1)</script>'
    pedaco = cliente.post(f"/apoio/{CHAVE}/video", data={"link": sujo, "titulo": "<script>alert(2)</script>"}).text
    assert "<script>" not in pedaco
    assert _videos() == [(CHAVE, ID)]


def test_assunto_que_nao_existe_da_404(cliente):
    assert cliente.post("/apoio/nao-existe/video", data={"link": ID}).status_code == 404


# ------------------------------------------------- scripts/gravar_videos.py
def test_script_grava_a_lista_aprovada_sem_duplicar(cliente):
    from app.database import SessionLocal
    from scripts.gravar_videos import gravar, linhas_do_arquivo

    itens = [
        {"assunto": "Art. 5", "chave": CHAVE, "video_id": ID},
        {"assunto": "Arts. 37 a 41", "chave": CHAVE, "video_id": OUTRO},
    ]
    linhas = linhas_do_arquivo(itens, {CHAVE})
    with SessionLocal() as db:
        assert gravar(db, linhas) == (2, 0)
        assert gravar(db, linhas) == (0, 0)  # de novo: nada muda
        linhas[0]["titulo"] = "Art. 5º"
        assert gravar(db, linhas) == (0, 1)
    assert _videos() == [(CHAVE, ID), (CHAVE, OUTRO)]
    assert "<h4>Art. 5º</h4>" in cliente.get(f"/estudo/{CHAVE}").text


@pytest.mark.parametrize(
    "item",
    [
        {"assunto": "x", "chave": "nao-existe", "video_id": ID},
        {"assunto": "x", "chave": CHAVE, "video_id": "curto"},
        {"assunto": "x", "chave": CHAVE, "video_id": f"https://youtu.be/{ID}"},
    ],
)
def test_script_para_tudo_se_um_item_nao_serve(item):
    from scripts.gravar_videos import linhas_do_arquivo

    with pytest.raises(SystemExit):
        linhas_do_arquivo([{"assunto": "ok", "chave": CHAVE, "video_id": ID}, item], {CHAVE})


def test_script_recusa_video_repetido_na_mesma_tela():
    from scripts.gravar_videos import linhas_do_arquivo

    with pytest.raises(SystemExit):
        linhas_do_arquivo([{"chave": CHAVE, "video_id": ID}, {"chave": CHAVE, "video_id": ID}], {CHAVE})


# ------------------------------------------- continuar em outro aparelho
@pytest.fixture()
def com_video(cliente):
    from app.database import SessionLocal
    from app.models.apoio import PosicaoVideo

    cliente.post(f"/apoio/{CHAVE}/video", data={"link": f"https://youtu.be/{ID}"})
    yield cliente
    with SessionLocal() as sessao:
        sessao.execute(delete(PosicaoVideo))
        sessao.commit()


def test_video_novo_comeca_do_inicio_e_avisa_o_servidor(com_video):
    html = com_video.get(f"/estudo/{CHAVE}").text
    assert f'embed/{ID}?rel=0&amp;enablejsapi=1"' in html
    assert f'data-video="{ID}"' in html
    assert "/static/video.js?v=" in html
    assert "Você parou em" not in html


def test_onde_parou_num_aparelho_e_de_onde_continua_no_outro(com_video):
    assert com_video.post(f"/apoio/video/{ID}/posicao", data={"segundos": 754, "duracao": 2400}).status_code == 204
    html = com_video.get(f"/estudo/{CHAVE}").text  # o "outro aparelho" e so outro pedido
    assert f"enablejsapi=1&amp;start=749" in html
    assert "Você parou em 12:29" in html


def test_posicao_nova_substitui_a_antiga(com_video):
    com_video.post(f"/apoio/video/{ID}/posicao", data={"segundos": 100, "duracao": 2400})
    com_video.post(f"/apoio/video/{ID}/posicao", data={"segundos": 300, "duracao": 0})
    assert "start=295" in com_video.get(f"/estudo/{CHAVE}").text


@pytest.mark.parametrize("segundos, duracao", [(12, 2400), (2380, 2400), (2400, 2400)])
def test_vinheta_e_fim_da_aula_voltam_do_inicio(com_video, segundos, duracao):
    com_video.post(f"/apoio/video/{ID}/posicao", data={"segundos": segundos, "duracao": duracao})
    html = com_video.get(f"/estudo/{CHAVE}").text
    assert "start=" not in html and "Você parou em" not in html


def test_posicao_so_vale_para_video_que_esta_no_app(com_video):
    assert com_video.post(f"/apoio/video/{OUTRO}/posicao", data={"segundos": 90}).status_code == 404
    assert com_video.post("/apoio/video/nao-e-id/posicao", data={"segundos": 90}).status_code == 404


def test_posicao_absurda_e_aparada(com_video):
    com_video.post(f"/apoio/video/{ID}/posicao", data={"segundos": -50, "duracao": 10**9})
    assert "start=" not in com_video.get(f"/estudo/{CHAVE}").text


def test_tela_do_assunto_tem_a_grade_do_pc_com_o_video_ao_lado(com_video):
    html = com_video.get(f"/estudo/{CHAVE}").text
    assert 'class="centro assunto-grade"' in html
    assert html.index('class="lado"') < html.index('id="video-aula"') < html.index('id="resumo"')
