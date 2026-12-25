"""Home: the setup checklist (until everything is done) and the list of games."""

import datetime
import re
import webbrowser

from PySide6.QtCore import QMimeData, Qt, QTimer
from PySide6.QtGui import QDrag
from PySide6.QtWidgets import QApplication, QFrame, QGridLayout, QHBoxLayout, QVBoxLayout, QWidget

from ..games import move, move_to, ordered
from ..games.custom import add_custom
from .. import report as R
from ..i18n import task_label
from ..report import detail_text, duration_text
from ..runner import RUN_KEY, load_last_results
from ..selfupdate import can_self_update
from ..toolfix import can_fix
from ..winutil import DAY_KEYS_EN, DAY_KEYS_ZH, missing_items, plain_name, short_name
from . import known, theme
from .widgets import ImageBox, ProgressBar, Toggle, button, label, panel, restyle, shadowed

COLUMNS = 3   # game tiles per row


def days_summary(app, days):
    if len(days) == 7:
        return app.tr("home.every_day")
    if not days:
        return app.tr("home.no_days")
    names = DAY_KEYS_ZH if app.lang == "zh" else DAY_KEYS_EN
    if app.lang == "zh":
        return "周" + "、".join(names[d] for d in sorted(days))
    return ", ".join(names[d] for d in sorted(days))


def last_result_text(app, entry):
    """'✅ today 07:38', '⚠️ yesterday 07:12 · 1 failed' or '❌ 11-20 07:05 · nothing got done'."""
    try:
        when = datetime.datetime.fromisoformat(entry["time"])
    except (KeyError, TypeError, ValueError):
        return None
    days = (datetime.date.today() - when.date()).days
    clock = f"{when:%H:%M}"
    day = (app.tr("last.today", time=clock) if days == 0 else
           app.tr("last.yesterday", time=clock) if days == 1 else f"{when:%m-%d} {clock}")
    outcome, failed = entry.get("outcome"), entry.get("failed", 0)
    if outcome == "ok":
        return f"✅ {day}", "last_ok"
    if outcome == "fail":
        return app.tr("last.fail", when=day), "last_fail"
    if failed:
        return app.tr("last.failed", when=day, n=failed), "last_warn"
    return app.tr("last.check", when=day), "last_warn"


def setup_card(app, steps):
    """The first-run guide: one step at a time, with what that step needs right in the card.
    The marks at the top show how far along it is."""
    card, box = panel("setup", spacing=12)
    current = next(i for i, s in enumerate(steps) if not s["done"])
    step = steps[current]
    head = QHBoxLayout()
    head.setSpacing(8)
    head.addWidget(label(app.tr("setup.title"), "h2"))
    head.addStretch()
    for i, other in enumerate(steps):
        mark = label("✓" if other["done"] else str(i + 1),
                     "stepdone" if other["done"] else ("stepnow" if i == current else "steptodo"))
        mark.setFixedSize(26, 26)
        mark.setAlignment(Qt.AlignCenter)
        mark.setToolTip(app.tr(f"setup.{other['key']}"))
        head.addWidget(mark)
    box.addLayout(head)

    box.addWidget(label(app.tr("setup.step_of", n=current + 1, total=len(steps)), "hint"))
    box.addWidget(label(app.tr(f"setup.{step['key']}"), "h1small"))
    box.addWidget(label(app.tr(f"setup.{step['key']}.hint"), "muted", wrap=True))
    actions = QHBoxLayout()
    actions.setSpacing(8)

    if step["key"] == "step1":
        chips = QHBoxLayout()
        chips.setSpacing(6)
        for game in ordered(app.cfg):
            chip = button(short_name(game.id, app.lang), "chip")
            chip.setCheckable(True)
            chip.setChecked(bool(app.cfg["games"][game.id].get("enabled")))

            def picked(on, gid=game.id):
                app.set_game_value(gid, "enabled", on)
                app.rebuild_soon("home", 120)   # the tiles below and "Next" follow
            chip.toggled.connect(picked)
            chips.addWidget(chip)
        chips.addStretch()
        box.addLayout(chips)
        go = button(app.tr("setup.next"), "primary", step["go"])
        go.setEnabled(step["ready"])
        actions.addWidget(go)
    elif step["key"] == "step2":
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(4)
        grid.setColumnStretch(2, 1)
        for row, gid in enumerate(step["games"]):
            missing = len(missing_items(gid, app.cfg["games"][gid]))
            grid.addWidget(label(plain_name(gid, app.lang)), row, 0)
            grid.addWidget(label(app.tr("setup.tool_missing", n=missing) if missing else app.tr("setup.tool_ready"),
                                 "last_warn" if missing else "last_ok"), row, 1)
            if missing:
                grid.addWidget(button(app.tr("setup.open_game"), "link", lambda _=False, gid=gid: app.open_game(gid)),
                               row, 2, Qt.AlignLeft)
        box.addLayout(grid)
        find = button(app.tr("finder.searching_short") if app.finding else app.tr("finder.button"), "primary",
                      app.find_and_show)
        find.setEnabled(not app.finding)
        actions.addWidget(find)
    elif step["key"] == "step4":
        actions.addWidget(button("Telegram", "primary", lambda: app.show_page("settings", "telegram")))
        actions.addWidget(button("Discord", None, lambda: app.show_page("settings", "discord")))
        actions.addWidget(button(app.tr("setup.skip"), None, step["skip"]))
    else:
        actions.addWidget(button(app.tr(f"setup.{step['key']}.go"), "primary", step["go"]))
    actions.addStretch()
    box.addLayout(actions)
    return card


