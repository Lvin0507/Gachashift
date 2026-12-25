"""The main window: the tabs along the top, the pages (sliding in from the side of the tab
picked), the save bar, and the background painted under it all."""

import copy
import ctypes
import datetime
import json
import os

import subprocess
import threading

from PySide6.QtCore import QEvent, QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QFrame, QHBoxLayout, QVBoxLayout, QWidget

from .. import __version__, finder, health, knownissues, preflight, selfupdate, toolcheck, toolfix, tooltasks
from ..config import app_dir, load_config, save_config
from ..updates import newer_release
from ..games import ordered
from ..i18n import t
from ..runner import last_results_file, run_alive, running_file
from ..system import gamma_marker, log_size, read_since, restore_gamma, stop_file
from ..winutil import (missing_items, plain_name, process_finished, scheduled_time, self_command,
                       start_elevated)
from . import games, history, home, known, run, schedule, settings, theme
from .widgets import ClickRipples, PillTabs, SmoothScroll, button, label, restyle, shadowed, slide_to

def veil_strength(pixmap):
    """How much to darken a background image: 60 for a dark picture, up to 190 for a white one."""
    if pixmap.isNull():
        return 0
    image = pixmap.toImage().scaled(24, 24)
    total = 0
    for x in range(24):
        for y in range(24):
            c = image.pixelColor(x, y)
            total += 0.2126 * c.red() + 0.7152 * c.green() + 0.0722 * c.blue()
    brightness = total / (24 * 24 * 255)
    return int(60 + 130 * brightness)


PAGES = ["home", "games", "run", "schedule", "history", "settings"]
# the old pages' names, now categories of Settings (a link elsewhere may still use them)
SETTINGS_PAGES = {"general": "general", "appearance": "appearance"}


