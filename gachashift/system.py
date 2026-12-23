"""Windows helpers shared by every game: processes, logs, windows, real-mouse clicks,
and the quiet mode (mute + dim) used while a run is in progress."""

import ctypes
import datetime
import os
import subprocess
import threading
import time
from ctypes import wintypes

import psutil

from .config import app_dir


def ts():
    return datetime.datetime.now().strftime("%H:%M:%S")


# ---------- stopping a run ----------
class StopRequested(Exception):
    """Raised inside a run when the user asked Gachashift to stop."""


def stop_file():
    """Creating this file (from the App or the Stop shortcut) asks a running Gachashift to stop."""
    return app_dir() / "stop.request"


def stop_requested():
    return stop_file().exists()


# Held together anywhere, these stop the run: in the dark, with the screen dimmed to almost
# nothing, a key combination is easier to find than the tray icon (1 Dec)
STOP_KEYS = (0x11, 0x12, 0x10, ord("S"))   # Ctrl, Alt, Shift, S
STOP_KEYS_TEXT = "Ctrl+Alt+Shift+S"


def stop_keys_held():
    """True while Ctrl+Alt+Shift+S are all held down, whichever window has the focus."""
    try:
        user32 = ctypes.windll.user32
        return all(user32.GetAsyncKeyState(key) & 0x8000 for key in STOP_KEYS)
    except Exception:
        return False


def clear_stop():
    try:
        stop_file().unlink()
    except FileNotFoundError:
        pass


_PUMP = None  # called about once a second while a run waits (the tray icon's events)


def set_pump(pump):
    global _PUMP
    _PUMP = pump


PUMP_STEP = 0.1   # seconds between two looks at the tray icon's clicks while waiting


def pause(seconds):
    """Sleep, but give up at once with StopRequested if the user asked to stop. Every wait in a
    run goes through here, so a stop takes effect within a second wherever the run is. With a
    tray icon, its clicks are handled every PUMP_STEP so its menu opens and works at once."""
    end = time.time() + seconds
    while True:
        if _PUMP is not None:
            try:
                _PUMP()
            except Exception:
                pass
        if stop_keys_held() and not stop_requested():
            print(f"[{ts()}] {STOP_KEYS_TEXT} pressed; stopping the run")
            stop_file().touch()  # so every later check sees the stop too
        if stop_requested():
            raise StopRequested()
        left = end - time.time()
        if left <= 0:
            return
        time.sleep(min(PUMP_STEP if _PUMP is not None else 1.0, left))


def seconds_since_input():
    """How long ago the keyboard or mouse was last used in this session."""
    class LASTINPUTINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]

    info = LASTINPUTINFO()
    info.cbSize = ctypes.sizeof(info)
    ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info))
    return (ctypes.windll.kernel32.GetTickCount() - info.dwTime) / 1000


# ---------- processes ----------
def process_running(exe_name):
    """Exact name check via psutil (tasklist truncates long names)."""
    exe_name = exe_name.lower()
    return any((p.info.get("name") or "").lower() == exe_name for p in psutil.process_iter(["name"]))


# Processes that cleanup must leave alone: a launcher downloading a game update while other
# games run (two games can share a launcher, and each closes it when it's done)
_PROTECTED = set()


def protect(pids):
    _PROTECTED.update(pids)


def unprotect(pids):
    _PROTECTED.difference_update(pids)


# Launchers that were already open when the run began. They are the player's: HoYoPlay
# downloading another game, or simply left open (2 Dec: Star Rail was downloading when the
# morning run would have closed HoYoPlay after ZZZ). Cleanup leaves them alone, no update is
# clicked in them, and one left open isn't taken for a client update.
_ALREADY_OPEN = set()


def note_already_open(exe_names):
    """Remember (and protect) the launchers among exe_names running right now; their names."""
    names = {n.lower() for n in exe_names if n}
    found = set()
    for p in psutil.process_iter(["name"]):
        name = (p.info.get("name") or "").lower()
        if name in names:
            _ALREADY_OPEN.add(p.pid)
            found.add(p.info.get("name"))
    protect(_ALREADY_OPEN)
    return sorted(found)


def forget_already_open():
    unprotect(_ALREADY_OPEN)
    _ALREADY_OPEN.clear()


def opened_before(exe_name):
    """True when a process of this name was already running when the run began."""
    exe_name = (exe_name or "").lower()
    return bool(exe_name) and any(p.pid in _ALREADY_OPEN for p in psutil.process_iter(["name"])
                                  if (p.info.get("name") or "").lower() == exe_name)


def running_since_start(exe_name):
    """process_running, leaving out what was already open when the run began."""
    exe_name = (exe_name or "").lower()
    return any(p.pid not in _ALREADY_OPEN for p in psutil.process_iter(["name"])
               if (p.info.get("name") or "").lower() == exe_name)


