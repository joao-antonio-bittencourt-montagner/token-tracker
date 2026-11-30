"""Janela de configurações (tudo também pode ser editado direto no config.json)."""

from __future__ import annotations

import os
import subprocess
import sys
import tkinter as tk
from dataclasses import replace
from tkinter import filedialog, messagebox, ttk

from ...core.config import Config
from . import theme


class SettingsDialog:
    def __init__(self, app):
        self.app = app
        cfg = app.cfg
        win = tk.Toplevel(app.root)
        win.title("TokenController - configurações")
        win.configure(bg=theme.BG, padx=14, pady=12)
        win.resizable(False, False)
        win.attributes("-topmost", True)
        self.win = win

        self.v_refresh = tk.StringVar(value=str(cfg.refresh_seconds))
        self.v_warn = tk.StringVar(value=str(cfg.warn_percent))
        self.v_crit = tk.StringVar(value=str(cfg.crit_percent))
        self.v_alerts = tk.BooleanVar(value=cfg.alerts)
        self.v_top = tk.BooleanVar(value=cfg.always_on_top)
        self.v_opacity = tk.DoubleVar(value=cfg.opacity)
        self.v_desktop = tk.StringVar(value=cfg.desktop_file)
        self.v_dirs = tk.StringVar(value="; ".join(cfg.claude_code_dirs))
        self.v_days = tk.StringVar(value=str(cfg.retention_days))
        self.v_org = tk.StringVar(value=cfg.org)
        fontes = {"auto": "Servidor (exato), com reserva local", "api": "Só servidor", "local": "Só local (Claude Desktop)"}
        self._fontes = fontes
        self.v_source = tk.StringVar(value=fontes.get(cfg.data_source, fontes["auto"]))

        r = 0

        def label(text):
            nonlocal r
            tk.Label(win, text=text, bg=theme.BG, fg=theme.FG, font=theme.FONT, anchor="w").grid(
                row=r, column=0, sticky="w", pady=3, padx=(0, 10))

        def entry(var, width=10):
            e = tk.Entry(win, textvariable=var, width=width, bg=theme.PANEL, fg=theme.FG,
                         insertbackground=theme.FG, relief="flat")
            e.grid(row=r, column=1, sticky="w", pady=3)
            return e

        label("Fonte dos limites do plano")
        ttk.Combobox(win, textvariable=self.v_source, values=list(self._fontes.values()), state="readonly",
                     width=34).grid(row=r, column=1, sticky="w"); r += 1
        label("Atualizar a cada (segundos)"); entry(self.v_refresh); r += 1
        label("Aviso a partir de (%)"); entry(self.v_warn); r += 1
        label("Crítico a partir de (%)"); entry(self.v_crit); r += 1
        label("Mostrar alertas"); tk.Checkbutton(win, variable=self.v_alerts, bg=theme.BG,
                                                 activebackground=theme.BG, selectcolor=theme.PANEL
                                                 ).grid(row=r, column=1, sticky="w"); r += 1
        label("Sempre no topo"); tk.Checkbutton(win, variable=self.v_top, bg=theme.BG,
                                                activebackground=theme.BG, selectcolor=theme.PANEL
                                                ).grid(row=r, column=1, sticky="w"); r += 1
        label("Opacidade"); tk.Scale(win, from_=0.3, to=1.0, resolution=0.05, orient="horizontal",
                                     variable=self.v_opacity, bg=theme.BG, fg=theme.FG, highlightthickness=0,
                                     troughcolor=theme.PANEL, length=180,
                                     command=lambda v: self._preview_opacity(v)
                                     ).grid(row=r, column=1, sticky="w"); r += 1

        orgs = []
        if app.snapshot is not None:
            orgs = app.snapshot.plan.orgs
        label("Organização (Desktop)")
        ttk.Combobox(win, textvariable=self.v_org, values=[""] + orgs, width=38).grid(row=r, column=1, sticky="w")
        r += 1

        label("Arquivo do Claude Desktop")
        f = tk.Frame(win, bg=theme.BG)
        f.grid(row=r, column=1, sticky="w")
        tk.Entry(f, textvariable=self.v_desktop, width=36, bg=theme.PANEL, fg=theme.FG,
                 insertbackground=theme.FG, relief="flat").pack(side="left")
        tk.Button(f, text="...", command=self._pick_file, relief="flat", bg=theme.PANEL, fg=theme.FG
                  ).pack(side="left", padx=4)
        r += 1
        tk.Label(win, text="(vazio = local padrão)", bg=theme.BG, fg=theme.MUTED, font=theme.FONT_SMALL
                 ).grid(row=r, column=1, sticky="w"); r += 1

        label("Pastas extras do Claude Code"); entry(self.v_dirs, 40); r += 1
        tk.Label(win, text="(separe com ;  -  ~/.claude é detectado sozinho)", bg=theme.BG, fg=theme.MUTED,
                 font=theme.FONT_SMALL).grid(row=r, column=1, sticky="w"); r += 1
        label("Dias de histórico do Code"); entry(self.v_days); r += 1

        btns = tk.Frame(win, bg=theme.BG)
        btns.grid(row=r, column=0, columnspan=2, sticky="e", pady=(12, 0))
        for text, cmd in (("Abrir pasta do config", self._open_folder), ("Cancelar", self._cancel),
                          ("Salvar", self._save)):
            tk.Button(btns, text=text, command=cmd, relief="flat", bg=theme.ACCENT if text == "Salvar" else theme.PANEL,
                      fg=theme.FG, padx=10).pack(side="left", padx=4)

    def _preview_opacity(self, v) -> None:
        try:
            self.app.root.attributes("-alpha", float(v))
        except tk.TclError:
            pass

    def _pick_file(self) -> None:
        p = filedialog.askopenfilename(parent=self.win, title="plan-usage-history.json",
                                       filetypes=[("JSON", "*.json"), ("Todos", "*.*")])
        if p:
            self.v_desktop.set(p)

    def _open_folder(self) -> None:
        folder = os.path.dirname(Config.path())
        if sys.platform.startswith("win"):
            os.startfile(folder)  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", folder])
        else:
            subprocess.Popen(["xdg-open", folder])

    def _cancel(self) -> None:
        self._preview_opacity(self.app.cfg.opacity)
        self.win.destroy()

    def _save(self) -> None:
        try:
            cfg = replace(
                self.app.cfg,
                refresh_seconds=int(float(self.v_refresh.get())),
                warn_percent=float(self.v_warn.get().replace(",", ".")),
                crit_percent=float(self.v_crit.get().replace(",", ".")),
                alerts=bool(self.v_alerts.get()),
                always_on_top=bool(self.v_top.get()),
                opacity=float(self.v_opacity.get()),
                desktop_file=self.v_desktop.get().strip(),
                claude_code_dirs=[p.strip() for p in self.v_dirs.get().split(";") if p.strip()],
                retention_days=int(float(self.v_days.get())),
                org=self.v_org.get().strip(),
                data_source=next((k for k, v in self._fontes.items() if v == self.v_source.get()), "auto"),
            )
        except ValueError:
            messagebox.showerror("TokenController", "Algum número está inválido.", parent=self.win)
            return
        self.app.apply_config(cfg)
        self.win.destroy()
