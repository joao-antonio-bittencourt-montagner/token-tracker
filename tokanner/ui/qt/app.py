"""Aplicativo Qt: painel + bandeja + notificações + thread de leitura."""

from __future__ import annotations

import getpass
import logging
import os
import re
import signal
import subprocess
import sys
import threading
import time
from typing import Optional

from PySide6.QtCore import QObject, QRectF, Qt, QtMsgType, QTimer, QUrl, Signal, qInstallMessageHandler
from PySide6.QtGui import QAction, QColor, QDesktopServices, QFont, QIcon, QPainter, QPen, QPixmap
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from ...core import autostart, log, paths
from ...core.config import Config
from ...core.paths import resource
from ...service import Snapshot, UsageService, selected_ais
from . import theme as T
from .panel import Panel

_log = log.get(__name__)
_log_qt = log.get("tokanner.qt")

# Canal local (named pipe no Windows) para manter uma cópia só por usuário. Nada sai da máquina.
INSTANCE_KEY = "Tokanner-" + re.sub(r"\W", "_", getpass.getuser())
LEGACY_INSTANCE_KEY = "TokenController-" + re.sub(r"\W", "_", getpass.getuser())   # cópias da versão 1.2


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
        icon_path = resource("icone.ico" if os.name == "nt" else "icone.png")
        if os.path.exists(icon_path):
            self.qapp.setWindowIcon(QIcon(icon_path))

        self.panel = Panel(compact=bool(getattr(cfg, "compact", False)), scale=float(getattr(cfg, "scale", 1.0)),
                           ais=selected_ais(cfg))
        self._apply_window_flags()
        self.panel.setWindowOpacity(cfg.opacity)
        self.panel.refresh_requested.connect(self.refresh)
        self.panel.details_requested.connect(self.open_details)
        self.panel.settings_requested.connect(self.open_settings)
        self.panel.hide_requested.connect(lambda: self.hide_panel("botão/menu do painel"))
        self.panel.quit_requested.connect(self.quit)
        self.panel.moved.connect(self._save_pos)
        self.panel.compact_toggled.connect(self._save_compact)
        self.panel.scale_changed.connect(self._save_scale)
        self.panel.ais_changed.connect(self.set_ais)
        self._place_panel()

        self.tray = None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = QSystemTrayIcon(ring_icon(None, T.FAINT))
            self.tray.setToolTip("Tokanner")
            menu = QMenu()
            menu.addAction("Mostrar / esconder painel", lambda: self.toggle_panel("menu da bandeja"))
            menu.addAction("Detalhes e gráficos", self.open_details)
            menu.addAction("Atualizar agora", self.refresh)
            menu.addAction("Configurações", self.open_settings)
            menu.addAction("Abrir log", self.open_log)
            menu.addSeparator()
            menu.addAction("Sair", self.quit)
            self.tray.setContextMenu(menu)
            self.tray.activated.connect(
                lambda reason: self.toggle_panel("clique no ícone da bandeja")
                if reason == QSystemTrayIcon.Trigger else None)
            self.tray.show()
            self._tray_menu = menu

        self.bridge = Bridge()
        self.bridge.snapshot.connect(self._on_snapshot)
        threading.Thread(target=self._worker, daemon=True).start()
        self.tick = QTimer(interval=15_000, timeout=lambda: self._render(alerts=False))
        self.tick.start()
        self._watch_screens()
        self._listen_for_instances()
        # Windows encerrando a sessão (desligar/sair): fecha sem passar por quit(), então registra aqui
        self.qapp.commitDataRequest.connect(lambda *_: _log.info("Windows está encerrando a sessão (desligar/sair)"))
        self.panel.visibility_reason = "abertura do app"
        self.panel.show()

    # ------------------------------------------------------------------ janela
    def _apply_window_flags(self):
        flags = Qt.FramelessWindowHint | Qt.Tool
        if self.cfg.always_on_top:
            flags |= Qt.WindowStaysOnTopHint
        visible = self.panel.isVisible()
        self.panel.visibility_reason = "silencioso"
        self.panel.setWindowFlags(flags)       # esconde a janela por dentro
        if visible:
            self.panel.visibility_reason = "silencioso"
            self.panel.show()
        self.panel.visibility_reason = None

    def _place_panel(self):
        self.panel.adjustSize()
        screen = self.qapp.primaryScreen().availableGeometry()
        if self.cfg.x is not None and self.cfg.y is not None:
            x, y = int(self.cfg.x), int(self.cfg.y)
        else:
            x, y = screen.right() - self.panel.width() - 10, screen.top() + 40
        self.panel.move(x, y)
        # posição salva pode ter ficado fora da tela ou sobre a barra de tarefas (resolução, monitor desligado...)
        if self.panel.keep_on_screen():
            self._save_pos(self.panel.x(), self.panel.y())

    def _watch_screens(self):
        """Monitor desligado/ligado ou barra de tarefas mudou de tamanho/lugar: reencaixa o painel."""
        def refit(*_):
            if self.panel.keep_on_screen():
                self._save_pos(self.panel.x(), self.panel.y())

        def watch(s):
            s.availableGeometryChanged.connect(lambda *_: QTimer.singleShot(0, refit))

        for s in self.qapp.screens():
            watch(s)
        self.qapp.screenAdded.connect(watch)
        self.qapp.screenRemoved.connect(lambda *_: QTimer.singleShot(0, refit))

    def _listen_for_instances(self):
        """Uma cópia aberta depois conecta aqui: esta responde com o PID, salva o estado e se fecha."""
        self._ipc = QLocalServer()
        QLocalServer.removeServer(INSTANCE_KEY)          # sobra de execução anterior (Linux/macOS)
        if not self._ipc.listen(INSTANCE_KEY):
            _log.warning("Não foi possível escutar %s (%s); abrir de novo não fechará esta cópia",
                         INSTANCE_KEY, self._ipc.errorString())
            return

        def on_connection():
            conn = self._ipc.nextPendingConnection()
            if conn is None:
                return
            _log.info("Outra cópia foi aberta: esta (PID %d) vai fechar", os.getpid())
            conn.write(str(os.getpid()).encode())
            conn.flush()
            conn.waitForBytesWritten(500)
            self._ipc.close()            # para de aceitar conexões; a nova cópia passa a escutar
            QTimer.singleShot(0, self.quit)

        self._ipc.newConnection.connect(on_connection)

    def _save_pos(self, x, y):
        self.cfg.x, self.cfg.y = x, y
        self._save_cfg()

    def _save_scale(self, k):
        self.cfg.scale = k
        self._save_cfg()

    def set_ais(self, ais):
        """Troca as IAs exibidas: salva, ajusta o painel e relê os dados (só das IAs escolhidas)."""
        self.cfg.ais = list(ais)
        self._save_cfg()
        self.panel.set_ais(selected_ais(self.cfg))
        if self.panel.isVisible() and self.panel.keep_on_screen():
            self._save_pos(self.panel.x(), self.panel.y())
        self.panel.status.setText("atualizando…")
        self._wake.set()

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

    def toggle_panel(self, reason: str = "app"):
        if self.panel.isVisible():
            self.hide_panel(reason)
        else:
            self.show_panel(reason)

    def show_panel(self, reason: str = "app"):
        self.panel.visibility_reason = reason
        self.panel.show()
        self.panel.keep_on_screen()
        self.panel.raise_()
        self.panel.activateWindow()

    def hide_panel(self, reason: str = "app"):
        if self.tray is None:
            self.quit()
            return
        self.panel.visibility_reason = reason
        self.panel.hide()
        if not getattr(self, "_hint_shown", False):
            self._hint_shown = True
            self.tray.showMessage("Tokanner", "Continuo aqui na bandeja. Clique no ícone para reabrir.",
                                  QSystemTrayIcon.Information, 4000)

    # ------------------------------------------------------------------ dados
    def _worker(self):
        while not self._stop.is_set():
            try:
                self.bridge.snapshot.emit(self.svc.snapshot())
            except Exception:  # noqa: BLE001 - nunca derrubar o painel por causa de uma leitura
                _log.exception("Erro ao ler dados")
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
        cx_wins = s.codex.limits.windows if s.codex is not None and s.codex.limits else []
        ag_wins = s.antigravity.limits.windows if s.antigravity is not None and s.antigravity.limits else []
        if self.tray is not None:
            tip = ["Tokanner"]
            if p.ok and s.show_claude:
                tip.append(f"Claude · sessão {p.five_hour.value:.0f}%  ·  semana {p.weekly.value:.0f}%")
            if cx_wins:
                tip.append("Codex · " + "  ·  ".join(f"{w.label} {w.percent:.0f}%" for w in cx_wins))
            if ag_wins:
                tip.append("Antigravity · " + "  ·  ".join(f"{w.label} {w.percent:.0f}%" for w in ag_wins))
            # o anel da bandeja mostra a 1ª IA exibida
            first_ai = selected_ais(self.cfg)[0]
            if first_ai == "claude" and p.ok:
                v = p.five_hour.value
            elif first_ai == "codex" and cx_wins:
                v = cx_wins[0].percent
            elif first_ai == "antigravity" and ag_wins:
                v = ag_wins[0].percent
            else:
                v = None
            self.tray.setIcon(ring_icon(v, T.FAINT if v is None else
                                        T.level_color(v, self.cfg.warn_percent, self.cfg.crit_percent)))
            self.tray.setToolTip("\n".join(tip))
        if alerts and p.ok and s.show_claude:
            self._check_alert("fh", "Sessão (5h)", p.five_hour.value)
            self._check_alert("sd", "Semana", p.weekly.value)
        if alerts:
            for i, w in enumerate(cx_wins[:2]):
                self._check_alert(f"cx{i}", f"Codex ({w.label})", w.percent)
            for i, w in enumerate(ag_wins[:2]):
                self._check_alert(f"ag{i}", f"Antigravity ({w.label})", w.percent)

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

    def open_log(self):
        path = log.log_path()
        if not os.path.exists(path):
            open(path, "a", encoding="utf-8").close()
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    def open_settings(self):
        from .settings import SettingsDialog

        SettingsDialog(self).exec()

    def apply_config(self, cfg: Config):
        self.cfg = cfg
        self.svc.apply_config(cfg)
        self._apply_window_flags()
        self.panel.setWindowOpacity(cfg.opacity)
        self.panel.set_ais(selected_ais(cfg))
        self._save_cfg()
        self.refresh()

    def quit(self):
        _log.info("Encerrando (PID %d, painel %s)", os.getpid(),
                  "visível" if self.panel.isVisible() else "escondido na bandeja")
        self.panel.visibility_reason = "encerrando"
        self._stop.set()
        self._wake.set()
        self.cfg.x, self.cfg.y = self.panel.x(), self.panel.y()
        self._save_cfg()
        if self.tray is not None:
            self.tray.hide()
        self.qapp.quit()

    def run(self) -> int:
        return self.qapp.exec()


