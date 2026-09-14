"""Gera os icones do app a partir de formas geometricas (sem fonte externa).

A marca e um "T" de Tutory em azul sobre fundo grafite, com um ponto verde no
canto — o mesmo verde que a interface usa para meta concluida.

Rode so quando quiser mudar o desenho; os PNGs ficam versionados em
app/static/. Precisa do Pillow, que NAO e dependencia do app:

    .venv/Scripts/python -m pip install pillow
    .venv/Scripts/python scripts/gerar_icones.py
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

DESTINO = Path(__file__).resolve().parent.parent / "app" / "static"

FUNDO = (11, 18, 32, 255)       # slate-950 puxando pro azul
AZUL = (56, 189, 248, 255)      # sky-400, o mesmo do "-Flow" no cabecalho
VERDE = (34, 197, 94, 255)      # emerald-500, cor de meta concluida

ESCALA = 8  # desenha grande e reduz: antialias de pobre, mas eficaz


def desenha(lado: int) -> Image.Image:
    g = lado * ESCALA
    img = Image.new("RGBA", (g, g), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # fundo com cantos arredondados
    d.rounded_rectangle([0, 0, g - 1, g - 1], radius=int(g * 0.22), fill=FUNDO)

    # barra horizontal do T
    d.rounded_rectangle(
        [int(g * 0.20), int(g * 0.25), int(g * 0.80), int(g * 0.38)],
        radius=int(g * 0.045),
        fill=AZUL,
    )
    # haste vertical do T
    d.rounded_rectangle(
        [int(g * 0.435), int(g * 0.25), int(g * 0.565), int(g * 0.78)],
        radius=int(g * 0.045),
        fill=AZUL,
    )
    # ponto de "concluido"
    r = int(g * 0.085)
    cx, cy = int(g * 0.735), int(g * 0.715)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=VERDE)

    return img.resize((lado, lado), Image.LANCZOS)


def main() -> None:
    DESTINO.mkdir(parents=True, exist_ok=True)

    for lado in (192, 512):
        caminho = DESTINO / f"icone-{lado}.png"
        desenha(lado).save(caminho)
        print("gerado", caminho.name)

    # iOS usa um icone proprio e nao arredonda sozinho o PNG do manifest
    desenha(180).save(DESTINO / "apple-touch-icon.png")
    print("gerado apple-touch-icon.png")

    # .ico multi-tamanho para a aba do navegador no desktop
    desenha(64).save(
        DESTINO / "favicon.ico",
        format="ICO",
        sizes=[(16, 16), (32, 32), (48, 48), (64, 64)],
    )
    print("gerado favicon.ico")


if __name__ == "__main__":
    main()
