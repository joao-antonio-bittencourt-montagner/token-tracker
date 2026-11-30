"""Formatação em português."""

from __future__ import annotations

from typing import Optional


def duration(ms: Optional[int]) -> str:
    if ms is None:
        return "?"
    s = max(0, int(ms) // 1000)
    d, s = divmod(s, 86400)
    h, s = divmod(s, 3600)
    m = s // 60
    if d:
        return f"{d}d {h}h"
    if h:
        return f"{h}h {m:02d}min"
    return f"{m}min"


_DIAS = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]


def when(epoch_ms: Optional[int]) -> str:
    """Dia da semana + hora local, ex.: 'qua 14:30'."""
    if epoch_ms is None:
        return "?"
    from datetime import datetime

    d = datetime.fromtimestamp(epoch_ms / 1000)
    return f"{_DIAS[d.weekday()]} {d:%H:%M}"


def age(seconds: Optional[float]) -> str:
    if seconds is None:
        return "nunca"
    if seconds < 90:
        return f"há {int(seconds)}s"
    m = int(seconds // 60)
    if m < 90:
        return f"há {m} min"
    h = m // 60
    if h < 48:
        return f"há {h} h"
    return f"há {h // 24} dias"


def tokens(n: int) -> str:
    """1234 -> 1,2 mil ; 3_400_000 -> 3,4 mi"""
    n = int(n)
    if n < 1000:
        return str(n)
    if n < 1_000_000:
        return f"{n / 1000:.1f} mil".replace(".", ",")
    if n < 1_000_000_000:
        return f"{n / 1_000_000:.2f} mi".replace(".", ",")
    return f"{n / 1_000_000_000:.2f} bi".replace(".", ",")


def pct(v: float) -> str:
    return f"{v:.0f}%"


def signed_pct(v: Optional[float]) -> str:
    if v is None:
        return "?"
    return f"{v:+.0f} pts"