def update_card(app):
    release = app.update_info
    one_click = can_self_update() and bool(release.zip_url)
    card, inner = panel("setup", spacing=6)
    row = QHBoxLayout()
    text = QVBoxLayout()
    text.addWidget(label(app.tr("update.available", version=release.version), "h2"))
    text.addWidget(label(app.tr("update.hint_install" if one_click else "update.hint"), "hint", wrap=True))
    row.addLayout(text, 1)

    def later():
        app.update_info = None
        app.show_page("home")

    row.addWidget(button(app.tr("update.later"), None, later))
    if one_click:
        row.addWidget(button(app.tr("update.notes"), None, lambda: webbrowser.open(release.page)))
        row.addWidget(button(app.tr("update.install"), "primary", app.install_update))
    else:
        row.addWidget(button(app.tr("update.download"), "primary", lambda: webbrowser.open(release.page)))
    inner.addLayout(row)
    return card


def health_card(app):
    """Windows and tool settings that would stop the morning run, each with a way to fix it
    where Windows has a page for it (a tool's settings are changed in the tool itself)."""
    card, inner = panel("setup", spacing=10)
    head = QHBoxLayout()
    head.addWidget(label(app.tr("health.title"), "h2"), 1)
    head.addWidget(button(app.tr("health.recheck"), None, app.check_health))
    inner.addLayout(head)
    for problem in app.health:
        row = QHBoxLayout()
        text = app.tr(problem.key, **problem.params)
        if problem.game:
            text = app.tr("health.tool_prefix", game=plain_name(problem.game, app.lang)) + text
        row.addWidget(label(text, "hint", wrap=True), 1)
        if problem.game and can_fix(problem.game, problem.key):
            row.addWidget(button(app.tr("fix.button"), None, lambda _=False, p=problem: app.fix_tool(p)),
                          0, Qt.AlignTop)
        if problem.fix:
            row.addWidget(button(app.tr("health.open"), None, lambda _=False, fix=problem.fix: app.open_fix(fix)),
                          0, Qt.AlignTop)
        inner.addLayout(row)
    return card


def order_buttons(app, gid, first, last):
    """Small ◀ ▶ that move the game earlier or later; games run in this order."""
    row = QHBoxLayout()
    row.setSpacing(0)
    for text, step, end in (("◀", -1, first), ("▶", 1, last)):
        arrow = button(text, "move", lambda _=False, step=step: shift(app, gid, step))
        arrow.setToolTip(app.tr("home.move_up" if step < 0 else "home.move_down"))
        arrow.setEnabled(not end)
        row.addWidget(arrow)
    return row


