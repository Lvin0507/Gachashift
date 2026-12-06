"""Games: one page per game with its switch, weekdays and settings, each with a plain hint."""

import os
import webbrowser

from PySide6.QtCore import QEvent, QSize, Qt, QTimer
from PySide6.QtWidgets import (QGridLayout, QCheckBox, QComboBox, QDialog, QHBoxLayout, QMessageBox, QVBoxLayout,
                               QWidget)

from .. import buttonfind
from ..config import app_dir
from ..games import ordered
from ..games.custom import is_custom, remove_custom
from ..system import bring_to_front, main_window_of, move_mouse_to
from ..toolcheck import bgi_files, bgi_flow_names, check_bgi
from ..winutil import (DAY_KEYS_EN, DAY_KEYS_ZH, PATH_KINDS, STEAM_ONLY, TOOLS, fields_of, launcher_of,
                       missing_items, parse_point, plain_name, short_name, window_under_cursor)
from .. import tooltasks
from . import lastrun, theme
from .widgets import (Choice, DayChips, Field, Fold, ImageBox, PillTabs, Toggle, button, label, panel, pick_file,
                      shadowed)


def keep_fold(app, name, fold):
    """A fold opens the way it was last left, on whichever game's page."""
    fold.flipped.connect(lambda on: app.folds.__setitem__(name, on))
    return fold


