"""Janela de detalhes: gráfico do histórico do plano + tokens do Claude Code."""

from __future__ import annotations

import time
import tkinter as tk
from datetime import datetime
from tkinter import ttk
from typing import List, Optional, Tuple

from ...core import fmt
from ...core.timeutil import start_of_today
from ...service import Snapshot
from . import theme

RANGES = [("6 h", 6 * 3600), ("24 h", 86400), ("7 dias", 7 * 86400), ("30 dias", 30 * 86400)]


def _style(root: tk.Misc) -> None:
    st = ttk.Style(root)
    try:
        st.theme_use("clam")
    except tk.TclError:
        pass
    st.configure(".", background=theme.BG, foreground=theme.FG, fieldbackground=theme.PANEL)
    st.configure("TNotebook", background=theme.BG, borderwidth=0)
    st.configure("TNotebook.Tab", background=theme.PANEL, foreground=theme.MUTED, padding=(12, 4))
    st.map("TNotebook.Tab", background=[("selected", theme.BG)], foreground=[("selected", theme.FG)])
    st.configure("Treeview", background=theme.PANEL, foreground=theme.FG, fieldbackground=theme.PANEL,
                 rowheight=22, borderwidth=0)
    st.configure("Treeview.Heading", background=theme.BG, foreground=theme.MUTED)
    st.configure("TRadiobutton", background=theme.BG, foreground=theme.FG)


class LineChart(tk.Canvas):
    """Gráfico de linhas 0-100% com faixas de aviso. Sem bibliotecas externas."""

    PAD_L, PAD_R, PAD_T, PAD_B = 36, 12, 12, 24

    def __init__(self, master, **kw):
        super().__init__(master, bg=theme.BG, highlightthickness=0, **kw)
        self.series: List[Tuple[str, str, List[Tuple[float, float]]]] = []
        self.t0 = self.t1 = 0.0
        self.warn, self.crit = 70.0, 90.0
        self.bind("<Configure>", lambda _e: self.redraw())

    def set(self, series, t0: float, t1: float, warn: float, crit: float) -> None:
        self.series, self.t0, self.t1, self.warn, self.crit = series, t0, t1, warn, crit
        self.redraw()

    def _xy(self, t: float, v: float, w: int, h: int) -> Tuple[float, float]:
        x = self.PAD_L + (t - self.t0) / max(1.0, self.t1 - self.t0) * (w - self.PAD_L - self.PAD_R)
        y = self.PAD_T + (1 - max(0.0, min(100.0, v)) / 100) * (h - self.PAD_T - self.PAD_B)
        return x, y

    def redraw(self) -> None:
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 50 or h < 50:
            return
        for v in (0, 25, 50, 75, 100):
            _, y = self._xy(self.t0, v, w, h)
            self.create_line(self.PAD_L, y, w - self.PAD_R, y, fill=theme.GRID)
            self.create_text(self.PAD_L - 6, y, text=f"{v}%", anchor="e", fill=theme.MUTED, font=theme.FONT_SMALL)
        for v, col in ((self.warn, theme.WARN), (self.crit, theme.CRIT)):
            _, y = self._xy(self.t0, v, w, h)
            self.create_line(self.PAD_L, y, w - self.PAD_R, y, fill=col, dash=(4, 3))
        span = self.t1 - self.t0
        fmt_t = "%H:%M" if span <= 86400 else "%d/%m"
        for i in range(5):
            t = self.t0 + span * i / 4
            x, _ = self._xy(t, 0, w, h)
            self.create_text(x, h - 8, text=datetime.fromtimestamp(t).strftime(fmt_t),
                             fill=theme.MUTED, font=theme.FONT_SMALL)
        lx = self.PAD_L + 8
        for name, color, pts in self.series:
            coords = []
            for t, v in pts:
                coords.extend(self._xy(t, v, w, h))
            if len(coords) >= 4:
                self.create_line(*coords, fill=color, width=2)
            elif len(coords) == 2:
                x, y = coords
                self.create_oval(x - 2, y - 2, x + 2, y + 2, fill=color, outline="")
            self.create_text(lx, self.PAD_T + 6, text=f"■ {name}", anchor="w", fill=color, font=theme.FONT_SMALL)
            lx += 110
        if not any(pts for _, _, pts in self.series):
            self.create_text(w / 2, h / 2, text="sem amostras neste período", fill=theme.MUTED, font=theme.FONT)


