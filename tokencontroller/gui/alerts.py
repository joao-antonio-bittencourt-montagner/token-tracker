"""Avisos quando um limite cruza os percentuais configurados (e quando zera)."""

from __future__ import annotations

import tkinter as tk
from typing import Dict, Optional

from . import theme


class Toast:
    """Janelinha no canto inferior direito que some sozinha. Clique para fechar."""

    def __init__(self, root: tk.Misc, title: str, body: str, color: str, ms: int = 8000):
        win = tk.Toplevel(root)
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.configure(bg=color)
        inner = tk.Frame(win, bg=theme.PANEL, padx=12, pady=8)
        inner.pack(padx=(4, 0), fill="both", expand=True)
        tk.Label(inner, text=title, bg=theme.PANEL, fg=theme.FG, font=theme.FONT_BOLD,
                 anchor="w").pack(fill="x")
        tk.Label(inner, text=body, bg=theme.PANEL, fg=theme.MUTED, font=theme.FONT,
                 anchor="w", justify="left", wraplength=260).pack(fill="x")
        win.update_idletasks()
        w, h = win.winfo_reqwidth(), win.winfo_reqheight()
        sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
        win.geometry(f"+{sw - w - 16}+{sh - h - 60}")
        for widget in (win, inner, *inner.winfo_children()):
            widget.bind("<Button-1>", lambda _e: win.destroy())
        win.after(ms, lambda: win.winfo_exists() and win.destroy())
        try:
            root.bell()
        except tk.TclError:
            pass


class AlertManager:
    """Guarda o último nível de cada medidor para avisar só na mudança (e não a cada leitura)."""

    def __init__(self, root: tk.Misc):
        self.root = root
        self.levels: Dict[str, int] = {}     # 0 ok, 1 aviso, 2 crítico
        self.values: Dict[str, float] = {}

    def check(self, key: str, label: str, value: Optional[float], warn: float, crit: float,
              enabled: bool) -> None:
        if value is None:
            return
        level = 2 if value >= crit else 1 if value >= warn else 0
        prev_level = self.levels.get(key)
        prev_value = self.values.get(key)
        self.levels[key], self.values[key] = level, value
        if not enabled or prev_level is None:
            return                            # primeira leitura: não avisa o que já estava assim
        if level > prev_level:
            color = theme.CRIT if level == 2 else theme.WARN
            Toast(self.root, f"{label}: {value:.0f}% usado",
                  "Limite crítico - considere pausar ou trocar para um modelo mais leve."
                  if level == 2 else "Você passou do nível de aviso.", color)
        elif prev_value is not None and prev_value >= warn and value < 5:
            Toast(self.root, f"{label} zerou", "A janela foi renovada. Bom trabalho!", theme.OK)
