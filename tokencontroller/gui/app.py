from __future__ import annotations

import queue
import threading
import time
import tkinter as tk
from datetime import datetime
from typing import Optional

from .. import fmt
from ..config import Config
from ..service import Snapshot, UsageService
from . import theme
from .alerts import AlertManager


class GaugeRow(tk.Frame):
    def __init__(self, master, title: str):
        super().__init__(master, bg=theme.BG)
        top = tk.Frame(self, bg=theme.BG)
        top.pack(fill="x")
        tk.Label(top, text=title, bg=theme.BG, fg=theme.MUTED, font=theme.FONT_SMALL).pack(side="left")
        self.value = tk.Label(top, text="--", bg=theme.BG, fg=theme.FG, font=theme.FONT_BIG)
        self.value.pack(side="right")
        self.bar = tk.Canvas(self, height=8, bg=theme.GRID, highlightthickness=0, bd=0)
        self.bar.pack(fill="x", pady=(1, 2))
        self.sub = tk.Label(self, text="", bg=theme.BG, fg=theme.MUTED, font=theme.FONT_SMALL, anchor="w")
        self.sub.pack(fill="x")
        self._pct = 0.0
        self._color = theme.OK
        self._marker: Optional[float] = None
        self.bar.bind("<Configure>", lambda _e: self._draw())

    def set(self, pct: Optional[float], color: str, sub: str, marker: Optional[float] = None) -> None:
        self._pct = 0.0 if pct is None else max(0.0, min(100.0, pct))
        self._color = color
        self._marker = marker
        self.value.config(text="--" if pct is None else f"{pct:.0f}%", fg=color if pct is not None else theme.MUTED)
        self.sub.config(text=sub)
        self._draw()

    def _draw(self) -> None:
        c = self.bar
        c.delete("all")
        w, h = max(1, c.winfo_width()), max(1, c.winfo_height())
        c.create_rectangle(0, 0, w * self._pct / 100, h, fill=self._color, width=0)
        if self._marker is not None:          # posição "ideal" para este ponto da semana
            x = w * max(0.0, min(100.0, self._marker)) / 100
            c.create_line(x, 0, x, h, fill=theme.FG, width=2)


