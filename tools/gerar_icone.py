"""Gera o ícone do app: tokencontroller/resources/icone.ico (+ icone.png 256 px).

    python tools/gerar_icone.py              # gera o ícone escolhido (ESTILO abaixo)
    python tools/gerar_icone.py --comparar   # folha docs/icones-comparacao.png com todas as opções

Desenhado com QPainter (PySide6, que o programa já usa). Cada tamanho é desenhado separadamente:
nos pequenos (16-32 px, barra de tarefas e bandeja) o desenho é simplificado e com traço mais grosso.
O .ico é montado aqui mesmo com PNGs dentro (formato aceito pelo Windows desde o Vista).
"""

from __future__ import annotations

import math
import os
import struct
import sys

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import (QBrush, QColor, QConicalGradient, QFont, QGuiApplication, QImage, QLinearGradient,
                           QPainter, QPainterPath, QPen, QRadialGradient)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ICO_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)
ESTILO = "aneis"

# paleta do app (ui/qt/theme.py)
BG_TOP, BG_BOTTOM = QColor("#2a2a33"), QColor("#121216")
TRACK = QColor(255, 255, 255, 28)
ORANGE, ORANGE_LIGHT, ORANGE_DEEP = QColor("#d97757"), QColor("#f4a582"), QColor("#b5502f")
CREAM = QColor("#f2e6dc")
GREEN, YELLOW, RED = QColor("#4ade80"), QColor("#fbbf24"), QColor("#f87171")


# ---------------------------------------------------------------- peças
def _background(p: QPainter, s: float, small: bool) -> None:
    """Quadrado arredondado escuro com leve gradiente e borda de luz no topo."""
    m = 0 if small else 8 * s
    r = QRectF(m, m, 256 * s - 2 * m, 256 * s - 2 * m)
    rad = r.width() * (0.2 if small else 0.235)
    g = QLinearGradient(r.topLeft(), r.bottomLeft())
    g.setColorAt(0, BG_TOP)
    g.setColorAt(1, BG_BOTTOM)
    p.setPen(Qt.NoPen)
    p.setBrush(g)
    p.drawRoundedRect(r, rad, rad)
    if not small:
        edge = QLinearGradient(r.topLeft(), r.bottomLeft())
        edge.setColorAt(0, QColor(255, 255, 255, 46))
        edge.setColorAt(0.5, QColor(255, 255, 255, 0))
        p.setPen(QPen(QBrush(edge), max(1.0, 2 * s)))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(r.adjusted(s, s, -s, -s), rad, rad)


def _arc(p: QPainter, c: QPointF, radius: float, width: float, frac: float, brush, start_deg: float = 90) -> None:
    """Arco no sentido horário a partir do topo (como os anéis do painel)."""
    rect = QRectF(c.x() - radius, c.y() - radius, 2 * radius, 2 * radius)
    p.setPen(QPen(brush, width, Qt.SolidLine, Qt.RoundCap))
    p.setBrush(Qt.NoBrush)
    p.drawArc(rect, int(start_deg * 16), int(-360 * 16 * frac))


def _track(p: QPainter, c: QPointF, radius: float, width: float) -> None:
    p.setPen(QPen(TRACK, width))
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(c, radius, radius)


def _orange_sweep(c: QPointF) -> QConicalGradient:
    g = QConicalGradient(c, 90)          # começa no topo e gira no sentido anti-horário do Qt
    g.setColorAt(0.0, ORANGE_LIGHT)
    g.setColorAt(0.35, ORANGE_DEEP)
    g.setColorAt(0.7, ORANGE)
    g.setColorAt(1.0, ORANGE_LIGHT)
    return g


def _glow_dot(p: QPainter, pt: QPointF, r: float, color: QColor) -> None:
    halo = QRadialGradient(pt, r * 2.6)
    c0 = QColor(color)
    c0.setAlpha(150)
    halo.setColorAt(0, c0)
    halo.setColorAt(1, QColor(color.red(), color.green(), color.blue(), 0))
    p.setPen(Qt.NoPen)
    p.setBrush(halo)
    p.drawEllipse(pt, r * 2.6, r * 2.6)
    p.setBrush(QColor("#fff7f0"))
    p.drawEllipse(pt, r, r)