def shift(app, gid, step):
    move(app.cfg, gid, step)
    app.changed()
    app.show_page("home")


POINTS = re.compile(r"^points (\d+)(\+?)$")
OUT_OF = re.compile(r"^(\d+)/(\d+)$")


def progress_of(entry):
    """(fraction 0..1, words) for a game's last run: its day-progress row when the report had
    one (activity, 110 points, 500/500, 3/4), else how many of its tasks went fine."""
    progress = entry.get("progress")
    if progress:
        key, status, detail = progress
        m, n = POINTS.match(detail or ""), OUT_OF.match(detail or "")
        if detail == "activity full":
            fraction = 1.0
        elif m and m.group(2) and status in R.CLEAN:
            fraction = 1.0   # read before the last task was done and claimed
        elif m:
            fraction = int(m.group(1)) / 100
        elif n and int(n.group(2)):
            fraction = int(n.group(1)) / int(n.group(2))
        else:
            fraction = 1.0 if status in R.CLEAN else 0.5
        return fraction, (key, detail)
    tasks = entry.get("tasks") or 0
    if tasks:
        return entry.get("done", 0) / tasks, None
    return (1.0 if entry.get("outcome") == "ok" else 0.0), None


GAME_MIME = "application/x-gachashift-game"


class Tile(QFrame):
    """A game's tile: a click opens the game, a drag onto another tile takes its place in the
    running order."""

    def __init__(self, app, gid):
        super().__init__()
        self.app, self.gid, self.pressed_at = app, gid, None
        self.setObjectName("tile")
        self.setProperty("ripple", True)
        self.setAcceptDrops(True)
        self.setCursor(Qt.PointingHandCursor)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.pressed_at = event.position().toPoint()

    def mouseMoveEvent(self, event):
        if self.pressed_at is None or not (event.buttons() & Qt.LeftButton):
            return
        if (event.position().toPoint() - self.pressed_at).manhattanLength() < QApplication.startDragDistance():
            return
        start, self.pressed_at = self.pressed_at, None
        drag = QDrag(self)
        data = QMimeData()
        data.setData(GAME_MIME, self.gid.encode("utf-8"))
        drag.setMimeData(data)
        drag.setPixmap(self.grab())
        drag.setHotSpot(start)
        drag.exec(Qt.MoveAction)

    def mouseReleaseEvent(self, event):
        if self.pressed_at is not None and event.button() == Qt.LeftButton:
            self.pressed_at = None
            self.app.open_game(self.gid)

    def _mark(self, on):
        self.setProperty("drop", "true" if on else "false")
        restyle(self)

    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat(GAME_MIME) and bytes(event.mimeData().data(GAME_MIME)).decode() != self.gid:
            self._mark(True)
            event.acceptProposedAction()

    def dragLeaveEvent(self, event):
        self._mark(False)

    def dropEvent(self, event):
        self._mark(False)
        moved = bytes(event.mimeData().data(GAME_MIME)).decode()
        move_to(self.app.cfg, moved, self.gid)
        event.acceptProposedAction()
        self.app.changed()
        self.app.rebuild_soon("home", delay=0)


