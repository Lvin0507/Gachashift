"""The game's last runs on its page: how the last one went, what needs a look and what to do
about it, so a yellow or red mark on Home has its reason one click away."""

import datetime

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QVBoxLayout, QWidget

from .. import report as R
from ..i18n import t
from ..runner import load_game_runs
from . import known, theme
from .widgets import button, label, panel

OUTCOME_KIND = {"ok": "last_ok", "fail": "last_fail"}   # anything else: last_warn
OUTCOME_ICON = {"ok": "✅", "fail": "❌"}                 # anything else: ⚠️


def when_of(entry):
    try:
        return datetime.datetime.fromisoformat(entry["time"])
    except (KeyError, TypeError, ValueError):
        return None


def day_text(app, when):
    days = (datetime.date.today() - when.date()).days
    clock = f"{when:%H:%M}"
    return (app.tr("last.today", time=clock) if days == 0 else
            app.tr("last.yesterday", time=clock) if days == 1 else f"{when:%m-%d} {clock}")


def verdict(app, entry):
    outcome = entry.get("outcome")
    failed = sum(task.get("status") == R.FAIL for task in entry.get("tasks") or [])
    if outcome == "ok":
        return app.tr("lastrun.all_done")
    if outcome == "fail":
        return app.tr("lastrun.nothing_done")
    return app.tr("lastrun.failed", n=failed) if failed else app.tr("lastrun.check")


def status_line(app, entry):
    """'⚠️ 昨天 06:18 · 8 分钟 · 有地方要看看', in the outcome's colour."""
    when = when_of(entry)
    parts = [day_text(app, when)] if when else []
    if entry.get("minutes"):
        parts.append(R.duration_text(entry["minutes"], app.lang))
    parts.append(verdict(app, entry))
    outcome = entry.get("outcome")
    line = label(OUTCOME_ICON.get(outcome, "⚠️") + " " + " · ".join(parts), OUTCOME_KIND.get(outcome, "last_warn"))
    line.setStyleSheet("font-size: 14px; font-weight: 600;")
    return line


def name_of(app, task):
    return (task.get("name") or {}).get(app.lang) or (task.get("name") or {}).get("en") or "?"


def task_text(app, task):
    detail = (task.get("detail") or {}).get(app.lang) or (task.get("detail") or {}).get("en")
    status = t(app.lang, f"status.{task.get('status')}")
    sep = "：" if app.lang == "zh" else ": "
    return f"{name_of(app, task)}{sep}{status}" + (f" ({detail})" if detail else "")


def problem_notes(app, entry):
    """The notes that mean something wants a look (a new tool version, a timeout), as text."""
    lines = []
    for key, params in entry.get("notes") or []:
        if key in R.INFO_NOTES:
            continue
        params = {k: t(app.lang, v) if isinstance(v, str) and v.startswith("hint.") else v
                  for k, v in (params or {}).items()}
        try:
            lines.append(t(app.lang, key, **params))
        except (KeyError, IndexError, ValueError):
            lines.append(t(app.lang, key))
    return lines


def problems_box(app, entry):
    """What needs a look, each with what to do: the tasks that didn't go through, the notes
    that mean trouble, and the actions the phone report lists. None when there is nothing."""
    tasks = [task for task in entry.get("tasks") or [] if task.get("status") not in R.CLEAN]
    notes = problem_notes(app, entry)
    todo = (entry.get("todo") or {}).get(app.lang) or []
    if not (tasks or notes or todo):
        return None
    frame = QFrame()
    frame.setObjectName("failbox" if entry.get("outcome") == "fail" else "lookbox")
    col = QVBoxLayout(frame)
    col.setContentsMargins(14, 10, 14, 10)
    col.setSpacing(6)
    for task in tasks:
        col.addWidget(label(task_text(app, task), None, wrap=True))
    for line in notes:
        col.addWidget(label(line, None, wrap=True))
    if todo:
        col.addWidget(label(app.tr("lastrun.todo"), "h3"))
        for line in todo:
            col.addWidget(label("→ " + line, "muted", wrap=True))
    return frame


