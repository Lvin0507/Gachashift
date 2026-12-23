"""Someone at the PC when the schedule fires.

A run takes over the mouse and keyboard for an hour or more, so the scheduled run first looks
whether someone is using the PC, and if so asks, waits or skips, as the player chose under
General. Every number here is a setting, because people use their PC at that hour in very
different ways (playing, watching something, working through the night).

Someone counts as being there when any of these is true (each can be turned off):

- the keyboard or mouse was used in the last few minutes (typing, playing);
- a program is full screen, by the signal Windows itself uses to hold back notifications
  (a full-screen game or video, a presentation);
- another program is playing sound (watching something without touching anything).

Then:

- Nothing full screen: a small window asks, without taking the focus: start now, later, or
  skip today. With no answer it does what General says (later, by default).
- Something full screen: nobody is asked, since the window could pull them out of their game.
  The player is told without being interrupted: the tray icon turns into "waiting" (with
  Start now / Skip today), a banner shows in a corner for a few seconds, and a message goes
  to Telegram / Discord. Once they leave full screen, the next look asks them.
- Waiting looks again every few minutes, and never past the latest time: then it asks once
  more and starts without an answer (or starts, or skips, as chosen).
- Ctrl+Alt+Shift+S, or Stop, while waiting skips today.
- A game or launcher Gachashift itself runs, full screen or playing sound with nobody
  touching the keyboard or mouse for half an hour, is what an earlier run left open, not a
  player (17 and 18 Dec 2026: Blue Archive's launcher, left by a run Windows ended, made two
  mornings wait for nobody).
- While waiting, the PC is kept from going to sleep, so the latest time really comes.

Nothing here may stop the morning run by itself failing: a signal that can't be read counts
as "nobody there", and a window or message that can't be shown is skipped."""

import datetime
import os
import time

from . import remote
from .i18n import t
from .system import KeepAwake, StopRequested, clear_stop, pause, seconds_since_input, ts

START, LATER, SKIP = "start", "later", "skip"

DEFAULTS = {
    "busy_check": True,         # look whether someone is using the PC when the schedule fires
    "busy_input_minutes": 2,    # keyboard or mouse used this recently counts (0: don't look)
    "busy_fullscreen": True,    # a full-screen program counts
    "busy_sound": True,         # another program playing sound counts
    "busy_countdown": 60,       # seconds the question waits for an answer
    "busy_no_answer": LATER,    # with no answer: later / start / skip
    "busy_every": 15,           # minutes between two looks while waiting
    "busy_latest_hours": 3,     # hours after the scheduled time it starts at the latest
    "busy_at_latest": "ask",    # at the latest time: ask (no answer starts) / start / skip
    "busy_notify": True,        # tell Telegram / Discord when it waits or skips
}
STEP = 5                        # seconds between two checks of the tray menu while waiting
LEFT_OVER_MINUTES = 30          # one of our games untouched this long was left by a run


def settings(cfg):
    opts = cfg.get("options", {})
    return {key: opts.get(key, value) for key, value in DEFAULTS.items()}


# --- who is there ---------------------------------------------------------------------------

QUNS_BUSY, QUNS_RUNNING_D3D_FULL_SCREEN, QUNS_PRESENTATION_MODE = 2, 3, 4


# Windows can say "busy" with nothing full screen (4 Dec 2026, 04:00: an empty desktop), so
# the window in front is looked at too. The desktop, the taskbar, the lock screen and live
# wallpapers are not someone using a program.
DESKTOP_CLASSES = {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"}
NOT_PROGRAMS = {"lockapp.exe", "explorer.exe", "wallpaper32.exe", "wallpaper64.exe", "lively.exe",
                "livelywpf.exe", "gachashift.exe"}


def foreground_window():
    """(class name, exe name, covers its whole screen) of the window in front, or None."""
    import ctypes
    from ctypes import wintypes

    import psutil

    from .system import _MonitorInfo
    user32 = ctypes.windll.user32
    user32.GetForegroundWindow.restype = wintypes.HWND
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return None
    name = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, name, 256)
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    try:
        exe = psutil.Process(pid.value).name()
    except psutil.Error:
        exe = ""
    rect = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    user32.MonitorFromWindow.restype = wintypes.HANDLE
    info = _MonitorInfo()
    info.cbSize = ctypes.sizeof(_MonitorInfo)
    if not user32.GetMonitorInfoW(user32.MonitorFromWindow(hwnd, 2), ctypes.byref(info)):
        return name.value, exe, False
    screen = info.rcMonitor
    covers = (rect.left <= screen.left and rect.top <= screen.top
              and rect.right >= screen.right and rect.bottom >= screen.bottom)
    return name.value, exe, covers


