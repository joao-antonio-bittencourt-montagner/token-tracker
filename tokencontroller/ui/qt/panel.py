"""Painel principal: cartão flutuante, sem bordas, com sombra e cantos arredondados.

O painel é redimensionável: arrastar qualquer borda/canto (ou Ctrl + roda do mouse) muda a *escala*
de tudo junto - anéis, fontes, ícones e espaçamentos - para nada ficar desproporcional ou cortado.
A largura nunca fica menor que o necessário para o texto caber.
"""

from __future__ import annotations

import time
from datetime import datetime
from typing import List, Optional

from PySide6.QtCore import QPoint, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QFont, QGuiApplication, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QLayout, QMenu,
                               QStackedWidget, QVBoxLayout, QWidget)

from ...core import fmt, log
from ...core.timeutil import start_of_today
from ...service import Snapshot
from . import theme as T
from .widgets import IconButton, RingGauge

SHADOW = 14                 # margem transparente em volta do cartão (sombra + área de agarrar a borda)
GRIP = SHADOW + 4           # distância da borda da janela que conta como "borda" para redimensionar
BASE_W = {False: 330, True: 300}   # largura do cartão na escala 1.0 (completo / compacto)
_log = log.get(__name__)
SCALE_MIN, SCALE_MAX = 0.75, 2.0
STALE_FORECAST_S = 10 * 60   # leitura mais velha que isso: previsão de 100% aparece apagada, com a idade
PRESETS = (("Pequeno", 0.85), ("Normal", 1.0), ("Grande", 1.25), ("Muito grande", 1.5))


# ---------------------------------------------------------------------- peças que escalam
class SLabel(QLabel):
    """QLabel que lembra o tamanho base da fonte e se ajusta à escala do painel."""

    def __init__(self, text: str = "", size: float = 9, weight=QFont.Normal, color: QColor = T.FG,
                 align=Qt.AlignLeft, caps: bool = False):
        super().__init__(text)
        self.base_pt, self.weight, self.caps, self.color, self._k = size, weight, caps, color, 1.0
        self.setAlignment(align | Qt.AlignVCenter)
        self.set_scale(1.0)

    def set_color(self, color: QColor) -> None:
        self.color = color
        self.set_scale(self._k)

    def set_scale(self, k: float) -> None:
        # O QSS global do app define font-size em "*", que ganha de setFont(); por isso a fonte vai no QSS.
        self._k = k
        w = self.weight.value if hasattr(self.weight, "value") else int(self.weight)
        spacing = "letter-spacing: 0.6px;" if self.caps else ""
        self.setStyleSheet(f"color: {self.color.name()}; background: transparent; "
                           f"font-size: {self.base_pt * k:.2f}pt; font-weight: {w}; {spacing}")


class Card(QFrame):
    """Fundo arredondado pintado à mão (o QSS não faz antialiasing nas bordas)."""

    radius = 16.0

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), self.radius, self.radius)
        p.fillPath(path, T.BG)
        p.setPen(QPen(QColor(255, 255, 255, 20), 1))
        p.drawPath(path)


class Tile(QFrame):
    """Superfície interna levemente mais clara (os blocos do Claude Code)."""

    radius = 10.0

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), self.radius, self.radius)
        p.fillPath(path, T.BG_2)
        p.setPen(QPen(QColor(255, 255, 255, 10), 1))
        p.drawPath(path)


class Pill(QLabel):
    """Aviso com fundo colorido translúcido e texto que quebra linha."""

    def __init__(self, color: QColor):
        super().__init__("")
        self.color = color
        self.base_pt = 8
        self.setWordWrap(True)
        self.setAlignment(Qt.AlignCenter)
        self.set_scale(1.0)

    def set_color(self, color: QColor) -> None:
        self.color = color
        self.set_scale(self._k)

    def set_scale(self, k: float) -> None:
        self._k = k
        c = self.color
        self.setStyleSheet(
            f"font-size: {self.base_pt * k:.2f}pt; font-weight: 600;"
            f"color: {c.name()}; background: rgba({c.red()},{c.green()},{c.blue()},28);"
            f"border: 1px solid rgba({c.red()},{c.green()},{c.blue()},60);"
            f"border-radius: {int(9 * k)}px; padding: {int(5 * k)}px {int(10 * k)}px;")