class App:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.svc = UsageService(cfg)
        self.queue: "queue.Queue[Snapshot]" = queue.Queue()
        self.snapshot: Optional[Snapshot] = None
        self.details = None
        self._refresh_now = threading.Event()
        self._stop = threading.Event()

        self.root = tk.Tk()
        self.root.title("TokenController")
        self.root.configure(bg=theme.ACCENT)
        self._set_icon(self.root)
        self.root.overrideredirect(True)
        self._apply_window_prefs()
        self.alerts = AlertManager(self.root)

        body = tk.Frame(self.root, bg=theme.BG, padx=10, pady=6)
        body.pack(fill="both", expand=True, padx=1, pady=1)
        self.body = body

        header = tk.Frame(body, bg=theme.BG)
        header.pack(fill="x")
        tk.Label(header, text="● TokenController", bg=theme.BG, fg=theme.ACCENT,
                 font=theme.FONT_BOLD).pack(side="left")
        for txt, cmd, tip in (("×", self.quit, "Fechar"), ("⚙", self.open_settings, "Configurações"),
                              ("≡", self.open_details, "Detalhes"), ("⟳", self.refresh, "Atualizar")):
            b = tk.Label(header, text=txt, bg=theme.BG, fg=theme.MUTED, font=theme.FONT_BOLD,
                         cursor="hand2", padx=4)
            b.pack(side="right")
            b.bind("<Button-1>", lambda _e, f=cmd: f())
            b.bind("<Enter>", lambda _e, w=b: w.config(fg=theme.FG))
            b.bind("<Leave>", lambda _e, w=b: w.config(fg=theme.MUTED))

        self.g5 = GaugeRow(body, "SESSÃO (janela de 5h)")
        self.g5.pack(fill="x", pady=(6, 2))
        self.gw = GaugeRow(body, "SEMANAL")
        self.gw.pack(fill="x", pady=(2, 2))

        sep = tk.Frame(body, height=1, bg=theme.GRID)
        sep.pack(fill="x", pady=4)
        self.code_line = tk.Label(body, text="Claude Code: --", bg=theme.BG, fg=theme.FG,
                                  font=theme.FONT, anchor="w", justify="left")
        self.code_line.pack(fill="x")
        self.status = tk.Label(body, text="lendo...", bg=theme.BG, fg=theme.MUTED,
                               font=theme.FONT_SMALL, anchor="w")
        self.status.pack(fill="x", pady=(2, 0))
        self._status_tip = ""
        self.status.bind("<Enter>", lambda _e: self._status_tip and self.status.config(
            text=self._status_tip[:80], fg=theme.WARN), add="+")
        self.status.bind("<Leave>", lambda _e: (self.status.config(fg=theme.MUTED), self._render(alerts=False)),
                         add="+")

        self.root.minsize(270, 10)
        self._bind_drag(body)
        self._build_menu()

        threading.Thread(target=self._worker, daemon=True).start()
        self.root.after(200, self._poll)
        self.root.after(1000, self._tick)

    # ------------------------------------------------------------------ janela
    @staticmethod
    def _set_icon(win: tk.Misc) -> None:
        """Usa assets/icone.ico (Windows) ou icone.png (outros) se existirem. Falha em silêncio."""
        import os

        base = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "assets")
        try:
            ico = os.path.join(base, "icone.ico")
            if os.name == "nt" and os.path.exists(ico):
                win.iconbitmap(default=ico)       # vale para todas as janelas do app
                return
            png = os.path.join(base, "icone.png")
            if os.path.exists(png):
                img = tk.PhotoImage(file=png)
                win.iconphoto(True, img)
                win._tc_icon = img                # evita o coletor de lixo apagar a imagem
        except tk.TclError:
            pass

    def _apply_window_prefs(self) -> None:
        self.root.attributes("-topmost", bool(self.cfg.always_on_top))
        try:
            self.root.attributes("-alpha", float(self.cfg.opacity))
        except tk.TclError:
            pass
        if self.cfg.x is not None and self.cfg.y is not None:
            self.root.geometry(f"+{int(self.cfg.x)}+{int(self.cfg.y)}")
        else:
            self.root.update_idletasks()
            sw = self.root.winfo_screenwidth()
            self.root.geometry(f"+{sw - 320}+60")

    def _bind_drag(self, widget: tk.Misc) -> None:
        def start(e):
            self._drag = (e.x_root - self.root.winfo_x(), e.y_root - self.root.winfo_y())

        def move(e):
            dx, dy = self._drag
            self.root.geometry(f"+{e.x_root - dx}+{e.y_root - dy}")

        def stop(_e):
            self.cfg.x, self.cfg.y = self.root.winfo_x(), self.root.winfo_y()
            self._save_cfg()

        targets = [widget]
        while targets:
            w = targets.pop()
            if not (isinstance(w, tk.Label) and w.cget("cursor") == "hand2"):
                w.bind("<ButtonPress-1>", start, add="+")
                w.bind("<B1-Motion>", move, add="+")
                w.bind("<ButtonRelease-1>", stop, add="+")
            w.bind("<Button-3>", self._popup, add="+")
            w.bind("<Double-Button-1>", lambda _e: self.open_details(), add="+")
            targets.extend(w.winfo_children())

    def _build_menu(self) -> None:
        m = tk.Menu(self.root, tearoff=False)
        m.add_command(label="Atualizar agora", command=self.refresh)
        m.add_command(label="Detalhes e gráficos", command=self.open_details)
        m.add_command(label="Configurações", command=self.open_settings)
        self._topmost_var = tk.BooleanVar(value=bool(self.cfg.always_on_top))
        m.add_checkbutton(label="Sempre no topo", variable=self._topmost_var, command=self._toggle_topmost)
        m.add_separator()
        m.add_command(label="Sair", command=self.quit)
        self.menu = m

    def _popup(self, e) -> None:
        try:
            self.menu.tk_popup(e.x_root, e.y_root)
        finally:
            self.menu.grab_release()

    def _toggle_topmost(self) -> None:
        self.cfg.always_on_top = bool(self._topmost_var.get())
        self.root.attributes("-topmost", self.cfg.always_on_top)
        self._save_cfg()

    def _save_cfg(self) -> None:
        try:
            self.cfg.save()
        except OSError:
            pass

    # ------------------------------------------------------------------ dados
    def _worker(self) -> None:
        while not self._stop.is_set():
            try:
                self.queue.put(self.svc.snapshot())
            except Exception as exc:  # noqa: BLE001 - nunca derrubar o painel por causa de leitura
                print("TokenController: erro ao ler dados:", exc)
            self._refresh_now.wait(timeout=self.cfg.refresh_seconds)
            self._refresh_now.clear()

    def refresh(self) -> None:
        self.status.config(text="atualizando...")
        self.svc.force_refresh()
        self._refresh_now.set()

    def _poll(self) -> None:
        latest = None
        try:
            while True:
                latest = self.queue.get_nowait()
        except queue.Empty:
            pass
        if latest is not None:
            self.snapshot = latest
            self._render()
            if self.details is not None:
                self.details.update_data(latest)
        self.root.after(300, self._poll)

    def _tick(self) -> None:
        """Atualiza as contagens regressivas a cada 15 s, sem reler arquivos."""
        if self.snapshot is not None:
            self._render(alerts=False)
        self.root.after(1000 * 15, self._tick)

    def _render(self, alerts: bool = True) -> None:
        s = self.snapshot
        if s is None:
            return
        now = time.time()
        now_ms = int(now * 1000)
        p, c, cfg = s.plan, s.code, self.cfg

        if p.ok:
            for row, g, key, label in ((self.g5, p.five_hour, "fh", "Sessão 5h"),
                                       (self.gw, p.weekly, "sd", "Semanal")):
                color = theme.level_color(g.value, cfg.warn_percent, cfg.crit_percent)
                if g.already_reset:
                    sub = "janela anterior acabou - provavelmente zerado"
                else:
                    approx = "" if g.reset_exact else "≈"
                    sub = f"reseta em {approx}{fmt.duration(g.reset_in_ms(now_ms))}"
                    if g.reset_at:
                        sub += f" ({fmt.when(g.reset_at)})"
                    if g.eta_ms is not None and g.reset_at and g.eta_ms < g.reset_in_ms(now_ms):
                        sub += f" · 100% em ~{fmt.duration(g.eta_ms)}!"
                marker = None
                if key == "sd" and g.pace is not None:
                    marker = g.value - g.pace
                    sub += f" · ritmo {fmt.signed_pct(g.pace)}"
                stale_local = p.source == "local" and p.is_stale(now_ms)
                if stale_local:
                    color = theme.MUTED              # dado velho: não finge ser o valor atual
                    sub = f"valor de {fmt.when(p.updated_at)} · " + sub
                row.set(g.value, color, sub, marker)
                if alerts:
                    self.alerts.check(key, label, g.value, cfg.warn_percent, cfg.crit_percent, cfg.alerts)
            if p.source == "servidor":
                plan_age = f"servidor {fmt.age(p.age_seconds(now_ms))}"
            else:
                stale = " · Desktop parado?" if p.is_stale(now_ms) else ""
                plan_age = f"local (estimado) {fmt.age(p.age_seconds(now_ms))}{stale}"
            if p.api_error:
                plan_age += " · ⚠ servidor"
        else:
            self.g5.set(None, theme.MUTED, p.error[:60] + ("…" if len(p.error) > 60 else ""))
            self.gw.set(None, theme.MUTED, "")
            plan_age = "plano: sem dados"

        if c.entries or not c.error:
            t5 = c.totals(now - 5 * 3600)
            today0 = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
            td = c.totals(today0)
            self.code_line.config(
                text=f"Claude Code  5h: {fmt.tokens(t5.total)}  ·  hoje: {fmt.tokens(td.total)}\n"
                     f"saída hoje {fmt.tokens(td.output)} · {td.messages} respostas")
        else:
            self.code_line.config(text="Claude Code: não encontrado nesta máquina")
        self.status.config(text=f"{plan_age} · lido {fmt.age(now - s.taken_at)}")
        self._status_tip = p.api_error

    # ------------------------------------------------------------------ janelas
    def open_details(self) -> None:
        from .details import DetailsWindow

        if self.details is not None and self.details.win.winfo_exists():
            self.details.win.lift()
            return
        self.details = DetailsWindow(self)
        if self.snapshot is not None:
            self.details.update_data(self.snapshot)

    def open_settings(self) -> None:
        from .settings import SettingsDialog

        SettingsDialog(self)

    def apply_config(self, cfg: Config) -> None:
        self.cfg = cfg
        self.svc.apply_config(cfg)
        self._topmost_var.set(bool(cfg.always_on_top))
        self.root.attributes("-topmost", bool(cfg.always_on_top))
        try:
            self.root.attributes("-alpha", float(cfg.opacity))
        except tk.TclError:
            pass
        self._save_cfg()
        self.refresh()

    def quit(self) -> None:
        self._stop.set()
        self._refresh_now.set()
        self.cfg.x, self.cfg.y = self.root.winfo_x(), self.root.winfo_y()
        self._save_cfg()
        self.root.destroy()

    def run(self) -> int:
        self.root.mainloop()
        return 0


def run() -> int:
    return App(Config.load()).run()