def game_tile(app, gid, last=None, first=False, end=False):
    """One game: name and switch, how its last run went, a bar for how far its day got."""
    game_cfg = app.cfg["games"][gid]
    enabled = bool(game_cfg.get("enabled"))
    card = Tile(app, gid)
    box = QVBoxLayout(card)
    box.setContentsMargins(16, 12, 16, 12)
    box.setSpacing(8)

    top = QHBoxLayout()
    top.setSpacing(10)
    image = app.cfg["appearance"].get("game_images", {}).get(gid, "")
    thumb = ImageBox(image, 32, 32, 8,
                     focus=app.cfg["appearance"].get("game_image_focus", {}).get(gid))
    if thumb.has_image():
        top.addWidget(thumb)
    else:
        thumb.deleteLater()
    name = label(plain_name(gid, app.lang), "gamename")
    name.setProperty("off", "false" if enabled else "true")
    top.addWidget(name, 1)
    toggle = Toggle(enabled)

    def flip(on):
        game_cfg["enabled"] = on
        app.changed()
        app.rebuild_soon("home")   # after the switch has slid across

    toggle.toggled.connect(flip)
    top.addWidget(toggle)
    box.addLayout(top)

    line = QHBoxLayout()
    if not enabled:
        state = label(app.tr("home.off"), "off")
    elif missing_items(gid, game_cfg):
        state = button(app.tr("home.setup_detail"), "link", lambda: app.open_game(gid))
        state.setStyleSheet(f"color: {theme.FAIL}; font-weight: 600;")
    else:
        result = last_result_text(app, last) if last else None
        if result and result[1] != "last_ok":
            # something to look at: the game's page says what, and what to do about it
            state = button(result[0], "link", lambda: app.open_game(gid, to_report=True))
            state.setStyleSheet(f"color: {theme.FAIL if result[1] == 'last_fail' else theme.WARN}; font-size: 13px;")
            state.setToolTip(app.tr("home.see_last_run"))
        else:
            state = label(*result) if result else label(app.tr("home.not_run"), "muted")
    line.addWidget(state, 1)
    line.addWidget(label(days_summary(app, game_cfg.get("days", [])), "hint"))
    box.addLayout(line)

    words, took = app.tr("home.not_run"), ""
    fraction, color = 0.0, theme.LINE
    if last and enabled:
        fraction, shown = progress_of(last)
        color = {"ok": theme.OK, "fail": theme.FAIL}.get(last.get("outcome"), theme.WARN)
        if shown:
            key, detail = shown
            words = f"{task_label(gid, key, app.lang)}：{detail_text(detail, app.lang)}" if app.lang == "zh" \
                else f"{task_label(gid, key, app.lang)}: {detail_text(detail, app.lang)}"
        else:
            words = app.tr("home.tasks_done", done=last.get("done", 0), tasks=last.get("tasks", 0)) \
                if last.get("tasks") else ""
        if last.get("seconds"):
            took = duration_text(max(1, round(last["seconds"] / 60)), app.lang)
    box.addWidget(ProgressBar(fraction, color))

    bottom = QHBoxLayout()
    bottom.setSpacing(6)
    bottom.addWidget(label(words, "hint"), 1)
    if took:
        bottom.addWidget(label(took, "hint"))
    bottom.addLayout(order_buttons(app, gid, first, end))
    box.addLayout(bottom)

    return card


def summary_card(app, run, last):
    """The last run at a glance: how many games came out all fine, which need a look."""
    card, box = panel(margins=(22, 18, 22, 18), spacing=8)
    try:
        when = datetime.datetime.fromisoformat(run["time"])
    except (KeyError, TypeError, ValueError):
        when = None
    days = (datetime.date.today() - when.date()).days if when else 99
    clock = f"{when:%H:%M}" if when else ""
    day = (app.tr("last.today", time=clock) if days == 0 else app.tr("last.yesterday", time=clock)
           if days == 1 else f"{when:%m-%d} {clock}" if when else "")
    box.addWidget(label(app.tr("home.last_run", when=day), "muted"))
    games = [g for g in run.get("games", []) if g in app.cfg["games"]]
    ok = sum((last.get(g) or {}).get("outcome") == "ok" for g in games)
    row = QHBoxLayout()
    row.setSpacing(12)
    big = label(app.tr("home.all_green", ok=ok, n=len(games)), "big")
    row.addWidget(big)
    look = len(games) - ok
    row.addWidget(label(app.tr("home.need_look", n=look) if look else app.tr("home.all_fine"),
                        "lookwarn" if look else "ok"), 0, Qt.AlignBottom)
    row.addStretch()
    box.addLayout(row)
    minutes = max(1, round(run.get("seconds", 0) / 60)) if run.get("seconds") else 0
    box.addWidget(label(app.tr("home.run_line", n=len(games), time=duration_text(minutes, app.lang)), "muted"))
    buttons = QHBoxLayout()
    buttons.addWidget(button(app.tr("home.go_run"), "primary", lambda: app.show_page("run")))
    buttons.addWidget(button(app.tr("home.go_report"), None, lambda: app.show_page("history")))
    buttons.addStretch()
    box.addLayout(buttons)
    return card