def kill(exe_names):
    names = {n.lower() for n in exe_names if n}
    if _PROTECTED:
        kill_processes([p for p in psutil.process_iter(["name"])
                        if (p.info.get("name") or "").lower() in names])
        return
    for name in names:
        subprocess.run(["taskkill", "/F", "/IM", name],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def kill_and_wait(exe_names, timeout=30, sleep=None, running=None):
    """kill, then wait until the processes are really gone (asked once more halfway).
    taskkill returns before a launcher has finished closing, so the next game start could
    still see it open: 6 Dec, ZZZ after its update found HYP.exe "already open", didn't ask
    Steam, and HYP was gone a moment later. Returns True when all are gone."""
    sleep = sleep or time.sleep
    running = running or process_running
    names = [n for n in exe_names if n]
    kill(names)
    waited, again = 0, False
    while any(running(n) for n in names):
        if waited >= timeout:
            return False
        if not again and waited >= timeout / 2:
            kill(names)
            again = True
        sleep(1)
        waited += 1
    return True


def processes_in(folder):
    """Processes whose executable lives inside `folder` (e.g. a tool's bundled python).
    Matching on the path keeps us from touching our own python.exe or anyone else's."""
    root = os.path.normcase(os.path.abspath(folder)) + os.sep
    found = []
    for p in psutil.process_iter(["exe", "name"]):
        exe = p.info.get("exe")
        if exe and os.path.normcase(exe).startswith(root):
            found.append(p)
    return found


# GRYPHLINK (Endfield, and the Arknights PC client) runs under plain names such as
# Launcher.exe or Games.exe, which other programs use too, so it is told apart by its folder
GRYPHLINK_FOLDERS = ("gryphlink", "hypergryph")
GRYPHLINK_NAMES = ("launcher.exe", "games.exe")


def elevated():
    """True when this process runs with administrator rights (the scheduled run does). A
    launcher that runs elevated can't be clicked without them, and starting it brings up
    Windows' own "allow this app?" question."""
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except (AttributeError, OSError):
        return False


def gryphlink_launcher(game_path):
    """GRYPHLINK's Launcher.exe, from the path of a game it installed
    (D:\\GRYPHLINK\\games\\Arknights_TC\\Arknights.exe -> D:\\GRYPHLINK\\Launcher.exe), or ""."""
    folder = os.path.dirname(os.path.abspath(game_path)) if game_path else ""
    for _ in range(3):
        parent = os.path.dirname(folder)
        if not folder or parent == folder:
            break
        folder = parent
        launcher = os.path.join(folder, "Launcher.exe")
        if any(name in folder.lower() for name in GRYPHLINK_FOLDERS) and os.path.isfile(launcher):
            return launcher
    return ""


def gryphlink_processes():
    found = []
    for p in psutil.process_iter(["exe", "name"]):
        exe = (p.info.get("exe") or "").lower()
        if (p.info.get("name") or "").lower() in GRYPHLINK_NAMES and any(f in exe for f in GRYPHLINK_FOLDERS):
            found.append(p)
    return found


def kill_processes(procs):
    for p in procs:
        if p.pid in _PROTECTED:
            continue
        try:
            p.kill()
        except psutil.Error:
            pass


# ---------- screenshots ----------
_QT_APP = None  # kept alive for the whole run; Qt allows only one application object


def capture_screen(path, quality=70):
    """Save the main screen as a JPEG and return its path, or None if that wasn't possible
    (e.g. on the lock screen). Uses Qt, which the program already ships."""
    global _QT_APP
    try:
        from PySide6.QtWidgets import QApplication
        _QT_APP = QApplication.instance() or QApplication([])
        screen = _QT_APP.primaryScreen()
        if screen is None:
            return None
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if screen.grabWindow(0).save(str(path), "JPG", quality):
            return str(path)
    except Exception as e:
        print(f"[{ts()}] screenshot failed: {e}")
    return None


def fingerprint_of(image, width=64, height=36):
    """A tiny grey copy of a QImage, one byte per pixel; None when it is (nearly) all black."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage
    grey = image.scaled(width, height, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    grey = grey.convertToFormat(QImage.Format_Grayscale8)
    pixels = b"".join(bytes(grey.constScanLine(y))[:width] for y in range(height))
    return pixels if pixels and max(pixels) > 8 else None


def screen_fingerprint():
    """A fingerprint of the screen, for telling whether anything on it is moving; None when
    the screen can't be seen (locked, switched off: the picture comes back black)."""
    global _QT_APP
    try:
        from PySide6.QtWidgets import QApplication
        _QT_APP = QApplication.instance() or QApplication([])
        screen = _QT_APP.primaryScreen()
        if screen is None:
            return None
        return fingerprint_of(screen.grabWindow(0).toImage())
    except Exception:
        return None


def looks_different(a, b, threshold=2.0):
    """True when two fingerprints differ by more than a flicker (mean change per pixel)."""
    return sum(abs(x - y) for x, y in zip(a, b)) / max(1, len(a)) > threshold


class StallWatch:
    """Notices a tool that has stopped making progress: its log hasn't grown and nothing on
    the screen has moved for `minutes`. A quiet log alone isn't enough (a long fight can be
    quiet), and a screen that can't be seen never counts as still."""

    def __init__(self, log=None, minutes=15, clock=time.time, look=screen_fingerprint):
        self.log, self.limit, self.clock, self.look = log, minutes * 60, clock, look
        self.minutes = minutes
        self.last_change = clock()
        self.size = self.screen = None

    def stuck(self):
        now = self.clock()
        # only the size: log_size would also remember the file's first bytes, and a game's
        # final read relies on those being from when the run started (27 Nov: OneDragon began
        # a new log file, this check remembered the new file's start, and the report read
        # only the last few lines of the run)
        size = _size(self.log) if self.log else None
        log_moved, self.size = size != self.size, size
        shot = self.look()
        if shot is None:
            screen_moved = True  # can't see the screen: never call it still
        else:
            screen_moved = self.screen is None or looks_different(shot, self.screen)
            self.screen = shot
        if log_moved or screen_moved:
            self.last_change = now
        return now - self.last_change >= self.limit


# ---------- logs ----------
# The first bytes of each log at the time its size was taken. Some tools (OneDragon) start
# a new log file on every launch; once the new file grows past the old size, a size check
# alone can no longer tell, so a changed start of the file also means "read from the top".
_LOG_HEADS = {}
HEAD_BYTES = 256


def _head(path):
    try:
        with open(path, "rb") as f:
            return f.read(HEAD_BYTES)
    except OSError:
        return b""


def _size(path):
    try:
        return os.path.getsize(path)
    except OSError:
        return None


def log_size(path):
    if not path or not os.path.exists(path):
        return 0
    _LOG_HEADS[path] = _head(path)
    return os.path.getsize(path)


def read_since(path, offset):
    """Everything written to `path` after byte `offset` (handles truncation/rotation)."""
    if not path or not os.path.exists(path):
        return ""
    old_head = _LOG_HEADS.get(path, b"")
    replaced = offset and old_head and _head(path)[:len(old_head)] != old_head
    if replaced or os.path.getsize(path) < offset:
        offset = 0
    with open(path, "rb") as f:
        f.seek(offset)
        return f.read().decode("utf-8", errors="ignore")


# ---------- windows and clicks ----------
def _user32():
    user32 = ctypes.windll.user32
    user32.GetForegroundWindow.restype = wintypes.HWND
    return user32


def make_dpi_aware():
    """Use real pixel coordinates even with 125%/150% display scaling."""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def pids_of(exe_name):
    return {p.pid for p in psutil.process_iter(["name"])
            if (p.info.get("name") or "").lower() == exe_name.lower()}


def windows_of(pids):
    """[(hwnd, client area)] of the visible top-level windows of these processes, largest first."""
    user32 = _user32()
    pids = set(pids)
    found = []
    enum_proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def callback(hwnd, _):
        if user32.IsWindowVisible(hwnd) and not user32.IsIconic(hwnd):
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value in pids:
                rect = wintypes.RECT()
                user32.GetClientRect(hwnd, ctypes.byref(rect))
                if rect.right * rect.bottom > 0:
                    found.append((hwnd, rect.right * rect.bottom))
        return True

    user32.EnumWindows(enum_proc(callback), 0)
    return sorted(found, key=lambda w: -w[1])


def main_window_of(exe_name=None, pids=None):
    """The largest visible top-level window owned by a process with this exe name (or one of
    these process ids), or None. By name, a process the run opened comes before one the
    player already had open: Steam's ZZZ opens its own HoYoPlay next to the player's, which
    may be on another game's page (2 Dec)."""
    if pids is None:
        pids = pids_of(exe_name)
        fresh = [pid for pid in pids if pid not in _ALREADY_OPEN]
        if fresh:
            pids = fresh
    windows = windows_of(pids)
    return windows[0][0] if windows else None


def client_size(hwnd):
    """(width, height) of a window's inside, in real pixels."""
    rect = wintypes.RECT()
    _user32().GetClientRect(hwnd, ctypes.byref(rect))
    return rect.right, rect.bottom


# Room kept free at the right of the screen for the progress window (overlay.py: 440 wide)
OVERLAY_ROOM = 480


class _MonitorInfo(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]


def work_area(hwnd):
    """(left, top, right, bottom) of the screen the window is on, without the taskbar."""
    user32 = _user32()
    user32.MonitorFromWindow.restype = wintypes.HANDLE
    monitor = user32.MonitorFromWindow(hwnd, 2)   # MONITOR_DEFAULTTONEAREST
    info = _MonitorInfo()
    info.cbSize = ctypes.sizeof(_MonitorInfo)
    if not user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
        return 0, 0, user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
    work = info.rcWork
    return work.left, work.top, work.right, work.bottom


def placed(size, work, keep_right=OVERLAY_ROOM):
    """Where a window of this outer size goes: in the middle of the usable screen, left of
    the progress window when there is room, never under the taskbar."""
    width, height = size
    left, top, right, bottom = work
    if right - left - keep_right >= width:
        right -= keep_right
    return left + max(0, (right - left - width) // 2), top + max(0, (bottom - top - height) // 2)


def set_client_size(hwnd, width, height):
    """Resize a window so its inside is width x height (the border and title bar come on top),
    and put it where nothing covers it (see placed). Returns the size it then has."""
    make_dpi_aware()
    user32 = _user32()
    style = user32.GetWindowLongW(hwnd, -16)      # GWL_STYLE
    ex_style = user32.GetWindowLongW(hwnd, -20)   # GWL_EXSTYLE
    rect = wintypes.RECT(0, 0, width, height)
    user32.AdjustWindowRectEx(ctypes.byref(rect), style, False, ex_style)
    outer = (rect.right - rect.left, rect.bottom - rect.top)
    x, y = placed(outer, work_area(hwnd))
    # SWP_NOZORDER | SWP_NOACTIVATE
    user32.SetWindowPos(hwnd, None, x, y, outer[0], outer[1], 0x0004 | 0x0010)
    return client_size(hwnd)


def window_rect(hwnd):
    where = wintypes.RECT()
    _user32().GetWindowRect(hwnd, ctypes.byref(where))
    return where.left, where.top, where.right, where.bottom


def keep_uncovered(hwnd):
    """Move a window that is partly under the taskbar or off the screen (its size kept).
    True when it was moved."""
    left, top, right, bottom = window_rect(hwnd)
    work = work_area(hwnd)
    if left >= work[0] and top >= work[1] and right <= work[2] and bottom <= work[3]:
        return False
    x, y = placed((right - left, bottom - top), work)
    # SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE
    _user32().SetWindowPos(hwnd, None, x, y, 0, 0, 0x0001 | 0x0004 | 0x0010)
    return True


def written_by(pids):
    """Bytes written so far by these processes and their children (an update being saved)."""
    total = 0
    for pid in set(pids):
        try:
            proc = psutil.Process(pid)
            for one in [proc] + proc.children(recursive=True):
                total += one.io_counters().write_bytes
        except (psutil.Error, AttributeError):
            continue
    return total


def minimize(hwnd):
    _user32().ShowWindow(hwnd, 6)  # SW_MINIMIZE; a launcher keeps downloading while minimized


def restore(hwnd):
    _user32().ShowWindow(hwnd, 9)  # SW_RESTORE (windows_of skips minimized windows)


def press_enter(hwnd):
    """Press Enter in a window: most confirm dialogs take it as their main button."""
    user32 = _user32()
    if bring_to_front(hwnd):
        user32.keybd_event(0x0D, 0, 0, 0)
        time.sleep(0.05)
        user32.keybd_event(0x0D, 0, 2, 0)  # KEYEVENTF_KEYUP


def bring_to_front(hwnd):
    """Restore a window and make it the foreground window. Returns True if it is in front."""
    user32 = _user32()
    user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    user32.SetForegroundWindow(hwnd)
    time.sleep(0.5)
    if user32.GetForegroundWindow() != hwnd:
        # Windows sometimes refuses focus changes; minimizing and restoring usually works
        user32.ShowWindow(hwnd, 6)  # SW_MINIMIZE
        time.sleep(0.3)
        user32.ShowWindow(hwnd, 9)
        user32.SetForegroundWindow(hwnd)
        time.sleep(0.5)
    return user32.GetForegroundWindow() == hwnd


def move_mouse_to(hwnd, fx, fy):
    """Put the mouse at a fraction of a window's client area (to show a spot, not click it)."""
    user32 = _user32()
    rect = wintypes.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(rect))
    point = wintypes.POINT(int(rect.right * fx), int(rect.bottom * fy))
    user32.ClientToScreen(hwnd, ctypes.byref(point))
    user32.SetCursorPos(point.x, point.y)


def click_in_window(hwnd, fx, fy):
    """Bring the window to the front and click with the real mouse at a fraction of its client
    area. Skips the click if the window won't come to the front, so a click never lands on
    some other window that happens to be on top. Returns True if it clicked."""
    user32 = _user32()
    if not bring_to_front(hwnd):
        print(f"[{ts()}] launcher window is not in front; not clicking this time")
        return False
    rect = wintypes.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(rect))
    point = wintypes.POINT(int(rect.right * fx), int(rect.bottom * fy))
    user32.ClientToScreen(hwnd, ctypes.byref(point))
    user32.SetCursorPos(point.x, point.y)
    time.sleep(0.1)
    user32.mouse_event(0x0002, 0, 0, 0, 0)  # left down
    time.sleep(0.05)
    user32.mouse_event(0x0004, 0, 0, 0, 0)  # left up
    return True