def _close_running_instances(max_rounds: int = 10) -> int:
    """Fecha toda cópia do Tokanner que estiver aberta. Devolve quantas foram fechadas.

    Cada cópia responde com o PID e sai sozinha (salvando a posição). Se não sair em ~3 s
    (travada), o processo é encerrado à força.
    """
    closed = 0
    for key in (INSTANCE_KEY, LEGACY_INSTANCE_KEY):
        closed += _close_on(key, max_rounds)
    return closed


def _close_on(key: str, max_rounds: int) -> int:
    closed = 0
    for _ in range(max_rounds):
        sock = QLocalSocket()
        sock.connectToServer(key)
        if not sock.waitForConnected(500):
            break                                   # ninguém escutando: não há outra cópia
        pid = None
        if sock.waitForReadyRead(1500):
            try:
                pid = int(bytes(sock.readAll()).decode().strip())
            except ValueError:
                pid = None
        sock.disconnectFromServer()
        if pid is not None and pid != os.getpid():
            if _wait_exit(pid, 3.0):
                _log.info("Cópia anterior (PID %d) fechou sozinha", pid)
            else:
                _log.warning("Cópia anterior (PID %d) não fechou em 3 s; encerrando à força", pid)
                _kill(pid)
                _wait_exit(pid, 2.0)
        else:
            _log.warning("Cópia anterior não respondeu com o PID (pode estar travada)")
        closed += 1
    return closed