def _arc_end(c: QPointF, radius: float, frac: float, start_deg: float = 90) -> QPointF:
    a = math.radians(start_deg - 360 * frac)
    return QPointF(c.x() + radius * math.cos(a), c.y() - radius * math.sin(a))


def _hexagon(p: QPainter, c: QPointF, r: float, brush) -> None:
    path = QPainterPath()
    for i in range(6):
        a = math.radians(90 + 60 * i)
        pt = QPointF(c.x() + r * math.cos(a), c.y() - r * math.sin(a))
        path.moveTo(pt) if i == 0 else path.lineTo(pt)
    path.closeSubpath()
    p.setPen(Qt.NoPen)
    p.setBrush(brush)
    p.drawPath(path)


# ---------------------------------------------------------------- estilos
def estilo_aneis(p: QPainter, size: int) -> None:
    """Dois anéis concêntricos (sessão e semana, como no painel) com uma ficha hexagonal no centro."""
    s = size / 256
    small = size <= 32
    _background(p, s, small)
    c = QPointF(128 * s, 128 * s)
    if small:                                    # 16-32 px: um anel grosso + ficha
        _track(p, c, 82 * s, 34 * s)
        _arc(p, c, 82 * s, 34 * s, 0.72, ORANGE)
        _hexagon(p, c, 34 * s, CREAM)
        return
    _track(p, c, 86 * s, 26 * s)
    _arc(p, c, 86 * s, 26 * s, 0.72, _orange_sweep(c))
    _track(p, c, 52 * s, 16 * s)
    _arc(p, c, 52 * s, 16 * s, 0.42, CREAM)
    _glow_dot(p, _arc_end(c, 86 * s, 0.72), 7.5 * s, ORANGE_LIGHT)
    hg = QLinearGradient(QPointF(c.x(), c.y() - 24 * s), QPointF(c.x(), c.y() + 24 * s))
    hg.setColorAt(0, ORANGE_LIGHT)
    hg.setColorAt(1, ORANGE)
    _hexagon(p, c, 22 * s, hg)


def estilo_medidor(p: QPainter, size: int) -> None:
    """Velocímetro: arco verde -> amarelo -> vermelho com ponteiro (= quanto do limite já foi)."""
    s = size / 256
    small = size <= 32
    _background(p, s, small)
    c = QPointF(128 * s, 146 * s)
    radius, width = (84 * s, 34 * s) if small else (88 * s, 24 * s)
    rect = QRectF(c.x() - radius, c.y() - radius, 2 * radius, 2 * radius)
    # o gradiente cônico do Qt gira no sentido anti-horário; o arco vai no horário a partir de 225°,
    # então "andar θ graus no arco" = posição 1 - θ/360 no gradiente (arco cobre de 1.0 até 0.25)
    g = QConicalGradient(c, 225)
    g.setColorAt(1.0, GREEN)
    g.setColorAt(0.8, YELLOW)
    g.setColorAt(0.5, ORANGE)
    g.setColorAt(0.25, RED)
    g.setColorAt(0.0, GREEN)
    p.setPen(QPen(QBrush(g), width, Qt.SolidLine, Qt.FlatCap if small else Qt.RoundCap))
    p.drawArc(rect, 225 * 16, -270 * 16)
    ang = math.radians(225 - 270 * 0.68)          # ponteiro em 68%
    tip = QPointF(c.x() + (radius - width * 0.2) * math.cos(ang), c.y() - (radius - width * 0.2) * math.sin(ang))
    p.setPen(QPen(CREAM, (14 if small else 9) * s, Qt.SolidLine, Qt.RoundCap))
    p.drawLine(c, tip)
    p.setPen(Qt.NoPen)
    p.setBrush(CREAM)
    p.drawEllipse(c, (22 if small else 15) * s, (22 if small else 15) * s)
    if not small:
        p.setBrush(BG_BOTTOM)
        p.drawEllipse(c, 6 * s, 6 * s)


