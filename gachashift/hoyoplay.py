"""Updating a game in HoYoPlay (Genshin, Star Rail), part of "Update games first".

These games are started by their tools, not through HoYoPlay, so there is no start button to
learn. Nothing here goes by the picture alone:
- an update is waiting when the installed version (config.ini next to the game's exe) is older
  than the one HoYoPlay's own API has out, and it is done when config.ini has the new one and
  HoYoPlay has gone quiet: Genshin 7.3 (22 Dec 2026) still downloaded and unpacked 0.5 GB for
  two minutes after config.ini said 7.3.0;
- it is at work when files change in the game's folder (that update finished some nearly every
  minute), or when HYP.exe or a program it started reads or writes a lot (it wrote 5 MB/s, and
  0.05 or less when idle). HYPHelper.exe draws the window: it moves megabytes a second with
  nothing to do, so it says nothing. The check of the files before config.ini is written changes
  none of them for minutes (Star Rail 4.8, 23 Dec: 7), but HYP.exe reads the whole game in it.
The picture is only used to find the button to click. launcher.exe --game=<biz> opens a game's
own page (HoYoPlay's shortcuts do the same)."""

import os
import subprocess
import time

import psutil

from .updater import (MAX_HOURS, RUN_ENDING, SETTLE, STEP, STUCK_AFTER,
                      LauncherUpdate, WindowsScreen, look)

LAUNCHER = "HYP.exe"
DRAWS = "hyphelper.exe"
BIZ = {"genshin": "hk4e_global", "starrail": "hkrpg_global"}
BUTTON = (0.85, 0.86)       # where its button is, when the picture doesn't show one clearly
NEAR = 0.08                 # a button seen further from there is something in the art: while it
                            # downloads the button is dark, and a yellow scrap was found instead
WRITING = 1_000_000         # bytes a second written that count as downloading or installing
READING = 5_000_000         # and read: checking the files writes nothing
WINDOW_WAIT = 120           # seconds for its window to open
PAGE_WAIT = 20              # and for the page to have loaded
START_LOOKS = 12            # looks, 10 s apart, for the update to get going after a click
NUDGE_IDLE = 12 * 60        # nothing done this long (9 min was seen): paused, or asking something
QUIET = 90                  # nothing done this long, with the new version in: finished


