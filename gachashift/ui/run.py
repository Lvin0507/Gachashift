"""Run: run everything now, or test one game, and watch the output as it happens.
The run itself lives in the window (it keeps going when you switch pages)."""

import datetime
import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QPlainTextEdit, QVBoxLayout, QWidget

from ..games import ordered
from ..system import read_since
from ..toolfix import can_fix
from ..winutil import plain_name, short_name
from .general import switch_row
from . import theme
from .widgets import Choice, button, label, panel, shadowed

TAIL_BYTES = 6000   # how much of the log the running view shows for a run it didn't start


def build(app):
    info = app.running_info()
    if info is not None:
        return running_view(app, info)   # while a run goes on, the page follows it
    page = QWidget()
    box = QVBoxLayout(page)
    box.setContentsMargins(0, 0, 8, 8)
    box.setSpacing(12)
    box.addWidget(shadowed(label(app.tr("test.heading"), "h1")))
    box.addWidget(shadowed(label(app.tr("test.explain"), "muted", wrap=True)))
    busy = app.run_busy()

    card, inner = panel(spacing=6)
    inner.addWidget(label(app.tr("run.all"), "h2"))
    inner.addWidget(label(app.tr("run.all_explain"), "hint", wrap=True))
    def start_all():
        dark = ["--dim"] if app.cfg["options"].get("dim_manual", False) else []
        app.start_run("--shutdown-after" if app.shutdown_after else "--no-shutdown", *dark)

    run_all = button(app.tr("run.all"), "primary", start_all)
    run_all.setEnabled(not busy)
    row = QHBoxLayout()
    row.addWidget(run_all)
    row.addStretch()
    inner.addSpacing(6)
    inner.addLayout(row)
    # for starting a run at night and going to sleep; saved right away, like General's switches
    inner.addLayout(switch_row(app.tr("run.dim"), bool(app.cfg["options"].get("dim_manual", False)),
                               lambda on: app.set_option_now("dim_manual", on)))
    inner.addWidget(label(app.tr("run.dim_hint"), "hint", wrap=True))
    # not saved: it only counts for the next run started here, so a test run some afternoon
    # can't shut the PC down because of a switch left on the night before
    row = switch_row(app.tr("run.shutdown"), app.shutdown_after,
                     lambda on: setattr(app, "shutdown_after", on))
    app.shutdown_toggle = row.itemAt(1).widget()
    inner.addLayout(row)
    inner.addWidget(label(app.tr("run.shutdown_hint"), "hint", wrap=True))
    box.addWidget(card)

    card, inner = panel(spacing=6)
    inner.addWidget(label(app.tr("run.one"), "h2"))
    inner.addWidget(label(app.tr("run.one_explain"), "hint", wrap=True))
    short = {g.id: short_name(g.id, app.lang) for g in ordered(app.cfg)}
    if app.test_game not in short:   # a custom game removed since
        app.test_game = next(iter(short))
    picker = Choice(list(short.items()), app.test_game)
    one = button(app.tr("test.run", game=short[app.test_game]), None,
                 lambda: app.start_run("--only", app.test_game))
    one.setEnabled(not busy)

    def pick(gid):
        app.test_game = gid
        one.setText(app.tr("test.run", game=short[gid]))

    picker.changed.connect(pick)
    inner.addSpacing(4)
    inner.addWidget(picker)
    row = QHBoxLayout()
    row.addWidget(one)
    row.addStretch()
    inner.addSpacing(6)
    inner.addLayout(row)
    box.addWidget(card)
    app.run_buttons = [run_all, one]
    box.addWidget(preflight_card(app))

    finished = bool(app.run_log) and app.run_handle is None
    app.run_status = shadowed(label(app.tr("test.running") if busy else app.tr("test.done") if finished else "",
                                    "muted"))
    box.addWidget(app.run_status)
    output = QPlainTextEdit()
    output.setReadOnly(True)
    output.setMinimumHeight(300)
    if app.run_log:
        output.setPlainText(read_since(app.run_log, app.run_start_offset))
        output.verticalScrollBar().setValue(output.verticalScrollBar().maximum())
    app.run_output = output
    box.addWidget(output, 1)
    return page


def board_rows(app, games):
    """(time, name, note, colour, current) per game, from running.json's progress list."""
    rows = []
    for row in games:
        gid, state = row.get("game"), row.get("state")
        if gid not in app.cfg["games"]:
            continue
        at, colour, current = row.get("at", "—"), theme.MUTED, False
        if state == "done":
            colour = {"ok": theme.OK, "fail": theme.FAIL}.get(row.get("outcome"), theme.WARN)
            note = app.tr(f"runview.done_{row.get('outcome', 'warn')}", n=row.get("minutes") or 1)
        elif state in ("running", "retrying", "updating"):
            colour, current = theme.current.accent, True
            note = app.tr(f"runview.{state}")
        elif state == "not_run":
            note = app.tr("runview.not_run")
        else:
            at, note = "—", app.tr("runview.waiting")
        rows.append((at, plain_name(gid, app.lang), note, colour, current))
    return rows


