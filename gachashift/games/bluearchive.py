"""Blue Archive JP (PC client) via BAAS.

The JP client must be opened from its launcher (click スタート), BAAS needs a 1280x720 window,
and BAAS exits by itself when done. Its .exe is only a launcher that starts the real BAAS
(pythonw.exe inside the BAAS folder), so we watch every process living in that folder.

BAAS writes no log file (its log only goes to its window). What it does keep is
config/<name>/event.json: each daily with the time it is next due ("next_tick"), moved past the
next reset as soon as the daily is finished. Reading that file before and after the run tells
which dailies got done, and where BAAS stopped."""

import json
import os
import subprocess
import time

from .. import report as R
from ..config import app_dir
from ..buttonfind import grab_client
from ..system import (StallWatch, StopRequested, click_in_window, kill, kill_processes,
                      launch_and_click, main_window_of, pause, processes_in, screen_fingerprint, ts)
from ..toolcheck import baas_config_paths, read_json
from . import ba_popup
from .base import Game, minutes_since

REG_KEY = r"Software\YostarJP\BlueArchive"
RESTART_GRACE = 45   # seconds BAAS may be gone while it restarts itself (an update)
WORKED_MINUTES = 3   # a runner that worked this long before being stopped did part of its list
STILL_MINUTES = 3          # the screen this long unchanged: tap where BAAS closes pop-ups
AFTER_TAP_MINUTES = 2      # still unchanged this long after the tap: BAAS is stuck
NO_PROGRESS_MINUTES = 20   # no daily finished for this long, even with the screen moving
MAX_RESTARTS = 3           # times BAAS is started again in one run after getting stuck
MAX_SKIPS = 2              # dailies turned off for the rest of the run after getting stuck twice
POPUP_GAP = 20             # seconds between two taps on a pop-up (it takes a moment to go)
MAX_POPUP_TAPS = 8         # in one run; a pop-up still there after this isn't one a tap closes
BLOCKED_LOOK = 15          # seconds between two looks for a screen nobody should tap
BLOCKED_STAYS = 20         # and how long it must stay: maintenance, or the terms of use
REWARD_WAIT = 10           # seconds a reward screen must stay before it counts as BAAS stuck
CLOSE_AFTER = 60           # seconds of a still screen before Gachashift looks for a pop-up's ×
CLOSE_LOOK = 30            # seconds between two looks for a × while the screen keeps moving
CLOSE_STAYS = 60           # a × in the same place this long is a pop-up BAAS doesn't get past
CLOSE_SAME = 0.012         # how far apart (fraction of the width) two sightings of one × may be
POPUP_NOTES = {"close": "note.ba_popup_closed", "reward": "note.ba_reward_closed",
               "download": "note.ba_download_ok"}
BLOCKED_NOTES = {"maintenance": "note.maintenance", "terms": "note.terms"}
KNOWN_TAPS = {"reward": "the game has stayed on 報酬獲得！; tapping TOUCH",
              "download": "the game is asking whether to download what it needs; tapping OK"}
# where BAAS's own pop-up handler taps to close 報酬獲得 and rank-up pop-ups, as a fraction
# of the 1280x720 window (core/picture.py, deal_with_pop_ups)
TAP = (640 / 1280, 100 / 720)
GAME_EXE = "BlueArchive.exe"
# Unity stores screen settings as "<name>_h<hash>"; match on the prefix
WINDOWED = {
    "Screenmanager Fullscreen mode": 3,
    "Screenmanager Resolution Width": 1280,
    "Screenmanager Resolution Height": 720,
    "Screenmanager Resolution Window Width": 1280,
    "Screenmanager Resolution Window Height": 720,
    "Screenmanager Resolution Use Native": 0,
    "Screenmanager Window Position X": 0,
    "Screenmanager Window Position Y": 0,
}
SKIP_EVENTS = ("restart",)  # BAAS's own restart at the daily reset, not a daily
# The dailies turned off in BAAS for one run, written down first so that they are turned
# back on even if the run never got to (the PC lost power, Gachashift crashed)
SKIPPED_FILE = "ba_skipped.json"


def event_paths(baas_dir):
    """event.json of each BAAS config that runs on startup (every config, when none does)."""
    configs = baas_config_paths({"baas_dir": baas_dir})
    running = [p for p, d in configs.items() if d.get("autostart") is True] or list(configs)
    return [os.path.join(os.path.dirname(p), "event.json") for p in running]