class BarChart(tk.Canvas):
    """Barras empilhadas por dia: entrada+saída+cache escrito (cor forte) e cache lido (cor fraca)."""

    def __init__(self, master, **kw):
        super().__init__(master, bg=theme.BG, highlightthickness=0, **kw)
        self.data: List[Tuple[str, int, int]] = []
        self.bind("<Configure>", lambda _e: self.redraw())

    def set(self, data: List[Tuple[str, int, int]]) -> None:
        self.data = data
        self.redraw()

    def redraw(self) -> None:
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 50 or h < 50 or not self.data:
            return
        top, bottom, left, right = 18, 20, 8, 8
        peak = max((a + b) for _, a, b in self.data) or 1
        n = len(self.data)
        slot = (w - left - right) / n
        bw = max(3, slot * 0.7)
        for i, (label, fresh, cached) in enumerate(self.data):
            x0 = left + i * slot + (slot - bw) / 2
            usable = h - top - bottom
            h_fresh = usable * fresh / peak
            h_cache = usable * cached / peak
            y_base = h - bottom
            self.create_rectangle(x0, y_base - h_fresh, x0 + bw, y_base, fill=theme.ACCENT, width=0)
            self.create_rectangle(x0, y_base - h_fresh - h_cache, x0 + bw, y_base - h_fresh,
                                  fill="#5a3b30", width=0)
            if n <= 14 or i % max(1, n // 10) == 0:
                self.create_text(x0 + bw / 2, h - 8, text=label, fill=theme.MUTED, font=theme.FONT_SMALL)
            if fresh + cached and (n <= 14):
                self.create_text(x0 + bw / 2, y_base - h_fresh - h_cache - 7, text=fmt.tokens(fresh + cached),
                                 fill=theme.MUTED, font=theme.FONT_SMALL)
        self.create_text(w - right, 6, anchor="ne", fill=theme.MUTED, font=theme.FONT_SMALL,
                         text="■ entrada+saída+cache escrito   ■ cache lido (escuro)")


class DetailsWindow:
    def __init__(self, app):
        self.app = app
        self.snapshot: Optional[Snapshot] = None
        win = tk.Toplevel(app.root)
        win.title("Tokanner - detalhes")
        win.configure(bg=theme.BG)
        win.geometry("760x560")
        win.protocol("WM_DELETE_WINDOW", self.close)
        self.win = win
        _style(win)

        nb = ttk.Notebook(win)
        nb.pack(fill="both", expand=True, padx=8, pady=8)

        # ---------------- aba plano
        tab1 = tk.Frame(nb, bg=theme.BG)
        nb.add(tab1, text="Limites do plano")
        bar = tk.Frame(tab1, bg=theme.BG)
        bar.pack(fill="x", pady=(6, 0))
        tk.Label(bar, text="Período:", bg=theme.BG, fg=theme.MUTED, font=theme.FONT).pack(side="left", padx=(4, 6))
        self.range_var = tk.IntVar(value=86400)
        for label, secs in RANGES:
            ttk.Radiobutton(bar, text=label, value=secs, variable=self.range_var,
                            command=self._draw_plan).pack(side="left", padx=4)
        self.plan_info = tk.Label(tab1, text="", bg=theme.BG, fg=theme.FG, font=theme.FONT,
                                  justify="left", anchor="w")
        self.plan_info.pack(fill="x", padx=6, pady=6)
        self.chart = LineChart(tab1, height=320)
        self.chart.pack(fill="both", expand=True, padx=4, pady=4)

        # ---------------- aba Claude Code
        tab2 = tk.Frame(nb, bg=theme.BG)
        nb.add(tab2, text="Tokens do Claude Code")
        self.code_info = tk.Label(tab2, text="", bg=theme.BG, fg=theme.FG, font=theme.FONT,
                                  justify="left", anchor="w")
        self.code_info.pack(fill="x", padx=6, pady=6)
        dbar = tk.Frame(tab2, bg=theme.BG)
        dbar.pack(fill="x")
        tk.Label(dbar, text="Por dia:", bg=theme.BG, fg=theme.MUTED, font=theme.FONT).pack(side="left", padx=(4, 6))
        self.days_var = tk.IntVar(value=7)
        for d in (7, 14, 30):
            ttk.Radiobutton(dbar, text=f"{d} dias", value=d, variable=self.days_var,
                            command=self._draw_code).pack(side="left", padx=4)
        self.bars = BarChart(tab2, height=170)
        self.bars.pack(fill="x", padx=4, pady=4)

        tables = tk.Frame(tab2, bg=theme.BG)
        tables.pack(fill="both", expand=True, padx=4, pady=4)
        cols = ("total", "entrada", "saida", "cache_w", "cache_r", "resp")
        heads = ("Total", "Entrada", "Saída", "Cache +", "Cache lido", "Resp.")
        self.tree_model = self._tree(tables, "Modelo (7 dias)", cols, heads)
        self.tree_proj = self._tree(tables, "Projeto (7 dias)", cols, heads)

        # ---------------- aba sobre
        tab3 = tk.Frame(nb, bg=theme.BG)
        nb.add(tab3, text="De onde vêm os dados")
        self.about = tk.Label(tab3, text="", bg=theme.BG, fg=theme.FG, font=theme.FONT,
                              justify="left", anchor="nw", wraplength=700)
        self.about.pack(fill="both", expand=True, padx=10, pady=10)

    def _tree(self, master, title, cols, heads) -> ttk.Treeview:
        frame = tk.Frame(master, bg=theme.BG)
        frame.pack(side="left", fill="both", expand=True, padx=2)
        tk.Label(frame, text=title, bg=theme.BG, fg=theme.MUTED, font=theme.FONT_SMALL, anchor="w").pack(fill="x")
        tree = ttk.Treeview(frame, columns=cols, show="tree headings", height=6)
        tree.heading("#0", text="Nome")
        tree.column("#0", width=120, stretch=True)
        for c, hname in zip(cols, heads):
            tree.heading(c, text=hname)
            tree.column(c, width=62, anchor="e", stretch=False)
        tree.pack(fill="both", expand=True)
        return tree

    # ------------------------------------------------------------------
    def update_data(self, snap: Snapshot) -> None:
        if not self.win.winfo_exists():
            return
        self.snapshot = snap
        self._draw_plan()
        self._draw_code()
        self._draw_about()

    def _draw_plan(self) -> None:
        s = self.snapshot
        if s is None:
            return
        now = time.time()
        span = self.range_var.get()
        p = s.plan
        if not p.ok:
            self.plan_info.config(text=p.error)
            self.chart.set([], now - span, now, self.app.cfg.warn_percent, self.app.cfg.crit_percent)
            return
        hist = self.app.svc.history(int((now - span) * 1000))
        fh = [(x.t / 1000, x.fh) for x in hist]
        sd = [(x.t / 1000, x.sd) for x in hist]
        now_ms = int(now * 1000)
        lines = []
        for label, g in (("Sessão 5h", p.five_hour), ("Semanal", p.weekly)):
            reset = "zerou" if g.already_reset else (
                ("" if g.reset_exact else "≈") + f"{fmt.duration(g.reset_in_ms(now_ms))} ({fmt.when(g.reset_at)})")
            burn = f"{g.burn_per_hour:.1f}%/h"
            eta = f" · 100% em ~{fmt.duration(g.eta_ms)}" if g.eta_ms is not None else ""
            lines.append(f"{label}: {g.value:.0f}% usado · reseta em {reset} · consumo {burn}{eta}")
        if p.weekly.pace is not None:
            lines.append(f"Ritmo semanal: {fmt.signed_pct(p.weekly.pace)} em relação a um consumo uniforme "
                         f"({'gastando rápido' if p.weekly.pace > 0 else 'com folga'})")
        lines.insert(0, "Fonte: " + ("servidor da Anthropic (exato)" if p.source == "servidor"
                                     else "arquivo do Claude Desktop (estimado)")
                     + (f"   ⚠ {p.api_error}" if p.api_error else ""))
        for name, pct, reset in p.extra_rows:
            lines.append(f"{name}: {pct:.0f}%" + (f" · reseta {fmt.when(reset)}" if reset else ""))
        for c in p.credits:
            lines.append(f"{c.label} (crédito, fora dos limites): {fmt.money(c.used, c.currency)}"
                         + (f" / {fmt.money(c.limit, c.currency)}" if c.limit else "") + " usados")
        if p.products:
            lines.append("Semana por produto: " + " · ".join(f"{x.label} {x.percent:.0f}%" for x in p.products))
        if len(p.orgs) > 1 and p.source == "local":
            lines.append(f"Organização: {p.org}  (há {len(p.orgs)} - escolha nas configurações)")
        self.plan_info.config(text="\n".join(lines))
        self.chart.set([("Sessão 5h", theme.SERIES_5H, fh), ("Semanal", theme.SERIES_WEEK, sd)],
                       now - span, now, self.app.cfg.warn_percent, self.app.cfg.crit_percent)

    def _draw_code(self) -> None:
        s = self.snapshot
        if s is None:
            return
        c = s.code
        now = time.time()
        if c.error and not c.entries:
            self.code_info.config(text=c.error)
        else:
            parts = []
            for label, since in (("Últimas 5h", now - 5 * 3600), ("Hoje", start_of_today(now)),
                                 ("7 dias", now - 7 * 86400), ("30 dias", now - 30 * 86400)):
                t = c.totals(since)
                parts.append(f"{label}: {fmt.tokens(t.total)} (saída {fmt.tokens(t.output)}, {t.messages} resp.)")
            self.code_info.config(text="   ·   ".join(parts[:2]) + "\n" + "   ·   ".join(parts[2:]))
        days = c.by_day(self.days_var.get(), now)
        self.bars.set([(d, t.fresh, t.cache_read) for d, t in days])
        for tree, rows in ((self.tree_model, c.by_model(now - 7 * 86400)),
                           (self.tree_proj, c.by_project(now - 7 * 86400))):
            tree.delete(*tree.get_children())
            for name, t in rows:
                tree.insert("", "end", text=name, values=(
                    fmt.tokens(t.total), fmt.tokens(t.input), fmt.tokens(t.output),
                    fmt.tokens(t.cache_write), fmt.tokens(t.cache_read), t.messages))

    def _draw_about(self) -> None:
        s = self.snapshot
        p, c = s.plan, s.code
        self.about.config(text=(
            "Arquivos são só lidos. A única conexão de rede é a consulta ao servidor da Anthropic "
            "(modo servidor), usando o login que o Claude Code já tem nesta máquina.\n\n"
            f"1) Limites do plano (5h e semanal) - fonte atual: {p.source}\n   Origem: {p.path}\n"
            f"   Amostras: {p.samples} · última {fmt.age(p.age_seconds())}\n"
            "   Quem grava: o Claude Desktop, enquanto está aberto. O horário de reset é ESTIMADO "
            "(≈) a partir do histórico. São os percentuais que o próprio Claude mostra em "
            "Configurações > Uso, mas só são amostrados enquanto o Desktop desta máquina está aberto.\n\n"
            f"2) Tokens do Claude Code\n   Pastas: {', '.join(c.roots) or '(nenhuma encontrada)'}\n"
            f"   Arquivos de sessão: {c.files} · respostas carregadas: {len(c.entries)}\n"
            "   Quem grava: o Claude Code, uma linha por resposta, com os contadores reais de tokens. "
            "Só cobre o Claude Code NESTA máquina; chats no claude.ai não ficam em log local.\n\n"
            "Cache lido costuma ser enorme e barato; 'entrada + saída + cache escrito' é o que mais "
            "pesa. Os percentuais do plano são a medida oficial do limite."))

    def close(self) -> None:
        self.app.details = None
        self.win.destroy()