def fullscreen_running(foreground=None):
    """The full-screen program's exe name (True when it can't be named), else False. Windows'
    own "don't show notifications now" first, then the window in front must really cover its
    screen and be a program, not the desktop."""
    try:
        import ctypes
        state = ctypes.c_int()
        if ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state)) != 0:
            return False
        if state.value not in (QUNS_BUSY, QUNS_RUNNING_D3D_FULL_SCREEN, QUNS_PRESENTATION_MODE):
            return False
    except Exception:
        return False
    if state.value == QUNS_PRESENTATION_MODE:
        return True   # presentation settings: no window to look at
    try:
        window = (foreground or foreground_window)()
    except Exception:
        return True   # can't look: go by Windows
    if not window:
        return False
    cls, exe, covers = window
    if cls in DESKTOP_CLASSES or (exe or "").lower() in NOT_PROGRAMS or not covers:
        return False
    return exe or True


LOUD = 0.01   # a peak meter reading above this is sound


def session_peaks():
    """[(exe name, peak)] for each program with an audio session; "" for Windows' own sounds."""
    from pycaw.pycaw import AudioUtilities, IAudioMeterInformation
    found = []
    for session in AudioUtilities.GetAllSessions():
        try:
            peak = session._ctl.QueryInterface(IAudioMeterInformation).GetPeakValue()
            exe = session.Process.name() if session.Process else ""
        except Exception:
            continue
        found.append((exe, peak))
    return found


def loudest(peaks):
    """The exe name of the loudest program making sound, or "" when none can be named."""
    playing = sorted(((peak, exe) for exe, peak in peaks if exe and peak > LOUD), reverse=True)
    return playing[0][1] if playing else ""


def sound_playing(samples=5, gap=0.2, sleep=time.sleep, peaks=None):
    """What is coming out of the speakers, by their peak meter over a second: the program's exe
    name when it can be told (True when it can't), else False."""
    try:
        from comtypes import CLSCTX_ALL
        from pycaw.pycaw import AudioUtilities, IAudioMeterInformation
        speakers = AudioUtilities.GetSpeakers()
        device = getattr(speakers, "_dev", speakers)  # newer pycaw wraps the device
        # QueryInterface, not ctypes.cast: a cast makes a second owner of the one reference
        # Windows gave, both let go of it, and the second time is a read of freed memory that
        # now and then ends the whole program with no error and no report (found 23 Dec 2026
        # as a test run that vanished about once in thirty)
        meter = device.Activate(IAudioMeterInformation._iid_, CLSCTX_ALL, None).QueryInterface(
            IAudioMeterInformation)
        for _ in range(samples):
            if meter.GetPeakValue() > LOUD:
                try:
                    return loudest((peaks or session_peaks)()) or True
                except Exception:
                    return True
            sleep(gap)
    except Exception:
        pass
    return False


def left_over(program, own, idle):
    """True when the program is one of Gachashift's own games or launchers (own: exe names)
    and nobody has touched the keyboard or mouse for LEFT_OVER_MINUTES: an earlier run left
    it there. Someone playing that game themselves is seen by their input."""
    if not isinstance(program, str) or program.lower() not in {n.lower() for n in own if n}:
        return False
    try:
        return idle() >= LEFT_OVER_MINUTES * 60
    except Exception:
        return False


