"""Painel principal: cartão flutuante, sem bordas, com sombra e cantos arredondados.

O painel é redimensionável: arrastar qualquer borda/canto (ou Ctrl + roda do mouse) muda a *escala*
de tudo junto - anéis, fontes, ícones e espaçamentos - para nada ficar desproporcional ou cortado.
A largura nunca fica menor que o necessário para o texto caber.
"""

from __future__ import annotations

import time
from datetime import datetime
from typing import List, Optional

from PySide6.QtCore import QEvent, QPoint, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QFont, QGuiApplication, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QLayout, QMenu,
                               QStackedWidget, QVBoxLayout, QWidget)

from ...core import fmt, log
from ...core.timeutil import start_of_today
from ...service import AIS, Snapshot
from . import theme as T
from .widgets import IconButton, MiniBar, RingGauge

AI_COLOR = {"claude": T.ACCENT, "codex": T.CODEX, "antigravity": T.ANTIGRAVITY}

SHADOW = 14                 # margem transparente em volta do cartão (sombra + área de agarrar a borda)
GRIP = SHADOW + 4           # distância da borda da janela que conta como "borda" para redimensionar
BASE_W = {False: 330, True: 300}   # largura do cartão na escala 1.0 (completo / compacto)
_log = log.get(__name__)
SCALE_MIN, SCALE_MAX = 0.75, 2.0
STALE_FORECAST_S = 10 * 60   # leitura mais velha que isso: previsão de 100% aparece apagada, com a idade
MAX_CREDITS = 3             # linhas de crédito (US$) mostradas no painel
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