def launcher_path():
    """HoYoPlay's launcher.exe, from what its installer wrote down; None when not installed."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Cognosphere\HYP\1_0") as key:
            path = os.path.join(winreg.QueryValueEx(key, "InstallPath")[0], "launcher.exe")
    except (ImportError, OSError):
        return None
    return path if os.path.isfile(path) else None


def transferred():
    """(bytes read, bytes written) so far by HYP.exe and what it started, by process, without
    the helpers that draw its window."""
    found = {}
    for hyp in psutil.process_iter(["name"]):
        if (hyp.info.get("name") or "").lower() != LAUNCHER.lower():
            continue
        try:
            family = [hyp] + hyp.children(recursive=True)
        except (psutil.Error, OSError):
            family = [hyp]
        for p in family:
            try:
                if p.name().lower() != DRAWS:
                    io = p.io_counters()
                    found[p.pid] = (io.read_bytes, io.write_bytes)
            except (psutil.Error, OSError):
                pass
    return found


def folder_state(folder):
    """(files, their total size, the newest change) in the game's folder: something else after
    every file an update finishes. 10,000 files take a twentieth of a second."""
    files, size, newest, folders = 0, 0, 0, [folder]
    while folders:
        try:
            with os.scandir(folders.pop()) as entries:
                for entry in entries:
                    if entry.is_dir(follow_symlinks=False):
                        folders.append(entry.path)
                    else:
                        info = entry.stat(follow_symlinks=False)
                        files, size = files + 1, size + info.st_size
                        newest = max(newest, info.st_mtime)
        except OSError:
            pass   # moved or deleted while looking
    return files, size, newest


IDLE_LOOKS = 3              # looks, 10 s apart, before a HoYoPlay left open counts as idle
RECENT_CHANGE = 15 * 60     # a file changed in a game's folder this recently: it may be updating
OPENING = 120               # seconds after it opens in which it writes each game's config.ini
                            # anew, with nothing to do (seen 23 Dec 2026, 3 s after it opened)


def opened_at():
    """When the HoYoPlay that is open was started, or 0."""
    times = []
    for p in psutil.process_iter(["name", "create_time"]):
        if (p.info.get("name") or "").lower() == LAUNCHER.lower():
            times.append(p.info.get("create_time") or 0)
    return max(times, default=0)


def close_if_idle(folders, log=print, sleep=time.sleep, usage=transferred, clock=time.time,
                  state=folder_state, running=None, close=None, opened=opened_at):
    """Close a HoYoPlay the player left open, when it is doing nothing, before a full run.
    One left open stops Zenless Zone Zero on Steam from starting (Steam's HoYoPlay is the same
    program, so Steam isn't asked while one is open) and keeps Genshin's and Star Rail's
    updates from being started in it. One that is downloading, checking or installing is left
    alone: it is waited for as before. folders: the folders of the games it installs.
    Returns "closed", "busy", "open" (it couldn't be closed), or None when it wasn't open."""
    from .system import kill_and_wait, process_running
    running = running or process_running
    if not running(LAUNCHER):
        return None
    newest = max([state(folder)[2] for folder in folders if folder] or [0])
    if clock() - newest < RECENT_CHANGE and newest > opened() + OPENING:
        log("HoYoPlay was left open and a game's files changed a moment ago; leaving it alone")
        return "busy"
    last = usage()
    for _ in range(IDLE_LOOKS):
        sleep(10)
        now = usage()
        read = sum(r - last[pid][0] for pid, (r, _) in now.items() if pid in last)
        written = sum(w - last[pid][1] for pid, (_, w) in now.items() if pid in last)
        if written >= WRITING * 10 or read >= READING * 10:
            log("HoYoPlay was left open and is at work; leaving it alone")
            return "busy"
        last = now
    log("HoYoPlay was left open and is doing nothing; closing it before the run")
    (close or kill_and_wait)([LAUNCHER, DRAWS])
    if running(LAUNCHER):
        # it runs with admin rights; a run started without them can't close it
        log("HoYoPlay couldn't be closed; it is left alone as before")
        return "open"
    return "closed"


class HoyoUpdate(LauncherUpdate):
    """One game's update in HoYoPlay. watch_only: HoYoPlay was the player's, already at work;
    it is waited for, and never clicked or closed."""

    def __init__(self, gid, target, installed, launcher, screen=None, game_exes=(), clock=time.time,
                 sleep=None, usage=transferred, run=subprocess.Popen, close=None, watch_only=False,
                 folder=lambda: None):
        super().__init__(gid, screen or WindowsScreen(exe=LAUNCHER, game_exes=game_exes),
                         f"{gid}:{LAUNCHER.lower()}", LAUNCHER.lower(), clock=clock, sleep=sleep)
        self.was = None   # the version installed before, when known
        self.target, self.installed, self.launcher = target, installed, launcher
        self.usage, self.run, self.close = usage, run, close or self._close
        self.watch_only, self.folder = watch_only, folder
        self.begun = watch_only
        self._last = None
        self.seen = False   # its button was in the picture at the last click

    @staticmethod
    def _close():
        from .system import kill_and_wait
        kill_and_wait([LAUNCHER])

    def queue(self):
        """Wait for its turn: one HoYoPlay window updates one game at a time. Until then it
        holds up no other game."""
        self.group = ""

    def done(self):
        from .news import numbers
        version = self.installed()
        return bool(version) and numbers(version) >= numbers(self.target)

    def busy(self):
        """True when HoYoPlay did something for a game since the last look."""
        now, usage, folder = self.clock(), self.usage(), self.folder()
        last, self._last = self._last, (now, usage, folder)
        if last is None or now <= last[0]:
            return False
        if folder != last[2]:
            return True
        read = sum(r - last[1][pid][0] for pid, (r, _) in usage.items() if pid in last[1])
        written = sum(w - last[1][pid][1] for pid, (_, w) in usage.items() if pid in last[1])
        seconds = now - last[0]
        return written >= WRITING * seconds or read >= READING * seconds

    def finish(self, result):
        super().finish(result)
        # one still downloading when the run ends is left to go on
        if not self.watch_only and result not in (RUN_ENDING, "hint.update_too_long"):
            self.close()
        return result

    def begin(self):
        """Open the game's page and click its button. "downloading", or why it didn't start."""
        self.begun, self.group, self.started = True, LAUNCHER.lower(), self.clock()
        try:
            self.run([self.launcher, f"--game={BIZ[self.gid]}"], cwd=os.path.dirname(self.launcher))
        except OSError as e:
            print(f"{self.gid}: could not open HoYoPlay: {e}")
            return self.finish("hint.update_no_window")
        while not self.screen.window():
            if self.clock() - self.started >= WINDOW_WAIT:
                return self.finish("hint.update_no_window")
            self.sleep(5)
        self.sleep(PAGE_WAIT)
        self.busy()
        if all(self._look() for _ in range(3)):   # not just the page loading
            return self._downloading(self.screen.window())   # it went on by itself
        for again in (False, True):   # the second only when the first did nothing at all
            if not self._click(answer=again):
                return self.finish("hint.update_no_window")
            if self.screen.game_running():
                # the button said start: the version read was wrong
                from .system import kill
                kill(self.screen.game_exes)
                return self.finish("hint.update_no_progress")
            if self._under_way(START_LOOKS) or (self.seen and self._button()[1] == "gone"):
                # the bright button turned into the dark progress: a second click would pause it
                return self._downloading(self.screen.window())
        return self.finish("hint.update_no_progress")

    def _button(self, pic=None):
        """(where the game's button is, "seen"), or (where it should be, "gone")."""
        from .buttonfind import far_apart, find_button
        pic = pic or self._picture()[1]
        if pic is None:
            return BUTTON, "no picture"
        spot = find_button(*pic)
        return (spot, "seen") if spot and not far_apart(spot, BUTTON, NEAR) else (BUTTON, "gone")

    def _under_way(self, looks):
        self.busy()
        for _ in range(looks):
            if self._look() or self.done():
                return True
        return False

    def _look(self):
        self.sleep(10)
        return self.busy()

    def _click(self, answer=False):
        """Click the game's button. HoYoPlay asks nothing after it (seen by the player, 22 Dec
        2026), so a question is only looked for, with answer, when a click did nothing."""
        hwnd, pic = self._picture()
        if pic is None:
            return False
        self.position, state = self._button(pic)
        self.seen = state == "seen"
        before = look(pic, self.position)
        dialogs = set(self.screen.dialogs(hwnd))
        self.screen.click(hwnd, *self.position)
        self.sleep(SETTLE)
        if answer and not self.screen.game_running():
            self._confirm(hwnd, dialogs, before, pic)
        return True

    def wait(self, deadline_hours=MAX_HOURS, until=None):
        """Wait until the new version is installed; a queued update starts here."""
        if self.result:
            return self.result
        if not self.begun and until is not None and self.clock() >= until:
            return self.finish(RUN_ENDING)   # no time left to start it
        if not self.begun and self.begin() != "downloading":
            return self.result
        moved_at = nudged_at = self.clock()
        gone_since = None
        self.busy()
        while True:
            now = self.clock()
            busy = self.busy()
            if busy:
                moved_at = nudged_at = now
            elif self.done() and now - moved_at >= QUIET:
                return self.finish("done")
            if until is not None and now >= until:
                return self.finish(RUN_ENDING)
            if now - self.started >= deadline_hours * 3600:
                return self.finish("hint.update_too_long")
            if not busy and now - moved_at >= STUCK_AFTER:
                return self.finish("hint.update_stuck")
            if not self.screen.pids():
                gone_since = gone_since or now   # it restarts itself to update itself
                if now - gone_since > WINDOW_WAIT:
                    return self.finish("hint.update_no_window")
            else:
                gone_since = None
                if not self.watch_only and not self.done() and now - nudged_at >= NUDGE_IDLE:
                    print(f"{self.gid}: HoYoPlay has done nothing for {NUDGE_IDLE // 60} min; "
                          "clicking its button")
                    nudged_at = now
                    if self.screen.window(restore=True) and self._click():
                        self.screen.minimize(self.screen.window())
            self.sleep(STEP)
