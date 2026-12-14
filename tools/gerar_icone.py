"""Gera o ícone do app: tokanner/resources/icone.ico (+ icone.png 256 px).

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
ESTILO = "tucano"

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


CYAN, CYAN_GLOW = QColor("#5ee7ff"), QColor("#1fb6e0")
INK = QColor("#0b0b0f")              # penas pretas do tucano


def _rounded_clip(s: float, small: bool) -> QPainterPath:
    m = 0 if small else 8 * s
    r = QRectF(m, m, 256 * s - 2 * m, 256 * s - 2 * m)
    rad = r.width() * (0.2 if small else 0.235)
    path = QPainterPath()
    path.addRoundedRect(r, rad, rad)
    return path


def _beak_path(s: float, big: bool) -> QPainterPath:
    """Bico do tucano: base na cabeça, curva por cima e ponta caída para baixo à direita."""
    def pt(x, y):
        return QPointF(x * s, y * s)

    b = QPainterPath()
    if big:
        b.moveTo(pt(122, 80))
        b.cubicTo(pt(165, 52), pt(228, 60), pt(244, 112))      # dorso curvo
        b.cubicTo(pt(249, 130), pt(248, 148), pt(240, 160))    # ponta caindo, afinada
        b.cubicTo(pt(222, 146), pt(174, 142), pt(126, 144))    # parte de baixo, quase reta
        b.cubicTo(pt(112, 128), pt(112, 96), pt(122, 80))      # base (some atrás da cabeça)
    else:
        b.moveTo(pt(104, 70))
        b.cubicTo(pt(158, 38), pt(238, 52), pt(252, 116))
        b.cubicTo(pt(256, 138), pt(254, 160), pt(244, 176))
        b.cubicTo(pt(220, 162), pt(160, 158), pt(108, 160))
        b.cubicTo(pt(92, 134), pt(92, 96), pt(104, 70))
    b.closeSubpath()
    return b


def _scanner_eye(p: QPainter, c: QPointF, s: float) -> None:
    """Olho de scanner: anel ciano com brilho, mira e linha de varredura."""
    halo = QRadialGradient(c, 34 * s)
    halo.setColorAt(0.0, QColor(94, 231, 255, 120))
    halo.setColorAt(1.0, QColor(94, 231, 255, 0))
    p.setPen(Qt.NoPen)
    p.setBrush(halo)
    p.drawEllipse(c, 34 * s, 34 * s)
    # anel
    ring = QConicalGradient(c, 90)
    ring.setColorAt(0.0, CYAN)
    ring.setColorAt(0.5, CYAN_GLOW)
    ring.setColorAt(1.0, CYAN)
    p.setPen(QPen(QBrush(ring), 5.5 * s))
    p.setBrush(QColor("#06131a"))
    p.drawEllipse(c, 17 * s, 17 * s)
    # marcas de mira (4 tracinhos fora do anel)
    p.setPen(QPen(CYAN, 3 * s, Qt.SolidLine, Qt.RoundCap))
    for ang in (45, 135, 225, 315):
        a = math.radians(ang)
        p.drawLine(QPointF(c.x() + 23 * s * math.cos(a), c.y() - 23 * s * math.sin(a)),
                   QPointF(c.x() + 28 * s * math.cos(a), c.y() - 28 * s * math.sin(a)))
    # pupila
    pup = QRadialGradient(c, 8 * s)
    pup.setColorAt(0.0, QColor("#e8fbff"))
    pup.setColorAt(0.45, CYAN)
    pup.setColorAt(1.0, QColor(31, 182, 224, 0))
    p.setPen(Qt.NoPen)
    p.setBrush(pup)
    p.drawEllipse(c, 8 * s, 8 * s)
    # linha de varredura atravessando o olho
    scan = QLinearGradient(QPointF(c.x() - 30 * s, c.y()), QPointF(c.x() + 30 * s, c.y()))
    scan.setColorAt(0.0, QColor(94, 231, 255, 0))
    scan.setColorAt(0.5, QColor(220, 250, 255, 255))
    scan.setColorAt(1.0, QColor(94, 231, 255, 0))
    p.setPen(QPen(QBrush(scan), 3.2 * s, Qt.SolidLine, Qt.RoundCap))
    p.drawLine(QPointF(c.x() - 32 * s, c.y() + 2 * s), QPointF(c.x() + 32 * s, c.y() + 2 * s))


def estilo_tucano(p: QPainter, size: int) -> None:
    """Tokanner: tucano de perfil, bico laranja (cor do app) e olho de scanner ciano."""
    s = size / 256
    small = size <= 32
    bg = QColor("#2b2d3a"), QColor("#111218")
    m = 0 if small else 8 * s
    r = QRectF(m, m, 256 * s - 2 * m, 256 * s - 2 * m)
    rad = r.width() * (0.2 if small else 0.235)
    g = QLinearGradient(r.topLeft(), r.bottomLeft())
    g.setColorAt(0, bg[0])
    g.setColorAt(1, bg[1])
    p.setPen(Qt.NoPen)
    p.setBrush(g)
    p.drawRoundedRect(r, rad, rad)
    p.save()
    p.setClipPath(_rounded_clip(s, small))

    def pt(x, y):
        return QPointF(x * s, y * s)

    def beak_gradient():
        g_ = QLinearGradient(pt(118, 70), pt(246, 160))
        g_.setColorAt(0.0, QColor("#ffd24a"))            # base amarelada
        g_.setColorAt(0.45, QColor("#ff9b2f"))           # laranja vivo
        g_.setColorAt(0.8, QColor("#f0652a"))
        g_.setColorAt(1.0, QColor("#d8432a"))            # perto da ponta, avermelhado
        return g_

    # brilho suave atrás da cabeça: o preto do tucano não some no fundo escuro
    glow = QRadialGradient(pt(92, 104), 110 * s)
    glow.setColorAt(0, QColor(70, 150, 190, 70))
    glow.setColorAt(1, QColor(70, 150, 190, 0))
    p.setBrush(glow)
    p.drawEllipse(pt(92, 104), 110 * s, 110 * s)

    if small:
        # silhueta: cabeça + bico + garganta + ponto ciano (lê bem em 16 px)
        p.setBrush(INK)
        p.drawEllipse(pt(64, 118), 66 * s, 66 * s)
        p.drawEllipse(pt(40, 250), 92 * s, 92 * s)
        p.setBrush(QColor("#fff3e6"))
        p.drawEllipse(pt(98, 168), 28 * s, 26 * s)
        p.setBrush(beak_gradient())
        p.drawPath(_beak_path(s, big=False))
        p.setBrush(CYAN)
        p.drawEllipse(pt(70, 104), 24 * s, 24 * s)
        p.restore()
        return

    # o desenho grande vai um pouco reduzido e centralizado: a ponta do bico não encosta na borda
    p.translate(14 * s, 16 * s)
    p.scale(0.88, 0.88)
    # corpo e cabeça
    p.setBrush(INK)
    p.drawEllipse(pt(60, 250), 110 * s, 104 * s)         # peito/corpo saindo pela borda de baixo
    p.drawEllipse(pt(84, 112), 56 * s, 56 * s)           # cabeça
    # luz de contorno na nuca (separa o preto do fundo)
    rim = QLinearGradient(pt(30, 60), pt(110, 140))
    rim.setColorAt(0, QColor(160, 220, 245, 150))
    rim.setColorAt(1, QColor(160, 220, 245, 0))
    p.setPen(QPen(QBrush(rim), 3.5 * s, Qt.SolidLine, Qt.RoundCap))
    p.setBrush(Qt.NoBrush)
    p.drawArc(QRectF(28 * s, 56 * s, 112 * s, 112 * s), 80 * 16, 120 * 16)
    p.setPen(Qt.NoPen)
    # garganta branca, encostada embaixo do bico
    throat = QRadialGradient(pt(116, 146), 40 * s)
    throat.setColorAt(0, QColor("#fffdf8"))
    throat.setColorAt(1, QColor("#efe2d4"))
    p.setBrush(throat)
    p.drawEllipse(pt(114, 152), 30 * s, 32 * s)
    # bico
    path = _beak_path(s, big=True)
    p.setBrush(beak_gradient())
    p.drawPath(path)
    p.save()
    p.setClipPath(path, Qt.IntersectClip)
    p.setBrush(QColor("#1b1012"))                        # ponta escura (tucano-toco)
    p.drawEllipse(pt(254, 152), 20 * s, 28 * s)
    shine = QLinearGradient(pt(150, 64), pt(150, 92))    # brilho no dorso
    shine.setColorAt(0, QColor(255, 255, 255, 140))
    shine.setColorAt(1, QColor(255, 255, 255, 0))
    p.setBrush(shine)
    p.drawEllipse(pt(180, 76), 50 * s, 12 * s)
    p.restore()
    # linha entre a parte de cima e a de baixo do bico
    jaw = QPainterPath(pt(128, 122))
    jaw.cubicTo(pt(168, 112), pt(214, 118), pt(240, 152))
    p.setPen(QPen(QColor(120, 40, 15, 160), 2.4 * s, Qt.SolidLine, Qt.RoundCap))
    p.setBrush(Qt.NoBrush)
    p.drawPath(jaw)
    p.setPen(Qt.NoPen)
    # olho de scanner
    _scanner_eye(p, pt(86, 100), s)
    p.restore()


ESTILOS = {"tucano": estilo_tucano, "aneis": estilo_aneis, "medidor": estilo_medidor, "ficha": estilo_ficha}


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
    res = os.path.join(ROOT, "tokanner", "resources")
    write_ico(os.path.join(res, "icone.ico"), [render(style, n) for n in ICO_SIZES])
    render(style, 256).save(os.path.join(res, "icone.png"))
    print("ok:", os.path.join(res, "icone.ico"), f"(estilo {style})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
