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


def window_now(elapsed_ms: Optional[int], window_ms: Optional[int]) -> str:
    """Onde estamos na janela: 'agora: 1h 06min de 5h' ou, em janelas de dias, 'agora: dia 7 de 7'."""
    if elapsed_ms is None or not window_ms:
        return ""
    day = 86400 * 1000
    if window_ms >= 2 * day:
        total = int(round(window_ms / day))
        return f"agora: dia {min(total, int(elapsed_ms // day) + 1)} de {total}"
    total_h = window_ms / 3600000
    return f"agora: {duration(elapsed_ms)} de {total_h:g}h"


def money(value: Optional[float], currency: str = "USD") -> str:
    """23.58 -> '$23.58' (US$ como o site mostra; outras moedas com o código na frente)."""
    if value is None:
        return "?"
    txt = f"{value:,.2f}" if abs(value - round(value)) > 0.004 else f"{value:,.0f}"
    return ("$" + txt) if (currency or "USD").upper() == "USD" else f"{currency.upper()} {txt}"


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
