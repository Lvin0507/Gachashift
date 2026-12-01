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

Nothing here may stop the morning run by itself failing: a signal that can't be read counts
as "nobody there", and a window or message that can't be shown is skipped."""

import datetime
import os
import time

from . import remote
from .i18n import t
from .system import StopRequested, clear_stop, pause, seconds_since_input, ts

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


def settings(cfg):
    opts = cfg.get("options", {})
    return {key: opts.get(key, value) for key, value in DEFAULTS.items()}


# --- who is there ---------------------------------------------------------------------------

QUNS_BUSY, QUNS_RUNNING_D3D_FULL_SCREEN, QUNS_PRESENTATION_MODE = 2, 3, 4


def fullscreen_running():
    """True when a program is full screen (Windows' own "don't show notifications now")."""
    try:
        import ctypes
        state = ctypes.c_int()
        if ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state)) != 0:
            return False
        return state.value in (QUNS_BUSY, QUNS_RUNNING_D3D_FULL_SCREEN, QUNS_PRESENTATION_MODE)
    except Exception:
        return False


def sound_playing(samples=5, gap=0.2, sleep=time.sleep):
    """True when something is coming out of the speakers, by their peak meter over a second."""
    try:
        from ctypes import POINTER, cast
        from comtypes import CLSCTX_ALL
        from pycaw.pycaw import AudioUtilities, IAudioMeterInformation
        speakers = AudioUtilities.GetSpeakers()
        device = getattr(speakers, "_dev", speakers)  # newer pycaw wraps the device
        meter = cast(device.Activate(IAudioMeterInformation._iid_, CLSCTX_ALL, None),
                     POINTER(IAudioMeterInformation))
        for _ in range(samples):
            if meter.GetPeakValue() > 0.01:
                return True
            sleep(gap)
    except Exception:
        pass
    return False


def someone_here(o, idle=None, full=None, sound=None):
    """Why someone seems to be at the PC: a list of "input", "fullscreen", "sound"."""
    idle, full, sound = idle or seconds_since_input, full or fullscreen_running, sound or sound_playing
    reasons = []
    try:
        if o["busy_input_minutes"] and idle() < o["busy_input_minutes"] * 60:
            reasons.append("input")
    except Exception:
        pass
    if o["busy_fullscreen"] and full():
        reasons.append("fullscreen")
    if o["busy_sound"] and sound():
        reasons.append("sound")
    return reasons


def why_text(lang, reasons):
    return t(lang, "busy.sep").join(t(lang, f"busy.why.{r}") for r in reasons)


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
                     teller=None):
    """(START or SKIP, seconds waited) for the scheduled run."""
    o = settings(cfg)
    if not o["busy_check"]:
        return START, 0
    look = look or someone_here
    ask = ask or ask_window
    teller = teller or Teller(cfg, lang)
    began = clock()
    latest = began + o["busy_latest_hours"] * 3600
    reasons = []
    try:
        while True:
            reasons = look(o)
            if not reasons:
                return START, clock() - began
            at_latest = clock() >= latest
            if at_latest and o["busy_at_latest"] in (START, SKIP):
                choice = o["busy_at_latest"]
            elif "fullscreen" in reasons:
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
            remote.write_json(remote.waiting_file(), {"pid": os.getpid(), "kind": "busy",
                                                      "latest": clock_text(latest)})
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
        remote.remove(remote.waiting_file())
        teller.close()
