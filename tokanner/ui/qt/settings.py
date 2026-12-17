"""Configurações."""

from __future__ import annotations

import os
from dataclasses import replace

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QFont
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFileDialog, QFormLayout,
                               QHBoxLayout, QLabel, QLineEdit, QPushButton, QSlider, QSpinBox, QVBoxLayout)

from ...core.config import Config
from ...core import autostart
from ...service import selected_ais
from . import theme as T

SOURCES = [("auto", "Servidor (exato), com reserva local"), ("api", "Só servidor"),
           ("local", "Só local (Claude Desktop, sem rede)")]


def _section(text: str) -> QLabel:
    lb = QLabel(text.upper())
    lb.setFont(T.font(7.5, QFont.DemiBold))
    lb.setStyleSheet(f"color: {T.MUTED.name()}; padding-top: 10px;")
    return lb


class SettingsDialog(QDialog):
    def __init__(self, app):
        super().__init__(None)
        self.app = app
        cfg = app.cfg
        self.setWindowTitle("Tokanner - configurações")
        self.setObjectName("Page")
        self.setMinimumWidth(500)
        v = QVBoxLayout(self)
        v.setContentsMargins(22, 18, 22, 18)
        title = QLabel("Configurações")
        title.setFont(T.font(14, QFont.DemiBold))
        v.addWidget(title)
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignLeft)
        form.setHorizontalSpacing(18)
        form.setVerticalSpacing(10)
        v.addLayout(form)

        form.addRow(_section("IAs no painel"))
        shown = selected_ais(cfg)
        self.ai_checks = {}
        for key, label in (("claude", "Claude (plano e Claude Code)"),
                           ("codex", "Codex (ChatGPT)"),
                           ("antigravity", "Antigravity (Gemini)")):
            cb = QCheckBox(label)
            cb.setChecked(key in shown)
            form.addRow("", cb)
            self.ai_checks[key] = cb
        hint = QLabel("Com mais de uma marcada, elas aparecem uma embaixo da outra. "
                      "Para trocar rápido: botão ⇄ do painel.")
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color: {T.MUTED.name()};")
        form.addRow("", hint)

        form.addRow(_section("Dados do Claude"))
        self.source = QComboBox()
        for key, label in SOURCES:
            self.source.addItem(label, key)
        self.source.setCurrentIndex(max(0, [k for k, _ in SOURCES].index(cfg.data_source)))
        form.addRow("Fonte dos limites", self.source)
        self.api_int = QSpinBox(minimum=60, maximum=3600, singleStep=30, suffix=" s", value=cfg.api_interval_seconds)
        form.addRow("Consultar servidor a cada", self.api_int)
        self.refresh = QSpinBox(minimum=10, maximum=3600, singleStep=10, suffix=" s", value=cfg.refresh_seconds)
        form.addRow("Reler arquivos a cada", self.refresh)

        form.addRow(_section("Alertas"))
        self.alerts = QCheckBox("Notificar ao cruzar os limites e quando a janela renovar")
        self.alerts.setChecked(cfg.alerts)
        form.addRow("", self.alerts)
        self.warn = QDoubleSpinBox(minimum=1, maximum=100, decimals=0, suffix=" %", value=cfg.warn_percent)
        self.crit = QDoubleSpinBox(minimum=1, maximum=100, decimals=0, suffix=" %", value=cfg.crit_percent)
        form.addRow("Aviso a partir de", self.warn)
        form.addRow("Crítico a partir de", self.crit)

        form.addRow(_section("Janela"))
        self.top = QCheckBox("Sempre no topo")
        self.top.setChecked(cfg.always_on_top)
        form.addRow("", self.top)
        self.autostart = QCheckBox("Abrir junto com o Windows")
        self.autostart.setChecked(autostart.enabled())
        self.autostart.setVisible(os.name == "nt")
        form.addRow("", self.autostart)
        self.opacity = QSlider(Qt.Horizontal, minimum=30, maximum=100, value=int(cfg.opacity * 100))
        self.opacity.valueChanged.connect(lambda val: app.panel.setWindowOpacity(val / 100))
        form.addRow("Opacidade", self.opacity)

        form.addRow(_section("Avançado"))
        row = QHBoxLayout()
        self.desktop = QLineEdit(cfg.desktop_file)
        self.desktop.setPlaceholderText("automático")
        pick = QPushButton("…")
        pick.setFixedWidth(36)
        pick.clicked.connect(self._pick)
        row.addWidget(self.desktop)
        row.addWidget(pick)
        form.addRow("Arquivo do Claude Desktop", row)
        self.dirs = QLineEdit("; ".join(cfg.claude_code_dirs))
        self.dirs.setPlaceholderText("~/.claude é detectado sozinho")
        form.addRow("Pastas extras do Claude Code", self.dirs)
        self.agy_cli = QLineEdit(cfg.antigravity_cli)
        self.agy_cli.setPlaceholderText("automático (agy no PATH ou ~/.gemini)")
        form.addRow("Executável do Antigravity (agy)", self.agy_cli)
        self.days = QSpinBox(minimum=1, maximum=365, suffix=" dias", value=cfg.retention_days)
        form.addRow("Histórico do Claude Code", self.days)

        btns = QHBoxLayout()
        b_folder = QPushButton("Abrir pasta do config")
        b_folder.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(Config.path()))))
        btns.addWidget(b_folder)
        btns.addStretch(1)
        b_cancel = QPushButton("Cancelar")
        b_cancel.clicked.connect(self._cancel)
        b_ok = QPushButton("Salvar")
        b_ok.setProperty("primary", True)
        b_ok.setDefault(True)
        b_ok.clicked.connect(self._save)
        btns.addWidget(b_cancel)
        btns.addWidget(b_ok)
        v.addSpacing(10)
        v.addLayout(btns)

    def _pick(self):
        path, _ = QFileDialog.getOpenFileName(self, "plan-usage-history.json", "", "JSON (*.json);;Todos (*.*)")
        if path:
            self.desktop.setText(path)

    def _cancel(self):
        self.app.panel.setWindowOpacity(self.app.cfg.opacity)
        self.reject()

    def _save(self):
        cfg = replace(self.app.cfg,
                      ais=[k for k, cb in self.ai_checks.items() if cb.isChecked()] or selected_ais(self.app.cfg),
                      data_source=self.source.currentData(),
                      api_interval_seconds=self.api_int.value(),
                      refresh_seconds=self.refresh.value(),
                      alerts=self.alerts.isChecked(),
                      warn_percent=self.warn.value(),
                      crit_percent=max(self.warn.value(), self.crit.value()),
                      always_on_top=self.top.isChecked(),
                      opacity=self.opacity.value() / 100,
                      desktop_file=self.desktop.text().strip(),
                      claude_code_dirs=[x.strip() for x in self.dirs.text().split(";") if x.strip()],
                      antigravity_cli=self.agy_cli.text().strip(),
                      retention_days=self.days.value())
        if os.name == "nt" and self.autostart.isChecked() != autostart.enabled():
            autostart.set_enabled(self.autostart.isChecked())
        self.app.apply_config(cfg)
        self.accept()

