"""Janela de detalhes: visão geral, histórico do plano e tokens do Claude Code."""

from __future__ import annotations

import time
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QDialog, QFrame, QGridLayout, QHBoxLayout,
                               QHeaderView, QLabel, QPushButton, QScrollArea, QTableWidget, QTableWidgetItem,
                               QTabWidget, QVBoxLayout, QWidget)

from ...core import fmt
from ...core.timeutil import start_of_today
from ...service import Snapshot
from . import theme as T
from .widgets import BarChart, LineChart, ShareBar

RANGES = [("6 h", 6 * 3600), ("24 h", 86400), ("7 dias", 7 * 86400), ("30 dias", 30 * 86400)]


def _lbl(text="", size=9.0, weight=QFont.Normal, color=None, wrap=False) -> QLabel:
    lb = QLabel(text)
    lb.setFont(T.font(size, weight))
    if color is not None:
        lb.setStyleSheet(f"color: {color.name()};")
    lb.setWordWrap(wrap)
    return lb


def _card() -> QFrame:
    f = QFrame()
    f.setObjectName("Card")
    return f


def _chips(options, default, on_change) -> QHBoxLayout:
    h = QHBoxLayout()
    h.setSpacing(4)
    grp = QButtonGroup(h)
    for label, val in options:
        b = QPushButton(label)
        b.setProperty("chip", True)
        b.setCheckable(True)
        b.setChecked(val == default)
        b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(lambda _=False, v=val: on_change(v))
        grp.addButton(b)
        h.addWidget(b)
    h.addStretch(1)
    h._group = grp  # mantém referência
    return h


class Stat(QWidget):
    """Número grande + legenda, para os cartões."""

    def __init__(self, caption: str):
        super().__init__()
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(2)
        self.cap = _lbl(caption.upper(), 7.5, QFont.DemiBold, T.MUTED)
        self.val = _lbl("--", 17, QFont.DemiBold)
        self.sub = _lbl("", 8.5, color=T.MUTED, wrap=True)
        v.addWidget(self.cap)
        v.addWidget(self.val)
        v.addWidget(self.sub)

    def set(self, val: str, sub: str = "", color=None):
        self.val.setText(val)
        self.val.setStyleSheet(f"color: {(color or T.FG).name()};")
        self.sub.setText(sub)


def _table(headers) -> QTableWidget:
    t = QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.verticalHeader().setVisible(False)
    t.setShowGrid(False)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setSelectionMode(QAbstractItemView.NoSelection)
    t.setFocusPolicy(Qt.NoFocus)
    hh = t.horizontalHeader()
    hh.setSectionResizeMode(0, QHeaderView.Stretch)
    for i in range(1, len(headers)):
        hh.setSectionResizeMode(i, QHeaderView.ResizeToContents)
        t.horizontalHeaderItem(i).setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
    hh.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    hh.setHighlightSections(False)
    t.verticalHeader().setDefaultSectionSize(30)
    t.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    t.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)   # a aba inteira já rola; a tabela mostra todas as linhas
    return t


def _fit_table(t: QTableWidget) -> None:
    h = t.horizontalHeader().height() + t.verticalHeader().length() + 2 * t.frameWidth() + 4
    t.setFixedHeight(max(h, 80))


