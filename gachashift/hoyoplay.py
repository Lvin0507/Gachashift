"""Updating a game in HoYoPlay (Genshin, Star Rail), part of "Update games first".

These games are started by their tools, not through HoYoPlay, so there is no start button to
learn. Nothing here goes by the picture alone:
- an update is waiting when the installed version (config.ini next to the game's exe) is older
  than the one HoYoPlay's own API has out, and it is done when config.ini has the new one;
- it is downloading when HoYoPlay's processes read or write a lot (22 Dec 2026, Genshin 7.3:
  HYPHelper.exe wrote 6 MB/s).
The picture is only used to find the button to click. launcher.exe --game=<biz> opens a game's
own page (HoYoPlay's shortcuts do the same)."""

import os
import subprocess
import time

import psutil

from .updater import (MAX_HOURS, RUN_ENDING, SETTLE, STEP, STUCK_AFTER,
                      LauncherUpdate, WindowsScreen, look)

LAUNCHER = "HYP.exe"
PROCESSES = ("hyp.exe", "hyphelper.exe")
BIZ = {"genshin": "hk4e_global", "starrail": "hkrpg_global"}
BUTTON = (0.85, 0.86)       # where its button is, when the picture doesn't show one clearly
WRITING = 1_000_000         # bytes a second written that count as downloading or installing
READING = 5_000_000         # and read: checking the files writes nothing
WINDOW_WAIT = 120           # seconds for its window to open
PAGE_WAIT = 20              # and for the page to have loaded
START_LOOKS = 6             # looks, 10 s apart, for the update to get going after a click
NUDGE_IDLE = 10 * 60        # nothing read or written this long: paused, or asking something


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
    """(bytes read, bytes written) so far by HoYoPlay's processes, by process."""
    found = {}
    for p in psutil.process_iter(["name"]):
        if (p.info.get("name") or "").lower() in PROCESSES:
            try:
                io = p.io_counters()
                found[p.pid] = (io.read_bytes, io.write_bytes)
            except (psutil.Error, OSError):
                pass
    return found


class HoyoUpdate(LauncherUpdate):
    """One game's update in HoYoPlay. watch_only: HoYoPlay was the player's, already at work;
    it is waited for, and never clicked or closed."""

    def __init__(self, gid, target, installed, launcher, screen=None, game_exes=(), clock=time.time,
                 sleep=None, usage=transferred, run=subprocess.Popen, close=None, watch_only=False):
        super().__init__(gid, screen or WindowsScreen(exe=LAUNCHER, game_exes=game_exes),
                         f"{gid}:{LAUNCHER.lower()}", LAUNCHER.lower(), clock=clock, sleep=sleep)
        self.target, self.installed, self.launcher = target, installed, launcher
        self.usage, self.run, self.close = usage, run, close or self._close
        self.watch_only = watch_only
        self.begun = watch_only
        self._last = None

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
        """True when HoYoPlay read or wrote a lot since the last look."""
        now, usage = self.clock(), self.usage()
        last, self._last = self._last, (now, usage)
        if last is None or now <= last[0]:
            return False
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
        if self._under_way(2):
            return self._downloading(self.screen.window())   # it went on by itself
        for again in (False, True):   # the second only when the first did nothing at all
            if not self._click(answer=again):
                return self.finish("hint.update_no_window")
            if self.screen.game_running():
                # the button said start: the version read was wrong
                from .system import kill
                kill(self.screen.game_exes)
                return self.finish("hint.update_no_progress")
            if self._under_way(START_LOOKS):
                return self._downloading(self.screen.window())
        return self.finish("hint.update_no_progress")

    def _under_way(self, looks):
        self.busy()
        for _ in range(looks):
            self.sleep(10)
            if self.busy() or self.done():
                return True
        return False

    def _click(self, answer=False):
        """Click the game's button. HoYoPlay asks nothing after it (seen by the player, 22 Dec
        2026), so a question is only looked for, with answer, when a click did nothing."""
        from .buttonfind import find_button
        hwnd, pic = self._picture()
        if pic is None:
            return False
        self.position = find_button(*pic) or BUTTON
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
            if self.done():
                self.sleep(STEP)   # let it finish what it does after the version is written
                return self.finish("done")
            if until is not None and now >= until:
                return self.finish(RUN_ENDING)
            if now - self.started >= deadline_hours * 3600:
                return self.finish("hint.update_too_long")
            if self.busy():
                moved_at = nudged_at = now
            elif now - moved_at >= STUCK_AFTER:
                return self.finish("hint.update_stuck")
            if not self.screen.pids():
                gone_since = gone_since or now   # it restarts itself to update itself
                if now - gone_since > WINDOW_WAIT:
                    return self.finish("hint.update_no_window")
            else:
                gone_since = None
                if not self.watch_only and now - nudged_at >= NUDGE_IDLE:
                    print(f"{self.gid}: HoYoPlay has done nothing for {NUDGE_IDLE // 60} min; "
                          "clicking its button")
                    nudged_at = now
                    if self.screen.window(restore=True) and self._click():
                        self.screen.minimize(self.screen.window())
            self.sleep(STEP)