def next_card(app):
    """When the next run is, and the two switches that matter before bed."""
    card, box = panel(margins=(22, 18, 22, 18), spacing=8)
    box.addWidget(label(app.tr("home.next"), "muted"))
    row = QHBoxLayout()
    row.setSpacing(10)
    if app.schedule:
        row.addWidget(label(app.schedule, "big"))
        hour, minute = (int(x) for x in app.schedule.split(":"))
        countdown = label("", "muted")

        def tick():
            now = datetime.datetime.now()
            at = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
            if at <= now:
                at += datetime.timedelta(days=1)
            left = int((at - now).total_seconds() // 60)
            countdown.setText(app.tr("home.in", h=left // 60, m=left % 60))

        tick()
        timer = QTimer(card)   # the page is kept between visits, so the time left keeps itself right
        timer.timeout.connect(tick)
        timer.start(30000)
        row.addWidget(countdown, 0, Qt.AlignBottom)
    else:
        row.addWidget(button(app.tr("home.no_schedule"), "link", lambda: app.show_page("schedule")))
    row.addStretch()
    box.addLayout(row)
    options = app.cfg["options"]
    for key, text in (("dim_screen", "home.dim"), ("shutdown", "home.shutdown")):
        line = QHBoxLayout()
        line.addWidget(label(app.tr(text)), 1)
        toggle = Toggle(bool(options.get(key, key == "shutdown")))
        # saved at once, like the Run page's switches: these are the ones changed before bed
        toggle.toggled.connect(lambda on, key=key: app.set_option_now(key, on))
        line.addWidget(toggle)
        box.addLayout(line)
    box.addStretch()
    return card


def new_custom(app):
    gid = add_custom(app.cfg)
    app.changed()
    app.open_game(gid)


def build(app):
    page = QWidget()
    box = QVBoxLayout(page)
    box.setContentsMargins(0, 0, 8, 8)
    box.setSpacing(14)
    if app.update_info:
        box.addWidget(update_card(app))
    if app.health:
        box.addWidget(health_card(app))
    if app.known:
        box.addWidget(known.home_card(app))
    steps = app.setup_steps()
    if not all(s["done"] for s in steps):
        box.addWidget(setup_card(app, steps))

    last = load_last_results()
    top = QGridLayout()
    top.setHorizontalSpacing(14)
    run = last.get(RUN_KEY)
    if run:
        top.addWidget(summary_card(app, run, last), 0, 0)
        top.addWidget(next_card(app), 0, 1)
        top.setColumnStretch(0, 3)
        top.setColumnStretch(1, 2)
    else:
        top.addWidget(next_card(app), 0, 0)
    box.addLayout(top)

    head = QHBoxLayout()
    head.addWidget(shadowed(label(app.tr("home.heading"), "h2")))
    head.addStretch()
    head.addWidget(shadowed(label(app.tr("home.order_hint"), "hint")))
    box.addLayout(head)

    grid = QGridLayout()
    grid.setHorizontalSpacing(12)
    grid.setVerticalSpacing(12)
    games = ordered(app.cfg)
    for i, game_cls in enumerate(games):
        grid.addWidget(game_tile(app, game_cls.id, last.get(game_cls.id), first=i == 0, end=i == len(games) - 1),
                       i // COLUMNS, i % COLUMNS)
    add = button(app.tr("custom.add"), "addtile", lambda: new_custom(app))
    add.setToolTip(app.tr("custom.add_tip"))
    grid.addWidget(add, len(games) // COLUMNS, len(games) % COLUMNS)
    for column in range(COLUMNS):
        grid.setColumnStretch(column, 1)
    box.addLayout(grid)
    box.addStretch()
    return page
