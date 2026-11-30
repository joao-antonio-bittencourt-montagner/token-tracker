"""Gera tokencontroller/resources/icone.ico (e um .png de prévia).

Só é necessário para REGERAR o ícone; o programa em si não usa Pillow.
    pip install pillow
    python tools/gerar_icone.py
"""
import os

from PIL import Image, ImageDraw, ImageFont

BG = (28, 28, 32, 255)
TRACK = (58, 58, 66, 255)
ACCENT = (217, 119, 87, 255)
FG = (236, 236, 239, 255)
S = 1024  # desenha grande e reduz (fica liso)


def desenhar() -> Image.Image:
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((32, 32, S - 32, S - 32), radius=220, fill=BG)
    m, w = 170, 96
    box = (m, m, S - m, S - m)
    d.arc(box, start=135, end=405, fill=TRACK, width=w)      # trilho do medidor (270°)
    d.arc(box, start=135, end=135 + 270 * 0.68, fill=ACCENT, width=w)  # 68% usado
    try:
        font = ImageFont.truetype("arialbd.ttf", 360)
    except OSError:
        try:
            font = ImageFont.truetype("DejaVuSans-Bold.ttf", 360)
        except OSError:
            font = ImageFont.load_default()
    d.text((S / 2, S / 2 + 20), "T", font=font, fill=FG, anchor="mm")
    return img


if __name__ == "__main__":
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out = os.path.join(here, "tokencontroller", "resources")
    os.makedirs(out, exist_ok=True)
    img = desenhar()
    img.resize((256, 256), Image.LANCZOS).save(os.path.join(out, "icone.png"))
    img.save(os.path.join(out, "icone.ico"),
             sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("ok:", os.path.join(out, "icone.ico"))
