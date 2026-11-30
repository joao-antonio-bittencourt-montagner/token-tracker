"""Funções de data/hora compartilhadas."""

from __future__ import annotations

from datetime import datetime


def start_of_today(now: float) -> float:
    """Timestamp da meia-noite (hora local) do dia de `now`."""
    d = datetime.fromtimestamp(now)
    return d.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