def read_events(paths):
    """{path: [daily, ...]} for each event.json that could be read."""
    found = {}
    for path in paths:
        data = read_json(path)
        if isinstance(data, list):
            found[path] = [e for e in data if isinstance(e, dict)]
    return found


def _tick(event):
    try:
        return float(event.get("next_tick") or 0)
    except (TypeError, ValueError):
        return 0.0


def _ticks(found):
    """Every daily's due time, to notice BAAS finishing one."""
    return {(path, e.get("func_name")): _tick(e) for path, events in found.items() for e in events}


def stuck_at(before, now, since, passed=()):
    """The daily BAAS is working on: the first one due that it hasn't finished (leaving out
    the ones turned off for this run)."""
    return next((name for name, status in daily_results(before, now, since, passed)
                 if status == R.FAIL and name not in passed), None)


def daily_results(before, after, since, passed=()):
    """[(name, status)] for each daily switched on in BAAS, in the order BAAS runs them:
    ALREADY when it wasn't due, OK when BAAS finished it during the run, FAIL for the first
    due one it didn't finish (where it stopped), SKIPPED for those it never got to. A daily
    in `passed` (turned off for this run after BAAS got stuck at it twice) is FAIL without
    being where BAAS stopped: BAAS went on to the ones after it."""
    later = _ticks(after)
    results, stopped = [], False
    for path, events in before.items():
        for event in sorted(events, key=lambda e: e.get("priority") or 0):
            func = event.get("func_name")
            if not event.get("enabled") or func in SKIP_EVENTS:
                continue
            name = event.get("event_name") or func
            if _tick(event) > since:
                status = R.ALREADY
            elif later.get((path, func), 0) > since:
                status = R.OK
            elif name in passed:
                status = R.FAIL
            elif not stopped:
                status, stopped = R.FAIL, True
            else:
                status = R.SKIPPED
            results.append((name, status))
    return results


def live_report(rep, dailies, passed=()):
    """BAAS's own record while it is still working: a daily that wasn't due or is finished is
    done, the first due one left is the one it is on, the rest are waiting."""
    states = {R.ALREADY: "done", R.OK: "done", R.SKIPPED: "waiting"}
    rep.live_states = []
    for name, status in dailies:
        rep.add(name, status)
        rep.live_states.append(states.get(status) or ("warn" if name in passed else "running"))
    return rep


def find_daily(found, name):
    """(event.json path, func_name) of a daily by the name the report uses."""
    for path, events in found.items():
        for event in events:
            if (event.get("event_name") or event.get("func_name")) == name:
                return path, event.get("func_name")
    return None


def _set_enabled(path, func, enabled):
    """Turn one daily on or off in event.json, written the way BAAS writes it."""
    with open(path, encoding="utf-8") as f:
        events = json.load(f)
    changed = False
    for event in events:
        if isinstance(event, dict) and event.get("func_name") == func and event.get("enabled") != enabled:
            event["enabled"] = enabled
            changed = True
    if changed:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(events, f, ensure_ascii=False, indent=2)
    return changed


def _skipped_file():
    return os.path.join(app_dir(), SKIPPED_FILE)


def skip_daily(found, name):
    """Turn a daily off in BAAS until the end of this run (BAAS must not be running: it
    writes event.json back from what it read). True when it was turned off."""
    where = find_daily(found, name)
    if not where:
        return False
    try:
        pending = read_json(_skipped_file()) or []
        pending = pending if isinstance(pending, list) else []
        pending.append({"path": where[0], "func": where[1]})
        with open(_skipped_file(), "w", encoding="utf-8") as f:
            json.dump(pending, f, ensure_ascii=False)
        return _set_enabled(where[0], where[1], False)
    except (OSError, ValueError) as e:
        print(f"[{ts()}] could not turn {name} off in BAAS: {e}")
        return False


def restore_skipped():
    """Turn back on every daily a run turned off (BAAS must not be running)."""
    pending = read_json(_skipped_file())
    if not isinstance(pending, list):
        return
    for item in pending:
        try:
            if _set_enabled(item["path"], item["func"], True):
                print(f"[{ts()}] turned {item['func']} back on in BAAS")
        except (OSError, ValueError, KeyError, TypeError) as e:
            print(f"[{ts()}] could not turn a daily back on in BAAS: {e}")
            return   # keep the list, to try again next time
    try:
        os.remove(_skipped_file())
    except OSError:
        pass