def button_look(hwnd, position):
    """How the launcher's button at position looks now, with the mouse moved off it."""
    from . import buttonfind, updater
    move_mouse_to(hwnd, 0.02, 0.5)
    time.sleep(0.4)
    try:
        picture = buttonfind.grab_client(hwnd, max_width=480)
    except Exception as e:
        print(f"could not look at the launcher: {type(e).__name__}: {e}")
        return None
    return updater.look(picture, position) if picture else None


def wait_for_window(exe_name, timeout=180):
    """Wait until a process with this exe name shows a window. True once it does; False after
    timeout seconds, or as soon as the process is gone."""
    start = time.time()
    while time.time() - start < timeout:
        if main_window_of(exe_name):
            return True
        if not process_running(exe_name):
            return False
        pause(5)
    return False


REOPEN_AFTER = 60   # seconds with no launcher window and no launcher process
REOPENS = 2


def launch_and_click(open_launcher, launcher_exe, button, game_exe, wait_after=30, timeout=600,
                     look_after=3, find=None, remember=None, careful=False, see=None,
                     window_timeout=0):
    """Open a game launcher, then keep clicking its start button until the game process appears.
    Clicking repeats because the launcher may still be checking for updates at first.
    With no calibrated position, or after look_after clicks there did nothing (a new screen,
    a redesigned launcher), the button is looked for in the window instead.

    remember: the key the start button's look is learned under (see updater.start_button):
    the look just before the click that started the game.
    careful: once a start button has been learned, don't click a button that steadily looks
    different. That is an update, and while it downloads the same spot pauses it. Returns False
    after a minute of that, with the launcher left open for the update to be handled.
    window_timeout: when set, wait_after counts from the game's first window rather than from
    its process, waiting up to this many seconds for the window. A tool started while the game
    has no window yet may take it for not running and start it a second time (ok-ww, 5 Dec).
    A launcher that closes before the game starts (or was closing as this began) is opened
    again, up to REOPENS times: 6 Dec, ZZZ waited 10 min for a HoYoPlay that was gone."""
    from . import buttonfind, updater
    find = find or buttonfind.find_in_window
    see = see or button_look
    make_dpi_aware()
    open_launcher()
    start = time.time()
    position = tuple(button) if button else None
    known = updater.start_button(remember) if remember else None
    clicks, looked = 0, False
    last_look, clicked, different = None, None, 0
    reopens, no_window_since, held = 0, None, False
    while time.time() - start < timeout:
        pause(10)
        if process_running(game_exe):
            print(f"[{ts()}] game started, waiting for it to load...")
            if remember and clicked and time.time() - clicked[0] < 90:
                updater.remember_start_button(remember, clicked[1], clicked[2])
            if window_timeout:
                waited = time.time()
                if wait_for_window(game_exe, window_timeout):
                    print(f"[{ts()}] {game_exe} has its window "
                          f"({round(time.time() - waited)}s after it started)")
                elif process_running(game_exe):
                    print(f"[{ts()}] {game_exe} still shows no window after "
                          f"{window_timeout}s; going on anyway")
            pause(wait_after)
            return True
        hwnd = main_window_of(launcher_exe)
        if not hwnd:
            now_t = time.time()
            no_window_since = no_window_since or now_t
            if (now_t - no_window_since >= REOPEN_AFTER and reopens < REOPENS
                    and not process_running(launcher_exe)):
                reopens += 1
                no_window_since = None
                print(f"[{ts()}] {launcher_exe} isn't open; opening it again")
                open_launcher()
            continue
        no_window_since = None
        if position is None or (clicks >= look_after and not looked):
            looked = position is not None  # with nothing calibrated, keep looking until found
            found = find(hwnd) if bring_to_front(hwnd) else None
            if found and (position is None or buttonfind.far_apart(found, position)):
                print(f"[{ts()}] found the start button at {found[0]}, {found[1]}; clicking there now")
                position = found
            if position is None:
                continue
        now = see(hwnd, position) if remember and bring_to_front(hwnd) else None
        if careful and known and now is not None:
            reference = see(hwnd, known[0]) if tuple(known[0]) != tuple(position) else now
            if not updater.same_look(reference, known[1]):
                # count only a steady look: a launcher animates while it starts up
                steady = last_look is not None and not updater.moved(last_look, reference)
                different = different + 1 if steady else 0
                last_look = reference
                if different >= 6:
                    print(f"[{ts()}] {launcher_exe} isn't showing its start button; not clicking")
                    return False
                if not held:
                    # said once, so a launcher that keeps changing and is never clicked
                    # doesn't leave minutes of silence in the log (7 Dec: 10 min)
                    print(f"[{ts()}] {launcher_exe}'s button doesn't look like its start "
                          "button; waiting before clicking")
                    held = True
                continue
            different, last_look = 0, None
        print(f"[{ts()}] clicking the start button in {launcher_exe}")
        if click_in_window(hwnd, *position):
            clicks += 1
            if now is not None:
                clicked = (time.time(), position, now)
    return False


