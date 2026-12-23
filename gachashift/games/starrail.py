"""Honkai: Star Rail via March7th Assistant (三月七小助手).

March7th Assistant has a command line meant for scripts: `March7th Assistant.exe` with no task
runs the full run the player set up, `--non-interactive` never stops to wait for Enter, and
`--after-finish Exit` closes the game when done, for this run only (the player's own
"after finishing" setting, which may be shutting down, is left as it is). It starts the game
itself.

Each run leaves a record, logs/runs/<run id>.json (under userdata/ in newer versions), with
every step of the full run and how it ended, so the report comes from that rather than from
the log text. The daily log (logs/<date>.log) adds a few details, such as the daily training
points, and tells the stall watch that something is still happening."""

import datetime
import glob
import json
import os
import re
import subprocess
import time

from .. import report as R
from ..buttonfind import grab_client
from ..system import (StopRequested, kill, kill_processes, log_size, main_window_of, pause, processes_in,
                      read_since, ts)
from . import sr_popup
from .base import Game, minutes_since

EXE = "March7th Assistant.exe"
GAME_EXE = "StarRail.exe"
SERVER_UTC = {"asia": 8, "america": -5, "europe": 1}
ARGS = ["--non-interactive", "--after-finish", "Exit"]

# The steps of a full run (module/overview/plan.py STEP_NAMES); the report shows them in
# this order. "prepare" is a group; its parts are recorded one by one.
STEPS = ["redemption", "relic_cleanup", "build_target", "support", "activity", "echo", "power",
         "resin", "ember", "weekly_currencywars", "weekly_divergent", "fight", "divergent_count",
         "universe", "forgottenhall", "purefiction", "apocalyptic", "lc3", "reward", "daily",
         "wrap_up"]
# A step not worth a line of its own: a lookup or a final sweep, not something the player
# turned on
QUIET = {"support", "wrap_up"}

# March7th Assistant's exit codes (utils/runs.py)
EXIT_FIRST_RUN, EXIT_BUSY, EXIT_STOPPED = 3, 4, 6
# A run whose record is closed (an exit code written) but whose window is still open, e.g.
# waiting for Enter after a success (pause_after_success), is closed after this long
FINISHED_GRACE = 60
AGREEMENT_LOOKS = 2        # looks, 15 s apart, the user agreement must stay on the screen

# Details from the daily log
DETAILS = {
    "power": re.compile(r"已结算 (\d+) 次"),
    "daily": re.compile(r"每日实训活跃度 (\d+/\d+)"),
    "weekly_divergent": re.compile(r"差分宇宙积分：(\d+ / \d+)"),
    "weekly_currencywars": re.compile(r"货币战争积分：(\d+ / \d+)"),
}
CHALLENGE_FAILED = re.compile(r"第(\d+)层挑战失败")
# The full run only checks for a new version (tasks/version); March7th Launcher installs it
NEW_VERSION = re.compile(r"发现新版本：(\S+)\s*——→\s*(\S+)")
LOG_LINE = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2},\d+ \| (\w+) \| (.*)$")


def data_dir(m7_path):
    """Newer versions keep config, logs and run records under userdata/ next to the exe."""
    folder = os.path.dirname(m7_path or "")
    newer = os.path.join(folder, "userdata")
    return newer if os.path.isdir(newer) else folder


def runs_dir(m7_path):
    return os.path.join(data_dir(m7_path), "logs", "runs")


def log_path(m7_path, day=None):
    day = day or datetime.date.today()
    return os.path.join(data_dir(m7_path), "logs", f"{day:%Y-%m-%d}.log")


def run_record(m7_path, since):
    """The newest run record started at or after `since` (a timestamp), or None. Run ids
    start with their start time, so the names sort in time order."""
    stamp = datetime.datetime.fromtimestamp(since - 5).strftime("%Y%m%d-%H%M%S")
    names = sorted(os.path.basename(p) for p in glob.glob(os.path.join(runs_dir(m7_path), "*.json")))
    for name in reversed(names):
        if name[:15] < stamp or not re.match(r"\d{8}-\d{6}-[0-9a-f]{4}\.json$", name):
            continue
        try:
            with open(os.path.join(runs_dir(m7_path), name), encoding="utf-8") as f:
                record = json.load(f)
        except (OSError, ValueError):
            continue
        if record.get("task") in (None, "main") and not record.get("workflow"):
            return record
    return None


