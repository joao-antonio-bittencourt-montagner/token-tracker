"""Cores e fontes. Mude aqui para trocar o visual inteiro."""

BG = "#1c1c20"
PANEL = "#26262c"
FG = "#ececef"
MUTED = "#9b9ba5"
GRID = "#3a3a42"
ACCENT = "#d97757"     # laranja
OK = "#4fb07c"
WARN = "#e2b340"
CRIT = "#e05555"
SERIES_5H = "#d97757"
SERIES_WEEK = "#6aa5e8"

FONT = ("Segoe UI", 9)
FONT_SMALL = ("Segoe UI", 8)
FONT_BOLD = ("Segoe UI Semibold", 9)
FONT_BIG = ("Segoe UI Semibold", 13)


def level_color(value: float, warn: float, crit: float) -> str:
    if value >= crit:
        return CRIT
    if value >= warn:
        return WARN
    return OK
