"""Componentes desenhados à mão com QPainter (antialiasing de verdade)."""

from __future__ import annotations

import math
from typing import List, Optional, Sequence, Tuple

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QFontMetricsF, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QToolTip, QWidget

from . import theme as T

START_DEG = 225          # arco de 270°, aberto embaixo
SPAN_DEG = 270


class RingGauge(QWidget):
    """Anel de progresso animado com % no centro."""

    def __init__(self, caption: str, diameter: int = 104, thickness: float = 9.0, parent=None,
                 compact: bool = False):
        super().__init__(parent)
        self.caption = caption
        self.base_diameter, self.base_thickness = diameter, thickness
        self.thickness = thickness
        self.compact = compact
        self._shown = 0.0
        self._target: Optional[float] = None
        self.color = T.OK
        self.marker: Optional[float] = None
        self.dimmed = False
        self.setFixedSize(diameter, diameter)
        self._anim = QVariantAnimation(self, duration=700, easingCurve=QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(self._on_anim)

    def set_scale(self, k: float) -> None:
        d = int(round(self.base_diameter * k))
        self.thickness = self.base_thickness * k
        self.setFixedSize(d, d)
        self.update()

    def _on_anim(self, v) -> None:
        self._shown = float(v)
        self.update()

    def set_value(self, value: Optional[float], color: QColor, marker: Optional[float] = None,
                  dimmed: bool = False) -> None:
        self.color, self.marker, self.dimmed = color, marker, dimmed
        if value is None:
            self._target = None
            self._anim.stop()
            self._shown = 0.0
            self.update()
            return
        value = max(0.0, min(100.0, value))
        if self._target is None or abs(value - self._target) > 0.05:
            self._target = value
            self._anim.stop()
            self._anim.setStartValue(self._shown)
            self._anim.setEndValue(value)
            self._anim.start()
        self.update()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        m = self.thickness / 2 + 3
        r = QRectF(m, m, self.width() - 2 * m, self.height() - 2 * m)

        track = QPen(T.LINE, self.thickness, Qt.SolidLine, Qt.RoundCap)
        p.setPen(track)
        p.drawArc(r, START_DEG * 16, -SPAN_DEG * 16)

        color = T.mix(self.color, T.FAINT, 0.65) if self.dimmed else self.color
        if self._target is not None and self._shown > 0.2:
            span = -SPAN_DEG * self._shown / 100.0
            glow = QColor(color)
            glow.setAlpha(45)
            p.setPen(QPen(glow, self.thickness + 6, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(r, START_DEG * 16, int(span * 16))
            grad_pen = QPen(color, self.thickness, Qt.SolidLine, Qt.RoundCap)
            p.setPen(grad_pen)
            p.drawArc(r, START_DEG * 16, int(span * 16))

        if self.marker is not None and self._target is not None:
            ang = math.radians(START_DEG - SPAN_DEG * max(0.0, min(100.0, self.marker)) / 100.0)
            cx, cy = r.center().x(), r.center().y()
            rad = r.width() / 2
            # traço branco atravessando a trilha (marca "agora" na janela), com contorno escuro para destacar
            half = self.thickness * 0.85
            a = QPointF(cx + (rad - half) * math.cos(ang), cy - (rad - half) * math.sin(ang))
            b = QPointF(cx + (rad + half) * math.cos(ang), cy - (rad + half) * math.sin(ang))
            w = max(1.6, self.thickness * 0.22)
            p.setPen(QPen(T.BG, w + 2.2, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(a, b)
            p.setPen(QPen(T.FG, w, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(a, b)

        # texto central - tamanhos em pixels proporcionais ao diâmetro (escala junto com a janela)
        d = float(self.width())
        num_px = d * (0.30 if self.compact else 0.25)
        pct_px = num_px * 0.48
        cap_px = d * (0.13 if self.compact else 0.085)
        f_num = T.font_px(num_px, QFont.DemiBold, display=True)
        f_pct = T.font_px(pct_px, QFont.Medium, display=True)
        txt = "--" if self._target is None else f"{self._shown:.0f}"
        w_num = QFontMetricsF(f_num).horizontalAdvance(txt)
        w_pct = QFontMetricsF(f_pct).horizontalAdvance("%") + 1 if self._target is not None else 0
        x0 = (d - w_num - w_pct) / 2
        cy = d * (0.47 if self.compact else 0.44)
        asc = QFontMetricsF(f_num).capHeight()
        base = cy + asc / 2                         # linha de base do número, centrado na altura das maiúsculas
        p.setPen(T.FG if not self.dimmed else T.MUTED)
        p.setFont(f_num)
        p.drawText(QPointF(x0, base), txt)
        if self._target is not None:
            p.setPen(T.MUTED)
            p.setFont(f_pct)
            p.drawText(QPointF(x0 + w_num + 1, base), "%")
        p.setPen(T.MUTED)
        f_cap = T.font_px(cap_px, QFont.DemiBold)
        f_cap.setLetterSpacing(QFont.PercentageSpacing, 108)
        p.setFont(f_cap)
        cap_y = base + d * (0.07 if not self.compact else 0.05)
        p.drawText(QRectF(0, cap_y, d, cap_px * 1.6), Qt.AlignHCenter | Qt.AlignTop, self.caption.upper())


class MiniBar(QWidget):
    """Barra fina arredondada (usada no modo compacto e nas linhas extras)."""

    def __init__(self, height: int = 6, parent=None):
        super().__init__(parent)
        self.setFixedHeight(height)
        self.value = 0.0
        self.color = T.OK

    def set_value(self, v: Optional[float], color: QColor) -> None:
        self.value = 0.0 if v is None else max(0.0, min(100.0, v))
        self.color = color
        self.update()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        h = self.height()
        p.setPen(Qt.NoPen)
        p.setBrush(T.LINE)
        p.drawRoundedRect(QRectF(0, 0, self.width(), h), h / 2, h / 2)
        if self.value > 0:
            p.setBrush(self.color)
            p.drawRoundedRect(QRectF(0, 0, max(h, self.width() * self.value / 100), h), h / 2, h / 2)


class IconButton(QWidget):
    """Botão com ícone vetorial desenhado (não depende de fontes de ícones)."""

    clicked = Signal()

    def __init__(self, kind: str, tip: str, size: int = 26, parent=None):
        super().__init__(parent)
        self.kind = kind
        self._hover = False
        self.base_size = size
        self.setFixedSize(size, size)
        self.setToolTip(tip)
        self.setCursor(Qt.PointingHandCursor)

    def set_scale(self, k: float) -> None:
        s = int(round(self.base_size * k))
        self.setFixedSize(s, s)

    def enterEvent(self, _e):
        self._hover = True
        self.update()

    def leaveEvent(self, _e):
        self._hover = False
        self.update()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit()

    def mousePressEvent(self, e):
        e.accept()          # não inicia arrasto da janela

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self._hover:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 22) if self.kind != "close" else QColor(248, 113, 113, 60))
            p.drawRoundedRect(QRectF(self.rect()), 7, 7)
        c = T.FG if self._hover else T.MUTED
        s = self.width()
        cx, cy, k = s / 2, s / 2, s / 26
        pen = QPen(c, 1.6 * max(1.0, k), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        if self.kind == "close":
            d = 4.5 * k
            p.drawLine(QPointF(cx - d, cy - d), QPointF(cx + d, cy + d))
            p.drawLine(QPointF(cx + d, cy - d), QPointF(cx - d, cy + d))
        elif self.kind == "refresh":
            r = 5.5 * k
            p.drawArc(QRectF(cx - r, cy - r, 2 * r, 2 * r), 60 * 16, 290 * 16)
            tip = QPointF(cx + r * math.cos(math.radians(60)), cy - r * math.sin(math.radians(60)))
            p.drawLine(tip, tip + QPointF(-3.2 * k, -0.6 * k))
            p.drawLine(tip, tip + QPointF(0.4 * k, 3.2 * k))
        elif self.kind == "chart":
            base = cy + 5 * k
            for i, h in enumerate((4, 9, 6.5)):
                x = cx - 4.5 * k + i * 4.5 * k
                p.drawLine(QPointF(x, base), QPointF(x, base - h * k))
        elif self.kind == "gear":
            r_out, r_in = 6.2 * k, 3.6 * k
            for i in range(8):
                a = math.radians(i * 45)
                p.drawLine(QPointF(cx + r_in * 1.25 * math.cos(a), cy + r_in * 1.25 * math.sin(a)),
                           QPointF(cx + r_out * math.cos(a), cy + r_out * math.sin(a)))
            p.drawEllipse(QPointF(cx, cy), r_in * 1.25, r_in * 1.25)
            p.drawEllipse(QPointF(cx, cy), 1.7 * k, 1.7 * k)
        elif self.kind == "compact":
            p.drawLine(QPointF(cx - 5 * k, cy), QPointF(cx + 5 * k, cy))
        elif self.kind == "expand":
            p.drawRoundedRect(QRectF(cx - 5 * k, cy - 4 * k, 10 * k, 8 * k), 2, 2)
        elif self.kind == "swap":           # ⇄ trocar a IA exibida
            for dy, sign in ((-2.6, 1), (2.6, -1)):
                y = cy + dy * k
                p.drawLine(QPointF(cx - 5 * k, y), QPointF(cx + 5 * k, y))
                tip = QPointF(cx + 5 * k * sign, y)
                p.drawLine(tip, tip + QPointF(-2.6 * k * sign, -2.2 * k))
                p.drawLine(tip, tip + QPointF(-2.6 * k * sign, 2.2 * k))


class LineChart(QWidget):
    """Gráfico de linhas 0-100% com preenchimento em degradê e tooltip ao passar o mouse."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.series: List[Tuple[str, QColor, List[Tuple[float, float]]]] = []
        self.t0 = self.t1 = 0.0
        self.warn, self.crit = 70.0, 90.0
        self.setMouseTracking(True)
        self.setMinimumHeight(220)
        self._hover_x: Optional[float] = None

    def set_data(self, series, t0, t1, warn, crit) -> None:
        self.series, self.t0, self.t1, self.warn, self.crit = series, t0, t1, warn, crit
        self.update()

    def _plot(self) -> QRectF:
        return QRectF(40, 28, self.width() - 52, self.height() - 56)

    def _xy(self, t: float, v: float) -> QPointF:
        r = self._plot()
        x = r.left() + (t - self.t0) / max(1.0, self.t1 - self.t0) * r.width()
        y = r.bottom() - max(0.0, min(100.0, v)) / 100 * r.height()
        return QPointF(x, y)

    def mouseMoveEvent(self, e):
        self._hover_x = e.position().x()
        self.update()

    def leaveEvent(self, _e):
        self._hover_x = None
        self.update()

    def paintEvent(self, _e) -> None:
        from datetime import datetime

        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self._plot()
        p.setFont(T.font(8))
        for v in (0, 25, 50, 75, 100):
            y = self._xy(self.t0, v).y()
            p.setPen(QPen(T.LINE, 1))
            p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
            p.setPen(T.FAINT)
            p.drawText(QRectF(0, y - 8, r.left() - 8, 16), Qt.AlignRight | Qt.AlignVCenter, f"{v}%")
        for v, c in ((self.warn, T.WARN), (self.crit, T.CRIT)):
            y = self._xy(self.t0, v).y()
            cc = QColor(c)
            cc.setAlpha(110)
            p.setPen(QPen(cc, 1, Qt.DashLine))
            p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
        span = self.t1 - self.t0
        fmt = "%H:%M" if span <= 86400 else "%d/%m"
        p.setPen(T.FAINT)
        for i in range(5):
            t = self.t0 + span * i / 4
            x = self._xy(t, 0).x()
            p.drawText(QRectF(x - 30, r.bottom() + 6, 60, 16), Qt.AlignCenter, datetime.fromtimestamp(t).strftime(fmt))

        any_pts = False
        for name, color, pts in self.series:
            if not pts:
                continue
            any_pts = True
            path = QPainterPath(self._xy(*pts[0]))
            for t, v in pts[1:]:
                path.lineTo(self._xy(t, v))
            fill = QPainterPath(path)
            fill.lineTo(self._xy(pts[-1][0], 0))
            fill.lineTo(self._xy(pts[0][0], 0))
            fill.closeSubpath()
            g = QLinearGradient(0, r.top(), 0, r.bottom())
            c1, c2 = QColor(color), QColor(color)
            c1.setAlpha(70)
            c2.setAlpha(0)
            g.setColorAt(0, c1)
            g.setColorAt(1, c2)
            p.fillPath(fill, QBrush(g))
            p.setPen(QPen(color, 2.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPath(path)

        # legenda
        x = r.left()
        p.setFont(T.font(8.5, QFont.DemiBold))
        for name, color, _pts in self.series:
            p.setPen(Qt.NoPen)
            p.setBrush(color)
            p.drawRoundedRect(QRectF(x, 8, 10, 10), 3, 3)
            p.setPen(T.MUTED)
            p.drawText(QPointF(x + 15, 17), name)
            x += 26 + p.fontMetrics().horizontalAdvance(name)

        if not any_pts:
            p.setPen(T.FAINT)
            p.setFont(T.font(10))
            p.drawText(r, Qt.AlignCenter, "sem amostras neste período")
            return

        if self._hover_x is not None and r.left() <= self._hover_x <= r.right():
            t = self.t0 + (self._hover_x - r.left()) / r.width() * span
            p.setPen(QPen(T.FAINT, 1, Qt.DashLine))
            p.drawLine(QPointF(self._hover_x, r.top()), QPointF(self._hover_x, r.bottom()))
            lines = [datetime.fromtimestamp(t).strftime("%d/%m %H:%M")]
            for name, color, pts in self.series:
                near = min(pts, key=lambda q: abs(q[0] - t)) if pts else None
                if near and abs(near[0] - t) < span / 40 + 600:
                    pt = self._xy(*near)
                    p.setPen(QPen(T.BG, 2))
                    p.setBrush(color)
                    p.drawEllipse(pt, 4, 4)
                    lines.append(f"{name}: {near[1]:.0f}%")
            QToolTip.showText(self.mapToGlobal(QPointF(self._hover_x + 12, r.top()).toPoint()), "\n".join(lines), self)


class BarChart(QWidget):
    """Barras empilhadas arredondadas: tokens 'novos' (cor forte) + cache lido (cor fraca)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.data: List[Tuple[str, int, int]] = []
        self.setMinimumHeight(170)
        self.setMouseTracking(True)
        self._hover: Optional[int] = None

    def set_data(self, data: Sequence[Tuple[str, int, int]]) -> None:
        self.data = list(data)
        self.update()

    def _slots(self):
        r = QRectF(8, 30, self.width() - 16, self.height() - 54)
        n = max(1, len(self.data))
        return r, r.width() / n

    def mouseMoveEvent(self, e):
        r, slot = self._slots()
        i = int((e.position().x() - r.left()) // slot)
        self._hover = i if 0 <= i < len(self.data) else None
        self.update()
        if self._hover is not None:
            from ...core import fmt
            d, fresh, cached = self.data[self._hover]
            QToolTip.showText(e.globalPosition().toPoint(),
                              f"{d}\nentrada+saída+cache escrito: {fmt.tokens(fresh)}\ncache lido: {fmt.tokens(cached)}", self)

    def leaveEvent(self, _e):
        self._hover = None
        self.update()

    def paintEvent(self, _e) -> None:
        from ...core import fmt

        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setFont(T.font(8.5, QFont.DemiBold))
        x = 8
        for name, color in (("entrada + saída + cache escrito", T.ACCENT), ("cache lido", T.mix(T.ACCENT, T.BG, 0.65))):
            p.setPen(Qt.NoPen)
            p.setBrush(color)
            p.drawRoundedRect(QRectF(x, 8, 10, 10), 3, 3)
            p.setPen(T.MUTED)
            p.drawText(QPointF(x + 15, 17), name)
            x += 30 + p.fontMetrics().horizontalAdvance(name)
        if not self.data:
            return
        r, slot = self._slots()
        peak = max((a + b) for _, a, b in self.data) or 1
        bw = max(4.0, min(28.0, slot * 0.62))
        p.setFont(T.font(7.5))
        for i, (label, fresh, cached) in enumerate(self.data):
            x0 = r.left() + i * slot + (slot - bw) / 2
            h_total = r.height() * (fresh + cached) / peak
            h_fresh = r.height() * fresh / peak
            alpha = 255 if self._hover in (None, i) else 120
            soft = T.mix(T.ACCENT, T.BG, 0.65)
            soft.setAlpha(alpha)
            strong = QColor(T.ACCENT)
            strong.setAlpha(alpha)
            p.setPen(Qt.NoPen)
            if h_total > 0:
                p.setBrush(soft)
                p.drawRoundedRect(QRectF(x0, r.bottom() - h_total, bw, h_total), 4, 4)
            if h_fresh > 0:
                p.setBrush(strong)
                p.drawRoundedRect(QRectF(x0, r.bottom() - h_fresh, bw, h_fresh), 4, 4)
            n = len(self.data)
            if n <= 14 or i % max(1, n // 10) == 0 or i == n - 1:
                p.setPen(T.FAINT)
                p.drawText(QRectF(x0 - 14, r.bottom() + 5, bw + 28, 14), Qt.AlignCenter, label)
            if n <= 14 and fresh + cached:
                p.setPen(T.MUTED)
                p.drawText(QRectF(x0 - 20, r.bottom() - h_total - 15, bw + 40, 13), Qt.AlignCenter,
                           fmt.tokens(fresh + cached).replace(" mil", "k").replace(" mi", "M"))


class ShareBar(QWidget):
    """Linha 'rótulo ····· barra ····· %'."""

    def __init__(self, label: str, parent=None):
        super().__init__(parent)
        self.label = label
        self.value = 0.0
        self.color = T.BLUE
        self.right_text = ""
        self.setFixedHeight(26)

    def set_value(self, v: float, color: QColor, right_text: str = "") -> None:
        self.value, self.color, self.right_text = v, color, right_text
        self.update()

    def sizeHint(self) -> QSize:
        return QSize(300, 26)

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w = self.width()
        p.setFont(T.font(9))
        p.setPen(T.FG)
        p.drawText(QRectF(0, 0, 140, 26), Qt.AlignVCenter | Qt.AlignLeft, self.label)
        p.setPen(T.MUTED)
        p.drawText(QRectF(w - 120, 0, 120, 26), Qt.AlignVCenter | Qt.AlignRight, self.right_text or f"{self.value:.0f}%")
        bar = QRectF(150, 10, max(10, w - 150 - 130), 6)
        p.setPen(Qt.NoPen)
        p.setBrush(T.LINE)
        p.drawRoundedRect(bar, 3, 3)
        p.setBrush(self.color)
        p.drawRoundedRect(QRectF(bar.left(), bar.top(), max(6, bar.width() * min(100, self.value) / 100), 6), 3, 3)
