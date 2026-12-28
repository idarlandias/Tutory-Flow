"""Passa os PNG do Blender para os WebP leves que o app serve.

    python assets/cenas/exportar.py <pasta-dos-png>

Cenario: 780 px de largura no celular, 1440 na tela grande. Mapa de distancia:
borrado de leve, para a borda dos objetos nao serrilhar quando a cena anda.
Icone: recortado no desenho e centrado num quadrado.
"""
import re
import sys
from pathlib import Path

from PIL import Image, ImageFilter

ORIGEM = Path(sys.argv[1])
DESTINO = Path(__file__).resolve().parents[2] / "app" / "static" / "cenas"
DESTINO.mkdir(parents=True, exist_ok=True)


def salvar(img, nome, qualidade):
    destino = DESTINO / f"{nome}.webp"
    img.save(destino, "WEBP", quality=qualidade, method=6)
    return destino.stat().st_size


total = 0
for arquivo in sorted(ORIGEM.glob("*.png")):
    nome = arquivo.stem
    img = Image.open(arquivo)
    cena = re.fullmatch(r"(\w+)-(dia|noite|prof)-(retrato|largo)", nome)
    if cena:
        tema, tipo, formato = cena.groups()
        largo = formato == "largo"
        saida = f"{tema}-{tipo}" + ("-largo" if largo else "")
        if tipo == "prof":
            lado = 480 if largo else 300
            img = img.convert("L").resize((lado, round(img.height * lado / img.width)), Image.LANCZOS)
            total += salvar(img.filter(ImageFilter.GaussianBlur(1.6)), saida, 90)
        else:
            lado = 1440 if largo else 780
            img = img.convert("RGB").resize((lado, round(img.height * lado / img.width)), Image.LANCZOS)
            total += salvar(img, saida, 86)
    elif nome.startswith("icone-"):
        img = img.convert("RGBA")
        img = img.crop(img.getchannel("A").getbbox())
        lado = max(img.size)
        quadro = Image.new("RGBA", (lado, lado), (0, 0, 0, 0))
        quadro.paste(img, ((lado - img.width) // 2, (lado - img.height) // 2))
        total += salvar(quadro.resize((192, 192), Image.LANCZOS), nome, 88)
    elif nome.startswith("semaforo-"):
        img = img.convert("RGBA")
        img = img.crop(img.getchannel("A").getbbox())
        total += salvar(img.resize((round(img.width * 440 / img.height), 440), Image.LANCZOS), nome, 88)
print(f"{total / 1024:.0f} KB em {DESTINO}")