def set_windowed():
    """Write the 1280x720 window BAAS needs. Full screen isn't restored: the game keeps its
    own full-screen toggle elsewhere, so the player just presses Alt+Enter."""
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_KEY, 0,
                        winreg.KEY_READ | winreg.KEY_WRITE) as key:
        i = 0
        while True:
            try:
                name = winreg.EnumValue(key, i)[0]
            except OSError:
                break
            for prefix, value in WINDOWED.items():
                if name.startswith(prefix + "_h"):
                    winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, value)
            i += 1


class BlueArchive(Game):
    id = "bluearchive"
    reset = (9, 4)  # 04:00 JST
    required = ("baas_dir", "launcher_path")

    def game_exes(self):
        return (GAME_EXE,)

    def launcher_exes(self):
        return (os.path.basename(self.cfg.get("launcher_path") or ""),)

    def open_launcher(self):
        launcher = self.cfg.get("launcher_path")
        if not launcher:
            return None
        return lambda: subprocess.Popen([launcher], cwd=os.path.dirname(launcher),
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def start_baas(self, baas_exe, baas_dir):
        print(f"[{ts()}] starting {baas_exe}")
        # its own console: redirecting its output crashes it on a cp932 system
        subprocess.Popen([baas_exe], cwd=baas_dir, creationflags=subprocess.CREATE_NEW_CONSOLE)

    def screen_watch(self, minutes, screen=None):
        """A StallWatch on the screen alone (BAAS has no log), continuing from the last picture
        so a change right after a tap counts."""
        watch = StallWatch(minutes=minutes, clock=lambda: time.time(), look=lambda: screen_fingerprint())
        watch.screen = screen
        return watch

    def tap_popup(self):
        """Tap the game where BAAS itself taps to close a reward pop-up. Returns True if it did."""
        hwnd = main_window_of(GAME_EXE)
        if not hwnd:
            return False
        print(f"[{ts()}] the screen hasn't moved for {STILL_MINUTES} min; tapping where BAAS "
              f"closes pop-ups")
        return click_in_window(hwnd, *TAP)

    known_since = None  # (kind, when) a screen ba_popup.find knows was first seen, while it stays

    def look_at_game(self, width):
        """(window, picture of the game at this width), or (None, None)."""
        hwnd = main_window_of(GAME_EXE)
        if not hwnd:
            return None, None
        try:
            return hwnd, grab_client(hwnd, max_width=width)
        except Exception as e:  # a look that fails must never stop the run
            print(f"[{ts()}] could not look at the game for a pop-up: {type(e).__name__}: {e}")
            return None, None

    def close_known(self):
        """Tap a screen BAAS stays on and ba_popup.find knows: TOUCH on 報酬獲得！, OK on the
        download the game asks about before the login. Returns which ("reward", "download")
        if it tapped, else None."""
        hwnd, picture = self.look_at_game(ba_popup.GRAB_WIDTH)
        found = ba_popup.find(picture) if hwnd else None
        if not found:
            self.known_since = None
            return None
        # BAAS taps these away itself within a second or two: only one that stays is stuck
        kind, now = found[0], time.time()
        if self.known_since is None or self.known_since[0] != kind:
            self.known_since = (kind, now)
        if now - self.known_since[1] < REWARD_WAIT:
            return None
        self.known_since = None
        print(f"[{ts()}] {KNOWN_TAPS[kind]}")
        return kind if click_in_window(hwnd, *found[1]) else None

    blocked_looked = 0.0  # when a screen nobody should tap was last looked for
    blocked_seen = None   # (kind, first seen) while it stays

    def blocked_by(self):
        """"maintenance" or "terms" once the game has stayed on that screen (see
        ba_popup.blocked), else None. Neither is tapped: the game is closed during maintenance,
        and accepting new terms is the player's own decision."""
        now = time.time()
        if now - self.blocked_looked < BLOCKED_LOOK:
            return None
        self.blocked_looked = now
        hwnd, picture = self.look_at_game(ba_popup.CLOSE_GRAB_WIDTH)
        kind = ba_popup.blocked(picture) if hwnd else None
        if kind is None:
            self.blocked_seen = None
            return None
        if self.blocked_seen is None or self.blocked_seen[0] != kind:
            self.blocked_seen = (kind, now)
        if now - self.blocked_seen[1] < BLOCKED_STAYS:
            return None
        print(f"[{ts()}] the game has stayed on its {kind} screen; ending it without tapping")
        return kind

    cross_looked = 0.0   # when a × was last looked for while the screen was moving
    cross_seen = None    # (first seen, x, y) of the × that has stayed in one place since

    def close_staying(self):
        """Tap a pop-up's × that has stayed in the same place for CLOSE_STAYS, whatever else
        on the screen moves. True if it tapped.

        8 Dec 2026: the 通知 about an event ending soon stopped BAAS for the whole hour and
        the screen never counted as still, so the × was never looked for: the game moves
        behind the pop-up, BAAS's own window keeps writing and a shop page was turning its
        pictures. BAAS closes what it knows within seconds, so a × it leaves for a minute
        is one it doesn't get past."""
        now = time.time()
        if now - self.cross_looked < CLOSE_LOOK:
            return False
        self.cross_looked = now
        hwnd, picture = self.look_at_game(ba_popup.CLOSE_GRAB_WIDTH)
        at = ba_popup.find_close(picture) if hwnd else None
        seen = self.cross_seen
        if at is None:
            self.cross_seen = None
            return False
        if seen is None or abs(at[0] - seen[1]) > CLOSE_SAME or abs(at[1] - seen[2]) > CLOSE_SAME:
            self.cross_seen = (now, at[0], at[1])
            return False
        if now - seen[0] < CLOSE_STAYS:
            return False
        self.cross_seen = None
        print(f"[{ts()}] a pop-up's × has stayed at {at[0]:.3f}, {at[1]:.3f} for "
              f"{int(now - seen[0])} s; tapping it")
        return click_in_window(hwnd, *at)

    def tap_close(self):
        """Tap the × of a pop-up the game is showing (see ba_popup.find_close). True if it
        found one and tapped it."""
        hwnd, picture = self.look_at_game(ba_popup.CLOSE_GRAB_WIDTH)
        at = ba_popup.find_close(picture) if hwnd else None
        if at is None:
            print(f"[{ts()}] the screen has been still for {CLOSE_AFTER} s; no pop-up × to tap")
            return False
        print(f"[{ts()}] the screen has been still for {CLOSE_AFTER} s; tapping the pop-up's × "
              f"at {at[0]:.3f}, {at[1]:.3f}")
        return click_in_window(hwnd, *at)

    def run(self, start_timeout=300, timeout=3600):
        timeout = self.time_for(timeout)   # less when the scheduled run must be over sooner
        baas_dir = self.cfg["baas_dir"]
        baas_exe = self.cfg.get("baas_exe") or os.path.join(baas_dir, "BlueArchiveAutoScript.exe")
        launcher = self.cfg["launcher_path"]
        launcher_exe = os.path.basename(launcher)
        rep = self.new_report()
        try:
            set_windowed()
        except OSError as e:
            print(f"could not set window size: {e}")
        reason, saw_baas, before = "timeout", False, {}
        ran_since = gone_since = None  # BAAS's task runner first seen; BAAS last seen gone
        restarts = []      # the daily BAAS was stuck at, each time it was started again
        passed = []        # dailies turned off for the rest of the run after two times stuck
        still_for = 0      # minutes BAAS had made no progress when it was last found stuck
        gave_up_at = None  # the daily BAAS got stuck at a second time
        popups = []        # (time, kind) of each pop-up Gachashift tapped away
        searched_at = None  # the still screen a × was last looked for on
        start = time.time()
        restore_skipped()   # a run that ended before turning them back on
        try:
            ok = launch_and_click(self.open_launcher(), launcher_exe, self.cfg["start_button"],
                                  GAME_EXE, remember=self.launcher_key(),
                                  careful=self.clicks_carefully())
            if not ok:
                rep.add("baas", R.FAIL)
                rep.note("note.not_started", hint="hint.launcher")
                return rep
            self.game_started = True
            start = launched = time.time()  # time BAAS itself, not the launcher
            before = read_events(event_paths(baas_dir))
            ticks = _ticks(before)
            self.live = lambda: live_report(self.new_report(),
                                            daily_results(before, read_events(list(before)), start, passed), passed)
            progress_at = start  # a daily last finished (or BAAS last started)
            runner_up = False    # BAAS's task runner seen since it was last started
            self.start_baas(baas_exe, baas_dir)
            still, tapped_at = self.screen_watch(STILL_MINUTES), None
            while time.time() - start < timeout:
                # look often at first: with nothing due, BAAS can come and go in seconds
                pause(2 if time.time() - launched < 60 else 15)
                now = time.time()
                why = None
                blocked = self.blocked_by()
                if blocked:
                    reason = blocked
                    break
                # a pop-up BAAS doesn't get past stops it for good: tap it away (at most a few
                # times, in case something only looks like one)
                can_tap = len(popups) < MAX_POPUP_TAPS and (not popups or now - popups[-1][0] >= POPUP_GAP)
                known = self.close_known() if can_tap else None
                if known:
                    popups.append((now, known))
                    continue
                # (never the × of a screen close_known is waiting on: there it means cancel)
                crosses = can_tap and self.known_since is None
                if runner_up and crosses and self.close_staying():
                    # a × BAAS has left alone for a minute, even with the screen moving
                    popups.append((now, "close"))
                    continue
                if runner_up:
                    stuck = still.stuck()
                    if (not stuck and crosses and now - still.last_change >= CLOSE_AFTER
                            and searched_at != still.last_change):
                        # still for a minute: BAAS may be waiting on a pop-up it doesn't know
                        searched_at = still.last_change  # once each time the screen stops
                        if self.tap_close():
                            popups.append((now, "close"))
                            continue
                    if stuck:
                        if tapped_at is None and self.tap_popup():
                            tapped_at = now
                            still = self.screen_watch(AFTER_TAP_MINUTES, still.screen)
                        else:
                            why = "stalled"
                    elif tapped_at is not None and still.last_change > tapped_at:
                        # the tap moved things on: back to the normal wait
                        tapped_at, still = None, self.screen_watch(STILL_MINUTES, still.screen)
                    if before:
                        latest = _ticks(read_events(list(before)))
                        if latest != ticks:
                            ticks, progress_at = latest, now
                        elif why is None and now - progress_at >= NO_PROGRESS_MINUTES * 60:
                            why = "no_progress"
                if why:
                    still_for = (STILL_MINUTES + AFTER_TAP_MINUTES if why == "stalled"
                                 else NO_PROGRESS_MINUTES)
                    at = stuck_at(before, read_events(list(before)), start, passed) if before else None
                    print(f"[{ts()}] BAAS is stuck ({why}) at {at or 'an unknown daily'}")
                    again = at in restarts
                    if at is None or len(restarts) >= MAX_RESTARTS or (again and len(passed) >= MAX_SKIPS):
                        reason = "stalled"
                        gave_up_at = at if again else None
                        break
                    # what the player does by hand: stop BAAS and start it again; it skips
                    # the dailies it already finished. Stuck at the same one twice: leave
                    # that one for today (turned off in BAAS until the run ends), so the
                    # dailies after it, such as collecting the rewards, still get done
                    restarts.append(at)
                    kill_processes(processes_in(baas_dir))
                    time.sleep(5)
                    if again:
                        if not skip_daily(before, at):
                            reason, gave_up_at = "stalled", at
                            break
                        passed.append(at)
                        print(f"[{ts()}] stuck at {at} twice: turned it off in BAAS for this run")
                    self.start_baas(baas_exe, baas_dir)
                    launched = progress_at = time.time()
                    runner_up, gone_since = False, None
                    still, tapped_at = self.screen_watch(STILL_MINUTES), None
                    continue
                procs = processes_in(baas_dir)
                baas_running = any((p.info.get("name") or "").lower() == "pythonw.exe" for p in procs)
                if baas_running:
                    saw_baas, runner_up, gone_since = True, True, None
                    ran_since = ran_since or time.time()
                    continue
                # BAAS's runner is gone (or never came). BAAS closes and starts again when it
                # updates itself, so only a gap that lasts counts
                if gone_since is None:
                    gone_since = time.time()
                if time.time() - gone_since < RESTART_GRACE:
                    continue
                if runner_up:
                    # BAAS itself has exited; helpers it leaves behind (e.g. adb.exe)
                    # are closed in the finally block below
                    reason = "exited"
                    break
                # BAAS was started (again, after getting stuck: then it counts as still stuck)
                # but its task runner hasn't come
                if not procs:
                    # nothing of BAAS left: it didn't stay
                    reason = "stalled" if saw_baas else "closed_early"
                    break
                if time.time() - launched > start_timeout:
                    reason = "stalled" if saw_baas else "not_started"
                    break
        except StopRequested as stop:
            # what BAAS finished before the stop, from its record; the rest wasn't run
            dailies = daily_results(before, read_events(list(before)), start, passed) if before else []
            for name, status in dailies:
                rep.add(name, status if status in (R.OK, R.ALREADY) or name in passed else R.SKIPPED)
            if not dailies:
                rep.add("baas", R.SKIPPED)
            stop.report = rep
            raise
        finally:
            self.capture([GAME_EXE, launcher_exe], baas_dir)
            kill_processes(processes_in(baas_dir))
            kill([GAME_EXE, launcher_exe])
            time.sleep(3)
            if passed:
                restore_skipped()

        for kind, key in POPUP_NOTES.items():
            count = sum(1 for _, tapped in popups if tapped == kind)
            if count:
                print(f"[{ts()}] tapped away a {kind} pop-up {count} time(s)")
                rep.note(key, count=count)
        minutes = minutes_since(start)
        if reason in BLOCKED_NOTES:
            # the game let nobody in: say what it was instead of where BAAS waited
            print(f"[{ts()}] Blue Archive ended: {reason}")
            rep.add("baas", R.FAIL)
            rep.note(BLOCKED_NOTES[reason])
            return rep
        stalled = still_for * 60 if reason == "stalled" else 0
        worked = (time.time() - ran_since - stalled) / 60 if ran_since else 0
        print(f"[{ts()}] Blue Archive ended: {reason}, BAAS runner seen={saw_baas}, "
              f"worked about {worked:.0f} min, started again for {restarts}")
        dailies = daily_results(before, read_events(list(before)), start, passed) if before else []
        if dailies and reason != "not_started":
            print(f"[{ts()}] BAAS dailies: " + ", ".join(f"{name}={status}" for name, status in dailies))
            # the notes say where BAAS got stuck; the generic "nothing moved" note would be
            # wrong when it went round in circles, or when starting it again got it past
            self.judge_dailies(rep, dailies, reason, minutes, restarts, gave_up_at, passed)
            return rep
        # no record to read (event.json not found): how long BAAS worked is the best sign
        if reason == "stalled":
            self.stalled = still_for
        if reason in ("stalled", "timeout") and worked >= WORKED_MINUTES:
            rep.add("baas", R.PARTIAL)
            rep.note("note.baas_stopped_after_work", minutes=round(worked))
        elif reason == "exited" and minutes >= 3:
            rep.add("baas", R.OK)
            rep.note("note.finished", minutes=minutes)
        elif reason == "exited":
            rep.add("baas", R.WARN)
            rep.note("note.quick_exit", minutes=minutes)
        elif reason == "closed_early":
            rep.add("baas", R.WARN)
            rep.note("note.baas_closed_early", seconds=max(1, round(time.time() - start)))
        elif reason == "not_started":
            rep.add("baas", R.FAIL)
            rep.note("note.baas_not_started")
        else:
            rep.add("baas", R.WARN)
            rep.note("note.timeout", minutes=minutes)
        return rep

    @staticmethod
    def judge_dailies(rep, dailies, reason, minutes, restarts=(), gave_up_at=None, passed=()):
        """Report each daily from BAAS's own record of what it finished."""
        due = [(name, status) for name, status in dailies if status != R.ALREADY]
        done = [name for name, status in due if status == R.OK]
        if due and not done and reason == "closed_early":
            # BAAS came and went without touching a daily that was due
            rep.add("baas", R.FAIL)
            rep.note("note.baas_closed_with_dailies", count=len(due))
            return
        for name, status in dailies:
            rep.add(name, status)
        stopped_at = next((name for name, status in due if status == R.FAIL and name not in passed), None)
        for name in dict.fromkeys(restarts):
            if name in passed:
                rep.note("note.baas_passed", task=name)
            elif name != stopped_at:   # started again, and it got past this daily
                rep.note("note.baas_restarted", task=name)
        if stopped_at is None:
            if due:
                rep.note("note.finished", minutes=minutes)
        elif stopped_at == gave_up_at:
            rep.note("note.baas_stuck_twice", task=stopped_at)
        elif reason == "exited":
            rep.note("note.baas_stopped_at", task=stopped_at)
        else:
            rep.note("note.baas_stuck_at", task=stopped_at)