def estilo_ficha(p: QPainter, size: int) -> None:
    """Fundo laranja vibrante, anel de progresso claro e ficha hexagonal: destaca na barra de tarefas."""
    s = size / 256
    small = size <= 32
    m = 0 if small else 8 * s
    r = QRectF(m, m, 256 * s - 2 * m, 256 * s - 2 * m)
    rad = r.width() * (0.2 if small else 0.235)
    g = QLinearGradient(r.topLeft(), r.bottomRight())
    g.setColorAt(0, ORANGE_LIGHT)
    g.setColorAt(0.55, ORANGE)
    g.setColorAt(1, ORANGE_DEEP)
    p.setPen(Qt.NoPen)
    p.setBrush(g)
    p.drawRoundedRect(r, rad, rad)
    c = QPointF(128 * s, 128 * s)
    w = (34 if small else 22) * s
    p.setPen(QPen(QColor(255, 255, 255, 60), w))
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(c, 84 * s, 84 * s)
    _arc(p, c, 84 * s, w, 0.72, QColor("#fffaf5"))
    hex_r = (36 if small else 34) * s
    _hexagon(p, c, hex_r, QColor("#fffaf5"))
    if not small:
        _hexagon(p, c, hex_r * 0.45, ORANGE)


ESTILOS = {"aneis": estilo_aneis, "medidor": estilo_medidor, "ficha": estilo_ficha}


# ---------------------------------------------------------------- saída
def render(style: str, size: int) -> QImage:
    img = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    ESTILOS[style](p, size)
    p.end()
    return img


def _png_bytes(img: QImage) -> bytes:
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.WriteOnly)
    img.save(buf, "PNG")
    return bytes(ba)


def write_ico(path: str, images) -> None:
    """ICO com PNGs dentro: cabeçalho + diretório + dados."""
    data = [_png_bytes(img) for img in images]
    out = struct.pack("<HHH", 0, 1, len(data))
    offset = 6 + 16 * len(data)
    for img, blob in zip(images, data):
        w = img.width()
        out += struct.pack("<BBBBHHII", 0 if w >= 256 else w, 0 if w >= 256 else w, 0, 0, 1, 32, len(blob), offset)
        offset += len(blob)
    with open(path, "wb") as fh:
        fh.write(out + b"".join(data))


def comparison_sheet(path: str) -> None:
    sizes = (256, 64, 48, 32, 24, 16)
    pad, label_h = 24, 34
    col_w = sum(sizes) + pad * (len(sizes) + 1)
    rows = list(ESTILOS)
    bgs = (QColor("#202020"), QColor("#f3f3f3"))          # barra de tarefas escura e clara
    row_h = 256 + 2 * pad
    sheet = QImage(col_w * 2, label_h + row_h * len(rows), QImage.Format_ARGB32_Premultiplied)
    sheet.fill(QColor("#101014"))
    p = QPainter(sheet)
    p.setRenderHint(QPainter.Antialiasing)
    f = QFont("Segoe UI")
    f.setPixelSize(17)
    f.setBold(True)
    p.setFont(f)
    for ri, name in enumerate(rows):
        y0 = label_h + ri * row_h
        for bi, bg in enumerate(bgs):
            x = bi * col_w
            p.fillRect(QRectF(x, y0, col_w, row_h), bg)
            cx = x + pad
            for sz in sizes:
                p.drawImage(QPointF(cx, y0 + pad + (256 - sz) / 2), render(name, sz))
                cx += sz + pad
        p.setPen(QColor("#f2f2f5"))
        p.drawText(QPointF(10, y0 - 9), f"{ri + 1}. {name}")
    p.setPen(QColor("#8b8b98"))
    p.drawText(QPointF(col_w + 10, label_h - 9), "fundo claro")
    p.end()
    sheet.save(path)


def main(argv) -> int:
    QGuiApplication.instance() or QGuiApplication(sys.argv[:1])
    if "--comparar" in argv:
        out = os.path.join(ROOT, "docs", "icones-comparacao.png")
        os.makedirs(os.path.dirname(out), exist_ok=True)
        comparison_sheet(out)
        print("ok:", out)
        return 0
    style = next((a for a in argv if a in ESTILOS), ESTILO)
    res = os.path.join(ROOT, "tokencontroller", "resources")
    write_ico(os.path.join(res, "icone.ico"), [render(style, n) for n in ICO_SIZES])
    render(style, 256).save(os.path.join(res, "icone.png"))
    print("ok:", os.path.join(res, "icone.ico"), f"(estilo {style})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