def rest_list(app, entry, everything=False):
    """'✅ The other 6 done ▸', opening to the list of them (or of every task when all is fine)."""
    tasks = entry.get("tasks") or []
    shown = tasks if everything else [task for task in tasks if task.get("status") in R.CLEAN]
    if not shown:
        return None
    holder = QWidget()
    col = QVBoxLayout(holder)
    col.setContentsMargins(0, 0, 0, 0)
    col.setSpacing(6)
    words = app.tr("lastrun.all_n", n=len(shown)) if everything else app.tr("lastrun.rest", n=len(shown))
    head = button(f"▸  {words}", "fold")
    head.setStyleSheet(f"color: {theme.MUTED}; text-align: left; padding: 2px 0;")
    col.addWidget(head)
    body = QWidget()
    grid = QGridLayout(body)
    grid.setContentsMargins(18, 0, 0, 0)
    grid.setHorizontalSpacing(32)
    grid.setVerticalSpacing(4)
    rows = (len(shown) + 1) // 2
    for i, task in enumerate(shown):
        grid.addWidget(label(task_text(app, task), "muted"), i % rows, i // rows)
    grid.setColumnStretch(0, 1)
    grid.setColumnStretch(1, 1)
    body.hide()
    col.addWidget(body)

    def flip():
        body.setVisible(not body.isVisible())
        head.setText(("▾  " if body.isVisible() else "▸  ") + words)

    head.clicked.connect(flip)
    return holder


def run_details(app, entry, box, told=()):
    """The status line, what needs a look, then the rest folded away. told: the game's known
    issues, right under what needs a look: a mark there may be one of them."""
    box.addWidget(status_line(app, entry))
    problems = problems_box(app, entry)
    if problems:
        box.addWidget(problems)
    for line in told:
        box.addWidget(line)
    rest = rest_list(app, entry, everything=problems is None)
    if rest:
        box.addWidget(rest)


def open_log(app, entry):
    """History, at the day of this run."""
    when = when_of(entry)
    app.history_date = f"{when:%Y-%m-%d}" if when else None
    app.show_page("history")


class DayDot(QWidget):
    """One day in the week strip: a dot in the day's colour (a ring for a day with no run),
    the weekday under it; the day being shown is circled."""

    picked = Signal()

    def __init__(self, colour, weekday, picked=False, empty=False):
        super().__init__()
        self.colour, self.weekday, self.chosen, self.empty = colour, weekday, picked, empty
        self.setFixedSize(26, 34)
        if not empty:
            self.setCursor(Qt.PointingHandCursor)

    def mousePressEvent(self, event):
        if not self.empty and event.button() == Qt.LeftButton:
            self.picked.emit()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        middle = self.width() / 2
        if self.chosen:
            p.setPen(QPen(QColor(theme.TEXT), 1.5))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(QRectF(middle - 9, 2, 18, 18))
        if self.empty:
            p.setPen(QPen(QColor(theme.LINE), 1.5))
            p.setBrush(Qt.NoBrush)
        else:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(self.colour))
        p.drawEllipse(QRectF(middle - 5, 6, 10, 10))
        p.setPen(QColor(theme.TEXT if self.chosen else theme.MUTED))
        font = p.font()
        font.setPixelSize(10)
        p.setFont(font)
        p.drawText(QRectF(0, 22, self.width(), 12), Qt.AlignCenter, self.weekday)


def colour_of(entry):
    return {"ok": theme.OK, "fail": theme.FAIL}.get(entry.get("outcome"), theme.WARN)


def week_strip(app, runs, shown, show):
    """The last seven days, oldest first: each day's last run as a dot."""
    names = ("一", "二", "三", "四", "五", "六", "日") if app.lang == "zh" else ("M", "T", "W", "T", "F", "S", "S")
    by_day = {}
    for entry in runs:
        when = when_of(entry)
        if when:
            by_day[when.date()] = entry   # the day's last run
    row = QHBoxLayout()
    row.setSpacing(2)
    today = datetime.date.today()
    for back in range(6, -1, -1):
        day = today - datetime.timedelta(days=back)
        entry = by_day.get(day)
        dot = DayDot(colour_of(entry) if entry else "", names[day.weekday()], entry is shown, entry is None)
        if entry:
            dot.setToolTip(f"{day:%m-%d} " + ("周" + names[day.weekday()] if app.lang == "zh" else f"{day:%a}")
                           + " · " + verdict(app, entry))
            dot.picked.connect(lambda entry=entry: show(entry))
        else:
            dot.setToolTip(f"{day:%m-%d} · " + app.tr("lastrun.no_run"))
        row.addWidget(dot)
    return row


def card(app, gid):
    """The card under the game's settings, or None before the game's first run."""
    runs = load_game_runs().get(gid) or []
    if not runs:
        return None
    frame, box = panel(spacing=10)
    holder = QWidget()
    inner = QVBoxLayout(holder)
    inner.setContentsMargins(0, 0, 0, 0)
    inner.setSpacing(10)

    def show(entry):
        """The card shows one run: the latest, or the day whose dot was clicked."""
        clear(inner)
        head = QHBoxLayout()
        head.setSpacing(12)
        latest = entry is runs[-1]
        head.addWidget(label(app.tr("lastrun.latest") if latest else app.tr("lastrun.that_day"), "h2"))
        head.addStretch()
        head.addLayout(week_strip(app, runs, entry, show))
        head.addSpacing(8)
        head.addWidget(button(app.tr("lastrun.log"), "link", lambda: open_log(app, entry)), 0, Qt.AlignVCenter)
        inner.addLayout(head)
        run_details(app, entry, inner, known.game_lines(app, gid) if latest else ())

    show(runs[-1])
    box.addWidget(holder)
    return frame


def clear(layout):
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        if widget:
            widget.setParent(None)   # gone from the card now, not at the next idle moment
            widget.deleteLater()
        elif item.layout():
            clear(item.layout())