class GaugeColumn(QWidget):
    def __init__(self, caption: str, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.ring = RingGauge(caption)
        lay.addWidget(self.ring, 0, Qt.AlignHCenter)
        self.line1 = SLabel("", 9, QFont.DemiBold, T.FG, Qt.AlignHCenter)
        self.line2 = SLabel("", 8, QFont.Normal, T.MUTED, Qt.AlignHCenter)
        lay.addWidget(self.line1)
        lay.addWidget(self.line2)


class Divider(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(1)

    def paintEvent(self, _e):
        QPainter(self).fillRect(self.rect(), T.LINE)


class StatusDot(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.color = T.FAINT
        self.setFixedSize(8, 8)

    def set_color(self, c: QColor):
        self.color = c
        self.update()

    def set_scale(self, k: float) -> None:
        s = max(6, int(round(8 * k)))
        self.setFixedSize(s, s)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        glow = QColor(self.color)
        glow.setAlpha(60)
        p.setBrush(glow)
        p.drawEllipse(QRectF(self.rect()))
        p.setBrush(self.color)
        s = self.width()
        p.drawEllipse(QRectF(s * 0.2, s * 0.2, s * 0.6, s * 0.6))


# ---------------------------------------------------------------------- painel
class Panel(QWidget):
    refresh_requested = Signal()
    details_requested = Signal()
    settings_requested = Signal()
    hide_requested = Signal()
    quit_requested = Signal()
    moved = Signal(int, int)
    compact_toggled = Signal(bool)
    scale_changed = Signal(float)

    def __init__(self, compact: bool = False, scale: float = 1.0):
        super().__init__(None, Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowTitle("TokenController")
        self.setMouseTracking(True)
        self.compact = compact
        self.scale = max(SCALE_MIN, min(SCALE_MAX, scale))
        self._drag: Optional[QPoint] = None
        self._resize = None            # (bordas, pos. inicial do mouse, geometria inicial, escala inicial)
        self._scaled: List[QWidget] = []
        self._margins = []             # (layout, margens base, espaçamento base)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(SHADOW, SHADOW, SHADOW, SHADOW)
        outer.setSizeConstraint(QLayout.SetNoConstraint)
        self.card = Card()
        self.card.setCursor(Qt.ArrowCursor)   # não herda o cursor de redimensionar da janela
        shadow = QGraphicsDropShadowEffect(self.card)
        shadow.setBlurRadius(28)
        shadow.setOffset(0, 6)
        shadow.setColor(QColor(0, 0, 0, 150))
        self.card.setGraphicsEffect(shadow)
        outer.addWidget(self.card)

        self.stack = QStackedWidget(self.card)
        cl = QVBoxLayout(self.card)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.addWidget(self.stack)
        self.stack.addWidget(self._build_full())
        self.stack.addWidget(self._build_compact())
        self.set_compact(compact, emit=False)

    # ------------------------------------------------------------------ montagem
    def _reg(self, w):
        self._scaled.append(w)
        return w

    def _lay(self, lay, margins=(0, 0, 0, 0), spacing=0):
        lay.setContentsMargins(*margins)
        lay.setSpacing(spacing)
        self._margins.append((lay, margins, spacing))
        return lay

    def _label(self, *a, **kw) -> SLabel:
        return self._reg(SLabel(*a, **kw))

    def _header(self, compact: bool):
        h = QHBoxLayout() if not compact else QVBoxLayout()
        self._lay(h, spacing=2)
        if not compact:
            dot = self._reg(StatusDot())
            dot.set_color(T.ACCENT)
            h.addWidget(dot)
            h.addSpacing(8)
            h.addWidget(self._label("TokenController", 10, QFont.DemiBold))
            h.addStretch(1)
        btns = [("refresh", "Atualizar agora", self.refresh_requested.emit),
                ("chart", "Detalhes e gráficos", self.details_requested.emit),
                ("gear", "Configurações", self.settings_requested.emit),
                ("expand" if compact else "compact", "Modo completo" if compact else "Modo compacto",
                 lambda: self.set_compact(not self.compact)),
                ("close", "Esconder (continua na bandeja)", self.hide_requested.emit)]
        if compact:
            btns = [btns[4], btns[3]]
        for kind, tip, cb in btns:
            b = self._reg(IconButton(kind, tip, 22 if compact else 26))
            b.clicked.connect(cb)
            h.addWidget(b)
        if compact:
            h.addStretch(1)
        return h

    def _build_full(self) -> QWidget:
        w = QWidget()
        v = self._lay(QVBoxLayout(w), (16, 12, 12, 14), 10)
        v.addLayout(self._header(False))

        row = self._lay(QHBoxLayout(), (0, 4, 4, 0), 12)
        self.g5 = GaugeColumn("sessão 5h")
        self.gw = GaugeColumn("semana")
        for col in (self.g5, self.gw):
            self._scaled += [col.ring, col.line1, col.line2]
            self._margins.append((col.layout(), (0, 0, 0, 0), 2))
            row.addWidget(col, 1)
        v.addLayout(row)

        self.warning = self._reg(Pill(T.WARN))
        self.warning.hide()
        v.addWidget(self.warning)

        tiles = self._lay(QHBoxLayout(), (0, 2, 4, 0), 8)
        self.code_today, self.code_sub = self._tile(tiles, "CLAUDE CODE · HOJE")
        self.code_5h, self.code_5h_sub = self._tile(tiles, "ÚLTIMAS 5H")
        v.addLayout(tiles)

        foot = self._lay(QHBoxLayout(), (4, 0, 4, 0), 7)
        self.dot = self._reg(StatusDot())
        foot.addWidget(self.dot, 0, Qt.AlignVCenter)
        self.status = self._label("lendo…", 8, QFont.Normal, T.FAINT)
        self.status.setWordWrap(True)
        foot.addWidget(self.status, 1)
        v.addLayout(foot)
        return w

    def _tile(self, parent_lay, title: str):
        t = Tile()
        tl = self._lay(QVBoxLayout(t), (12, 9, 12, 10), 1)
        tl.addWidget(self._label(title, 7, QFont.DemiBold, T.MUTED, caps=True))
        big = self._label("--", 14, QFont.DemiBold)
        tl.addWidget(big)
        sub = self._label("", 8, QFont.Normal, T.MUTED)
        tl.addWidget(sub)
        parent_lay.addWidget(t, 1)
        self._tiles = getattr(self, "_tiles", []) + [t]
        return big, sub

    def _build_compact(self) -> QWidget:
        w = QWidget()
        h = self._lay(QHBoxLayout(w), (12, 8, 6, 8), 8)
        self.c5 = self._reg(RingGauge("5h", 60, 6, compact=True))
        self.cw = self._reg(RingGauge("sem", 60, 6, compact=True))
        h.addWidget(self.c5, 0, Qt.AlignVCenter)
        h.addWidget(self.cw, 0, Qt.AlignVCenter)
        info = self._lay(QVBoxLayout(), (4, 0, 0, 0), 1)
        self.c_reset = self._label("", 9, QFont.DemiBold)
        self.c_sub = self._label("", 8, QFont.Normal, T.MUTED)
        info.addStretch(1)
        info.addWidget(self.c_reset)
        info.addWidget(self.c_sub)
        info.addStretch(1)
        h.addLayout(info, 1)
        h.addLayout(self._header(True))
        return w

    # ------------------------------------------------------------------ escala / tamanho
    def set_scale(self, k: float, emit: bool = False) -> None:
        k = round(max(SCALE_MIN, min(SCALE_MAX, k)), 3)
        self.scale = k
        for w in self._scaled:
            w.set_scale(k)
        for lay, (l, t, r, b), sp in self._margins:
            lay.setContentsMargins(int(l * k), int(t * k), int(r * k), int(b * k))
            lay.setSpacing(int(round(sp * k)))
        for t in getattr(self, "_tiles", []):
            t.radius = 10 * k
        self.card.radius = 16 * k
        self._relayout()
        if emit:
            self.scale_changed.emit(k)
            if self.isVisible() and self.keep_on_screen():
                self.moved.emit(self.x(), self.y())

    # ------------------------------------------------------------------ posição
    def keep_on_screen(self) -> bool:
        """Encaixa o cartão na área útil do monitor mais próximo (fora da barra de tarefas).

        Por cima da barra de tarefas o painel some: ela também é "sempre no topo" e, ao ganhar foco
        (clique, notificação, relógio), passa na frente dele. Devolve True se precisou mover.
        """
        card = self.geometry().adjusted(SHADOW, SHADOW, -SHADOW, -SHADOW)
        screens = QGuiApplication.screens()
        if not screens:
            return False
        c = card.center()

        def dist(s):
            g = s.availableGeometry()
            dx = max(g.left() - c.x(), 0, c.x() - g.right())
            dy = max(g.top() - c.y(), 0, c.y() - g.bottom())
            return dx * dx + dy * dy

        area = min(screens, key=dist).availableGeometry()
        dx = dy = 0
        if card.right() > area.right():
            dx = area.right() - card.right()
        if card.left() + dx < area.left():
            dx = area.left() - card.left()
        if card.bottom() > area.bottom():
            dy = area.bottom() - card.bottom()
        if card.top() + dy < area.top():
            dy = area.top() - card.top()
        if dx or dy:
            _log.info("Painel encaixado na tela: (%d, %d) -> (%d, %d)", self.x(), self.y(),
                      self.x() + dx, self.y() + dy)
            self.move(self.x() + dx, self.y() + dy)
            return True
        return False

    def _relayout(self) -> None:
        page = self.stack.currentWidget()
        lay = page.layout()
        # ativa os layouts de dentro para fora, senão o cálculo usa tamanhos antigos (anéis maiores sobrepondo texto)
        for w in reversed(page.findChildren(QWidget)):
            if w.layout() is not None:
                w.layout().invalidate()
                w.layout().activate()
        lay.invalidate()
        lay.activate()
        width = max(int(BASE_W[self.compact] * self.scale), lay.totalMinimumSize().width())
        height = lay.totalHeightForWidth(width) if lay.hasHeightForWidth() else -1
        height = max(height, lay.totalMinimumSize().height())
        self.stack.setFixedSize(width, height)
        # Sem setFixedSize na janela: com mínimo = máximo, o Windows recusava encolher a janela nativa
        # (ao trocar para o compacto ela ficava com a altura antiga e o cartão boiando no meio).
        # O redimensionamento é feito por este código, então a janela não precisa de trava de tamanho.
        self._target = QSize(width + 2 * SHADOW, height + 2 * SHADOW)
        self.resize(self._target)
        self._enforce_size()
        QTimer.singleShot(0, self._enforce_size)

    def _enforce_size(self) -> None:
        # Ao trocar de modo, o Qt às vezes atualiza só o widget e não a janela nativa do Windows
        # (widget 448x134, janela 489x463: o cartão compacto ficava boiando num retângulo grande).
        if self.size() != self._target:
            self.resize(self._target)
        handle = self.windowHandle()
        if handle is not None and handle.size() != self._target:
            handle.resize(self._target)

    def set_compact(self, compact: bool, emit: bool = True) -> None:
        old = QRect(self.geometry())
        self.compact = compact
        self.stack.setCurrentIndex(1 if compact else 0)
        for i in range(self.stack.count()):
            self.stack.widget(i).setVisible(i == self.stack.currentIndex())
        self.set_scale(self.scale)
        if emit and self.isVisible():
            # painel do lado direito da tela: mantém o canto superior direito parado ao trocar de modo
            scr = self.screen().availableGeometry() if self.screen() else None
            if scr is not None and old.center().x() > scr.center().x():
                self.move(old.right() - self.width() + 1, old.y())
            self.keep_on_screen()
            self.moved.emit(self.x(), self.y())
        if emit:
            self.compact_toggled.emit(compact)

    # ------------------------------------------------------------------ dados
    def render(self, s: Snapshot, warn: float, crit: float) -> None:
        now = time.time()
        now_ms = int(now * 1000)
        p, c = s.plan, s.code
        stale = p.ok and p.source == "local" and p.is_stale(now_ms)

        for col, mini, g, is_week in ((self.g5, self.c5, p.five_hour, False), (self.gw, self.cw, p.weekly, True)):
            if not p.ok:
                col.ring.set_value(None, T.FAINT)
                mini.set_value(None, T.FAINT)
                col.line1.setText("sem dados")
                col.line2.setText("")
                continue
            color = T.level_color(g.value, warn, crit)
            marker = (g.value - g.pace) if (is_week and g.pace is not None) else None
            col.ring.set_value(g.value, color, marker, stale)
            mini.set_value(g.value, color, None, stale)
            if g.already_reset:
                col.line1.setText("renovado")
                col.line2.setText("janela anterior acabou")
                continue
            approx = "" if g.reset_exact else "≈"
            col.line1.setText(f"reseta {approx}{_when(g.reset_at)}")
            rest = g.reset_in_ms(now_ms)
            if is_week and g.pace is not None:
                sign = "acima" if g.pace > 0 else "abaixo"
                col.line2.setText(f"{abs(g.pace):.0f} pts {sign} do ritmo")
            else:
                col.line2.setText(f"em {fmt.duration(rest)}" if rest is not None else "")

        # aviso de "vai estourar antes do reset"
        msg, color = "", T.WARN
        if p.ok:
            age = p.age_seconds(now_ms)
            old_data = age is not None and age > STALE_FORECAST_S
            for name, g in (("sessão", p.five_hour), ("semana", p.weekly)):
                rest = g.reset_in_ms(now_ms)
                eta = g.eta_in_ms(now_ms)           # contado de agora, não da leitura
                if eta is not None and rest is not None and eta < rest and not g.already_reset:
                    if old_data:
                        # sem leitura nova: o número não é confiável, mostra apagado e diz a idade
                        msg, color = f"{name.capitalize()}: 100% em ~{fmt.duration(eta)}? · sem leitura {fmt.age(age)}", T.MUTED
                    else:
                        msg = f"Nesse ritmo a {name} chega a 100% em ~{fmt.duration(eta)}"
                        if g.value >= crit:
                            color = T.CRIT
                    break
        if stale:
            msg, color = f"Valores de {fmt.when(p.updated_at)} - o Claude Desktop não atualizou desde então", T.MUTED
        self.warning.setText(msg)
        self.warning.set_color(color)
        self.warning.setVisible(bool(msg))

        today0 = start_of_today(now)
        if c.entries or not c.error:
            td = c.totals(today0)
            t5 = c.totals(now - 5 * 3600)
            self.code_today.setText(fmt.tokens(td.total))
            self.code_sub.setText(f"{td.messages} respostas")
            self.code_5h.setText(fmt.tokens(t5.total))
            self.code_5h_sub.setText(f"saída {fmt.tokens(t5.output)}")
        else:
            self.code_today.setText("--")
            self.code_sub.setText("não encontrado")
            self.code_5h.setText("--")
            self.code_5h_sub.setText("")

        if p.ok and p.source == "servidor":
            dot, text = (T.WARN if p.api_error else T.OK), f"servidor · atualizado {fmt.age(p.age_seconds(now_ms))}"
        elif p.ok:
            dot, text = T.FAINT, f"local (estimado) · {fmt.age(p.age_seconds(now_ms))}"
        else:
            dot, text = T.CRIT, (p.error[:60] + "…") if len(p.error) > 60 else p.error
        if p.api_error:
            text += "  ⚠"
        self.dot.set_color(dot)
        self.status.setText(text)
        self.status.setToolTip(p.api_error or p.error or "")
        self.dot.setToolTip(p.api_error or "")

        if p.ok and not p.five_hour.already_reset:
            self.c_reset.setText(f"sessão reseta {_when(p.five_hour.reset_at)}")
            rest = p.five_hour.reset_in_ms(now_ms)
            self.c_sub.setText(f"em {fmt.duration(rest)}" if rest is not None else "")
        else:
            self.c_reset.setText("")
            self.c_sub.setText(text if not p.ok else "")
        self._relayout()

    # ------------------------------------------------------------------ pintura
    def paintEvent(self, _e):
        # Alfa 1/255 na margem: invisível, mas faz o Windows entregar os cliques da borda para a janela
        # (pixels 100% transparentes "atravessam" e a borda não daria para agarrar).
        QPainter(self).fillRect(self.rect(), QColor(0, 0, 0, 1))

    # ------------------------------------------------------------------ mouse: mover / redimensionar
    def _edges_at(self, pos: QPoint):
        r = self.rect()
        e = Qt.Edges()
        if pos.x() < GRIP:
            e |= Qt.LeftEdge
        elif pos.x() > r.width() - GRIP:
            e |= Qt.RightEdge
        if pos.y() < GRIP:
            e |= Qt.TopEdge
        elif pos.y() > r.height() - GRIP:
            e |= Qt.BottomEdge
        return e

    @staticmethod
    def _cursor_for(e):
        if e in (Qt.LeftEdge | Qt.TopEdge, Qt.RightEdge | Qt.BottomEdge):
            return Qt.SizeFDiagCursor
        if e in (Qt.RightEdge | Qt.TopEdge, Qt.LeftEdge | Qt.BottomEdge):
            return Qt.SizeBDiagCursor
        if e & (Qt.LeftEdge | Qt.RightEdge):
            return Qt.SizeHorCursor
        if e & (Qt.TopEdge | Qt.BottomEdge):
            return Qt.SizeVerCursor
        return Qt.ArrowCursor

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        gpos = e.globalPosition().toPoint()
        edges = self._edges_at(e.position().toPoint())
        if edges:
            self._resize = (edges, gpos, QRect(self.geometry()), self.scale, self.stack.size())
        else:
            self._drag = gpos - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        gpos = e.globalPosition().toPoint()
        if self._resize is not None:
            self._do_resize(gpos)
        elif self._drag is not None and e.buttons() & Qt.LeftButton:
            self.move(gpos - self._drag)
        else:
            self.setCursor(self._cursor_for(self._edges_at(e.position().toPoint())))

    def _do_resize(self, gpos: QPoint) -> None:
        edges, start, geo, k0, size0 = self._resize
        dx, dy = gpos.x() - start.x(), gpos.y() - start.y()
        w0, h0 = max(1, size0.width()), max(1, size0.height())
        factors = []
        if edges & Qt.LeftEdge:
            factors.append((w0 - dx) / w0)
        if edges & Qt.RightEdge:
            factors.append((w0 + dx) / w0)
        if edges & Qt.TopEdge:
            factors.append((h0 - dy) / h0)
        if edges & Qt.BottomEdge:
            factors.append((h0 + dy) / h0)
        f = max(factors, key=lambda v: abs(v - 1.0))
        new_k = round(max(SCALE_MIN, min(SCALE_MAX, k0 * f)), 2)
        if abs(new_k - self.scale) >= 0.01:
            self.set_scale(new_k)
        # a borda oposta fica parada
        x = geo.right() - self.width() + 1 if edges & Qt.LeftEdge else geo.x()
        y = geo.bottom() - self.height() + 1 if edges & Qt.TopEdge else geo.y()
        self.move(x, y)

    def mouseReleaseEvent(self, e):
        if self._resize is not None:
            self._resize = None
            self.scale_changed.emit(self.scale)
            self.keep_on_screen()
            self.moved.emit(self.x(), self.y())
        elif self._drag is not None:
            self._drag = None
            self.keep_on_screen()           # pode arrastar livremente; ao soltar, encaixa na tela
            self.moved.emit(self.x(), self.y())

    def leaveEvent(self, _e):
        if self._resize is None:
            self.unsetCursor()

    def wheelEvent(self, e):
        if e.modifiers() & Qt.ControlModifier:
            step = 0.05 if e.angleDelta().y() > 0 else -0.05
            self.set_scale(self.scale + step, emit=True)
            e.accept()
        else:
            e.ignore()

    def mouseDoubleClickEvent(self, e):
        if not self._edges_at(e.position().toPoint()):
            self.details_requested.emit()

    def contextMenuEvent(self, e):
        m = QMenu(self)
        m.addAction("Atualizar agora", self.refresh_requested.emit)
        m.addAction("Detalhes e gráficos", self.details_requested.emit)
        m.addAction("Configurações", self.settings_requested.emit)
        m.addAction("Modo completo" if self.compact else "Modo compacto", lambda: self.set_compact(not self.compact))
        size = m.addMenu("Tamanho")
        for name, k in PRESETS:
            a = size.addAction(name, lambda k=k: self.set_scale(k, emit=True))
            a.setCheckable(True)
            a.setChecked(abs(self.scale - k) < 0.01)
        size.addSeparator()
        size.addAction("Dica: arraste as bordas ou use Ctrl + roda do mouse").setEnabled(False)
        m.addSeparator()
        m.addAction("Esconder", self.hide_requested.emit)
        m.addAction("Sair", self.quit_requested.emit)
        m.exec(e.globalPos())


def _when(ms: Optional[int]) -> str:
    """Hoje: '13:00'; outro dia: 'qua 15:00'."""
    if ms is None:
        return "?"
    d = datetime.fromtimestamp(ms / 1000)
    if d.date() == datetime.now().date():
        return d.strftime("%H:%M")
    return fmt.when(ms)
