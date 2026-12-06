"""Colours, the stylesheet, and the user's appearance settings (accent, background, opacity).

Panels use semi-transparent colours, and the window paints the background image underneath,
so the image shows through as much as the panel opacity allows."""

from PySide6.QtGui import QColor

# The colour sets the Appearance page offers. Navy is the original; graphite is a neutral
# dark grey with thin borders on the panels.
_DARK = {"OK": "#7BD3A0", "FAIL": "#EF7D7D", "WARN": "#E8C27C", "KNOB": "#F2F2F5", "LIGHT": False}
_LIGHT = {"OK": "#23875A", "FAIL": "#CF4444", "WARN": "#A66A12", "KNOB": "#FFFFFF", "LIGHT": True}
PALETTES = {
    "navy": dict(_DARK, BG="#141B2D", PANEL="#1C2540", LINE="#2D3858", PICKED="#46557F",
                 TEXT="#E9E7F2", MUTED="#98A1BE", BORDER="", ON_ACCENT="#141B2D"),
    "graphite": dict(_DARK, BG="#0E1117", PANEL="#161B25", LINE="#262D3A", PICKED="#36435E",
                     TEXT="#E6EAF2", MUTED="#8B93A7", BORDER="#222936", ON_ACCENT="#0E1117"),
    "mocha": dict(_DARK, BG="#1A1512", PANEL="#251D19", LINE="#3A2E27", PICKED="#5A473B",
                  TEXT="#F2E9E1", MUTED="#B09E91", BORDER="", ON_ACCENT="#1A1512"),
    "ocean": dict(_DARK, BG="#0D1B1E", PANEL="#14282C", LINE="#213F43", PICKED="#2F5A5F",
                  TEXT="#E2F1EF", MUTED="#8DABA8", BORDER="", ON_ACCENT="#0D1B1E"),
    "paper": dict(_LIGHT, BG="#F3F1EC", PANEL="#FFFFFF", LINE="#E3DFD6", PICKED="#CDC6B8",
                  TEXT="#1F1E1C", MUTED="#6C675E", BORDER="#E3DFD6", ON_ACCENT="#1F1E1C"),
    "sky": dict(_LIGHT, BG="#EDF2F8", PANEL="#FFFFFF", LINE="#D8E1EC", PICKED="#B9CBE2",
                TEXT="#1A2330", MUTED="#5C697A", BORDER="#D8E1EC", ON_ACCENT="#1A2330"),
}
THEMES = list(PALETTES)

BG = "#141B2D"        # window base, deep indigo
PANEL = "#1C2540"     # panels and sidebar
LINE = "#2D3858"      # borders, inactive controls
PICKED = "#46557F"    # selected nav item or choice
TEXT = "#E9E7F2"
MUTED = "#98A1BE"
BORDER = ""           # a thin line round the panels, or none
ON_ACCENT = "#141B2D"  # text on an accent-coloured button
KNOB = "#F2F2F5"      # a switch's knob
LIGHT = False         # a light theme: no dark glow behind text
OK = "#7BD3A0"
FAIL = "#EF7D7D"
WARN = "#E8C27C"

ACCENTS = ["#F4B860", "#7AA2F7", "#9ECE6A", "#F7768E", "#BB9AF7", "#73DACA"]


def use_palette(name):
    """Make these module colours the palette's; widgets read them on every repaint."""
    globals().update(PALETTES.get(name, PALETTES["navy"]))


class Theme:
    """The live appearance. Widgets that paint themselves read it on every repaint."""

    def __init__(self):
        self.accent = ACCENTS[0]
        self.opacity = 82
        self.background = ""
        self.palette = "navy"

    def load(self, appearance):
        self.accent = appearance.get("accent") or ACCENTS[0]
        self.opacity = int(appearance.get("panel_opacity", 82))
        self.background = appearance.get("background") or ""
        self.palette = appearance.get("theme") if appearance.get("theme") in PALETTES else "navy"
        use_palette(self.palette)


current = Theme()


def rgba(color, alpha):
    c = QColor(color)
    return f"rgba({c.red()}, {c.green()}, {c.blue()}, {max(0.0, min(1.0, alpha)):.2f})"


def shade(color, factor):
    """Darker (factor < 1) or lighter (factor > 1) version of a colour."""
    c = QColor(color)
    return c.darker(int(100 / factor)).name() if factor < 1 else c.lighter(int(100 * factor)).name()