def wait_for_reset(utc_offset_hours, reset_hour=4, margin_minutes=5, max_wait_hours=2, on_wait=None):
    """Wait until just after a server's daily reset (if it is due within max_wait_hours),
    so the run counts for today rather than yesterday. Returns the minutes waited."""
    tz = datetime.timezone(datetime.timedelta(hours=utc_offset_hours))
    now = datetime.datetime.now(tz)
    reset = now.replace(hour=reset_hour, minute=margin_minutes, second=0, microsecond=0)
    wait = (reset - now).total_seconds()
    if 0 < wait <= max_wait_hours * 3600:
        if on_wait:
            on_wait(round(wait / 60))
        pause(wait)
        return round(wait / 60)
    return 0


# ---------- screen gamma ----------
class _DISPLAY_DEVICE(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("DeviceName", wintypes.WCHAR * 32),
                ("DeviceString", wintypes.WCHAR * 128), ("StateFlags", wintypes.DWORD),
                ("DeviceID", wintypes.WCHAR * 128), ("DeviceKey", wintypes.WCHAR * 128)]


_RAMP = wintypes.WORD * 768  # 256 steps each for red, green and blue


def gamma_marker():
    """Present while the screens are darkened, so a run that died can be cleaned up later."""
    return app_dir() / "gamma.dim"