class MainWindow(QWidget):
    update_found = Signal(object)     # updates.Release; emitted from the checking thread
    update_progress = Signal(int)    # percent of the download
    update_ready = Signal(str)       # the updater script, once the download checks out
    update_failed = Signal(str)      # why the update couldn't be installed
    tools_found = Signal(object)     # {game id: {setting: value}}; emitted from the search thread
    health_checked = Signal(object)  # [health.Problem]; emitted from the checking thread
    preflight_done = Signal(object)  # (problems, channels reached); from the checking thread
    issues_found = Signal(object)    # [known issue]; emitted from the checking thread

    def __init__(self):
        super().__init__()
        self.update_info = None  # an updates.Release once a newer one is known
        self.health = []         # health.Problem list, filled in the background
        self.known = []          # the known issues that apply here (knownissues.active)
        self.known_dialog = None  # the small window telling of them, while it is open
        self.preflight = None    # None, "busy", or (problems, channels reached)
        self.finding = False     # Find tools is looking (the pages read these two while they build)
        self.updating = False    # an update is downloading
        self.cfg = load_config()
        self.saved_cfg = copy.deepcopy(self.cfg)
        self.current_game = ordered(self.cfg)[0].id
        self.page = "home"
        self.settings_section = "general"   # the category the Settings page shows
        self.kept = {}        # page name -> its widget, built ahead and kept between visits
        self.kept_for = {}    # page name -> what it was built from (see page_basis)
        self.folds = {}                     # the Games page's folded sections: name -> open
        self.to_report = False              # the Games page scrolls to its last-run card once
        self.history_date = None            # History opens at this day once ("2026-12-06")
        self.previous_game = None           # the Games page's last game, for its highlight to glide
        self.schedule = scheduled_time()   # "HH:MM" or None; asking Windows is slow, so cache it
        self._background = (None, None, 0)  # (path, QPixmap, veil alpha) cache
        # a run started from the Run page; it outlives page switches and language changes
        self.test_game = ordered(self.cfg)[0].id
        self.run_handle = None
        self.run_log = None
        self.run_start_offset = self.run_offset = 0
        self.run_output = self.run_status = None
        self.run_buttons = []
        self.shutdown_after = False   # Run page's "shut down when done", for the next run only
        self.shutdown_toggle = None
        self.stopping = False
        self.run_timer = QTimer(self)
        self.run_timer.timeout.connect(self.poll_run)
        self.save_timer = QTimer(self)   # saves a moment after the last change
        self.save_timer.setSingleShot(True)
        self.save_timer.timeout.connect(self.save)
        self.saved_note = QTimer(self)   # takes "Saved" off the bar again
        self.saved_note.setSingleShot(True)
        self.saved_note.timeout.connect(lambda: self.status.text() == self.tr("saved") and self.set_status(""))
        if gamma_marker().exists() and self.running_info() is None:
            try:
                restore_gamma()  # an earlier run ended without putting the screen back
            except Exception:
                pass
        self.ripples = ClickRipples(self)   # every click answers with a ripple
        QApplication.instance().installEventFilter(self.ripples)
        self.setWindowTitle("Gachashift")
        self.resize(1000, 700)
        self.setMinimumSize(860, 560)
        self.restore_place()
        self.build()
        self.watch_timer = QTimer(self)  # shows Stop whenever any run is going on
        self.watch_timer.timeout.connect(self.watch_runs)
        self.watch_timer.start(2000)
        self.update_found.connect(self.on_update_found)
        self.update_progress.connect(lambda p: self.set_status(self.tr("update.downloading", n=p), "accent"))
        self.update_ready.connect(self.on_update_ready)
        self.update_failed.connect(self.on_update_failed)
        self.tools_found.connect(self.on_tools_found)
        self.health_checked.connect(self.on_health_checked)
        self.preflight_done.connect(self.on_preflight_done)
        self.issues_found.connect(self.on_issues_found)
        self.check_health()
        try:
            from .. import remote
            remote.keep_running(self.cfg)   # Telegram commands, when that is on
        except Exception as e:
            print(f"Telegram listener not started: {e}")
        if self.cfg["options"].get("check_updates", True):
            # in the background, so a slow or missing connection never delays the window
            threading.Thread(target=self.check_updates, daemon=True).start()
        if self.cfg["options"].get("known_issues", True):
            self.check_known_issues()

    def check_updates(self):
        found = newer_release()
        if found:
            self.update_found.emit(found)

    def check_known_issues(self):
        """Ask GitHub for the known issues, in the background like the update check."""
        cfg = copy.deepcopy(self.cfg)
        threading.Thread(target=lambda: self.issues_found.emit(knownissues.active(cfg)), daemon=True).start()

    def on_issues_found(self, issues):
        if not self.cfg["options"].get("known_issues", True):
            return   # turned off while GitHub was being asked
        changed, self.known = issues != self.known, issues
        if changed and self.page in ("home", "games"):
            self.show_page(self.page)
        self.tell_known_issues()

    def set_known_issues(self, on):
        """General's switch: off takes the line off Home at once, on asks GitHub again."""
        self.set_option("known_issues", on)
        if on:
            self.check_known_issues()
        else:
            self.known = []
            self.changed()   # Home is kept built: it is built anew without its line

    def tell_known_issues(self):
        """Show the issues not shown before, once, in a small window. Only while someone is
        at the App and no run is going on: a window opening by itself must never get between
        a tool and its game."""
        if self.known_dialog is not None or not self.isActiveWindow():
            return
        new = knownissues.unseen(self.known)
        if not new or self.run_handle is not None or self.running_info():
            return
        knownissues.mark_seen(new)
        self.show_known_issues(new)

    def show_known_issues(self, issues):
        if self.known_dialog is not None or not issues:
            return
        self.known_dialog = known.dialog(self, issues)
        self.known_dialog.finished.connect(lambda *_: setattr(self, "known_dialog", None))
        self.known_dialog.open()

    def changeEvent(self, event):
        if (event.type() == QEvent.ActivationChange and self.isActiveWindow()
                and getattr(self, "known", None)):
            # found while the App was in the background: told when its owner comes back to it
            QTimer.singleShot(400, self.tell_known_issues)
        super().changeEvent(event)

    def check_health(self):
        """Look for Windows and tool settings that would stop the morning run (takes a moment)."""
        cfg = copy.deepcopy(self.cfg)  # the settings page may change it meanwhile
        lang = self.lang

        def work():
            tooltasks.warm(cfg["games"], lang)   # so the Games page opens quickly the first time
            problems = health.check()
            problems += toolcheck.check(cfg)
            self.health_checked.emit(problems)
        threading.Thread(target=work, daemon=True).start()

    def start_preflight(self):
        """Every check at once, plus a test message (a few seconds, in the background)."""
        if self.preflight == "busy":
            return
        self.preflight = "busy"
        if self.cfg != self.saved_cfg:
            self.save()
        cfg = copy.deepcopy(self.saved_cfg)  # what the morning run will actually use
        text = self.tr("preflight.message")

        def work():
            try:
                result = preflight.check(cfg, text)
            except Exception as e:  # never leave the button stuck on "checking"
                result = ([health.Problem("preflight.error", {"error": f"{type(e).__name__}: {e}"})], [])
            self.preflight_done.emit(result)
        threading.Thread(target=work, daemon=True).start()
        if self.page == "run":
            self.show_page("run")

    def on_preflight_done(self, result):
        self.preflight = result
        problems, _ = result
        # the Windows and tool findings are what Home's check shows too
        self.health = [p for p in problems if p.key.startswith(("health.", "tool."))]
        if self.page in ("run", "home"):
            self.show_page(self.page)

    def fix_tool(self, problem):
        """Change the tool's own setting behind a problem, then check again."""
        error = toolfix.fix(problem.game, problem.key, self.cfg["games"].get(problem.game, {}))
        if error:
            self.set_status(self.tr(error), "fail")
            return
        self.set_status(self.tr("fix.done"), "ok")
        if isinstance(self.preflight, tuple):
            problems, reached = self.preflight
            self.preflight = ([p for p in problems if p is not problem], reached)
        self.health = [p for p in self.health if not (p.game == problem.game and p.key == problem.key)]
        self.show_page(self.page)
        self.check_health()

    def on_health_checked(self, problems):
        self.health = problems
        if self.page == "home":
            self.show_page("home")

    @staticmethod
    def open_fix(fix):
        if fix.startswith("ms-settings:"):
            os.startfile(fix)
        else:
            subprocess.Popen(fix, shell=True)

    def find_tools(self):
        """Search for every game's tool in the background (it can take up to 20 seconds)."""
        if self.finding:
            return
        self.finding = True
        self.set_status(self.tr("finder.searching"), "accent")
        games_cfg = copy.deepcopy(self.cfg["games"])

        def work():
            found = finder.settings_from(finder.search(finder.search_roots()))
            # where each tool already starts its game beats a file found on the disk
            finder.fill_missing(games_cfg, found)
            for gid, path in toolfix.game_paths_from_tools(games_cfg).items():
                found.setdefault(gid, {})["game_path"] = path
            self.tools_found.emit(found)
        threading.Thread(target=work, daemon=True).start()

    def find_and_show(self):
        """Find tools from the setup guide on Home, whose button then says it is looking."""
        self.find_tools()
        if self.page == "home":
            self.show_page("home")

    def on_tools_found(self, found):
        self.finding = False
        changed = finder.fill_missing(self.cfg["games"], found)
        if self.page in ("games", "home"):
            self.show_page(self.page)  # show the filled-in paths
        if changed:
            names = "、" if self.lang == "zh" else ", "
            self.set_status(self.tr("finder.filled", games=names.join(
                plain_name(gid, self.lang) for gid in changed)), "ok")
        else:
            self.set_status(self.tr("finder.nothing"), "")

    def on_update_found(self, release):
        self.update_info = release
        if self.page == "home":
            self.show_page("home")

    def install_update(self):
        """Download and check the new version in the background, then close so the updater
        can replace the files and open the new version."""
        if self.updating:
            return
        if self.run_handle is not None or self.running_info():
            self.set_status(self.tr("update.busy"), "fail")
            return
        if self.cfg != self.saved_cfg:
            self.save()  # settings live in config.json, which the update leaves alone
        self.updating = True
        self.set_status(self.tr("update.downloading", n=0), "accent")
        release = self.update_info

        def work():
            try:
                self.update_ready.emit(str(selfupdate.prepare(release, self.update_progress.emit)))
            except Exception as e:  # anything at all: the old version keeps working
                self.update_failed.emit(str(e))

        threading.Thread(target=work, daemon=True).start()

    def on_update_ready(self, script):
        if self.run_handle is not None or self.running_info():
            self.updating = False  # a run started during the download; try again later
            self.set_status(self.tr("update.busy"), "fail")
            return
        # the Telegram listener runs from the same files; the new version starts it again
        from .. import remote
        remote.stop_listener()
        selfupdate.start_updater(script)
        QApplication.instance().quit()

    def on_update_failed(self, reason):
        self.updating = False
        self.set_status(self.tr("update.failed", reason=reason), "fail")

    # ---------- helpers ----------
    @property
    def lang(self):
        return self.cfg.get("language", "en")

    def tr(self, key, **kwargs):
        return t(self.lang, key, **kwargs)

    def set_status(self, text, kind=""):
        self.status.setText(text)
        self.status.setProperty("kind", kind)
        restyle(self.status)

    KEPT_PAGES = ("settings", "home")   # the heavy pages: built ahead, shown at once

    def page_basis(self, name):
        """Everything a kept page shows; when this differs, the page is built anew."""
        basis = [copy.deepcopy(self.cfg)]
        if name == "home":
            try:
                results = os.path.getmtime(last_results_file())
            except OSError:
                results = None
            basis += [results, self.schedule, datetime.date.today(), id(self.update_info),
                      [id(p) for p in self.health], self.lang, [issue["id"] for issue in self.known]]
        return basis

    def drop_kept(self, name):
        page = self.kept.pop(name, None)
        self.kept_for.pop(name, None)
        if page is not None:
            try:
                page.deleteLater()
            except RuntimeError:
                pass   # went with the window's old layout

    def prepare_pages(self):
        """Build the kept pages while nothing else is going on, so visiting them is instant."""
        builders = {"settings": settings.build, "home": home.build}
        for name in self.KEPT_PAGES:
            if name not in self.kept and self.page != name:
                self.kept[name] = builders[name](self)
                self.kept[name].hide()
                self.kept_for[name] = self.page_basis(name)

    def changed(self):
        stale = [name for name in list(getattr(self, "kept", {}))
                 if self.page != name and self.kept_for.get(name) != self.page_basis(name)]
        for name in stale:
            self.drop_kept(name)   # something it shows changed on another page
        if stale:
            QTimer.singleShot(900, self.prepare_pages)
        if getattr(self, "stop_button", None) is not None and self.stop_button.isVisible():
            return  # the bar is showing that a run is going on
        # there is no Save button: a change is saved by itself a moment after the last one,
        # so typing a path doesn't write the file on every letter
        if self.cfg != self.saved_cfg:
            self.save_timer.start(500)

    def set_game_value(self, gid, key, value):
        self.cfg["games"][gid][key] = value
        self.changed()

    def set_option(self, key, value):
        self.cfg["options"][key] = value
        self.changed()

    def set_option_now(self, key, value):
        """Change and save one option at once, leaving other unsaved changes as they are
        (for a switch next to a Run button, which won't start with unsaved changes)."""
        self.cfg["options"][key] = value
        self.saved_cfg["options"][key] = value
        save_config(self.saved_cfg)
        self.changed()

    def set_language(self, key, value):
        self.cfg[key] = value
        if key == "language":
            self.build()  # every label changes
        else:
            self.changed()

    def open_game(self, gid, to_report=False):
        """to_report: scroll down to the game's last run (a yellow or red line on Home)."""
        self.current_game = gid
        self.to_report = to_report
        self.show_page("games", keep_scroll=False)   # another game's page starts at its top

    def setup_steps(self):
        """The first-run checklist, worked out from the settings themselves."""
        enabled = [g.id for g in ordered(self.cfg) if self.cfg["games"][g.id].get("enabled")]
        tg = self.cfg["telegram"]
        setup = self.cfg.setdefault("setup", {"test_run_done": False, "skip_telegram": False})
        not_ready = [g for g in enabled if missing_items(g, self.cfg["games"][g])]

        def skip_telegram():
            setup["skip_telegram"] = True
            self.changed()
            self.show_page("home")

        def games_picked():
            setup["games_picked"] = True
            self.changed()
            self.show_page("home")

        # choosing games is done when the player says so (or has plainly moved on), not at the
        # first switch: they may want several
        picked = setup.get("games_picked") or setup.get("test_run_done") or bool(self.schedule)
        return [
            {"key": "step1", "done": bool(enabled) and bool(picked), "go": games_picked, "ready": bool(enabled)},
            {"key": "step2", "done": bool(enabled) and not not_ready, "games": enabled,
             "go": lambda: self.open_game(not_ready[0] if not_ready else (enabled or ["endfield"])[0])},
            # one finished run from the Run page is enough, however many games are turned on
            {"key": "step3", "done": bool(setup.get("test_run_done")), "go": lambda: self.show_page("run")},
            {"key": "step4", "done": bool(setup.get("skip_telegram")) or bool(
                tg.get("enabled") and tg.get("bot_token") and tg.get("chat_id")) or bool(
                self.cfg.get("discord", {}).get("enabled") and self.cfg["discord"].get("webhook_url")),
             "go": lambda: self.show_page("settings", "telegram"), "skip": skip_telegram},
            {"key": "step5", "done": bool(self.schedule), "go": lambda: self.show_page("schedule")},
        ]

    # ---------- appearance ----------
    def apply_theme(self):
        theme.current.load(self.cfg["appearance"])
        QApplication.instance().setStyleSheet(theme.stylesheet(self.lang))
        self.update()
        self.changed()

    def paintEvent(self, _):
        """The background: a plain colour, or the user's image cropped to fill the window
        with a light veil so text on the panels stays readable."""
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(theme.BG))
        path = theme.current.background
        if path and os.path.exists(path):
            if self._background[0] != path:
                pixmap = QPixmap(path)
                self._background = (path, pixmap, veil_strength(pixmap))
            pixmap = self._background[1]
            if not pixmap.isNull():
                # scaling a large picture smoothly is slow, and a page sliding repaints the
                # window every frame: keep the scaled copy until the window's size changes
                key = (path, self.width(), self.height())
                if getattr(self, "_scaled_key", None) != key:
                    self._scaled = pixmap.scaled(self.size(), Qt.KeepAspectRatioByExpanding,
                                                 Qt.SmoothTransformation)
                    self._scaled_key = key
                scaled = self._scaled
                x = (scaled.width() - self.width()) // 2
                y = (scaled.height() - self.height()) // 2
                p.drawPixmap(0, 0, scaled, x, y, self.width(), self.height())
                # brighter images get a stronger veil, so white text outside the panels
                # (page titles, the save status) stays readable on any picture
                veil = QColor(theme.BG)
                veil.setAlpha(self._background[2])
                p.fillRect(self.rect(), veil)

    # ---------- layout ----------
    def build(self):
        """(Re)build the whole window, e.g. after the language changes."""
        for name in list(self.kept):
            self.drop_kept(name)   # their texts are in the old language
        old = self.layout()
        if old:
            QWidget().setLayout(old)  # detach the old layout and its widgets
        theme.current.load(self.cfg["appearance"])
        QApplication.instance().setStyleSheet(theme.stylesheet(self.lang))

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # the tabs, centred along the top; the name and version on the left, balanced on the right
        top = QFrame()
        top.setObjectName("topbar")
        bar_row = QHBoxLayout(top)
        bar_row.setContentsMargins(20, 10, 20, 10)
        version = label(f"Gachashift v{__version__}", "hint")
        bar_row.addWidget(version, 1)
        self.nav = PillTabs([(name, self.tr(f"nav.{name}")) for name in PAGES],
                            self.page if self.page in PAGES else "home")
        self.nav.picked.connect(self.show_page)
        bar_row.addWidget(self.nav)
        bar_row.addStretch(1)
        root.addWidget(top)

        right = QVBoxLayout()
        right.setContentsMargins(28, 16, 20, 14)
        right.setSpacing(10)
        self.scroll = SmoothScroll()
        right.addWidget(self.scroll, 1)

        bar = QHBoxLayout()
        self.status = shadowed(label("", "status"))
        bar.addWidget(self.status, 1)
        self.stop_button = button(self.tr("bar.stop"), "danger", self.stop_run)
        self.stop_button.hide()
        bar.addWidget(self.stop_button)
        right.addLayout(bar)
        root.addLayout(right, 1)
        self.show_page(self.page, animate=False)
        QTimer.singleShot(600, self.prepare_pages)

    def rebuild_soon(self, name, delay=None):
        """Rebuild a page once a switch on it has finished sliding, so its motion is seen."""
        from .widgets import Toggle
        QTimer.singleShot(Toggle.SLIDE_MS + 40 if delay is None else delay,
                          lambda: self.page == name and self.show_page(name))

    def show_page(self, name, section=None, animate=True, keep_scroll=True, fade=False):
        """Show a page. The same page again is rebuilt where it was scrolled to (a switch on
        Home rebuilds it); another page slides in from the side of its tab."""
        if name in SETTINGS_PAGES:
            name, section = "settings", section or SETTINGS_PAGES[name]
        if name == "settings" and section:
            current = self.scroll.widget()
            if self.page == "settings" and hasattr(current, "show_section") and section != self.settings_section:
                current.show_section(section)   # already on Settings: just slide to the category
                return
            self.settings_section = section
        before = self.page
        self.page = name
        builders = {"home": home.build, "games": games.build, "run": run.build,
                    "schedule": schedule.build, "history": history.build, "settings": settings.build}

        def change():
            self.run_output = self.run_status = None  # the Run page recreates these
            self.run_buttons = []
            shown = self.scroll.widget()
            if shown is not None and before in self.kept and shown is self.kept[before] and before != name:
                self.scroll.takeWidget().hide()   # kept for the next visit, not deleted
                self.kept_for[before] = self.page_basis(before)   # as its switches show now
            if name in self.KEPT_PAGES:
                # built ahead of time and kept: a visit only has to show it. The same page
                # asked for again (a switch on it) is always built anew.
                if before == name or name not in self.kept or self.kept_for.get(name) != self.page_basis(name):
                    if name in self.kept and self.kept[name] is shown:
                        self.kept.pop(name)   # the scroll area deletes it when replaced
                    self.drop_kept(name)
                    self.kept[name] = builders[name](self)
                    self.kept_for[name] = self.page_basis(name)
                page = self.kept[name]
                if name == "settings" and self.settings_section != getattr(page, "section", None):
                    page.show_section(self.settings_section, animate=False)
            else:
                page = builders[name](self) if name in builders else self.placeholder(name)
            self.scroll.setWidget(page)
            page.show()

        if before == name and fade:
            slide_to(self.scroll, change)   # the same tab, another view: it fades in
        elif before == name:
            kept = self.scroll.keep_position() if keep_scroll else 0
            change()
            if self.scroll.widget().layout() is not None:
                self.scroll.widget().layout().activate()
            self.scroll.verticalScrollBar().setValue(kept)
        elif animate and before in PAGES and name in PAGES:
            # the highlight starts with the page, once it is built, so the two move as one
            slide_to(self.scroll, change, dx=1 if PAGES.index(name) > PAGES.index(before) else -1,
                     then=lambda: self.nav.pick(name))
        else:
            change()
            self.nav.pick(name, animate=False)
        self.changed()
        self.watch_runs()

    def placeholder(self, name):
        page = QWidget()
        col = QVBoxLayout(page)
        col.setContentsMargins(0, 0, 0, 0)
        col.addWidget(shadowed(label(self.tr(f"nav.{name}"), "h1")))
        col.addWidget(label(self.tr("soon"), "muted", wrap=True))
        col.addStretch()
        return page

    # ---------- running ----------
    def run_busy(self):
        return self.run_handle is not None or self.running_info() is not None

    def start_run(self, *options):
        if self.cfg != self.saved_cfg:
            self.save()   # a change from the last half second: the run reads the saved file
        # the run writes everything it prints to today's log; the app shows that file as it grows
        self.run_log = str(app_dir() / "logs" / f"gachashift_{datetime.date.today():%Y-%m-%d}.log")
        self.run_start_offset = self.run_offset = log_size(self.run_log)
        program, arguments = self_command(*options)
        handle = start_elevated(arguments, program)
        if not handle:
            self.run_status.setText(self.tr("test.denied"))
            return
        self.run_handle = handle
        for b in self.run_buttons:
            b.setEnabled(False)
        self.run_status.setText(self.tr("test.running"))
        self.run_output.clear()
        self.run_timer.start(700)

    def poll_run(self):
        finished = process_finished(self.run_handle)
        new = read_since(self.run_log, self.run_offset)
        self.run_offset = log_size(self.run_log)
        if new and self.run_output is not None:
            self.run_output.moveCursor(self.run_output.textCursor().MoveOperation.End)
            self.run_output.insertPlainText(new)
            self.run_output.verticalScrollBar().setValue(self.run_output.verticalScrollBar().maximum())
        if not finished:
            return
        self.run_timer.stop()
        ctypes.windll.kernel32.CloseHandle(self.run_handle)
        self.run_handle = None
        # one finished run completes the setup checklist's test step
        for cfg in (self.cfg, self.saved_cfg):
            cfg.setdefault("setup", {})["test_run_done"] = True
        save_config(self.saved_cfg)
        for b in self.run_buttons:
            b.setEnabled(True)
        # the switch counted for that run only (if it ran to the end, the PC is shutting down)
        self.shutdown_after = False
        if self.shutdown_toggle is not None:
            self.shutdown_toggle.setChecked(False)
        if self.run_status is not None:
            self.run_status.setText(self.tr("test.done"))

    @staticmethod
    def running_info():
        """Details of a run in progress (from the app or the schedule), or None."""
        try:
            info = json.loads(running_file().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return info if run_alive(info) else None

    def watch_runs(self):
        info = self.running_info()
        running = info is not None
        if self.page == "run":
            # the Run page follows the run: its running view while one goes on, back after
            shows_run = getattr(self.scroll.widget(), "running_view", False)
            if running != shows_run and not getattr(self, "_rebuilding_run", False):
                self._rebuilding_run = True
                try:
                    self.show_page("run", fade=True)
                finally:
                    self._rebuilding_run = False
                return
            if running:
                run.refresh_running(self, info)
        self.stop_button.setVisible(running)
        if running:
            self.stop_button.setEnabled(not self.stopping)
            self.set_status(self.tr("bar.stopping" if self.stopping else "bar.running"), "accent")
        elif self.stopping:
            self.stopping = False
            self.changed()

    def stop_run(self):
        stop_file().touch()  # the run checks for this file every second
        self.stopping = True
        self.watch_runs()

    # ---------- save and close ----------
    def save(self):
        self.save_timer.stop()
        save_config(self.cfg)
        self.saved_cfg = copy.deepcopy(self.cfg)
        problems = []
        for game_cls in ordered(self.cfg):
            game_cfg = self.cfg["games"][game_cls.id]
            if game_cfg.get("enabled"):
                missing = missing_items(game_cls.id, game_cfg)
                if missing:
                    names = ", ".join(self.tr(f"f.{key}") for key in missing)
                    problems.append(f"{plain_name(game_cls.id, self.lang)} ({names})")
        if getattr(self, "stop_button", None) is not None and self.stop_button.isVisible():
            return  # the bar is showing that a run is going on
        if problems:
            self.set_status(self.tr("save.missing", items="; ".join(problems)), "fail")
        else:
            self.set_status(self.tr("saved"), "ok")
            self.saved_note.start(2500)

    # ---------- where the window was ----------
    @staticmethod
    def place_file():
        return app_dir() / "window.json"

    def restore_place(self):
        """The size, position and page the window had when it was last closed."""
        try:
            place = json.loads(self.place_file().read_text(encoding="utf-8"))
            x, y, w, h = (int(v) for v in place["rect"])
        except (OSError, ValueError, KeyError, TypeError):
            return
        screen = QApplication.screenAt(QPoint(x + w // 2, y + 20))
        if screen is None:
            return   # that screen is gone: keep the default place
        self.resize(max(w, self.minimumWidth()), max(h, self.minimumHeight()))
        self.move(x, y)
        if place.get("maximized"):
            self.setWindowState(Qt.WindowMaximized)
        if place.get("page") in PAGES and place["page"] != "run":
            self.page = place["page"]
        if place.get("settings_section") in settings.CATEGORIES:
            self.settings_section = place["settings_section"]

    def keep_place(self):
        rect = self.normalGeometry() if self.isMaximized() else self.geometry()
        place = {"rect": [rect.x(), rect.y(), rect.width(), rect.height()], "maximized": self.isMaximized(),
                 "page": self.page, "settings_section": self.settings_section}
        try:
            self.place_file().write_text(json.dumps(place), encoding="utf-8")
        except OSError:
            pass

    def closeEvent(self, event):
        if self.run_handle is not None:
            self.show_page("run")  # a run started here is still going; keep its output visible
            event.ignore()
            return
        if self.cfg != self.saved_cfg:
            self.save()   # a change from the last half second
        self.keep_place()
        event.accept()