def timeline(app, games):
    """The games down a line: when each started, a dot in its colour, how it went."""
    holder = QWidget()
    holder.setObjectName("catbar")
    holder.setAttribute(Qt.WA_StyledBackground)
    holder.setFixedWidth(280)
    col = QVBoxLayout(holder)
    col.setContentsMargins(14, 14, 14, 14)
    col.setSpacing(2)
    rows = board_rows(app, games)
    if not rows:
        col.addWidget(label(app.tr("runview.starting"), "muted", wrap=True))
    for at, name, note, colour, current in rows:
        row = QWidget()
        if current:
            row.setObjectName("currentrow")
            row.setAttribute(Qt.WA_StyledBackground)
        grid = QGridLayout(row)
        grid.setContentsMargins(8, 6, 8, 6)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(0)
        time = label(at, "hint")
        time.setFixedWidth(40)
        grid.addWidget(time, 0, 0, Qt.AlignTop)
        dot = QWidget()
        dot.setFixedSize(12, 12)
        dot.setStyleSheet(f"background: {colour}; border-radius: 6px;")
        grid.addWidget(dot, 0, 1, Qt.AlignVCenter)
        grid.addWidget(label(name, "h2" if current else None), 0, 2)
        note_label = label(note, "hint")
        note_label.setStyleSheet(f"color: {colour};" if colour != theme.MUTED else "")
        grid.addWidget(note_label, 1, 2)
        grid.setColumnStretch(2, 1)
        col.addWidget(row)
    col.addStretch()
    return holder


