"""Gera docs/painel.png e docs/painel-compacto.png com dados de DEMONSTRAÇÃO (não consulta o servidor).

    python tools/gerar_prints.py

Precisa da plataforma gráfica normal do Windows: com QT_QPA_PLATFORM=offscreen as fontes viram quadrados.
"""

import os
import random
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtCore import QElapsedTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from tokanner.service import Snapshot  # noqa: E402
from tokanner.sources.code_logs import CodeUsage, Entry  # noqa: E402
from tokanner.sources.codex_logs import CodexLimits, CodexUsage, CodexWindow  # noqa: E402
from tokanner.sources.api import CreditRow  # noqa: E402
from tokanner.sources.desktop import FIVE_HOURS_MS, WEEK_MS, Gauge, PlanStatus  # noqa: E402


def demo_snapshot() -> Snapshot:
    now = time.time()
    now_ms = int(now * 1000)
    five = Gauge(value=62.0, reset_at=now_ms + (1 * 60 + 48) * 60_000, reset_exact=True)
    five.project(burn_per_hour=27.0, read_at_ms=now_ms - 40_000)        # ~1h24 até 100%: aviso aparece
    week = Gauge(value=38.0, reset_at=now_ms + int(3.6 * 86400 * 1000), reset_exact=True)
    week.pace = week.value - (1.0 - (week.reset_at - now_ms) / WEEK_MS) * 100.0
    five.window_ms, week.window_ms = FIVE_HOURS_MS, WEEK_MS
    plan = PlanStatus(ok=True, source="servidor", updated_at=now_ms - 40_000, five_hour=five, weekly=week)
    plan.credits = [CreditRow("Crédito promocional", 23.58, 500.0, "USD", week.reset_at)]

    rnd = random.Random(7)
    entries = []
    for i in range(180):                                               # respostas ao longo do dia
        ts = now - rnd.uniform(0, 9 * 3600)
        entries.append(Entry(ts=ts, model="claude-opus-5-5" if i % 3 else "claude-sonnet-5-5",
                             project="meu-projeto", input=rnd.randint(200, 2_000),
                             output=rnd.randint(300, 4_000), cache_write=rnd.randint(0, 20_000),
                             cache_read=rnd.randint(50_000, 400_000)))
    code = CodeUsage(entries=sorted(entries, key=lambda e: e.ts), scanned_at=now)
    return Snapshot(plan=plan, code=code, taken_at=now, codex=demo_codex(now, rnd))


def demo_codex(now: float, rnd: random.Random) -> CodexUsage:
    limits = CodexLimits(plan="plus", read_at=now - 7 * 60, windows=[
        CodexWindow(label="5h", percent=41.0, window_minutes=300, resets_at=now + 2.3 * 3600),
        CodexWindow(label="semana", percent=18.0, window_minutes=10080, resets_at=now + 4.2 * 86400)])
    entries = []
    for _ in range(46):
        ts = now - rnd.uniform(0, 6 * 3600)
        cached = rnd.randint(20_000, 90_000)
        entries.append(Entry(ts=ts, model="gpt-5.5", project="meu-projeto", input=rnd.randint(500, 6_000),
                             output=rnd.randint(200, 2_500), cache_write=0, cache_read=cached))
    return CodexUsage(entries=sorted(entries, key=lambda e: e.ts), scanned_at=now, limits=limits)


def settle(qapp, ms: int = 1500) -> None:
    """Deixa as animações dos anéis terminarem antes do print."""
    t = QElapsedTimer()
    t.start()
    while t.elapsed() < ms:
        qapp.processEvents()
        time.sleep(0.01)


def main() -> int:
    qapp = QApplication(sys.argv)
    from tokanner.ui.qt import theme as T
    from tokanner.ui.qt.panel import Panel

    qapp.setFont(T.font(10))
    qapp.setStyleSheet(T.QSS)
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "docs")    # pasta opcional (prévia)
    os.makedirs(out, exist_ok=True)
    snap = demo_snapshot()
    only_codex = Snapshot(plan=PlanStatus(error="Claude não encontrado nesta máquina"), code=CodeUsage(),
                          taken_at=snap.taken_at, codex=snap.codex, show_claude=False)
    for compact, s, ais, name in ((False, snap, ["claude"], "painel.png"),
                                  (True, snap, ["claude", "codex"], "painel-compacto.png"),
                                  (False, only_codex, ["codex"], "painel-so-codex.png"),
                                  (True, snap, ["claude"], "painel-compacto-uma-ia.png")):
        p = Panel(compact=compact, scale=1.0, ais=ais)
        p.render(s, 70, 90)
        p.move(200, 200)
        p.show()
        settle(qapp)
        path = os.path.join(out, name)
        p.grab().save(path)
        p.close()
        print("ok:", path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