def someone_here(o, idle=None, full=None, sound=None, own=()):
    """Why someone seems to be at the PC: a list of "input", "fullscreen", "sound" (the last
    two as "fullscreen:<exe>" / "sound:<exe>" when the program is known). own: the exe names
    of the games and launchers Gachashift runs (left_over)."""
    idle, full, sound = idle or seconds_since_input, full or fullscreen_running, sound or sound_playing
    reasons = []
    try:
        if o["busy_input_minutes"] and idle() < o["busy_input_minutes"] * 60:
            reasons.append("input")
    except Exception:
        pass
    if o["busy_fullscreen"]:
        program = full()
        if program and not left_over(program, own, idle):
            reasons.append(f"fullscreen:{program}" if isinstance(program, str) else "fullscreen")
    if o["busy_sound"]:
        program = sound()
        if program and not left_over(program, own, idle):
            reasons.append(f"sound:{program}" if isinstance(program, str) else "sound")
    return reasons


def why_text(lang, reasons):
    def one(reason):
        kind, _, app = reason.partition(":")
        if app:
            return t(lang, f"busy.why.{kind}_app", app=app)
        return t(lang, f"busy.why.{reason}")
    return t(lang, "busy.sep").join(one(r) for r in reasons)


def is_fullscreen(reason):
    return reason == "fullscreen" or reason.startswith("fullscreen:")


def clock_text(when):
    return datetime.datetime.fromtimestamp(when).strftime("%H:%M")


# --- telling the player without interrupting ------------------------------------------------

class Teller:
    """The tray icon while waiting (with Start now / Skip today), a corner banner, and a
    message to Telegram / Discord. Every part fails soft."""

    def __init__(self, cfg, lang):
        self.cfg, self.lang = cfg, lang
        self.choice = None      # set from the tray menu
        self.messaged = False
        self.tray = self.banner = None

    def _tray(self):
        if self.tray is not None:
            return self.tray
        try:
            from PySide6.QtGui import QAction, QIcon
            from PySide6.QtWidgets import QApplication, QMenu, QStyle, QSystemTrayIcon
            from . import system
            from .tray import allow_taskbar_clicks, icon_file
            app = system._QT_APP = QApplication.instance() or QApplication([])
            app.setQuitOnLastWindowClosed(False)
            if not QSystemTrayIcon.isSystemTrayAvailable():
                return None
            allow_taskbar_clicks()
            path = icon_file()
            icon = QSystemTrayIcon(QIcon(path) if path else app.style().standardIcon(QStyle.SP_MediaPause))
            menu = QMenu()
            title = QAction("", menu)
            title.setEnabled(False)
            menu.addAction(title)
            menu.addSeparator()
            for key, choice in (("busy.start_now", START), ("busy.skip_today", SKIP)):
                action = QAction(t(self.lang, key), menu)
                action.triggered.connect(lambda _=False, c=choice: setattr(self, "choice", c))
                menu.addAction(action)
            icon.setContextMenu(menu)
            icon.show()
            self.tray = (app, icon, menu, title)
            system.set_pump(self.pump)
        except Exception as e:
            print(f"waiting tray icon unavailable: {type(e).__name__}: {e}")
            self.tray = False
        return self.tray

    def pump(self):
        if self.tray:
            self.tray[0].processEvents()
        if self.banner is not None:
            self.banner.refresh()

    def waiting(self, reasons, next_look, latest):
        why = why_text(self.lang, reasons)
        text = t(self.lang, "busy.waiting", why=why, at=clock_text(next_look), latest=clock_text(latest))
        print(f"[{ts()}] {text}")
        tray = self._tray()
        if tray:
            tray[3].setText(t(self.lang, "busy.tray", latest=clock_text(latest)))
            tray[1].setToolTip(("Gachashift: " + t(self.lang, "busy.tray", latest=clock_text(latest)))[:127])
        try:
            from .overlay import Banner
            if self.banner is not None:
                self.banner.close()
            self.banner = Banner(text)
        except Exception as e:
            print(f"banner not shown: {type(e).__name__}: {e}")
        if not self.messaged and settings(self.cfg)["busy_notify"]:
            self.messaged = True
            self._send(t(self.lang, "busy.message_waiting", why=why, latest=clock_text(latest)))
        self.pump()

    def skipped(self, reasons, by_hand=False):
        key = "busy.message_skipped_by_hand" if by_hand else "busy.message_skipped"
        text = t(self.lang, key, why=why_text(self.lang, reasons))
        print(f"[{ts()}] {text}")
        if settings(self.cfg)["busy_notify"]:
            self._send(text)

    def _send(self, text):
        try:
            from .report import send_text
            send_text(self.cfg, text)
        except Exception as e:
            print(f"could not send the message: {type(e).__name__}")

    def close(self):
        if self.banner is not None:
            self.banner.close()
            self.banner = None
        if self.tray:
            from . import system
            system.set_pump(None)
            try:
                self.tray[1].hide()
                self.tray[0].processEvents()
            except Exception:
                pass
        self.tray = None