class DetailsWindow(QDialog):
    def __init__(self, app):
        super().__init__(None)
        self.app = app
        self.snapshot: Optional[Snapshot] = None
        self.span = 86400
        self.days = 14
        self.setWindowTitle("Tokanner - detalhes")
        self.setObjectName("Page")
        self.resize(860, 640)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(10)
        title = QHBoxLayout()
        title.addWidget(_lbl("Seu uso do Claude", 16, QFont.DemiBold))
        title.addStretch(1)
        self.source_lbl = _lbl("", 8.5, color=T.MUTED)
        title.addWidget(self.source_lbl)
        root.addLayout(title)

        tabs = QTabWidget()
        root.addWidget(tabs, 1)
        tabs.addTab(self._tab_overview(), "Visão geral")
        tabs.addTab(self._tab_history(), "Histórico do plano")
        tabs.addTab(self._tab_code(), "Claude Code")
        tabs.addTab(self._tab_about(), "Fontes de dados")

    # ------------------------------------------------------------------ abas
    def _scroll(self, inner: QWidget) -> QScrollArea:
        sa = QScrollArea()
        sa.setWidgetResizable(True)
        sa.setFrameShape(QFrame.NoFrame)
        inner.setObjectName("Page")
        sa.setWidget(inner)
        return sa

    def _tab_overview(self) -> QWidget:
        w = QWidget()
        g = QGridLayout(w)
        g.setContentsMargins(0, 12, 0, 0)
        g.setSpacing(12)
        self.ov = {}
        for i, (key, cap) in enumerate((("fh", "Sessão (5h)"), ("sd", "Semana"),
                                        ("code_today", "Claude Code hoje"), ("code_7d", "Claude Code 7 dias"))):
            c = _card()
            lay = QVBoxLayout(c)
            lay.setContentsMargins(16, 14, 16, 14)
            st = Stat(cap)
            lay.addWidget(st)
            self.ov[key] = st
            g.addWidget(c, 0, i)

        prod = _card()
        pl = QVBoxLayout(prod)
        pl.setContentsMargins(16, 14, 16, 14)
        pl.addWidget(_lbl("USO DA SEMANA POR PRODUTO", 7.5, QFont.DemiBold, T.MUTED))
        self.prod_box = QVBoxLayout()
        self.prod_box.setSpacing(0)
        pl.addLayout(self.prod_box)
        pl.addStretch(1)
        g.addWidget(prod, 1, 0, 1, 2)

        lim = _card()
        ll = QVBoxLayout(lim)
        ll.setContentsMargins(16, 14, 16, 14)
        ll.addWidget(_lbl("OUTROS LIMITES", 7.5, QFont.DemiBold, T.MUTED))
        self.lim_box = QVBoxLayout()
        self.lim_box.setSpacing(0)
        ll.addLayout(self.lim_box)
        ll.addStretch(1)
        g.addWidget(lim, 1, 2, 1, 2)
        g.setRowStretch(2, 1)
        return self._scroll(w)

    def _tab_history(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 12, 0, 0)
        v.addLayout(_chips(RANGES, self.span, self._set_span))
        c = _card()
        cl = QVBoxLayout(c)
        cl.setContentsMargins(10, 10, 10, 10)
        self.chart = LineChart()
        cl.addWidget(self.chart)
        v.addWidget(c, 1)
        self.hist_info = _lbl("", 9, color=T.MUTED, wrap=True)
        v.addWidget(self.hist_info)
        return w

    def _tab_code(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 12, 0, 0)
        v.setSpacing(12)
        stats = QHBoxLayout()
        stats.setSpacing(12)
        self.cs = {}
        for key, cap in (("5h", "Últimas 5h"), ("today", "Hoje"), ("7d", "7 dias"), ("30d", "30 dias")):
            c = _card()
            lay = QVBoxLayout(c)
            lay.setContentsMargins(14, 12, 14, 12)
            st = Stat(cap)
            lay.addWidget(st)
            self.cs[key] = st
            stats.addWidget(c)
        v.addLayout(stats)
        c = _card()
        cl = QVBoxLayout(c)
        cl.setContentsMargins(12, 10, 12, 10)
        cl.addLayout(_chips([("7 dias", 7), ("14 dias", 14), ("30 dias", 30)], self.days, self._set_days))
        self.bars = BarChart()
        cl.addWidget(self.bars)
        v.addWidget(c)
        tables = QVBoxLayout()       # uma embaixo da outra: 7 colunas não cabem lado a lado
        tables.setSpacing(12)
        heads = ["", "Total", "Entrada", "Saída", "Cache +", "Cache lido", "Resp."]
        self.t_model = _table(["Modelo (7 dias)"] + heads[1:])
        self.t_proj = _table(["Projeto (7 dias)"] + heads[1:])
        for t in (self.t_model, self.t_proj):
            c = _card()
            cl = QVBoxLayout(c)
            cl.setContentsMargins(10, 8, 10, 8)
            cl.addWidget(t)
            tables.addWidget(c)
        v.addLayout(tables)
        v.addStretch(1)
        return self._scroll(w)

    def _tab_about(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(4, 16, 4, 0)
        self.about = _lbl("", 9.5, wrap=True)
        self.about.setTextFormat(Qt.RichText)
        self.about.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        v.addWidget(self.about)
        v.addStretch(1)
        return self._scroll(w)

    def _set_span(self, v):
        self.span = v
        self._draw_history()

    def _set_days(self, v):
        self.days = v
        self._draw_code()

    # ------------------------------------------------------------------ dados
    def update_data(self, snap: Snapshot) -> None:
        self.snapshot = snap
        self._draw_overview()
        self._draw_history()
        self._draw_code()
        self._draw_about()

    def _clear(self, box):
        while box.count():
            it = box.takeAt(0)
            if it.widget():
                it.widget().deleteLater()

    def _draw_overview(self):
        s, cfg = self.snapshot, self.app.cfg
        p, c = s.plan, s.code
        now = time.time()
        now_ms = int(now * 1000)
        self.source_lbl.setText(("● servidor da Anthropic (exato)" if p.source == "servidor" else
                                 "● arquivo do Claude Desktop (estimado)") + (f"   ⚠ {p.api_error}" if p.api_error else ""))
        for key, g in (("fh", p.five_hour), ("sd", p.weekly)):
            if not p.ok:
                self.ov[key].set("--", p.error)
                continue
            col = T.level_color(g.value, cfg.warn_percent, cfg.crit_percent)
            if g.already_reset:
                sub = "janela renovada"
            else:
                sub = f"reseta {fmt.when(g.reset_at)} (em {fmt.duration(g.reset_in_ms(now_ms))})"
                now_txt = fmt.window_now(g.elapsed_ms(now_ms), g.window_ms)
                if now_txt:
                    sub += f" · {now_txt}"
                if g.burn_per_hour > 0:
                    sub += f"\nconsumo {g.burn_per_hour:.1f}%/h"
                if g.pace is not None:
                    sub += f" · ritmo {fmt.signed_pct(g.pace)}"
            self.ov[key].set(f"{g.value:.0f}%", sub, col)
        td, t7 = c.totals(start_of_today(now)), c.totals(now - 7 * 86400)
        self.ov["code_today"].set(fmt.tokens(td.total), f"{td.messages} respostas · saída {fmt.tokens(td.output)}")
        self.ov["code_7d"].set(fmt.tokens(t7.total), f"{t7.messages} respostas · saída {fmt.tokens(t7.output)}")

        self._clear(self.prod_box)
        if p.products:
            for x in p.products:
                b = ShareBar(x.label)
                b.set_value(x.percent, T.BLUE)
                self.prod_box.addWidget(b)
        else:
            self.prod_box.addWidget(_lbl("disponível no modo servidor", 9, color=T.FAINT))
        self._clear(self.lim_box)
        for name, pct, reset in p.extra_rows:
            b = ShareBar(name)
            b.set_value(pct, T.level_color(pct, cfg.warn_percent, cfg.crit_percent),
                        f"{pct:.0f}%" + (f" · {fmt.when(reset)}" if reset else ""))
            self.lim_box.addWidget(b)
        for c in p.credits:             # uso coberto por créditos (não conta para 5h/semana)
            b = ShareBar(c.label)
            b.setToolTip("Coberto por créditos: não conta para os limites de 5h e da semana.")
            b.set_value(c.percent or 0.0, T.BLUE, fmt.money(c.used, c.currency)
                        + (f" / {fmt.money(c.limit, c.currency)}" if c.limit else " usados"))
            self.lim_box.addWidget(b)
        if not p.extra_rows and not p.credits:
            self.lim_box.addWidget(_lbl("nenhum outro limite informado", 9, color=T.FAINT))

    def _draw_history(self):
        if self.snapshot is None:
            return
        now = time.time()
        cfg = self.app.cfg
        hist = self.app.svc.history(int((now - self.span) * 1000))
        fh = [(x.t / 1000, x.fh) for x in hist]
        sd = [(x.t / 1000, x.sd) for x in hist]
        self.chart.set_data([("Sessão 5h", T.ACCENT, fh), ("Semana", T.BLUE, sd)],
                            now - self.span, now, cfg.warn_percent, cfg.crit_percent)
        src = "leituras do servidor salvas por este programa" if self.snapshot.plan.source == "servidor" \
            else "amostras do Claude Desktop"
        self.hist_info.setText(f"{len(hist)} pontos no período ({src}). Passe o mouse no gráfico para ver os valores.")

    def _draw_code(self):
        if self.snapshot is None:
            return
        c = self.snapshot.code
        now = time.time()
        for key, since in (("5h", now - 5 * 3600), ("today", start_of_today(now)),
                           ("7d", now - 7 * 86400), ("30d", now - 30 * 86400)):
            t = c.totals(since)
            self.cs[key].set(fmt.tokens(t.total), f"saída {fmt.tokens(t.output)} · {t.messages} resp.")
        self.bars.set_data([(d, t.fresh, t.cache_read) for d, t in c.by_day(self.days, now)])
        for table, rows in ((self.t_model, c.by_model(now - 7 * 86400)), (self.t_proj, c.by_project(now - 7 * 86400))):
            table.setRowCount(len(rows))
            for r, (name, t) in enumerate(rows):
                vals = [name, fmt.tokens(t.total), fmt.tokens(t.input), fmt.tokens(t.output),
                        fmt.tokens(t.cache_write), fmt.tokens(t.cache_read), str(t.messages)]
                for col, v in enumerate(vals):
                    it = QTableWidgetItem(v)
                    it.setTextAlignment((Qt.AlignLeft if col == 0 else Qt.AlignRight) | Qt.AlignVCenter)
                    if col == 1:
                        f = it.font()
                        f.setBold(True)
                        it.setFont(f)
                    table.setItem(r, col, it)
            _fit_table(table)

    def _draw_about(self):
        p, c = self.snapshot.plan, self.snapshot.code
        mut = T.MUTED.name()
        self.about.setText(f"""
<h3>Limites do plano (sessão e semana)</h3>
<p><b>Fonte atual:</b> {'servidor da Anthropic - exato' if p.source == 'servidor' else 'arquivo do Claude Desktop - estimado'}<br>
<span style="color:{mut}">{p.path}</span></p>
<p style="color:{mut}">No modo servidor o programa consulta <code>api.anthropic.com/api/oauth/usage</code> a cada ~2 min usando
o login que o Claude Code já tem nesta máquina (o token é só lido). É a única conexão de rede do programa.
O endpoint não é documentado; se falhar, o painel usa o arquivo do Claude Desktop e mostra ⚠.</p>
<h3>Tokens do Claude Code</h3>
<p><b>Pastas:</b> {', '.join(c.roots) or '(nenhuma)'}<br>
<span style="color:{mut}">{c.files} arquivos de sessão · {len(c.entries)} respostas carregadas.
Só horário, modelo, projeto e contadores são lidos - nunca o texto das conversas.
Cobre apenas o Claude Code desta máquina.</span></p>
<p style="color:{mut}"><b>Cache lido</b> costuma ser enorme e barato. <b>Entrada + saída + cache escrito</b> é o que mais pesa.</p>
""")
