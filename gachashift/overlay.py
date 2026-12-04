"""A small see-through window on the right of the screen while a run is going: which game is
running, for how long, and the last lines of the log.

Most tools take over the mouse while they play, and the game covers both Gachashift's own
window and the tray, so without this there is no way to see what a run is doing. Two things
keep the window from getting in the tools' way:

- Screenshots can't see it (Windows' WDA_EXCLUDEFROMCAPTURE, from Windows 10 2004). Tools
  that look at the whole screen, and Gachashift's own search for a pop-up's ×, see the game
  under it as if it weren't there. On an older Windows the window isn't shown at all.
- Clicks go through it to whatever is under it, and it never takes the focus.

Like the tray icon, it is only redrawn while the run waits in system.pause(), which happens
many times a second. Nothing here may ever stop a run: every failure just hides the window."""

import collections
import datetime
import os
import time

from .config import app_dir

WIDTH, HEIGHT = 440, 200
MARGIN = 12          # from the right edge of the screen
LINES = 6            # log lines shown
READ_EVERY = 0.5     # seconds between two reads of the log
TOPMOST_EVERY = 5    # seconds between two reminders to Windows to keep it on top
OPACITY = 0.78

WDA_EXCLUDEFROMCAPTURE = 0x11
GWL_EXSTYLE = -20
WS_EX_NOACTIVATE = 0x08000000
HWND_TOPMOST = -1
SWP_NOSIZE, SWP_NOMOVE, SWP_NOACTIVATE = 0x1, 0x2, 0x10


def run_log_path(day=None):
    """Today's run log, as __main__.start_run_log names it."""
    return app_dir() / "logs" / f"gachashift_{(day or datetime.date.today()):%Y-%m-%d}.log"


class LogTail:
    """The last few lines added to a log since this was made."""

    def __init__(self, path, lines=LINES):
        self.path = str(path)
        self.lines = collections.deque(maxlen=lines)
        self.partial = ""
        try:
            self.offset = os.path.getsize(self.path)
        except OSError:
            self.offset = 0

    def read(self):
        """The newest lines (oldest first), after taking in what was written since last time."""
        try:
            size = os.path.getsize(self.path)
            if size < self.offset:   # a new file (a new day): start from its top
                self.offset, self.partial = 0, ""
            if size > self.offset:
                with open(self.path, "rb") as f:
                    f.seek(self.offset)
                    data = f.read(size - self.offset)
                self.offset = size
                text = self.partial + data.decode("utf-8", errors="replace")
                *done, self.partial = text.split("\n")
                for line in done:
                    line = line.rstrip("\r")
                    if line.strip():
                        self.lines.append(line)
        except OSError:
            pass
        return list(self.lines)


def place(screen, size=(WIDTH, HEIGHT), margin=MARGIN):
    """Top-left corner for the window: against the right edge of the screen, halfway down.
    screen is the screen's usable area as (left, top, width, height)."""
    left, top, width, height = screen
    return left + width - size[0] - margin, top + (height - size[1]) // 2


def elapsed_text(seconds):
    seconds = max(0, int(seconds))
    hours, rest = divmod(seconds, 3600)
    return f"{hours}:{rest // 60:02d}:{rest % 60:02d}" if hours else f"{rest // 60}:{rest % 60:02d}"


def short(line, limit=160):
    """A log line for the small window: "[13:55:33] text" as "13:55:33 text", cut if very long."""
    if line.startswith("[") and line[9:11] == "] ":
        line = line[1:9] + " " + line[11:]
    return line if len(line) <= limit else line[:limit - 1] + "…"


def tasks_line(shown, lang):
    """The running game's tasks in one line: "✓ 3/6 · ● Daily commissions", with "⚠ 1" when
    some went wrong. shown is what live.LiveTasks saves; "" when there is nothing to say."""
    rows = (shown or {}).get("rows") or []
    if not rows:
        return ""
    count = lambda state: sum(1 for row in rows if row.get("state") == state)   # noqa: E731
    parts = [f"✓ {count('done')}/{len(rows)}"]
    if count("warn"):
        parts.append(f"⚠ {count('warn')}")
    now = next((row for row in rows if row.get("state") == "running"), None)
    if now:
        names = now.get("names") or {}
        parts.append("● " + (names.get(lang) or names.get("en") or ""))
    return " · ".join(parts)


def exclude_from_capture(hwnd):
    """Hide the window from every screenshot; True if Windows agreed."""
    try:
        import ctypes
        return bool(ctypes.windll.user32.SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE))
    except Exception:
        return False


def _never_activate(hwnd):
    try:
        import ctypes
        user32 = ctypes.windll.user32
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE, user32.GetWindowLongW(hwnd, GWL_EXSTYLE) | WS_EX_NOACTIVATE)
    except Exception:
        pass


def _keep_on_top(hwnd):
    try:
        import ctypes
        ctypes.windll.user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0,
                                          SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
    except Exception:
        pass