def _pid_alive(pid: int) -> bool:
    if os.name == "nt":
        import ctypes

        k32 = ctypes.windll.kernel32
        h = k32.OpenProcess(0x1000 | 0x00100000, False, pid)   # QUERY_LIMITED_INFORMATION | SYNCHRONIZE
        if not h:
            return False
        try:
            return k32.WaitForSingleObject(h, 0) == 0x102           # WAIT_TIMEOUT = ainda rodando
        finally:
            k32.CloseHandle(h)
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _wait_exit(pid: int, timeout: float) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if not _pid_alive(pid):
            return True
        time.sleep(0.1)
    return not _pid_alive(pid)


def _kill(pid: int) -> None:
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        else:
            os.kill(pid, signal.SIGKILL)
    except OSError:
        pass


def _qt_message(mode, _context, message):
    """Avisos internos do Qt (sem console no pythonw) vão para o log."""
    level = {QtMsgType.QtDebugMsg: logging.DEBUG, QtMsgType.QtInfoMsg: logging.INFO,
             QtMsgType.QtWarningMsg: logging.WARNING}.get(mode, logging.ERROR)
    _log_qt.log(level, "%s", message)


def _migrate_autostart():
    try:
        return autostart.migrate_legacy()
    except OSError as exc:
        return f"Não foi possível migrar o 'abrir com o Windows': {exc}"


def run() -> int:
    qInstallMessageHandler(_qt_message)
    QApplication.instance() or QApplication(sys.argv)
    _close_running_instances()                      # a cópia nova sempre substitui as antigas
    for note in (paths.finish_legacy_migration(), _migrate_autostart()):
        if note:
            _log.info("%s", note)
    _log.info("Painel aberto (PID %d)", os.getpid())
    code = QtApp(Config.load()).run()
    _log.info("Painel fechado (código %s)", code)
    return code
