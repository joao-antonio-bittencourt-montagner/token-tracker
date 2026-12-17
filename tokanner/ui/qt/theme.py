"""Paleta, fontes e folha de estilo (QSS). Mude aqui para trocar o visual inteiro."""

from PySide6.QtGui import QColor, QFont

BG = QColor("#16161a")          # fundo do cartão
BG_2 = QColor("#1e1e24")        # superfícies internas
LINE = QColor("#2c2c35")        # trilhos e divisórias
FG = QColor("#f2f2f5")
MUTED = QColor("#8b8b98")
FAINT = QColor("#5c5c68")
ACCENT = QColor("#d97757")      # laranja
CODEX = QColor("#5eead4")       # verde-água: marca a seção do Codex / ChatGPT
ANTIGRAVITY = QColor("#818cf8") # índigo: marca a seção do Antigravity / Gemini
OK = QColor("#4ade80")
WARN = QColor("#fbbf24")
CRIT = QColor("#f87171")
BLUE = QColor("#60a5fa")

FAMILY = "Segoe UI Variable Text"
FAMILY_DISPLAY = "Segoe UI Variable Display"


def font(size: float, weight: QFont.Weight = QFont.Normal, display: bool = False) -> QFont:
    f = QFont(FAMILY_DISPLAY if display else FAMILY)
    f.setFamilies([FAMILY_DISPLAY if display else FAMILY, "Segoe UI", "Inter", "DejaVu Sans", "Sans Serif"])
    f.setPointSizeF(size)
    f.setWeight(weight)
    f.setHintingPreference(QFont.PreferNoHinting)
    return f


def font_px(px: float, weight: QFont.Weight = QFont.Normal, display: bool = False) -> QFont:
    """Fonte em pixels (para desenhos que escalam com o tamanho do widget)."""
    f = font(10, weight, display)
    f.setPixelSize(max(6, int(round(px))))
    return f


def level_color(value: float, warn: float, crit: float) -> QColor:
    if value >= crit:
        return CRIT
    if value >= warn:
        return WARN
    return OK


def mix(a: QColor, b: QColor, t: float) -> QColor:
    t = max(0.0, min(1.0, t))
    return QColor(int(a.red() + (b.red() - a.red()) * t), int(a.green() + (b.green() - a.green()) * t),
                  int(a.blue() + (b.blue() - a.blue()) * t), int(a.alpha() + (b.alpha() - a.alpha()) * t))


def css(c: QColor) -> str:
    return c.name()


QSS = f"""
* {{ color: {FG.name()}; }}
QDialog, QWidget#Page {{ background: {BG.name()}; }}
QLabel[muted="true"] {{ color: {MUTED.name()}; }}
QLabel[faint="true"] {{ color: {FAINT.name()}; }}
QLabel[h1="true"] {{ font-size: 15pt; font-weight: 600; }}
QLabel[h2="true"] {{ font-size: 11pt; font-weight: 600; }}
QFrame#Card {{ background: {BG_2.name()}; border: 1px solid {LINE.name()}; border-radius: 12px; }}
QTabWidget::pane {{ border: none; }}
QTabBar::tab {{ background: transparent; color: {MUTED.name()}; padding: 8px 14px; margin-right: 4px;
               border-bottom: 2px solid transparent; font-weight: 600; }}
QTabBar::tab:selected {{ color: {FG.name()}; border-bottom: 2px solid {ACCENT.name()}; }}
QTabBar::tab:hover {{ color: {FG.name()}; }}
QTableWidget {{ background: transparent; border: none; gridline-color: transparent;
               selection-background-color: {LINE.name()}; }}
QTableWidget::item {{ padding: 4px 8px; border-bottom: 1px solid {LINE.name()}; }}
QHeaderView::section {{ background: transparent; color: {MUTED.name()}; border: none; padding: 6px 8px;
                       font-size: 8.5pt; font-weight: 600; }}
QPushButton {{ background: {LINE.name()}; border: none; border-radius: 8px; padding: 7px 14px; }}
QPushButton:hover {{ background: #383843; }}
QPushButton[primary="true"] {{ background: {ACCENT.name()}; color: #1a1a1a; font-weight: 600; }}
QPushButton[primary="true"]:hover {{ background: #e48a6c; }}
QPushButton[chip="true"] {{ background: transparent; color: {MUTED.name()}; padding: 4px 10px; border-radius: 12px; }}
QPushButton[chip="true"]:checked {{ background: {LINE.name()}; color: {FG.name()}; }}
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {{ background: {BG_2.name()}; border: 1px solid {LINE.name()};
               border-radius: 8px; padding: 6px 8px; }}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {{ border-color: {ACCENT.name()}; }}
QComboBox QAbstractItemView {{ background: {BG_2.name()}; border: 1px solid {LINE.name()}; selection-background-color: {LINE.name()}; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 4px; border: 1px solid {FAINT.name()}; background: {BG_2.name()}; }}
QCheckBox::indicator:checked {{ background: {ACCENT.name()}; border-color: {ACCENT.name()}; }}
QSlider::groove:horizontal {{ height: 4px; background: {LINE.name()}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {ACCENT.name()}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {FG.name()}; width: 14px; height: 14px; margin: -5px 0; border-radius: 7px; }}
QScrollBar:vertical {{ background: transparent; width: 8px; margin: 2px; }}
QScrollBar:horizontal {{ background: transparent; height: 8px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {LINE.name()}; border-radius: 3px; min-height: 24px; }}
QScrollBar::handle:horizontal {{ background: {LINE.name()}; border-radius: 3px; min-width: 24px; }}
QScrollBar::handle:hover {{ background: #3d3d48; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}
QAbstractScrollArea::corner {{ background: transparent; }}
QMenu {{ background: {BG_2.name()}; border: 1px solid {LINE.name()}; border-radius: 10px; padding: 6px; }}
QMenu::item {{ padding: 7px 22px 7px 12px; border-radius: 6px; }}
QMenu::item:selected {{ background: {LINE.name()}; }}
QMenu::separator {{ height: 1px; background: {LINE.name()}; margin: 4px 8px; }}
QToolTip {{ background: {BG_2.name()}; color: {FG.name()}; border: 1px solid {LINE.name()}; padding: 6px; border-radius: 6px; }}
"""