def details_from_log(text):
    """Step id -> detail text from the log: the counts the player cares about."""
    found = {}
    for step, pattern in DETAILS.items():
        matches = pattern.findall(text)
        if matches:
            found[step] = matches[-1].replace(" ", "")
    if "power" in found:
        found["power"] = "x" + found["power"]   # rounds fought
    failed = CHALLENGE_FAILED.findall(text)
    if failed:
        # the three challenges log the same way; the one that failed is named by its section
        found["challenge_failed"] = failed[-1]
    return found


def last_error(text):
    for line in reversed(text.splitlines()):
        m = LOG_LINE.match(line.strip())
        if m and m.group(1) == "ERROR":
            return m.group(2)[:60]
    return ""


LIVE_STATES = {"success": "done", "skipped": "done", "failed": "warn", "running": "running"}


def live_report(record, rep, log_text=""):
    """The record while March7th Assistant is still working: it says itself which step is
    running, so the list for the App needs no guessing."""
    rep = parse_record(record, rep, 0, log_text)
    steps = {s.get("id"): s.get("status") for s in (record or {}).get("steps") or [] if isinstance(s, dict)}
    rep.live_states = [LIVE_STATES.get(steps.get(task.key), "waiting") for task in rep.tasks]
    return rep


def parse_record(record, rep, minutes, log_text="", stopped=False):
    """The report from a run record: one line per step the full run planned or ran."""
    if not record:
        rep.note("note.no_records")
        return rep
    details = details_from_log(log_text)
    steps = {s.get("id"): s for s in record.get("steps") or [] if isinstance(s, dict)}
    planned = [s for s in record.get("plan") or [] if isinstance(s, str)]
    order = [s for s in STEPS if s in steps or s in planned] + \
            [s for s in list(steps) + planned if s not in STEPS]
    for step in dict.fromkeys(order):
        if step in QUIET or step == "prepare":
            continue
        state = (steps.get(step) or {}).get("status")
        detail = details.get(step, "")
        if state == "success":
            status = R.OK
        elif state == "skipped":
            status, detail = R.ALREADY, ""
        elif state == "failed":
            status = R.FAIL
            if step in ("forgottenhall", "purefiction", "apocalyptic") and "challenge_failed" in details:
                detail = detail or f"F{details['challenge_failed']}"
        elif state in ("running", "interrupted"):
            status = R.SKIPPED if stopped else R.FAIL
        else:
            status = R.SKIPPED   # planned, never reached
        rep.add(step, status, detail)
    code = record.get("exit_code")
    newer = NEW_VERSION.findall(log_text)
    if newer:
        rep.note("note.m7_new_version", old=newer[-1][0], new=newer[-1][1])
    if stopped:
        return rep
    # every planned step ended: a failed one is in the list above, the run itself went through
    went_through = bool(planned) and all(
        (steps.get(step) or {}).get("status") in ("success", "skipped", "failed") for step in planned)
    if code == EXIT_FIRST_RUN:
        rep.note("note.m7_first_run")
    elif code == EXIT_BUSY:
        rep.note("note.m7_busy")
    elif record.get("status") == "success" or code == 0 or (code == 1 and went_through):
        rep.note("note.finished", minutes=minutes)
    elif record.get("status") == "running" and code is None:
        rep.note("note.no_done_marker", reason="March7th Assistant was closed before it finished")
    else:
        reason = record.get("error") or last_error(log_text) or record.get("status") or "?"
        rep.note("note.interrupted", reason=str(reason)[:80])
    return rep