def running_view(app, info):
    """The Run page while a run goes on: the games as a timeline on the left; on the right
    what is running now and the log as it grows. Back to the usual page after."""
    page = QWidget()
    box = QVBoxLayout(page)
    box.setContentsMargins(0, 0, 8, 8)
    box.setSpacing(12)
    head = QHBoxLayout()
    head.addWidget(shadowed(label(app.tr("runview.title"), "h1")))
    head.addStretch()
    try:
        since = datetime.datetime.fromisoformat(info.get("since", ""))
        minutes = max(1, int((datetime.datetime.now() - since).total_seconds() // 60))
        head.addWidget(shadowed(label(app.tr("runview.since", at=f"{since:%H:%M}", n=minutes), "muted")))
    except ValueError:
        pass
    box.addLayout(head)

    row = QHBoxLayout()
    row.setSpacing(14)
    app.run_timeline_box = QVBoxLayout()
    app.run_timeline_box.setContentsMargins(0, 0, 0, 0)
    app.run_timeline_box.addWidget(timeline(app, info.get("games", [])))
    row.addLayout(app.run_timeline_box)

    card, inner = panel(spacing=10)
    app.run_now = label(info.get("now") or app.tr("runview.starting"), "h2")
    app.run_now.setWordWrap(True)
    inner.addWidget(app.run_now)
    # the tasks of the game that is running, as its tool gets through them
    app.run_tasks_box = QVBoxLayout()
    app.run_tasks_box.setContentsMargins(0, 0, 0, 0)
    app.run_tasks_box.addWidget(task_list(app, info.get("tasks")))
    app.run_tasks_seen = info.get("tasks")
    inner.addLayout(app.run_tasks_box)
    output = QPlainTextEdit()
    output.setReadOnly(True)
    output.setMinimumHeight(280)
    if app.run_log and app.run_handle is not None:
        output.setPlainText(read_since(app.run_log, app.run_start_offset))   # a run started here
    else:
        output.setPlainText(log_tail(app))   # the schedule's run: the end of today's log
    output.verticalScrollBar().setValue(output.verticalScrollBar().maximum())
    app.run_output = output
    inner.addWidget(output, 1)   # Stop is on the bar below, as on every page
    row.addWidget(card, 1)
    box.addLayout(row, 1)
    app.run_status = None
    app.run_board_seen = info.get("games")
    page.running_view = True
    return page


def todays_log(app):
    from ..config import app_dir
    return str(app_dir() / "logs" / f"gachashift_{datetime.date.today():%Y-%m-%d}.log")


TASK_MARKS = {"done": ("✓", "last_ok"), "warn": ("⚠", "last_warn"), "running": ("●", "last_warn"),
              "waiting": ("○", "hint")}


def task_list(app, tasks):
    """The running game's tasks in two columns: done, the one being done, and those to come.
    Read from the tool's log every few seconds (live.LiveTasks); empty until the tool has
    logged its first task."""
    holder = QWidget()
    rows = (tasks or {}).get("rows") or []
    if not rows:
        holder.hide()
        return holder
    col = QVBoxLayout(holder)
    col.setContentsMargins(0, 0, 0, 4)
    col.setSpacing(6)
    done = sum(1 for row in rows if row.get("state") == "done")
    col.addWidget(label(app.tr("runview.tasks", game=plain_name(tasks.get("game", ""), app.lang),
                               done=done, n=len(rows)), "muted"))
    grid = QGridLayout()
    grid.setHorizontalSpacing(24)
    grid.setVerticalSpacing(3)
    half = (len(rows) + 1) // 2
    for i, row in enumerate(rows):
        state = row.get("state")
        mark, kind = TASK_MARKS.get(state, TASK_MARKS["waiting"])
        names = row.get("names") or {}
        text = names.get(app.lang) or names.get("en") or ""
        detail = (row.get("detail") or {}).get(app.lang)
        if detail:
            text += f"  ({detail})"
        if state == "running":
            text += "  " + app.tr("runview.task_now")
        line = QHBoxLayout()
        line.setSpacing(8)
        sign = label(mark, kind)
        sign.setFixedWidth(16)
        line.addWidget(sign)
        line.addWidget(label(text, "hint" if state == "waiting" else None), 1)
        grid.addLayout(line, i % half, i // half)
    grid.setColumnStretch(0, 1)
    grid.setColumnStretch(1, 1)
    col.addLayout(grid)
    return holder


def log_tail(app):
    """The last part of today's log, starting at a whole line."""
    path = todays_log(app)
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as f:
            f.seek(max(0, size - TAIL_BYTES))
            text = f.read().decode("utf-8", "replace")
    except OSError:
        return ""
    return text.split("\n", 1)[1] if size > TAIL_BYTES and "\n" in text else text


def refresh_running(app, info):
    """Every couple of seconds while the running view is shown: the timeline when a game's
    state changed, the line on top, and (for a run the App didn't start) the log."""
    if info.get("games") != getattr(app, "run_board_seen", None) and getattr(app, "run_timeline_box", None):
        old = app.run_timeline_box.takeAt(0)
        if old is not None and old.widget() is not None:
            old.widget().deleteLater()
        app.run_timeline_box.addWidget(timeline(app, info.get("games", [])))
        app.run_board_seen = info.get("games")
    if getattr(app, "run_now", None) is not None and info.get("now"):
        app.run_now.setText(info["now"])
    if info.get("tasks") != getattr(app, "run_tasks_seen", None) and getattr(app, "run_tasks_box", None):
        old = app.run_tasks_box.takeAt(0)
        if old is not None and old.widget() is not None:
            old.widget().deleteLater()
        app.run_tasks_box.addWidget(task_list(app, info.get("tasks")))
        app.run_tasks_seen = info.get("tasks")
    if app.run_handle is None and app.run_output is not None:
        bar = app.run_output.verticalScrollBar()
        at_end = bar.value() >= bar.maximum() - 4
        text = log_tail(app)
        if text != app.run_output.toPlainText():
            app.run_output.setPlainText(text)
            if at_end:
                bar.setValue(bar.maximum())


def preflight_card(app):
    """Will tomorrow morning's run work? Every check at once, plus a test message."""
    card, inner = panel(spacing=6)
    inner.addWidget(label(app.tr("preflight.title"), "h2"))
    inner.addWidget(label(app.tr("preflight.explain"), "hint", wrap=True))
    if app.cfg != app.saved_cfg:
        inner.addWidget(label(app.tr("preflight.unsaved"), "muted", wrap=True))
    busy = app.preflight == "busy"
    start = button(app.tr("preflight.checking") if busy else app.tr("preflight.start"), None,
                   app.start_preflight)
    start.setEnabled(not busy)
    row = QHBoxLayout()
    row.addWidget(start)
    row.addStretch()
    inner.addSpacing(6)
    inner.addLayout(row)
    if isinstance(app.preflight, tuple):
        problems, reached = app.preflight
        inner.addSpacing(6)
        if not problems:
            inner.addWidget(label(app.tr("preflight.all_good"), "ok", wrap=True))
        for problem in problems:
            line = QHBoxLayout()
            line.addWidget(label("• " + problem_text(app, problem), "hint", wrap=True), 1)
            if problem.game and can_fix(problem.game, problem.key):
                line.addWidget(button(app.tr("fix.button"), None, lambda _=False, p=problem: app.fix_tool(p)),
                               0, Qt.AlignTop)
            if problem.fix:
                line.addWidget(button(app.tr("health.open"), None,
                                      lambda _=False, fix=problem.fix: app.open_fix(fix)), 0, Qt.AlignTop)
            inner.addLayout(line)
        if reached:
            inner.addWidget(label(app.tr("preflight.sent", channels=" / ".join(reached)), "muted", wrap=True))
    return card


def problem_text(app, problem):
    params = dict(problem.params)
    if problem.key == "preflight.missing":
        sep = "、" if app.lang == "zh" else ", "
        params["items"] = sep.join(app.tr(f"f.{key}") for key in params.get("items", []))
    text = app.tr(problem.key, **params)
    if problem.game:
        text = app.tr("health.tool_prefix", game=plain_name(problem.game, app.lang)) + text
    return text