def ask_window(lang, o, latest, at_latest):
    """The question, without taking the focus; START / LATER / SKIP, or None for no answer."""
    try:
        from .prompt import ask_before_start
        return ask_before_start(lang, seconds=o["busy_countdown"], no_answer=START if at_latest else o["busy_no_answer"],
                                later_minutes=None if at_latest else o["busy_every"],
                                latest=clock_text(latest))
    except Exception as e:  # no window: as if nobody answered
        print(f"could not ask: {type(e).__name__}: {e}")
        return None


# --- deciding -----------------------------------------------------------------------------------

def wait_for_free_pc(cfg, lang, log=print, clock=time.time, wait=pause, look=None, ask=None,
                     teller=None, own=(), start_by=None):
    """(START or SKIP, seconds waited) for the scheduled run.
    own: exe names of the games and launchers Gachashift runs (left_over).
    start_by: the latest the run can start and still be done before Windows ends it (seconds
    since the epoch), or None. The latest time is never past it: on 17 Dec 2026 a run that
    waited until 07:00 had three of its six hours left."""
    o = settings(cfg)
    if not o["busy_check"]:
        return START, 0
    look = look or (lambda o: someone_here(o, own=own))
    ask = ask or ask_window
    teller = teller or Teller(cfg, lang)
    began = clock()
    latest = began + o["busy_latest_hours"] * 3600
    if start_by is not None:
        latest = max(began, min(latest, start_by))
    reasons = []
    awake = KeepAwake().__enter__()   # no sleep before the latest time comes
    try:
        while True:
            reasons = look(o)
            if not reasons:
                return START, clock() - began
            at_latest = clock() >= latest
            if at_latest and o["busy_at_latest"] in (START, SKIP):
                choice = o["busy_at_latest"]
            elif any(is_fullscreen(r) for r in reasons):
                # asking would pull them out of their game or video: tell them instead
                choice = START if at_latest else o["busy_no_answer"]
            else:
                choice = ask(lang, o, latest, at_latest) or (START if at_latest else o["busy_no_answer"])
            if choice == LATER and at_latest:
                choice = START  # no waiting past the latest time
            log(f"[{ts()}] someone seems to be at the PC ({', '.join(reasons)}): {choice}")
            if choice == START:
                return START, clock() - began
            if choice == SKIP:
                teller.skipped(reasons)
                return SKIP, clock() - began
            next_look = min(clock() + o["busy_every"] * 60, latest)
            teller.waiting(reasons, next_look, latest)
            remote.write_json(remote.waiting_file(), dict(remote.own_process(), kind="busy",
                                                          latest=clock_text(latest)))
            while clock() < next_look:
                wait(min(STEP, next_look - clock()))
                teller.choice = remote.take_choice() or teller.choice   # /run or /skip
                if teller.choice == START:
                    return START, clock() - began
                if teller.choice == SKIP:
                    teller.skipped(reasons, by_hand=True)
                    return SKIP, clock() - began
    except StopRequested:  # Ctrl+Alt+Shift+S or Stop while waiting: not today
        clear_stop()
        teller.skipped(reasons, by_hand=True)
        return SKIP, clock() - began
    finally:
        awake.__exit__(None, None, None)
        remote.remove(remote.waiting_file())
        teller.close()