def _displays():
    names, i = [], 0
    while True:
        device = _DISPLAY_DEVICE()
        device.cb = ctypes.sizeof(device)
        if not ctypes.windll.user32.EnumDisplayDevicesW(None, i, ctypes.byref(device), 0):
            return names
        if device.StateFlags & 1:  # attached to the desktop
            names.append(device.DeviceName)
        i += 1


def _set_ramp(name, ramp):
    gdi32 = ctypes.windll.gdi32
    hdc = gdi32.CreateDCW("DISPLAY", name, None, None)
    try:
        return bool(gdi32.SetDeviceGammaRamp(hdc, ctypes.byref(ramp)))
    finally:
        gdi32.DeleteDC(hdc)


def _get_ramp(name):
    gdi32 = ctypes.windll.gdi32
    hdc = gdi32.CreateDCW("DISPLAY", name, None, None)
    try:
        ramp = _RAMP()
        return ramp if gdi32.GetDeviceGammaRamp(hdc, ctypes.byref(ramp)) else None
    finally:
        gdi32.DeleteDC(hdc)


def ramp_level(ramp):
    """The brightness (0-1) a linear ramp was set to, from its top entry."""
    return ramp[255] / (255 * 257) if ramp is not None else None


def _linear_ramp(level):
    ramp = _RAMP()
    for channel in range(3):
        for i in range(256):
            ramp[channel * 256 + i] = min(65535, int(i * 257 * level))
    return ramp


