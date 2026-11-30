"""Aplicativo Qt: painel + bandeja + notificações + thread de leitura."""

from __future__ import annotations

import os
import sys
import threading
from typing import Optional

from PySide6.QtCore import QObject, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QFont, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from ..config import Config
from ..service import Snapshot, UsageService
from . import theme as T
from .panel import Panel

ASSETS = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "assets")


class Bridge(QObject):
    snapshot = Signal(object)


def ring_icon(pct: Optional[float], color: QColor) -> QIcon:
    """Ícone da bandeja: anel com o % da sessão."""
    size = 64
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(T.BG)
    p.drawRoundedRect(QRectF(2, 2, 60, 60), 14, 14)
    r = QRectF(10, 10, 44, 44)
    p.setPen(QPen(T.LINE, 8, Qt.SolidLine, Qt.RoundCap))
    p.drawArc(r, 0, 360 * 16)
    if pct is not None and pct > 0:
        p.setPen(QPen(color, 8, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(r, 90 * 16, int(-360 * 16 * min(100.0, pct) / 100))
    p.setPen(T.FG)
    f = QFont("Segoe UI")
    f.setPixelSize(22 if pct is None or pct < 100 else 17)
    f.setBold(True)
    p.setFont(f)
    p.drawText(QRectF(0, 0, size, size), Qt.AlignCenter, "–" if pct is None else f"{pct:.0f}")
    p.end()
    return QIcon(pm)


class QtApp:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.svc = UsageService(cfg)
        self.snapshot: Optional[Snapshot] = None
        self.details = None
        self._levels = {}
        self._values = {}
        self._wake = threading.Event()
        self._stop = threading.Event()

        self.qapp = QApplication.instance() or QApplication(sys.argv)
        self.qapp.setQuitOnLastWindowClosed(False)
        self.qapp.setFont(T.font(10))       # fonte padrão via setFont (no QSS ela anularia os setFont() dos widgets)
        self.qapp.setStyleSheet(T.QSS)
        icon_path = os.path.join(ASSETS, "icone.ico" if os.name == "nt" else "icone.png")
        if os.path.exists(icon_path):
            self.qapp.setWindowIcon(QIcon(icon_path))

        self.panel = Panel(compact=bool(getattr(cfg, "compact", False)), scale=float(getattr(cfg, "scale", 1.0)))
        self._apply_window_flags()
        self.panel.setWindowOpacity(cfg.opacity)
        self.panel.refresh_requested.connect(self.refresh)
        self.panel.details_requested.connect(self.open_details)
        self.panel.settings_requested.connect(self.open_settings)
        self.panel.hide_requested.connect(self.hide_panel)
        self.panel.quit_requested.connect(self.quit)
        self.panel.moved.connect(self._save_pos)
        self.panel.compact_toggled.connect(self._save_compact)
        self.panel.scale_changed.connect(self._save_scale)
        self._place_panel()

        self.tray = None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = QSystemTrayIcon(ring_icon(None, T.FAINT))
            self.tray.setToolTip("TokenController")
            menu = QMenu()
            menu.addAction("Mostrar / esconder painel", self.toggle_panel)
            menu.addAction("Detalhes e gráficos", self.open_details)
            menu.addAction("Atualizar agora", self.refresh)
            menu.addAction("Configurações", self.open_settings)
            menu.addSeparator()
            menu.addAction("Sair", self.quit)
            self.tray.setContextMenu(menu)
            self.tray.activated.connect(
                lambda reason: self.toggle_panel() if reason == QSystemTrayIcon.Trigger else None)
            self.tray.show()
            self._tray_menu = menu

        self.bridge = Bridge()
        self.bridge.snapshot.connect(self._on_snapshot)
        threading.Thread(target=self._worker, daemon=True).start()
        self.tick = QTimer(interval=15_000, timeout=lambda: self._render(alerts=False))
        self.tick.start()
        self.panel.show()

    # ------------------------------------------------------------------ janela
    def _apply_window_flags(self):
        flags = Qt.FramelessWindowHint | Qt.Tool
        if self.cfg.always_on_top:
            flags |= Qt.WindowStaysOnTopHint
        visible = self.panel.isVisible()
        self.panel.setWindowFlags(flags)
        if visible:
            self.panel.show()

    def _place_panel(self):
        self.panel.adjustSize()
        screen = self.qapp.primaryScreen().availableGeometry()
        if self.cfg.x is not None and self.cfg.y is not None:
            x, y = int(self.cfg.x), int(self.cfg.y)
            # garante que continua visível se a resolução mudou
            if not any(s.availableGeometry().contains(x + 40, y + 40) for s in self.qapp.screens()):
                x, y = screen.right() - self.panel.width() - 10, screen.top() + 40
        else:
            x, y = screen.right() - self.panel.width() - 10, screen.top() + 40
        self.panel.move(x, y)

    def _save_pos(self, x, y):
        self.cfg.x, self.cfg.y = x, y
        self._save_cfg()

    def _save_scale(self, k):
        self.cfg.scale = k
        self._save_cfg()

    def _save_compact(self, compact):
        self.cfg.compact = compact
        self._save_cfg()
        if self.snapshot:
            self._render(alerts=False)

    def _save_cfg(self):
        try:
            self.cfg.save()
        except OSError:
            pass

    def toggle_panel(self):
        if self.panel.isVisible():
            self.hide_panel()
        else:
            self.panel.show()
            self.panel.raise_()

    def hide_panel(self):
        if self.tray is None:
            self.quit()
            return
        self.panel.hide()
        if not getattr(self, "_hint_shown", False):
            self._hint_shown = True
            self.tray.showMessage("TokenController", "Continuo aqui na bandeja. Clique no ícone para reabrir.",
                                  QSystemTrayIcon.Information, 4000)

    # ------------------------------------------------------------------ dados
    def _worker(self):
        while not self._stop.is_set():
            try:
                self.bridge.snapshot.emit(self.svc.snapshot())
            except Exception as exc:  # noqa: BLE001
                print("TokenController: erro ao ler dados:", exc, file=sys.stderr)
            self._wake.wait(timeout=self.cfg.refresh_seconds)
            self._wake.clear()

    def refresh(self):
        self.panel.status.setText("atualizando…")
        self.svc.force_refresh()
        self._wake.set()

    def _on_snapshot(self, snap: Snapshot):
        self.snapshot = snap
        self._render(alerts=True)
        if self.details is not None and self.details.isVisible():
            self.details.update_data(snap)

    def _render(self, alerts: bool):
        s = self.snapshot
        if s is None:
            return
        self.panel.render(s, self.cfg.warn_percent, self.cfg.crit_percent)
        p = s.plan
        if self.tray is not None:
            if p.ok:
                g = p.five_hour
                self.tray.setIcon(ring_icon(g.value, T.level_color(g.value, self.cfg.warn_percent, self.cfg.crit_percent)))
                self.tray.setToolTip(f"TokenController\nSessão: {p.five_hour.value:.0f}%  ·  Semana: {p.weekly.value:.0f}%")
            else:
                self.tray.setIcon(ring_icon(None, T.FAINT))
        if alerts and p.ok:
            self._check_alert("fh", "Sessão (5h)", p.five_hour.value)
            self._check_alert("sd", "Semana", p.weekly.value)

    def _check_alert(self, key, label, value):
        warn, crit = self.cfg.warn_percent, self.cfg.crit_percent
        level = 2 if value >= crit else 1 if value >= warn else 0
        prev, prev_v = self._levels.get(key), self._values.get(key)
        self._levels[key], self._values[key] = level, value
        if prev is None or not self.cfg.alerts or self.tray is None:
            return
        if level > prev:
            self.tray.showMessage(f"{label}: {value:.0f}% usado",
                                  "Nível crítico - considere pausar ou usar um modelo mais leve." if level == 2
                                  else "Você passou do nível de aviso.",
                                  QSystemTrayIcon.Warning if level == 2 else QSystemTrayIcon.Information, 8000)
        elif prev_v is not None and prev_v >= warn and value < 5:
            self.tray.showMessage(f"{label} renovada", "O limite voltou a zero.", QSystemTrayIcon.Information, 6000)

    # ------------------------------------------------------------------ janelas
    def open_details(self):
        from .details import DetailsWindow

        if self.details is None:
            self.details = DetailsWindow(self)
        if self.snapshot is not None:
            self.details.update_data(self.snapshot)
        self.details.show()
        self.details.raise_()
        self.details.activateWindow()

    def open_settings(self):
        from .settings import SettingsDialog

        SettingsDialog(self).exec()

    def apply_config(self, cfg: Config):
        self.cfg = cfg
        self.svc.apply_config(cfg)
        self._apply_window_flags()
        self.panel.setWindowOpacity(cfg.opacity)
        self._save_cfg()
        self.refresh()

    def quit(self):
        self._stop.set()
        self._wake.set()
        self.cfg.x, self.cfg.y = self.panel.x(), self.panel.y()
        self._save_cfg()
        if self.tray is not None:
            self.tray.hide()
        self.qapp.quit()

    def run(self) -> int:
        return self.qapp.exec()


def run() -> int:
    return QtApp(Config.load()).run()