class StarRail(Game):
    id = "starrail"
    required = ("m7_path",)

    @property
    def reset(self):
        return (SERVER_UTC.get(self.cfg.get("server"), 8), 4)

    def game_exes(self):
        return (GAME_EXE,)

    def hoyoplay_path(self):
        return self.cfg.get("game_path") or None

    def missing_settings(self):
        missing = super().missing_settings()
        if self.cfg.get("m7_path") and not os.path.isfile(self.cfg["m7_path"]):
            missing.append("m7_path")
        return missing

    agreement_seen = 0   # looks in a row that showed the updated user agreement

    def agreement_asked(self):
        """True once the game has stayed on its updated user agreement (see sr_popup)."""
        try:
            hwnd = main_window_of(GAME_EXE)
            picture = grab_client(hwnd, max_width=sr_popup.GRAB_WIDTH) if hwnd else None
        except Exception as e:   # a look that fails must never stop the run
            print(f"[{ts()}] could not look at the game for a notice: {type(e).__name__}: {e}")
            picture = None
        self.agreement_seen = self.agreement_seen + 1 if sr_popup.agreement_shown(picture) else 0
        if self.agreement_seen < AGREEMENT_LOOKS:
            return False
        print(f"[{ts()}] the game has stayed on its updated user agreement; ending it without clicking")
        return True

    def run(self):
        m7_path = self.cfg["m7_path"]
        folder = os.path.dirname(m7_path)
        try:
            limit = max(30, int(self.cfg.get("time_limit") or 240)) * 60
        except (TypeError, ValueError):
            limit = 240 * 60
        limit = self.time_for(limit)   # less when the scheduled run must be over sooner
        log = log_path(m7_path)
        offset = log_size(log)
        rep = self.new_report()
        start, reason, stop, saw_m7 = time.time(), "timeout", None, False
        print(f"[{ts()}] starting {m7_path} {' '.join(ARGS)}")
        try:
            proc = subprocess.Popen([m7_path, *ARGS], cwd=folder,
                                    creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0))
        except OSError as e:
            print(f"[{ts()}] starrail: could not start March7th Assistant: {e}")
            rep.add("main", R.FAIL, str(e)[:60])
            rep.note("note.not_started", hint="hint.m7_path")
            return rep
        watch = self.watch(log)
        self.live = lambda: live_report(run_record(m7_path, start), self.new_report(), read_since(log, offset))
        try:
            rounds, closed_at = 0, None
            while time.time() - start < limit:
                pause(5)
                rounds += 1
                running = proc.poll() is None or bool(processes_in(folder))
                saw_m7 = saw_m7 or running
                if not running:
                    reason = "exited"
                    break
                if rounds % 3:
                    continue
                record = run_record(m7_path, start)
                if record and record.get("exit_code") is not None:
                    # the run is over by its own record; only its window is left
                    closed_at = closed_at or time.time()
                    if time.time() - closed_at >= FINISHED_GRACE:
                        reason = "finished"
                        break
                elif self.stuck(watch):
                    reason = "stalled"
                    break
                elif self.agreement_asked():
                    # March7th Assistant doesn't know this notice and would wait until it gives
                    # up; accepting it is the player's own decision, so nothing is clicked
                    reason = "terms"
                    break
        except StopRequested as e:
            stop, reason = e, "stopped"
        finally:
            self.capture([GAME_EXE], folder)
            kill_processes(processes_in(folder))
            kill([GAME_EXE])
            time.sleep(2)
        print(f"[{ts()}] Star Rail ended: {reason}, exit code {proc.poll()}")
        text = read_since(log, offset)
        if datetime.date.today() != datetime.date.fromtimestamp(start):
            # the run went past midnight: yesterday's file had the start
            text = read_since(log_path(m7_path, datetime.date.fromtimestamp(start)), 0) + "\n" + \
                read_since(log_path(m7_path), 0)
        record = run_record(m7_path, start)
        rep = parse_record(record, rep, minutes_since(start), text, stopped=bool(stop))
        if stop:
            stop.report = rep
            raise stop
        if reason == "terms":
            rep.note("note.terms")
        if R.outcome(rep) != "ok":
            outdated = self.client_outdated()   # why it couldn't get in
            if outdated:
                rep.note("note.client_outdated", old=outdated[0], new=outdated[1])
        if reason == "timeout":
            rep.note("note.timeout", minutes=round(limit / 60))
        return rep