def stylesheet(lang):
    a = current.opacity / 100
    accent = current.accent
    family = '"Microsoft YaHei UI", "Segoe UI"' if lang == "zh" else '"Segoe UI", "Microsoft YaHei UI"'
    return f"""
* {{ font-family: {family}; font-size: 14px; color: {TEXT}; }}
QToolTip {{ background: {PANEL}; border: 1px solid {LINE}; padding: 4px; }}

QFrame#sidebar {{ background: {rgba(PANEL, min(1.0, a + 0.08))}; border: none; }}
QPushButton#nav {{ text-align: left; padding: 10px 14px; border: none; border-radius: 9px;
                   background: transparent; font-size: 15px; }}
QPushButton#nav:hover {{ background: {rgba(LINE, 0.7)}; }}
QPushButton#nav:checked {{ background: {rgba(PICKED, 0.95)}; }}
QFrame#topbar {{ background: {rgba(PANEL, min(1.0, a + 0.08))}; border: none;
                 {f"border-bottom: 1px solid {BORDER};" if BORDER else ""} }}
QWidget#catbar {{ background: {rgba(PANEL, a)}; border-radius: 14px;
                 {f"border: 1px solid {BORDER};" if BORDER else ""} }}
QPushButton#gtab {{ background: transparent; border: none; border-radius: 8px; padding: 6px 14px;
                   color: {MUTED}; }}
QPushButton#gtab:hover {{ background: transparent; color: {TEXT}; }}
QPushButton#gtab:checked {{ background: transparent; color: {TEXT}; font-weight: 600; }}
QPushButton#tab {{ background: transparent; border: none; border-radius: 10px; padding: 8px 18px;
                  color: {MUTED}; font-weight: 600; }}
QPushButton#tab:hover, QPushButton#tab:checked {{ background: transparent; color: {TEXT}; }}
QPushButton#cat {{ background: transparent; border: none; border-radius: 9px; padding: 10px 14px;
                  text-align: left; color: {MUTED}; }}
QPushButton#cat:hover {{ background: transparent; color: {TEXT}; }}
QPushButton#cat:checked {{ background: transparent; color: {TEXT}; font-weight: 600; }}

QFrame#panel {{ background: {rgba(PANEL, a)}; border-radius: 14px;
                {f"border: 1px solid {BORDER};" if BORDER else ""} }}
QFrame#setup {{ background: {rgba(PANEL, a)}; border-radius: 14px; border: 1px solid {rgba(accent, 0.55)}; }}
QFrame#bar {{ background: transparent; }}

QLabel#h1 {{ font-size: 26px; font-weight: 700; }}
QLabel#big {{ font-size: 32px; font-weight: 700; }}
QWidget#currentrow {{ background: {rgba(LINE, 0.75)}; border-radius: 10px; }}
QLabel#lookwarn {{ color: {WARN}; font-weight: 600; }}
QFrame#lookbox {{ background: {rgba(WARN, 0.10)}; border: 1px solid {rgba(WARN, 0.35)}; border-radius: 10px; }}
QFrame#failbox {{ background: {rgba(FAIL, 0.10)}; border: 1px solid {rgba(FAIL, 0.35)}; border-radius: 10px; }}
QLabel#h3 {{ font-size: 13px; font-weight: 600; }}
QPushButton#addtile {{ background: transparent; border: 1px dashed {LINE}; border-radius: 14px; color: {MUTED};
                      min-height: 96px; }}
QPushButton#addtile:hover {{ color: {TEXT}; border-color: {MUTED}; }}
QLabel#h2 {{ font-size: 16px; font-weight: 600; }}
QLabel#gamename {{ font-size: 16px; font-weight: 600; }}
QLabel#gamename[off="true"] {{ color: {MUTED}; }}
QLabel#muted {{ color: {MUTED}; font-size: 13px; }}
QLabel#hint {{ color: {MUTED}; font-size: 12px; }}
QLabel#error {{ color: {FAIL}; font-size: 12px; }}
QLabel#ok {{ color: {OK}; font-weight: 600; }}
QLabel#fail {{ color: {FAIL}; font-weight: 600; }}
QLabel#last_ok {{ color: {OK}; font-size: 13px; }}
QLabel#last_warn {{ color: {WARN}; font-size: 13px; }}
QLabel#last_fail {{ color: {FAIL}; font-size: 13px; }}
QLabel#off {{ color: {MUTED}; font-weight: 600; }}
QLabel#status {{ color: {MUTED}; font-size: 13px; }}
QLabel#status[kind="ok"] {{ color: {OK}; }}
QLabel#status[kind="fail"] {{ color: {FAIL}; }}
QLabel#status[kind="accent"] {{ color: {accent}; }}
QLabel#stepdone {{ color: {OK}; font-size: 14px; font-weight: 700; background: {rgba(LINE, 0.6)}; border-radius: 13px; }}
QLabel:disabled, QLabel#hint:disabled, QLabel#muted:disabled, QLabel#h2:disabled {{ color: {rgba(MUTED, 0.45)}; }}
QLabel#steptodo {{ color: {MUTED}; font-size: 13px; background: {rgba(LINE, 0.6)}; border-radius: 13px; }}
QLabel#stepnow {{ color: {ON_ACCENT}; font-size: 13px; font-weight: 700; background: {accent}; border-radius: 13px; }}
QLabel#h1small {{ font-size: 20px; font-weight: 700; }}

QPushButton {{ background: {rgba(LINE, 0.95)}; border: none; border-radius: 8px; padding: 7px 14px; }}
QPushButton:hover {{ background: {PICKED}; }}
QPushButton:pressed {{ background: {shade(PICKED, 0.85)}; padding-top: 8px; padding-bottom: 6px; }}
QPushButton#primary:pressed {{ background: {shade(accent, 0.8)}; padding-top: 9px; padding-bottom: 7px; }}
QPushButton#tab:pressed, QPushButton#cat:pressed, QPushButton#gtab:pressed, QPushButton#link:pressed,
QPushButton#move:pressed {{ background: transparent; }}
QFrame#tile {{ background: {rgba(PANEL, a)}; border-radius: 14px;
               border: 1px solid {BORDER if BORDER else "transparent"}; }}
QFrame#tile:hover {{ border: 1px solid {rgba(accent, 0.7)}; }}
QFrame#tile[drop="true"] {{ border: 2px dashed {accent}; }}
QPushButton:disabled {{ color: {MUTED}; background: {rgba(LINE, 0.5)}; }}
QPushButton#primary {{ background: {accent}; color: {ON_ACCENT}; font-weight: 700; padding: 8px 22px; }}
QPushButton#primary:hover {{ background: {shade(accent, 0.9)}; }}
QPushButton#danger {{ background: {FAIL}; color: {"#FFFFFF" if LIGHT else BG}; font-weight: 700; padding: 8px 22px; }}
QPushButton#fold {{ background: transparent; padding: 0; border-radius: 8px; text-align: left; }}
QPushButton#fold:hover {{ background: {rgba(LINE, 0.35)}; }}
QPushButton#fold:pressed {{ background: {rgba(LINE, 0.6)}; }}
QPushButton#link {{ background: transparent; color: {accent}; padding: 0; text-align: left; }}
QPushButton#link:hover {{ text-decoration: underline; }}
QPushButton#move {{ background: transparent; color: {MUTED}; padding: 0 4px; font-size: 13px; }}
QPushButton#move:hover {{ color: {TEXT}; }}
QPushButton#move:disabled {{ color: {rgba(MUTED, 0.25)}; }}
QPushButton#chip {{ background: {rgba(LINE, 0.95)}; border-radius: 11px; padding: 4px 12px; }}
QPushButton#chip:checked {{ background: {accent}; color: {ON_ACCENT}; font-weight: 600; }}
QPushButton#seg {{ background: {rgba(LINE, 0.95)}; border-radius: 0; padding: 6px 14px; }}
QPushButton#seg:checked {{ background: {PICKED}; color: {TEXT}; }}
QPushButton#swatch {{ border-radius: 13px; padding: 0; min-width: 28px; min-height: 28px;
                      max-width: 28px; max-height: 28px; }}
QPushButton#swatch:checked {{ border: 3px solid {TEXT}; }}

QLineEdit {{ background: {rgba(BG, 0.85)}; border: 1px solid {LINE}; border-radius: 8px;
             padding: 6px 10px; selection-background-color: {accent}; selection-color: {ON_ACCENT}; }}
QLineEdit:focus {{ border: 1px solid {accent}; }}
QLineEdit[error="true"] {{ border: 1px solid {FAIL}; }}

QCheckBox {{ spacing: 10px; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border-radius: 5px; border: 1px solid {LINE};
                        background: {rgba(BG, 0.7)}; }}
QCheckBox::indicator:checked {{ background: {accent}; border: 1px solid {accent}; }}

QSlider::groove:horizontal {{ height: 6px; background: {rgba(LINE, 0.95)}; border-radius: 3px; }}
QSlider::sub-page:horizontal {{ background: {accent}; border-radius: 3px; }}
QSlider::handle:horizontal {{ background: {TEXT}; width: 16px; height: 16px; margin: -5px 0; border-radius: 8px; }}
QSlider::sub-page:horizontal:disabled {{ background: {rgba(LINE, 0.95)}; }}
QSlider::handle:horizontal:disabled {{ background: {MUTED}; }}
QLineEdit:disabled {{ color: {MUTED}; background: {rgba(BG, 0.4)}; }}

QPlainTextEdit {{ background: {rgba(BG, min(1.0, a + 0.05))}; border: 1px solid {LINE}; border-radius: 10px;
                  padding: 8px; font-size: 13px; }}
QComboBox {{ background: {rgba(LINE, 0.95)}; border: none; border-radius: 8px; padding: 6px 12px; min-width: 60px; }}
QComboBox:hover {{ background: {PICKED}; }}
QComboBox::drop-down {{ border: none; width: 20px; }}
QComboBox QAbstractItemView {{ background: {PANEL}; border: 1px solid {LINE}; selection-background-color: {PICKED};
                               outline: none; }}

QScrollArea, QScrollArea > QWidget > QWidget, QStackedWidget {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 4px 2px; }}
QScrollBar::handle:vertical {{ background: {rgba(LINE, 0.95)}; border-radius: 4px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
"""