def dim_gamma(level=0.05):
    """Darken every display by lowering its gamma ramp to `level` (0-1). Only the light the
    monitor gives off changes: screenshots and screen capture still see the normal picture, so
    the tools keep working. Windows refuses very dark ramps unless GdiIcmGammaRange allows them,
    so this steps up from `level` until each display accepts. Returns the level reached, or None."""
    reached = dim_each(level)
    accepted = [step for step in reached.values() if step is not None]
    return max(accepted) if accepted else None


def dim_each(level, displays=None, set_ramp=None):
    """{display name: the level it accepted, or None if it refused every step}."""
    set_ramp = set_ramp or _set_ramp
    steps = [level] + [s / 100 for s in range(10, 101, 5) if s / 100 > level]
    reached = {}
    for name in (displays if displays is not None else _displays()):
        reached[name] = next((step for step in steps if set_ramp(name, _linear_ramp(step))), None)
    if any(step is not None for step in reached.values()):
        try:
            gamma_marker().touch()
        except OSError:
            pass
    return reached


class DimKeeper:
    """Keeps the screens dark for the whole run. A monitor that wakes up (the PC was left with
    its screen off, and the run's first click turns it on) gets its colour profile loaded
    again, which puts the gamma back to normal; a monitor that was asleep also ignores a
    brightness change. So every `every` seconds this checks each screen and darkens it again
    if it was reset: every second, since until then a woken screen is at full brightness
    (2 Dec: 2-3 seconds of light at 4 am). The hardware brightness is checked once a minute,
    as DDC/CI is slow."""

    def __init__(self, level, every=1, displays=None, get_ramp=None, set_ramp=None,
                 brightness=None, log=print):
        self.level, self.every, self.log = level, every, log
        self.displays = displays or _displays
        self.get_ramp, self.set_ramp = get_ramp or _get_ramp, set_ramp or _set_ramp
        self.brightness = brightness  # screen_brightness_control, or None
        self.originals = None         # hardware brightness before the run, once readable
        self.reached = {}             # gamma level each screen accepted
        self._stop = threading.Event()
        self._thread = None

    def start(self):
        self.reached = dim_each(self.level, self.displays(), self.set_ramp)
        for name, step in self.reached.items():
            self.log(f"screen {name} darkened to {int(step * 100)}%" if step is not None
                     else f"screen {name} refused to be darkened")
        if self.brightness is not None:
            try:
                self.originals = self.brightness.get_brightness()
                self.brightness.set_brightness(int(self.level * 100))
            except Exception as e:
                self.log(f"brightness not changed (monitor may not support it): {e}")
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        return self

    def _run(self):
        rounds = 0
        while not self._stop.wait(self.every):
            rounds += 1
            try:
                self.keep_once(hardware=rounds % max(1, round(60 / self.every)) == 0)
            except Exception as e:
                print(f"keeping the screens dark failed once: {e}")

    def keep_once(self, hardware=True):
        for name in self.displays():
            step = self.reached.get(name)
            if step is None:
                # a screen that was off at the start (or refused) gets another try
                step = dim_each(self.level, [name], self.set_ramp)[name]
                if step is not None:
                    self.reached[name] = step
                    self.log(f"screen {name} darkened to {int(step * 100)}% (it was off before)")
                continue
            current = ramp_level(self.get_ramp(name))
            if current is not None and abs(current - step) > 0.02:
                if self.set_ramp(name, _linear_ramp(step)):
                    self.log(f"screen {name} had been reset to {int(current * 100)}%; darkened again")
        if hardware and self.brightness is not None:
            try:
                now = self.brightness.get_brightness()
            except Exception:
                return
            target = int(self.level * 100)
            if self.originals is None or len(self.originals) != len(now):
                self.originals = list(now)
            for index, value in enumerate(now):
                if value is not None and value != target:
                    if self.originals[index] in (None, target):
                        self.originals[index] = value
                    try:
                        self.brightness.set_brightness(target, display=index)
                    except Exception:
                        pass

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)