class NameLabel(SLabel):
    """Nome da IA na frente da linha (modo compacto): largura fixa para os anéis ficarem alinhados."""

    def __init__(self, text: str, color: QColor):
        super().__init__(text, 8.5, QFont.DemiBold, color)

    def set_scale(self, k: float) -> None:
        super().set_scale(k)
        self.setFixedWidth(int(round(52 * k)))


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
        self.line3 = SLabel("", 7.5, QFont.Normal, T.FAINT, Qt.AlignHCenter)   # "agora: 1h 06min de 5h"
        lay.addWidget(self.line1)
        lay.addWidget(self.line2)
        lay.addWidget(self.line3)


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
    ais_changed = Signal(list)        # o usuário escolheu outras IAs para exibir

    def __init__(self, compact: bool = False, scale: float = 1.0, ais: Optional[List[str]] = None):
        super().__init__(None, Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowTitle("Tokanner")
        self.setMouseTracking(True)
        self.compact = compact
        self.scale = max(SCALE_MIN, min(SCALE_MAX, scale))
        self._drag: Optional[QPoint] = None
        self._resize = None            # (bordas, pos. inicial do mouse, geometria inicial, escala inicial)
        self._scaled: List[QWidget] = []
        self._margins = []             # (layout, margens base, espaçamento base)
        self.visibility_reason: Optional[str] = None   # quem pediu o próximo show/hide (vai para o log)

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
        self.ais = [AIS[0][0]]
        self.set_compact(compact, emit=False)
        self.set_ais(ais or self.ais)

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
            h.addWidget(self._label("Tokanner", 10, QFont.DemiBold))
            h.addStretch(1)
        btns = [("refresh", "Atualizar agora", self.refresh_requested.emit),
                ("chart", "Detalhes e gráficos", self.details_requested.emit),
                ("gear", "Configurações", self.settings_requested.emit),
                ("expand" if compact else "compact", "Modo completo" if compact else "Modo compacto",
                 lambda: self.set_compact(not self.compact)),
                ("close", "Esconder (continua na bandeja)", self.hide_requested.emit)]
        swap = ("swap", "Trocar a IA exibida", self._ai_menu)
        btns = [btns[4], btns[3], swap] if compact else [swap] + btns
        for kind, tip, cb in btns:
            b = self._reg(IconButton(kind, tip, 22 if compact else 26))
            b.clicked.connect(cb)
            h.addWidget(b)
            if kind == "swap":
                self._swap_btns = getattr(self, "_swap_btns", []) + [b]
        if compact:
            h.addStretch(1)
        return h

    def _build_full(self) -> QWidget:
        w = QWidget()
        outer = self._lay(QVBoxLayout(w), (16, 12, 12, 14), 10)
        outer.addLayout(self._header(False))
        # parte do Claude numa caixa própria: some inteira para quem não usa o Claude
        self.claude_box = QWidget()
        v = self._lay(QVBoxLayout(self.claude_box), (0, 0, 0, 0), 10)
        outer.addWidget(self.claude_box)
        # título "CLAUDE": só aparece quando há mais de uma IA no painel
        self.claude_title = QWidget()
        th = self._lay(QHBoxLayout(self.claude_title), (4, 0, 0, 0), 6)
        cdot = self._reg(StatusDot())
        cdot.set_color(T.ACCENT)
        th.addWidget(cdot, 0, Qt.AlignVCenter)
        th.addWidget(self._label("CLAUDE", 7, QFont.DemiBold, T.MUTED, caps=True))
        th.addStretch(1)
        v.addWidget(self.claude_title)

        row = self._lay(QHBoxLayout(), (0, 4, 4, 0), 12)
        self.g5 = GaugeColumn("sessão 5h")
        self.gw = GaugeColumn("semana")
        for col in (self.g5, self.gw):
            self._scaled += [col.ring, col.line1, col.line2, col.line3]
            self._margins.append((col.layout(), (0, 0, 0, 0), 2))
            row.addWidget(col, 1)
        v.addLayout(row)

        self.warning = self._reg(Pill(T.WARN))
        self.warning.hide()
        v.addWidget(self.warning)

        v.addWidget(self._build_credits())

        tiles = self._lay(QHBoxLayout(), (0, 2, 4, 0), 8)
        self.code_today, self.code_sub = self._tile(tiles, "CLAUDE CODE · HOJE")
        self.code_5h, self.code_5h_sub = self._tile(tiles, "ÚLTIMAS 5H")
        v.addLayout(tiles)

        self.ai_tiles = {}
        self.codex_box = self._build_ai_tile("codex", "CODEX · CHATGPT", T.CODEX)
        outer.addWidget(self.codex_box)
        self.antigravity_box = self._build_ai_tile("antigravity", "ANTIGRAVITY · GEMINI", T.ANTIGRAVITY)
        outer.addWidget(self.antigravity_box)

        foot = self._lay(QHBoxLayout(), (4, 0, 4, 0), 7)
        self.dot = self._reg(StatusDot())
        foot.addWidget(self.dot, 0, Qt.AlignVCenter)
        self.status = self._label("lendo…", 8, QFont.Normal, T.FAINT)
        self.status.setWordWrap(True)
        foot.addWidget(self.status, 1)
        outer.addLayout(foot)
        return w

    def _build_credits(self) -> QWidget:
        """'Uso coberto por créditos': some quando o servidor não informa nenhum crédito."""
        self.credit_tile = t = Tile()
        t.setToolTip("Uso pago por créditos (ex.: promocionais).\n"
                     "Não conta para o limite da sessão de 5h nem para o da semana.")
        tl = self._lay(QVBoxLayout(t), (12, 9, 12, 10), 4)
        tl.addWidget(self._label("USO COBERTO POR CRÉDITOS", 7, QFont.DemiBold, T.MUTED, caps=True))
        self.credit_rows = []
        for _ in range(MAX_CREDITS):
            box = QWidget()
            bl = self._lay(QVBoxLayout(box), (0, 2, 0, 0), 3)
            top = self._lay(QHBoxLayout(), (0, 0, 0, 0), 8)
            name = self._label("", 9, QFont.DemiBold)
            value = self._label("", 8.5, QFont.Normal, T.MUTED)
            top.addWidget(name, 1)
            top.addWidget(value, 0)
            bl.addLayout(top)
            bar = MiniBar(5)
            bl.addWidget(bar)
            sub = self._label("", 7.5, QFont.Normal, T.FAINT)
            bl.addWidget(sub)
            tl.addWidget(box)
            self.credit_rows.append({"w": box, "name": name, "value": value, "bar": bar, "sub": sub})
        self._tiles = getattr(self, "_tiles", []) + [t]
        t.hide()
        return t

    def _render_credits(self, credits, warn: float, crit: float) -> None:
        self.credit_tile.setVisible(bool(credits))
        for i, row in enumerate(self.credit_rows):
            c = credits[i] if i < len(credits) else None
            row["w"].setVisible(c is not None)
            if c is None:
                continue
            row["name"].setText(c.label)
            used = fmt.money(c.used, c.currency)
            row["value"].setText(f"{used} / {fmt.money(c.limit, c.currency)} usados" if c.limit else f"{used} usados")
            pct = c.percent
            row["bar"].setVisible(pct is not None)
            row["bar"].set_value(pct, T.BLUE if pct is None or pct < warn else T.level_color(pct, warn, crit))
            row["sub"].setText(f"reseta {_when(c.reset_ms)}" if c.reset_ms else "")
            row["sub"].setVisible(bool(c.reset_ms))

    def _build_ai_tile(self, key: str, title: str, color: QColor) -> QWidget:
        """Seção de limites + tokens de hoje para uma IA secundária (Codex ou Antigravity)."""
        t = Tile()
        tl = self._lay(QVBoxLayout(t), (12, 9, 12, 10), 6)
        head = self._lay(QHBoxLayout(), (0, 0, 0, 0), 6)
        dot = self._reg(StatusDot())
        dot.set_color(color)
        head.addWidget(dot, 0, Qt.AlignVCenter)
        head.addWidget(self._label(title, 7, QFont.DemiBold, T.MUTED, caps=True))
        head.addStretch(1)
        plan_lbl = self._label("", 7, QFont.DemiBold, color, caps=True)
        head.addWidget(plan_lbl)
        tl.addLayout(head)

        row = self._lay(QHBoxLayout(), (0, 0, 0, 0), 10)
        cols = []
        for _ in range(2):
            col = QWidget()
            h = self._lay(QHBoxLayout(col), (0, 0, 0, 0), 8)
            ring = self._reg(RingGauge("", 58, 6, compact=True))
            h.addWidget(ring, 0, Qt.AlignVCenter)
            txt = self._lay(QVBoxLayout(), (0, 0, 0, 0), 0)
            l1 = self._label("", 8.5, QFont.DemiBold)
            l2 = self._label("", 7.5, QFont.Normal, T.MUTED)
            txt.addStretch(1)
            txt.addWidget(l1)
            txt.addWidget(l2)
            txt.addStretch(1)
            h.addLayout(txt, 1)
            row.addWidget(col, 1)
            cols.append((col, ring, l1, l2))
        tl.addLayout(row)
        tokens_lbl = self._label("", 8, QFont.Normal, T.MUTED)
        tokens_lbl.setWordWrap(True)
        tl.addWidget(tokens_lbl)
        self._tiles = getattr(self, "_tiles", []) + [t]
        self.ai_tiles[key] = {"plan": plan_lbl, "cols": cols, "tokens": tokens_lbl}
        return t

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
        """Uma linha por IA: [nome] anel anel  reset. Com uma IA só, o nome não aparece."""
        w = QWidget()
        h = self._lay(QHBoxLayout(w), (12, 8, 6, 8), 8)
        rows = self._lay(QVBoxLayout(), (0, 0, 0, 0), 4)
        self.crow = {}
        for key, name in AIS:
            roww = QWidget()
            rh = self._lay(QHBoxLayout(roww), (0, 0, 0, 0), 8)
            name_lb = self._reg(NameLabel(name, AI_COLOR[key]))
            rh.addWidget(name_lb, 0, Qt.AlignVCenter)
            rings = (self._reg(RingGauge("5h", 60, 6, compact=True)),
                     self._reg(RingGauge("sem", 60, 6, compact=True)))
            for r in rings:
                rh.addWidget(r, 0, Qt.AlignVCenter)
            info = self._lay(QVBoxLayout(), (4, 0, 0, 0), 1)
            l1 = self._label("", 9, QFont.DemiBold)
            l2 = self._label("", 8, QFont.Normal, T.MUTED)
            info.addStretch(1)
            info.addWidget(l1)
            info.addWidget(l2)
            info.addStretch(1)
            rh.addLayout(info, 1)
            rows.addWidget(roww)
            self.crow[key] = {"w": roww, "name": name_lb, "rings": rings, "l1": l1, "l2": l2}
        h.addLayout(rows, 1)
        h.addLayout(self._header(True))
        return w

    # ------------------------------------------------------------------ escolha das IAs
    def set_ais(self, ais: List[str]) -> None:
        """Quais IAs aparecem (na ordem de AIS). Chamado pelo app; o render usa self.ais."""
        self.ais = [k for k, _ in AIS if k in ais] or [AIS[0][0]]
        multi = len(self.ais) > 1
        for key, row in self.crow.items():
            row["w"].setVisible(key in self.ais)
            row["name"].setVisible(multi)
        self.claude_box.setVisible("claude" in self.ais)
        self.claude_title.setVisible(multi)
        self.codex_box.setVisible("codex" in self.ais)
        self.antigravity_box.setVisible("antigravity" in self.ais)
        self._relayout()

    def _ai_menu(self) -> None:
        """Clicar numa IA mostra só ela; em "Mostrar juntas" dá para marcar várias."""
        m = QMenu(self)
        for key, name in AIS:
            a = m.addAction(name, lambda k=key: self.ais_changed.emit([k]))
            a.setCheckable(True)
            a.setChecked(self.ais == [key])
        m.addSeparator()
        sub = m.addMenu("Mostrar juntas")
        for key, name in AIS:
            a = sub.addAction(name)
            a.setCheckable(True)
            a.setChecked(key in self.ais)
            a.toggled.connect(lambda on, k=key: self._toggle_ai(k, on))
        btn = next((b for b in getattr(self, "_swap_btns", []) if b.isVisible()), None)
        pos = btn.mapToGlobal(btn.rect().bottomLeft()) if btn is not None else QCursor.pos()
        m.exec(pos)

    def _toggle_ai(self, key: str, on: bool) -> None:
        ais = [k for k in self.ais if k != key] + ([key] if on else [])
        if ais:                           # pelo menos uma IA fica visível
            self.ais_changed.emit(ais)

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
        if "claude" in self.ais:
            self._render_claude(s, warn, crit, now)
        if "codex" in self.ais:
            self._render_ai_tile(
                "codex", s.codex, "codex", "sem uso recente do Codex", "Codex não encontrado",
                "Os limites vêm da última resposta do Codex nesta máquina; "
                "só mudam quando o Codex é usado. O ChatGPT do site/app não entra aqui.",
                warn, crit, now,
            )
        if "antigravity" in self.ais:
            self._render_ai_tile(
                "antigravity", s.antigravity, "agy", "sem leitura do Antigravity", "Antigravity não encontrado",
                "Os limites vêm do comando `agy usage` e os tokens vêm dos bancos locais do Antigravity.",
                warn, crit, now,
            )
        if self.ais[0] == "codex":
            self._secondary_footer(s.codex, "Codex · arquivos locais", T.CODEX, now)
        elif self.ais[0] == "antigravity":
            self._secondary_footer(s.antigravity, "Antigravity · agy usage", T.ANTIGRAVITY, now)
        self._relayout()

    def _render_claude(self, s: Snapshot, warn: float, crit: float, now: float) -> None:
        now_ms = int(now * 1000)
        p, c = s.plan, s.code
        stale = p.ok and p.source == "local" and p.is_stale(now_ms)
        minis = self.crow["claude"]["rings"]

        for col, mini, g, is_week in ((self.g5, minis[0], p.five_hour, False), (self.gw, minis[1], p.weekly, True)):
            col.line3.setText("")
            if not p.ok:
                col.ring.set_value(None, T.FAINT)
                mini.set_value(None, T.FAINT)
                col.line1.setText("sem dados")
                col.line2.setText("")
                continue
            color = T.level_color(g.value, warn, crit)
            # marca branca no anel = "agora" dentro da janela (à frente dela = gastando mais rápido que o tempo)
            marker = g.elapsed_pct(now_ms)
            col.ring.set_value(g.value, color, marker, stale)
            mini.set_value(g.value, color, marker, stale)
            now_txt = fmt.window_now(g.elapsed_ms(now_ms), g.window_ms)
            col.line3.setText(("≈ " if now_txt and not g.reset_exact else "") + now_txt)
            col.ring.setToolTip("Marca branca: onde \"agora\" está na janela" + (f" ({now_txt[7:]})" if now_txt else ""))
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
        self._render_credits(p.credits if p.ok else [], warn, crit)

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

        row = self.crow["claude"]
        if p.ok and not p.five_hour.already_reset:
            row["l1"].setText(f"sessão reseta {_when(p.five_hour.reset_at)}")
            rest = p.five_hour.reset_in_ms(now_ms)
            row["l2"].setText(f"em {fmt.duration(rest)}" if rest is not None else "")
        else:
            row["l1"].setText("")
            row["l2"].setText(text if not p.ok else "")

    def _render_ai_tile(self, key: str, usage, empty_cap: str, empty_msg: str, missing_msg: str,
                        tooltip: str, warn: float, crit: float, now: float) -> None:
        tile = self.ai_tiles[key]
        wins = usage.limits.windows[:2] if usage is not None and usage.limits else []
        row = self.crow[key]
        for i, (col, ring, l1, l2) in enumerate(tile["cols"]):
            mini = row["rings"][i]
            if i > 0 and i >= len(wins):
                col.setVisible(False)
                mini.setVisible(False)
                continue
            col.setVisible(True)
            mini.setVisible(True)
            if i >= len(wins):
                ring.set_value(None, T.FAINT)
                mini.set_value(None, T.FAINT)
                mini.caption = empty_cap
                l1.setText("limites")
                l2.setText(empty_msg if usage is not None else missing_msg)
                continue
            w = wins[i]
            color = T.level_color(w.percent, warn, crit)
            ring.set_value(w.percent, color)
            mini.set_value(w.percent, color)
            mini.caption = _short_window(w.label)
            l1.setText("Sessão 5h" if w.label == "5h" else w.label.capitalize())
            if w.already_reset:
                l2.setText("renovado")
            else:
                rest = w.reset_in_s(now)
                l2.setText(f"reseta {_when(int(w.resets_at * 1000))}" + (
                    f" · {fmt.duration(int(rest * 1000))}" if rest is not None and rest < 86400 else "")
                    if w.resets_at is not None else "")
        lim = usage.limits if usage is not None else None
        td = usage.totals(start_of_today(now)) if usage is not None else None
        tile["plan"].setText(f"plano {lim.plan}" if lim and lim.plan else "")
        parts = [f"hoje {fmt.tokens(td.total)} tokens · {td.messages} respostas"] if td else []
        if lim and lim.read_at:
            parts.append(f"limites lidos {fmt.age(lim.age_s(now))}")
        tile["tokens"].setText(" · ".join(parts))
        tile["tokens"].setToolTip(tooltip)
        first = wins[0] if wins else None
        tokens_today = f"hoje {fmt.tokens(td.total)} tokens" if td else ""
        if first is not None and first.resets_at is not None:
            what = "sessão" if first.label == "5h" else first.label
            row["l1"].setText(f"{what} reseta {_when(int(first.resets_at * 1000))}")
            rest = first.reset_in_s(now)
            row["l2"].setText(f"em {fmt.duration(int(rest * 1000))}" if rest is not None else tokens_today)
        else:
            row["l1"].setText("renovado" if first is not None else ("sem leitura" if usage is not None else "não encontrado"))
            row["l2"].setText(tokens_today)

    def _secondary_footer(self, usage, label: str, color: QColor, now: float) -> None:
        lim = usage.limits if usage is not None else None
        self.dot.set_color(color)
        self.status.setText(label + (f" · {fmt.age(lim.age_s(now))}" if lim and lim.read_at else ""))
        self.status.setToolTip("")
        self.dot.setToolTip("")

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

    # Log de visibilidade: explica depois por que o painel "sumiu" (escondido, minimizado, fora da tela...).
    def _log_visibility(self, what: str, spontaneous: bool):
        reason = self.visibility_reason
        self.visibility_reason = None
        if reason == "silencioso":        # setWindowFlags esconde e mostra a janela por dentro
            return
        if reason is None:
            reason = "pelo Windows" if spontaneous else "sem pedido explícito"
        g = self.geometry()
        _log.info("Painel %s (%s) em (%d, %d) %dx%d", what, reason, g.x(), g.y(), g.width(), g.height())

    def showEvent(self, e):
        super().showEvent(e)
        self._log_visibility("mostrado", e.spontaneous())

    def hideEvent(self, e):
        super().hideEvent(e)
        self._log_visibility("escondido", e.spontaneous())

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QEvent.WindowStateChange:
            if self.windowState() & Qt.WindowMinimized:
                _log.info("Painel minimizado (pelo Windows, ex.: Win+D / 'Mostrar área de trabalho')")
            elif e.oldState() & Qt.WindowMinimized:
                _log.info("Painel restaurado depois de minimizado")

    def mouseDoubleClickEvent(self, e):
        if not self._edges_at(e.position().toPoint()):
            self.details_requested.emit()

    def contextMenuEvent(self, e):
        m = QMenu(self)
        m.addAction("Atualizar agora", self.refresh_requested.emit)
        m.addAction("Detalhes e gráficos", self.details_requested.emit)
        m.addAction("Configurações", self.settings_requested.emit)
        m.addAction("Modo completo" if self.compact else "Modo compacto", lambda: self.set_compact(not self.compact))
        ais = m.addMenu("IA exibida")
        for key, name in AIS:
            a = ais.addAction(name, lambda k=key: self.ais_changed.emit([k]))
            a.setCheckable(True)
            a.setChecked(self.ais == [key])
        ais.addSeparator()
        both = ais.addAction("Todas juntas", lambda: self.ais_changed.emit([k for k, _ in AIS]))
        both.setCheckable(True)
        both.setChecked(len(self.ais) == len(AIS))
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


def _short_window(label: str) -> str:
    """'semana' -> 'sem', '30 dias' -> '30d' (legenda curta dentro do anel)."""
    if label == "semana":
        return "sem"
    if label.endswith(" dias") or label.endswith(" dia"):
        return label.split()[0] + "d"
    return label


def _when(ms: Optional[int]) -> str:
    """Hoje: '13:00'; outro dia: 'qua 15:00'."""
    if ms is None:
        return "?"
    d = datetime.fromtimestamp(ms / 1000)
    if d.date() == datetime.now().date():
        return d.strftime("%H:%M")
    return fmt.when(ms)
