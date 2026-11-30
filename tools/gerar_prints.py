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

from tokencontroller.service import Snapshot  # noqa: E402
from tokencontroller.sources.code_logs import CodeUsage, Entry  # noqa: E402
from tokencontroller.sources.desktop import WEEK_MS, Gauge, PlanStatus  # noqa: E402


def demo_snapshot() -> Snapshot:
    now = time.time()
    now_ms = int(now * 1000)
    five = Gauge(value=62.0, reset_at=now_ms + (1 * 60 + 48) * 60_000, reset_exact=True)
    five.project(burn_per_hour=27.0, read_at_ms=now_ms - 40_000)        # ~1h24 até 100%: aviso aparece
    week = Gauge(value=38.0, reset_at=now_ms + int(3.6 * 86400 * 1000), reset_exact=True)
    week.pace = week.value - (1.0 - (week.reset_at - now_ms) / WEEK_MS) * 100.0
    plan = PlanStatus(ok=True, source="servidor", updated_at=now_ms - 40_000, five_hour=five, weekly=week)

    rnd = random.Random(7)
    entries = []
    for i in range(180):                                               # respostas ao longo do dia
        ts = now - rnd.uniform(0, 9 * 3600)
        entries.append(Entry(ts=ts, model="claude-opus-5-5" if i % 3 else "claude-sonnet-5-5",
                             project="meu-projeto", input=rnd.randint(200, 2_000),
                             output=rnd.randint(300, 4_000), cache_write=rnd.randint(0, 20_000),
                             cache_read=rnd.randint(50_000, 400_000)))
    code = CodeUsage(entries=sorted(entries, key=lambda e: e.ts), scanned_at=now)
    return Snapshot(plan=plan, code=code, taken_at=now)


def settle(qapp, ms: int = 1500) -> None:
    """Deixa as animações dos anéis terminarem antes do print."""
    t = QElapsedTimer()
    t.start()
    while t.elapsed() < ms:
        qapp.processEvents()
        time.sleep(0.01)


def main() -> int:
    qapp = QApplication(sys.argv)
    from tokencontroller.ui.qt import theme as T
    from tokencontroller.ui.qt.panel import Panel

    qapp.setFont(T.font(10))
    qapp.setStyleSheet(T.QSS)
    out = os.path.join(ROOT, "docs")
    os.makedirs(out, exist_ok=True)
    snap = demo_snapshot()
    for compact, name in ((False, "painel.png"), (True, "painel-compacto.png")):
        p = Panel(compact=compact, scale=1.0)
        p.render(snap, 70, 90)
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