class RunOverlay:
    def __init__(self, text, log_path=None, clock=time.time, hint=""):
        self.clock, self.started = clock, clock()
        self.window = None
        self.text, self.hint = text, hint
        self.task_text = ""
        self.tail = LogTail(log_path or run_log_path())
        self.read_at = self.topmost_at = 0.0
        try:
            self._build()
        except Exception as e:  # no window is fine; the run itself matters
            print(f"progress window unavailable: {type(e).__name__}: {e}")
            self.window = None

    def _build(self):
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QFont
        from PySide6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget

        app = QApplication.instance() or QApplication([])
        window = QWidget(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
                         | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus)
        window.setAttribute(Qt.WA_ShowWithoutActivating)
        window.setAttribute(Qt.WA_TranslucentBackground)
        window.setWindowOpacity(OPACITY)
        window.setFixedSize(WIDTH, HEIGHT)
        window.setStyleSheet(
            "QWidget#panel { background: rgba(18, 20, 28, 230); border-radius: 10px; }"
            "QLabel { color: #e8e8ee; background: transparent; }"
            "QLabel#title { color: #F4B860; font-weight: 600; }"
            "QLabel#tasks { color: #9fe0b0; }"
            "QLabel#hint { color: #9aa0b4; font-size: 8pt; }")
        panel = QWidget(window)
        panel.setObjectName("panel")
        panel.setGeometry(0, 0, WIDTH, HEIGHT)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(4)
        self.title = QLabel(panel)
        self.title.setObjectName("title")
        self.log = QLabel(panel)
        self.log.setTextFormat(Qt.PlainText)
        # long lines wrap; the newest line stays at the bottom, the oldest go off the top
        self.log.setWordWrap(True)
        self.log.setAlignment(Qt.AlignLeft | Qt.AlignBottom)
        mono = QFont("Consolas")
        mono.setStyleHint(QFont.Monospace)
        mono.setPointSize(8)
        self.log.setFont(mono)
        self.tasks_label = QLabel(panel)   # the running game's tasks, once its tool has logged one
        self.tasks_label.setObjectName("tasks")
        self.tasks_label.setTextFormat(Qt.PlainText)
        self.tasks_label.hide()
        layout.addWidget(self.title)
        layout.addWidget(self.tasks_label)
        layout.addWidget(self.log, 1)
        if self.hint:
            footer = QLabel(self.hint, panel)
            footer.setObjectName("hint")
            layout.addWidget(footer)

        area = app.primaryScreen().availableGeometry()
        window.move(*place((area.x(), area.y(), area.width(), area.height())))
        window.show()
        self.hwnd = int(window.winId())
        if not exclude_from_capture(self.hwnd):
            # without this the tools could see it over the game and misread the screen
            window.hide()
            window.deleteLater()
            print("progress window not shown: this Windows can't hide it from screenshots "
                  "(needs Windows 10 2004 or newer)")
            return
        _never_activate(self.hwnd)
        self.window = window
        self.refresh(force=True)

    def status(self, text):
        self.text = text
        self.refresh(force=True)

    def tasks(self, shown, lang):
        """How far the running game's tool has got (see tasks_line)."""
        self.task_text = tasks_line(shown, lang)
        self.refresh(force=True)

    def refresh(self, force=False):
        """Called from the run's pause: redraw now and then."""
        if self.window is None:
            return
        try:
            now = self.clock()
            if force or now - self.read_at >= READ_EVERY:
                self.read_at = now
                self.title.setText(f"Gachashift · {self.text} · {elapsed_text(now - self.started)}")
                self.tasks_label.setText(self.task_text)
                self.tasks_label.setVisible(bool(self.task_text))
                self.log.setText("\n".join(short(line) for line in self.tail.read()))
            if now - self.topmost_at >= TOPMOST_EVERY:
                self.topmost_at = now
                _keep_on_top(self.hwnd)  # a game that makes itself topmost would cover it
        except Exception as e:
            print(f"progress window closed: {type(e).__name__}: {e}")
            self.close()

    def close(self):
        if self.window is not None:
            try:
                self.window.hide()
                self.window.deleteLater()
            except Exception:
                pass
            self.window = None


BANNER_SECONDS = 10
BANNER_WIDTH = 420


class Banner:
    """A short note in the bottom-right corner that goes away by itself, for when someone is
    full screen and mustn't be interrupted (busy.py). Like the progress window, clicks go
    through it and screenshots can't see it; where Windows can't hide it, it isn't shown.
    It shows over borderless full-screen games and videos; an exclusive full-screen game
    covers it, so the tray icon and the Telegram / Discord message carry the same news."""

    def __init__(self, text, seconds=BANNER_SECONDS, clock=time.time):
        self.clock, self.until = clock, clock() + seconds
        self.window = None
        try:
            self._build(text)
        except Exception as e:
            print(f"banner unavailable: {type(e).__name__}: {e}")
            self.window = None

    def _build(self, text):
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QApplication, QLabel, QWidget

        app = QApplication.instance() or QApplication([])
        window = QWidget(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
                         | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus)
        window.setAttribute(Qt.WA_ShowWithoutActivating)
        window.setAttribute(Qt.WA_TranslucentBackground)
        window.setWindowOpacity(OPACITY)
        note = QLabel(text, window)
        note.setObjectName("banner")
        note.setWordWrap(True)
        note.setStyleSheet("QLabel#banner { background: rgba(18, 20, 28, 235); color: #e8e8ee;"
                           " border-left: 4px solid #F4B860; border-radius: 8px; padding: 10px 14px; }")
        note.setFixedWidth(BANNER_WIDTH)
        note.adjustSize()
        window.setFixedSize(note.size())
        area = app.primaryScreen().availableGeometry()
        window.move(area.x() + area.width() - note.width() - MARGIN,
                    area.y() + area.height() - note.height() - MARGIN)
        window.show()
        self.hwnd = int(window.winId())
        if not exclude_from_capture(self.hwnd):
            window.hide()
            window.deleteLater()
            return
        _never_activate(self.hwnd)
        _keep_on_top(self.hwnd)
        self.window = window
        self.note = note

    def refresh(self):
        if self.window is not None and self.clock() >= self.until:
            self.close()

    def close(self):
        if self.window is not None:
            try:
                self.window.hide()
                self.window.deleteLater()
            except Exception:
                pass
            self.window = None