def tool_tasks_fold(app, gid, game_cfg):
    """What the tool is set to run, read from its own settings, each task with its switch.
    A switch changes the tool's own file (tooltasks.set_task); what a task does in detail
    stays in the tool, whose own page is the reference. Folded to one line until opened."""
    tool = TOOLS[gid][0]
    found = tooltasks.tasks(gid, game_cfg, app.lang)
    tasks, keys = (found["tasks"], found["keys"]) if found else ([], [])
    state = [on for _, on in tasks]

    def count():
        return app.tr("tasks.count", on=sum(state), n=len(state)) if found else app.tr("tasks.unread")

    def fill(inner):
        head = QHBoxLayout()
        head.addStretch()
        path = game_cfg.get(tooltasks.TOOL_PATHS.get(gid, "")) or ""
        if path and os.path.exists(path):
            head.addWidget(button(app.tr("tasks.open", tool=tool), None, lambda: open_tool(path)))
        head.addWidget(button(app.tr("tasks.reload"), None, lambda: app.show_page("games")))
        if found is None:
            inner.addWidget(label(app.tr("tasks.unknown", tool=tool), "muted", wrap=True))
            inner.addLayout(head)
            return
        said = label("", "hint", wrap=True)
        said.hide()

        def restyle(widget, name):
            widget.setObjectName(name)
            widget.style().unpolish(widget)
            widget.style().polish(widget)

        def say(text, kind):
            restyle(said, kind)
            said.setText(text)
            said.show()

        def switched(i, toggle, name, on):
            if state[i] == on:   # being put back after a refusal
                return
            problem = tooltasks.set_task(gid, game_cfg, keys[i], on)
            if problem:
                toggle.setChecked(not on)
                say(app.tr(problem, tool=tool), "error")
                return
            state[i] = on
            restyle(name, "" if on else "muted")
            fold.set_summary(count())
            say(app.tr("tasks.saved", tool=tool), "hint")

        grid = QGridLayout()
        grid.setHorizontalSpacing(32)
        grid.setVerticalSpacing(6)
        rows = (len(tasks) + 1) // 2
        for i, (text, on) in enumerate(tasks):
            line = QHBoxLayout()
            line.setSpacing(10)
            name = label(text, None if on else "muted")
            line.addWidget(name, 1)
            if keys[i] is None:   # a choice made in the tool, not a switch
                line.addWidget(label(app.tr("tasks.in_tool"), "hint"))
            else:
                toggle = Toggle(on)
                toggle.toggled.connect(lambda now, i=i, toggle=toggle, name=name: switched(i, toggle, name, now))
                line.addWidget(toggle)
            grid.addLayout(line, i % rows, i // rows)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        inner.addLayout(grid)
        inner.addWidget(said)
        inner.addWidget(label(app.tr("tasks.note", tool=tool), "hint", wrap=True))
        inner.addLayout(head)

    fold = Fold(app.tr("tasks.title", tool=tool), count(), fill=fill, opened=app.folds.get("tasks", False))
    return keep_fold(app, "tasks", fold)


def open_tool(path):
    """Open the tool itself (or its folder), where its tasks are set."""
    try:
        os.startfile(path)   # Windows
    except (AttributeError, OSError) as e:
        print(f"could not open {path}: {e}")


def build(app):
    if app.current_game not in app.cfg["games"]:   # a custom game removed since
        app.current_game = ordered(app.cfg)[0].id
    gid = app.current_game
    game_cfg = app.cfg["games"][gid]
    custom = is_custom(game_cfg)
    page = GamesPage(app)
    box = QVBoxLayout(page)
    box.setContentsMargins(0, 0, 8, 8)
    box.setSpacing(12)

    picker = PillTabs([(g.id, short_name(g.id, app.lang)) for g in ordered(app.cfg)], gid, name="gtab")
    picker.setObjectName("catbar")
    picker.setAttribute(Qt.WA_StyledBackground)   # the stylesheet's panel behind the names
    picker.picked.connect(app.open_game)
    if app.previous_game and app.previous_game != gid:
        picker.glide_from(app.previous_game)   # the highlight glides over from the last game
    app.previous_game = gid
    top = QHBoxLayout()
    top.addWidget(picker)
    top.addStretch()
    find = button(app.tr("finder.button"), None, app.find_tools)
    find.setToolTip(app.tr("finder.tooltip"))
    top.addWidget(find)
    box.addLayout(top)

    # the game's own picture, if one is set, stands tall on the left at every window size,
    # with everything else beside it
    poster = Poster(app, gid, app.cfg["appearance"].get("game_images", {}).get(gid, ""))
    if poster.has_image():
        body = QHBoxLayout()
        body.setSpacing(18)
        body.addWidget(poster, 0, Qt.AlignTop)
        side = QWidget()
        box_outer, box = box, QVBoxLayout(side)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(12)
        body.addWidget(side, 1)
        box_outer.addLayout(body)
        page.poster, page.top = poster, top
    else:
        poster.deleteLater()
        box_outer = box

    box.addWidget(shadowed(label(plain_name(gid, app.lang), "h1")))
    if custom:
        box.addWidget(shadowed(label(app.tr("custom.explain"), "hint", wrap=True)))
    else:
        tool, url = TOOLS[gid]
        box.addWidget(shadowed(button(app.tr("games.tool_page", tool=tool), "link",
                                      lambda: webbrowser.open(url))), 0, Qt.AlignLeft)

    card, inner = panel(spacing=12)
    row = QHBoxLayout()
    row.addWidget(label(app.tr("games.enabled"), "h2"))
    row.addStretch()
    toggle = Toggle(bool(game_cfg.get("enabled")))
    toggle.toggled.connect(lambda on: app.set_game_value(gid, "enabled", on))
    row.addWidget(toggle)
    inner.addLayout(row)
    days = DayChips(DAY_KEYS_ZH if app.lang == "zh" else DAY_KEYS_EN, game_cfg.get("days", []))
    days.changed.connect(lambda value: app.set_game_value(gid, "days", value))
    inner.addWidget(days)
    box.addWidget(card)
    def add_fields(inner):
        inner.setSpacing(18)
        for key, kind, extra in fields_of(gid, game_cfg):
            steam = game_cfg.get("client") == "steam" if gid == "zzz" else game_cfg.get("steam_client")
            if gid in ("zzz", "wuthering") and not steam and key in STEAM_ONLY:
                continue
            if custom and key == "done_line" and game_cfg.get("done_when") != "log":
                continue
            field = make_field(app, gid, key, kind, extra)
            if not custom and hasattr(field, "edit"):
                field.edit.textChanged.connect(lambda _: show_missing())   # a path typed or browsed
            inner.addWidget(field)

    def show_missing():
        n = len(missing_items(gid, game_cfg))
        fold.set_summary(app.tr("games.details_missing", n=n) if n else app.tr("games.details_ok"),
                         "error" if n else "hint")

    if custom:   # a program of the player's own is all settings: nothing to fold away
        card, inner = panel(spacing=18)
        add_fields(inner)
        box.addWidget(card)
    else:
        # the paths are found by "Find tools" and then rarely touched: one line, unless
        # something is still missing, which opens it
        missing = bool(missing_items(gid, game_cfg))
        fold = Fold(app.tr("games.details"), fill=add_fields)
        show_missing()
        if missing or app.folds.get("details"):
            fold.set_open(True, animate=False)
        if not missing:
            keep_fold(app, "details", fold)   # one opened to fix a path isn't a wish to keep it open
        box.addWidget(fold)
        box.addWidget(tool_tasks_fold(app, gid, game_cfg))
    last = lastrun.card(app, gid)
    if last:
        box.addWidget(last)
        if getattr(app, "to_report", False):
            # after the page has slid in and been laid out
            def scroll_to():
                try:
                    app.scroll.ensureWidgetVisible(last, 0, 24)
                except RuntimeError:   # the page was rebuilt in the meantime
                    pass
            QTimer.singleShot(450, scroll_to)
    app.to_report = False
    if custom:
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(button(app.tr("custom.remove"), None, lambda: remove(app, gid)))
        box.addLayout(row)
    box.addStretch()
    if box is not box_outer:
        box_outer.addStretch()
    return page


class GamesPage(QWidget):
    """The Games page; it sizes the game's picture to the window: about a third of the width,
    and as tall as what is in view below the game names."""

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.poster = self.top = None
        app.scroll.viewport().installEventFilter(self)   # the window made taller or shorter

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Resize and self.poster is not None:
            self.fit_poster()
        return False

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.poster is not None:
            self.fit_poster()

    def fit_poster(self):
        width = max(Poster.MIN_WIDTH, min(Poster.MAX_WIDTH, round(self.width() * 0.3)))
        above = self.top.sizeHint().height() + self.layout().spacing()
        below = self.layout().contentsMargins().bottom()
        height = max(Poster.MIN_HEIGHT, self.app.scroll.viewport().height() - above - below)
        if self.poster.size() != QSize(width, height):
            self.poster.setFixedSize(width, height)


class Poster(ImageBox):
    """The game's picture on its page. Dragging it moves which part of the picture shows
    (kept per game); a double click puts it back to the middle."""

    MIN_WIDTH, MAX_WIDTH, MIN_HEIGHT = 220, 520, 300

    def __init__(self, app, gid, path):
        self.app, self.gid = app, gid
        focus = app.cfg["appearance"].get("game_image_focus", {}).get(gid)
        super().__init__(path, 260, 420, radius=16, focus=focus)
        self.grab = None
        self.setCursor(Qt.OpenHandCursor)
        self.setToolTip(app.tr("games.image_drag"))

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.grab = (event.position(), self.focus)
            self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        if self.grab is None:
            return
        start, (fx, fy) = self.grab
        moved = event.position() - start
        across, down = self.overflow()
        # the picture follows the mouse: dragging right shows more of its left side
        if across:
            fx = min(1.0, max(0.0, fx - moved.x() / across))
        if down:
            fy = min(1.0, max(0.0, fy - moved.y() / down))
        self.focus = (fx, fy)
        self.update()

    def mouseReleaseEvent(self, event):
        if self.grab is not None:
            self.grab = None
            self.setCursor(Qt.OpenHandCursor)
            self.keep()

    def mouseDoubleClickEvent(self, event):
        self.focus = (0.5, 0.5)
        self.update()
        self.keep()

    def keep(self):
        focus = self.app.cfg["appearance"].setdefault("game_image_focus", {})
        if self.focus == (0.5, 0.5):
            focus.pop(self.gid, None)
        else:
            focus[self.gid] = [round(self.focus[0], 3), round(self.focus[1], 3)]
        self.app.changed()


def remove(app, gid):
    answer = QMessageBox.question(app, app.tr("custom.remove"),
                                  app.tr("custom.remove_ask", game=plain_name(gid, app.lang)))
    if answer != QMessageBox.Yes:
        return
    remove_custom(app.cfg, gid)
    app.current_game = ordered(app.cfg)[0].id
    app.changed()
    app.show_page("home")


def make_field(app, gid, key, kind, extra):
    game_cfg = app.cfg["games"][gid]
    title, hint = app.tr(f"f.{key}"), app.tr(f"h.{key}")

    if kind == "bool":
        holder = QWidget()
        col = QVBoxLayout(holder)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(4)
        check = QCheckBox(title)
        check.setChecked(bool(game_cfg.get(key)))
        def toggled(on):
            app.set_game_value(gid, key, on)
            if key == "steam_client":
                app.show_page("games")  # Steam-only settings appear or disappear

        check.toggled.connect(toggled)
        col.addWidget(check)
        col.addWidget(label(hint, "hint", wrap=True))
        return holder

    if kind == "choice":
        holder = QWidget()
        col = QVBoxLayout(holder)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(4)
        col.addWidget(label(title, "h2"))
        col.addWidget(label(hint, "hint", wrap=True))
        choice = Choice([(v, app.tr(f"choice.{v}")) for v in extra], game_cfg.get(key, extra[0]))

        def picked(value):
            app.set_game_value(gid, key, value)
            if gid == "wuthering" and key == "task":
                days = sorted(game_cfg.get("days") or [])
                if value == "DailyTask" and len(days) < 7:
                    app.set_game_value(gid, "days", list(range(7)))   # a daily run is every day
                    app.show_page("games")
                elif value == "GardenTask" and len(days) == 7:
                    app.set_game_value(gid, "days", [0])               # the garden is weekly
                    app.show_page("games")
            if key in ("client", "done_when"):
                app.show_page("games")  # settings that only count for one choice come and go

        choice.changed.connect(picked)
        col.addWidget(choice)
        return holder

    if kind == "bgi_config":
        return bgi_config_field(app, gid, key, title, hint)

    value = game_cfg.get(key, "")
    if kind == "point":
        value = ", ".join(str(v) for v in value) if isinstance(value, list) else str(value)
    elif kind == "number":
        value = str(value)
    side_text = on_side = None
    field = None
    if kind in PATH_KINDS or kind == "log":
        side_text = app.tr("browse")
        on_side = lambda: (lambda p: p and field.edit.setText(p))(
            pick_file(app, "file" if kind == "log" else kind, field.edit.text()))
    elif kind == "point":
        side_text = app.tr("calib.button")
        on_side = lambda: calibrate(app, gid, field.edit)
    field = Field(title, hint, value or "", side_text, on_side)

    def check(text):
        text = text.strip()
        message = ""
        if kind == "point":
            point = parse_point(text)
            if point:
                game_cfg[key] = point
            else:
                message = app.tr("button.invalid")
        elif kind == "number":
            if text.isdigit() and 1 <= int(text) <= 1440:
                game_cfg[key] = int(text)
            else:
                message = app.tr("custom.minutes_invalid")
        else:
            game_cfg[key] = text
            if kind in PATH_KINDS and text and not os.path.exists(text):
                message = app.tr("path.missing")
        field.set_error(message)
        app.changed()

    field.edit.textChanged.connect(check)
    if key == "name" and is_custom(game_cfg):
        # the name is in the heading and the lists: show it there once typed
        shown = value
        field.edit.editingFinished.connect(
            lambda: game_cfg.get("name", "") != shown and app.show_page("games"))
    if value:
        check(field.edit.text())  # show problems with the saved value straight away
    return field


DEFAULT_FLOW = "默认配置"   # what BetterGI runs when no config is named


class FlowPicker(QComboBox):
    """BetterGI's one-dragon configs, read again each time the list opens (the BetterGI path
    may have just been filled in, or a config added in BetterGI). A plain list like the other
    pickers in the app, so a click anywhere opens it; a saved name BetterGI no longer has
    stays in the list so it can be seen (and is flagged)."""

    def __init__(self, names_now, value):
        super().__init__()
        self.names_now = names_now
        self.refill(value)

    def refill(self, value):
        value = value or DEFAULT_FLOW
        names = self.names_now()
        if value not in names:
            names = [value] + names
        self.blockSignals(True)
        self.clear()
        self.addItems(names)
        self.setCurrentText(value)
        self.blockSignals(False)

    def showPopup(self):
        self.refill(self.currentText())
        self.currentTextChanged.emit(self.currentText())   # check the config again too
        super().showPopup()


def bgi_config_field(app, gid, key, title, hint):
    game_cfg = app.cfg["games"][gid]
    holder = QWidget()
    col = QVBoxLayout(holder)
    col.setContentsMargins(0, 0, 0, 0)
    col.setSpacing(4)
    col.addWidget(label(title, "h2"))
    col.addWidget(label(hint, "hint", wrap=True))
    names = lambda: bgi_flow_names(game_cfg.get("bgi_path", ""))
    picker = FlowPicker(names, game_cfg.get(key, ""))
    row = QHBoxLayout()
    row.addWidget(picker)
    row.addStretch()
    col.addLayout(row)
    error = label("", "error")
    error.hide()
    col.addWidget(error)

    def check(text):
        saved = game_cfg.get(key, "")
        if text != (saved or DEFAULT_FLOW):
            game_cfg[key] = text
            app.changed()
        found = names()
        # only when BetterGI's configs can be read: otherwise there's nothing to compare with
        if found and text not in found:
            message = app.tr("bgi.config_missing")
        else:
            # each config has its own finishing action: an empty one leaves BetterGI open
            problems = check_bgi(bgi_files({"bgi_path": game_cfg.get("bgi_path", ""),
                                            "onedragon_config": text}))
            message = "\n".join(app.tr(p) for p in problems
                                 if p in ("tool.bgi_finish", "tool.power", "tool.bgi_domain"))
        error.setText(message)
        error.setVisible(bool(message))

    picker.currentTextChanged.connect(check)
    check(picker.currentText())
    return holder


def calibrate(app, gid, edit):
    """Read the launcher's start button position from where the mouse rests after a countdown,
    and check that the window under the mouse really is that launcher."""
    expected = launcher_of(gid, app.cfg["games"][gid])
    dialog = QDialog(app)
    dialog.setWindowTitle(app.tr("calib.title"))
    dialog.setWindowFlag(Qt.WindowStaysOnTopHint)
    dialog.setStyleSheet(f"QDialog {{ background: {theme.BG}; }}")
    col = QVBoxLayout(dialog)
    col.setContentsMargins(22, 18, 22, 18)
    col.setSpacing(12)
    col.addWidget(label(app.tr("calib.explain", launcher=expected), None, wrap=True))
    message = label("", "h2", wrap=True)
    col.addWidget(message)
    row = QHBoxLayout()
    start = button(app.tr("calib.start"))
    auto = button(app.tr("calib.auto"))
    use = button(app.tr("calib.use"), "primary")
    use.hide()
    row.addWidget(start)
    row.addWidget(auto)
    row.addStretch()
    row.addWidget(use)
    col.addLayout(row)
    found = {}
    timer = QTimer(dialog)
    count = {"n": 0}

    def tick():
        count["n"] -= 1
        if count["n"] > 0:
            message.setText(app.tr("calib.countdown", n=count["n"]))
            return
        timer.stop()
        exe, x, y = window_under_cursor()
        if x is None or exe.lower() != expected.lower():
            message.setText(app.tr("calib.wrong", exe=exe, expected=expected))
        else:
            found.update(x=x, y=y)
            message.setText(app.tr("calib.found", exe=exe, x=x, y=y))
            use.show()
        start.setText(app.tr("calib.again"))
        start.setEnabled(True)

    def begin():
        use.hide()
        start.setEnabled(False)
        count["n"] = 6
        tick()
        timer.start(1000)

    def look():
        """Find the button in the launcher's window, and put the mouse on it to show where."""
        use.hide()
        hwnd = main_window_of(expected)
        if not hwnd:
            message.setText(app.tr("calib.no_window", launcher=expected))
            return
        picture = buttonfind.grab_client(hwnd) if bring_to_front(hwnd) else None
        point = buttonfind.find_button(*picture) if picture else None
        dialog.raise_()
        if not point:
            # keep what was looked at, so a launcher it can't read can be worked out later
            path = app_dir() / "logs" / f"buttonfind_{os.path.splitext(expected)[0]}.png"
            try:
                path.parent.mkdir(exist_ok=True)
                saved = picture and buttonfind.save_picture(picture, path)
            except Exception:
                saved = False
            message.setText(app.tr("calib.auto_none") + ("\n" + app.tr("calib.auto_saved", path=path) if saved else ""))
            return
        found.update(x=point[0], y=point[1])
        move_mouse_to(hwnd, *point)
        message.setText(app.tr("calib.auto_found", x=point[0], y=point[1]))
        use.show()

    timer.timeout.connect(tick)
    start.clicked.connect(begin)
    auto.clicked.connect(look)
    use.clicked.connect(lambda: (edit.setText(f"{found['x']}, {found['y']}"), dialog.accept()))
    dialog.move(40, 40)
    dialog.resize(420, 180)
    dialog.show()