def restore_gamma():
    """Put every display back to the normal, linear gamma ramp."""
    for name in _displays():
        _set_ramp(name, _linear_ramp(1.0))
    try:
        gamma_marker().unlink()
    except FileNotFoundError:
        pass


# ---------- quiet mode ----------
ES_CONTINUOUS, ES_SYSTEM_REQUIRED, ES_DISPLAY_REQUIRED = 0x80000000, 0x1, 0x2


def _execution_state(flags):
    try:
        ctypes.windll.kernel32.SetThreadExecutionState(flags)
    except AttributeError:  # not Windows
        pass


def keep_display_on(on=True):
    """Keep the screen from turning off (and the screen saver from starting) while the games
    run. Asking for this also switches a screen that was turned off back on, so the run asks
    only once the screens are dimmed (2 Dec: the screen lit up for a moment at the start)."""
    _execution_state(ES_CONTINUOUS | ES_SYSTEM_REQUIRED | (ES_DISPLAY_REQUIRED if on else 0))


def display_off():
    """Turn the screens off, as the power button set to "turn off the display" does. They come
    back on at the next touch of the mouse or keyboard."""
    try:
        # HWND_BROADCAST, WM_SYSCOMMAND, SC_MONITORPOWER, 2 = off; posted, so no window can hang us
        ctypes.windll.user32.PostMessageW(0xFFFF, 0x0112, 0xF170, 2)
    except AttributeError:  # not Windows
        pass


