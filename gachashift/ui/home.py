"""Home: the setup checklist (until everything is done) and the list of games."""

import datetime
import webbrowser

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QVBoxLayout, QWidget

from ..games import move, ordered
from ..games.custom import add_custom
from ..runner import load_last_results
from ..selfupdate import can_self_update
from ..toolfix import can_fix
from ..winutil import DAY_KEYS_EN, DAY_KEYS_ZH, missing_items, plain_name
from . import theme
from .widgets import ImageBox, Toggle, button, label, panel, shadowed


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
    card, box = panel("setup", spacing=12)
    done = sum(1 for s in steps if s["done"])
    head = QHBoxLayout()
    head.addWidget(label(app.tr("setup.title"), "h2"))
    head.addStretch()
    head.addWidget(label(app.tr("setup.progress", done=done, total=len(steps)), "muted"))
    box.addLayout(head)

    grid = QGridLayout()
    grid.setHorizontalSpacing(14)
    grid.setVerticalSpacing(10)
    grid.setColumnStretch(1, 1)
    first_open = next((i for i, s in enumerate(steps) if not s["done"]), None)
    for row, step in enumerate(steps):
        mark = label("✓" if step["done"] else str(row + 1), "stepdone" if step["done"] else "steptodo")
        mark.setFixedWidth(22)
        mark.setAlignment(Qt.AlignTop | Qt.AlignHCenter)
        grid.addWidget(mark, row, 0, Qt.AlignTop)
        text = QVBoxLayout()
        text.setSpacing(2)
        title = label(app.tr(f"setup.{step['key']}"), "gamename")
        title.setProperty("off", "true" if step["done"] else "false")
        text.addWidget(title)
        if not step["done"]:
            text.addWidget(label(app.tr(f"setup.{step['key']}.hint"), "hint", wrap=True))
        grid.addLayout(text, row, 1)
        if not step["done"]:
            actions = QHBoxLayout()
            actions.setSpacing(6)
            if step.get("skip"):
                actions.addWidget(button(app.tr("setup.skip"), None, step["skip"]))
            # the next step to do stands out; the rest stay quiet
            go = button(app.tr("setup.go"), "primary" if row == first_open else None, step["go"])
            actions.addWidget(go)
            grid.addLayout(actions, row, 2, Qt.AlignTop)
    box.addLayout(grid)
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
    """Small ▲ ▼ that move the game up or down; games run in this order."""
    col = QVBoxLayout()
    col.setSpacing(0)
    for text, step, end in (("▲", -1, first), ("▼", 1, last)):
        arrow = button(text, "move", lambda _=False, step=step: shift(app, gid, step))
        arrow.setToolTip(app.tr("home.move_up" if step < 0 else "home.move_down"))
        arrow.setEnabled(not end)
        col.addWidget(arrow)
    return col


def shift(app, gid, step):
    move(app.cfg, gid, step)
    app.changed()
    app.show_page("home")


def game_row(app, gid, last=None, first_row=False, last_row=False):
    game_cfg = app.cfg["games"][gid]
    enabled = bool(game_cfg.get("enabled"))
    card, box = panel(margins=(16, 12, 18, 12))
    row = QHBoxLayout()
    row.setSpacing(14)
    row.addLayout(order_buttons(app, gid, first_row, last_row))
    image = app.cfg["appearance"].get("game_images", {}).get(gid, "")
    thumb = ImageBox(image, 52, 52, 10)
    if thumb.has_image():
        row.addWidget(thumb)
    else:
        thumb.deleteLater()

    text = QVBoxLayout()
    text.setSpacing(2)
    name = label(plain_name(gid, app.lang), "gamename")
    name.setProperty("off", "false" if enabled else "true")
    text.addWidget(name)
    text.addWidget(label(days_summary(app, game_cfg.get("days", [])), "muted"))
    result = last_result_text(app, last) if last else None
    if result:
        text.addWidget(label(*result))
    row.addLayout(text, 1)

    if not enabled:
        state = label(app.tr("home.off"), "off")
    elif missing_items(gid, game_cfg):
        state = button(app.tr("home.setup_detail"), "link", lambda: app.open_game(gid))
        state.setStyleSheet(f"color: {theme.FAIL}; font-weight: 600;")
    else:
        state = label(app.tr("home.ready_detail"), "ok")
    row.addWidget(state)

    toggle = Toggle(enabled)

    def flip(on):
        game_cfg["enabled"] = on
        app.changed()
        app.show_page("home")

    toggle.toggled.connect(flip)
    row.addWidget(toggle)
    box.addLayout(row)
    for widget in (card, name):
        widget.setCursor(Qt.PointingHandCursor)
    card.mousePressEvent = lambda e, gid=gid: app.open_game(gid)
    return card


def new_custom(app):
    gid = add_custom(app.cfg)
    app.changed()
    app.open_game(gid)


def build(app):
    page = QWidget()
    box = QVBoxLayout(page)
    box.setContentsMargins(0, 0, 8, 8)
    box.setSpacing(12)
    box.addWidget(shadowed(label(app.tr("home.heading"), "h1")))
    if app.update_info:
        box.addWidget(update_card(app))
    if app.health:
        box.addWidget(health_card(app))

    steps = app.setup_steps()
    if all(s["done"] for s in steps):
        box.addWidget(shadowed(label(app.tr("setup.all_done", time=app.schedule), "ok")))
    else:
        box.addWidget(setup_card(app, steps))

    last = load_last_results()
    games = ordered(app.cfg)
    box.addWidget(label(app.tr("home.order_hint"), "hint"))
    for i, game_cls in enumerate(games):
        box.addWidget(game_row(app, game_cls.id, last.get(game_cls.id),
                               first_row=i == 0, last_row=i == len(games) - 1))
    row = QHBoxLayout()
    add = button(app.tr("custom.add"), None, lambda: new_custom(app))
    add.setToolTip(app.tr("custom.add_tip"))
    row.addWidget(add)
    row.addStretch()
    box.addLayout(row)
    box.addStretch()
    return page
