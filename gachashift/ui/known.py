"""Known issues in the App: a line on Home while there are any, and a small window that
shows each new one once (what the report will show, and whether anything needs doing)."""

import datetime
import webbrowser

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QFrame, QHBoxLayout, QLayout, QVBoxLayout

from ..knownissues import of_game
from ..toolupdate import TOOL_NAMES
from ..winutil import plain_name
from . import theme
from .widgets import button, label, panel

DIALOG_WIDTH = 500
DIALOG_MARGIN, BOX_MARGIN = 22, 14


def plain(text, name=None, wrap=True):
    """A label for text that came from the list on GitHub: shown as written, never as markup."""
    widget = label(text, name, wrap=wrap)
    widget.setTextFormat(Qt.PlainText)
    return widget


def words(app, issue, part):
    return issue[part].get(app.lang) or issue[part]["en"]


def where(app, issue):
    return plain_name(issue["game"], app.lang) if issue["game"] else "Gachashift"


def headline(app, issue):
    return f"{where(app, issue)} · {words(app, issue, 'title')}"


def small_print(app, issue):
    """'ok-ww · since 12-24': whose problem it is and how long it has been there."""
    parts = [TOOL_NAMES[issue["game"]]] if issue["game"] in TOOL_NAMES else []
    if issue["since"]:
        day = datetime.date.fromisoformat(issue["since"])
        parts.append(app.tr("known.since", date=f"{day:%m-%d}"))
    return " · ".join(parts)


def issue_box(app, issue, width):
    """One issue in full: which game, what shows, what (if anything) to do. The wrapped lines
    are given their width, so the window can work out how tall they come."""
    frame = QFrame()
    frame.setObjectName("lookbox")
    col = QVBoxLayout(frame)
    col.setContentsMargins(BOX_MARGIN, 10, BOX_MARGIN, 10)
    col.setSpacing(6)
    for line in (plain(headline(app, issue), "h3"), plain(words(app, issue, "text"))):
        line.setFixedWidth(width - 2 * BOX_MARGIN)
        col.addWidget(line)
    foot = QHBoxLayout()
    foot.addWidget(plain(small_print(app, issue), "hint", wrap=False), 1)
    if issue["link"]:
        foot.addWidget(button(app.tr("known.link"), "link", lambda _=False, link=issue["link"]: webbrowser.open(link)))
    col.addLayout(foot)
    return frame


def dialog(app, issues):
    """The small window. It is opened, not run: the app behind it keeps working."""
    window = QDialog(app)
    window.setWindowTitle("Gachashift")
    window.setStyleSheet(f"QDialog {{ background: {theme.BG}; }}")
    window.setAttribute(Qt.WA_DeleteOnClose)
    inside = DIALOG_WIDTH - 2 * DIALOG_MARGIN
    col = QVBoxLayout(window)
    col.setContentsMargins(DIALOG_MARGIN, 18, DIALOG_MARGIN, 18)
    col.setSpacing(12)
    col.setSizeConstraint(QLayout.SetFixedSize)   # as tall as what it says, no taller
    col.addWidget(label(app.tr("known.title"), "h2"))
    intro = label(app.tr("known.intro"), "hint", wrap=True)
    intro.setFixedWidth(inside)
    col.addWidget(intro)
    for issue in issues:
        col.addWidget(issue_box(app, issue, inside))
    row = QHBoxLayout()
    row.addStretch()
    row.addWidget(button(app.tr("known.ok"), "primary", window.accept))
    col.addLayout(row)
    return window


def home_card(app):
    """Home's line for as long as an issue lasts: which games, in a few words; the rest is one
    click away."""
    card, box = panel(margins=(20, 12, 20, 12), spacing=4)
    head = QHBoxLayout()
    head.addWidget(label(app.tr("known.home"), "h3"), 1)
    head.addWidget(button(app.tr("known.view"), "link", lambda: app.show_known_issues(app.known)))
    box.addLayout(head)
    for issue in app.known:
        box.addWidget(plain(headline(app, issue), "muted"))
    return card


def game_lines(app, gid):
    """The game's own issues, for under its last run: the mark up there may be one of these."""
    found = []
    for issue in of_game(getattr(app, "known", None) or [], gid):
        frame = QFrame()
        col = QVBoxLayout(frame)
        col.setContentsMargins(0, 2, 0, 0)
        col.setSpacing(2)
        col.addWidget(plain(app.tr("known.game_line", title=words(app, issue, "title")), "h3"))
        col.addWidget(plain(words(app, issue, "text"), "hint"))
        found.append(frame)
    return found