class KeepAwake:
    """Tell Windows the PC is busy for as long as a run lasts: no sleep. Some tools click
    through window messages rather than the real mouse, which Windows doesn't count as use,
    so without this it could sleep in the middle of a game. The screen is kept on too, but
    only from when the games start (keep_display_on), after the screens are dimmed."""

    def __enter__(self):
        _execution_state(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
        return self

    def __exit__(self, *exc):
        _execution_state(ES_CONTINUOUS)  # back to normal
        return False


class QuietMode:
    """Mute the speakers and/or dim the screens for the duration of a run, then restore
    exactly what was there before. Each part fails soft: a missing library or an external
    monitor without DDC/CI just means that part is skipped."""

    def __init__(self, mute=True, dim=False, dim_level=0.3):
        self.mute, self.dim, self.dim_level = mute, dim, dim_level
        self._volume = self._was_muted = None
        self._keeper = None

    def __enter__(self):
        if self.mute:
            try:
                from comtypes import CLSCTX_ALL
                from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
                speakers = AudioUtilities.GetSpeakers()
                # newer pycaw exposes the volume control directly; older versions need Activate()
                volume = getattr(speakers, "EndpointVolume", None)
                if volume is None:
                    interface = speakers.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
                    # not ctypes.cast: see busy.sound_playing
                    volume = interface.QueryInterface(IAudioEndpointVolume)
                self._volume = volume
                self._was_muted = self._volume.GetMute()
                self._volume.SetMute(1, None)
            except Exception as e:
                print(f"mute skipped: {e}")
        if self.dim:
            # hardware brightness works on laptops and DDC/CI monitors; gamma works almost
            # everywhere else, so use both, and keep them applied for the whole run
            try:
                import screen_brightness_control as sbc
            except Exception:
                sbc = None
            try:
                self._keeper = DimKeeper(self.dim_level, brightness=sbc).start()
            except Exception as e:
                print(f"screen not darkened: {e}")
        return self

    def screen_on(self, settle=2.0, step=0.1):
        """Keep the screen on for the games (keep_display_on). That wakes a screen that was
        off, and a woken screen comes back at full brightness, so the dimming is put back at
        once, over and over for the moment the screen takes to come on."""
        keep_display_on()
        keeper = self._keeper
        if keeper is None:
            return
        waited = 0.0
        while waited < settle:
            time.sleep(step)
            waited += step
            try:
                keeper.keep_once(hardware=False)
            except Exception:
                pass

    def __exit__(self, *exc):
        if self._volume is not None:
            try:
                self._volume.SetMute(self._was_muted, None)
            except Exception:
                pass
        keeper = self._keeper
        if keeper is not None:
            if not stop_requested():
                # nobody stopped it, so nobody is watching: turn the screens off first and
                # put the brightness back behind them, rather than light up the room at the
                # end (2 Dec); they come back as they were at the next touch of the mouse
                keep_display_on(False)
                display_off()
                time.sleep(2)
            keeper.stop()
            try:
                restore_gamma()
            except Exception:
                pass
            if keeper.brightness is not None and keeper.originals:
                for index, level in enumerate(keeper.originals):
                    if level is not None:
                        try:
                            keeper.brightness.set_brightness(level, display=index)
                        except Exception:
                            pass
        return False


def shutdown(delay=5):
    time.sleep(delay)
    subprocess.run(["shutdown", "/s", "/t", "0"])


# ---------- Steam ----------
_OUR_STEAM = set()  # pids of the Steam this process started (it already has admin rights)


def process_elevated(pid):
    """True if the process runs with admin rights, False if not, None if that can't be told."""
    try:
        kernel32, advapi32 = ctypes.windll.kernel32, ctypes.windll.advapi32
        kernel32.OpenProcess.restype = wintypes.HANDLE
        process = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not process:
            return None
        try:
            token = wintypes.HANDLE()
            if not advapi32.OpenProcessToken(process, 0x0008, ctypes.byref(token)):  # TOKEN_QUERY
                return None
            try:
                elevated, size = wintypes.DWORD(), wintypes.DWORD()
                if not advapi32.GetTokenInformation(token, 20, ctypes.byref(elevated),  # TokenElevation
                                                    ctypes.sizeof(elevated), ctypes.byref(size)):
                    return None
                return bool(elevated.value)
            finally:
                kernel32.CloseHandle(token)
        finally:
            kernel32.CloseHandle(process)
    except Exception:
        return None


def restart_steam_if_running():
    """A Steam that is already running without admin rights makes admin-only games ask for
    elevation (a UAC prompt no script can click). Close it gracefully so that our elevated
    process starts Steam again and everything it launches inherits admin rights."""
    running = pids_of("steam.exe")
    if not running:
        return
    if running & _OUR_STEAM:
        return  # started by us: restarting would only interrupt its downloads
    if all(process_elevated(pid) for pid in running):
        # already has admin rights, e.g. restarted for this game's update check a moment ago
        # (30 Nov: Steam was restarted twice for one game, about 20 s each time)
        _OUR_STEAM.update(running)
        return
    print(f"[{ts()}] Steam is already running; restarting it with admin rights")
    os.startfile("steam://exit")  # graceful exit
    for _ in range(30):
        pause(2)
        if not process_running("steam.exe"):
            return
    kill(["steam.exe"])
    pause(3)


def open_steam_game(appid, exes, running=None, restart=None, open_url=None):
    """Ask Steam to start a game, unless its launcher or the game is already open: Steam then
    only answers with an error window ("already running"), and the launcher that is open is
    the one to click in. Returns True when Steam was asked."""
    running = running or process_running
    already = [exe for exe in exes if exe and running(exe)]
    if already:
        print(f"[{ts()}] {already[0]} is already open, so Steam isn't asked to start it again")
        return False
    (restart or restart_steam_if_running)()   # so the game inherits our admin rights
    (open_url or os.startfile)(f"steam://rungameid/{appid}")
    return True


def start_steam_elevated(wait=45):
    """Make sure Steam is running with our admin rights and signed in before a tool
    launches a Steam game directly (Steam's DRM hands the launch back to Steam)."""
    restart_steam_if_running()
    os.startfile("steam://open/main")
    pause(wait)
    _OUR_STEAM.update(pids_of("steam.exe"))


# ---------- lock screen ----------
def session_locked():
    """True while the lock or sign-in screen is up. Screen capture and real-mouse clicks don't
    work there, so no tool can do anything until someone signs in."""
    return process_running("LogonUI.exe")


def wait_for_unlock(max_wait=120):
    """Give Windows a moment in case it is just waking up; return False if it is still on the
    lock screen after that."""
    waited = 0
    while session_locked() and waited < max_wait:
        pause(10)
        waited += 10
    return not session_locked()
