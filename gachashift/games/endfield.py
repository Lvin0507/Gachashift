"""Arknights: Endfield via MaaEnd. MaaEnd launches the game itself and exits when done."""

import datetime
import glob
import json
import re
import os
import shutil
import subprocess
import time

from .. import report as R
from .. import toolcheck
from ..config import app_dir
from ..system import (StopRequested, gryphlink_processes, kill, kill_processes, pause, process_running,
                      read_since, start_steam_elevated, ts)
from ..toolupdate import ToolAlive, updaters_in, wait_for_updaters, written_since
from . import maaend_tasks
from .base import FailureShots, Game, remove_file

TASKS = ["LaunchGamePC", "StashBackpackMain", "DijiangRewards", "OutpostTradingSchedule",
         "AutoStockStapleSchedule", "AutoStockpileMain", "DeliveryJobsMain", "AutoSellMain",
         "EnvironmentMonitoringMain", "TrialOfSwordmancyMain", "SeizeDeliveryJobs",
         "VisitFriendsMain", "CreditShoppingMain", "GiftOperatorMain", "DailyRewardStart",
         "MXU_KILLPROC"]
ALIASES = {"SeizeDeliveryJobsMain": "SeizeDeliveryJobs",
           "SeizeDeliveryJobsCheckOngoingJob": "SeizeDeliveryJobs",
           "SellProductSchedule": "AutoSellMain",
           # MaaEnd renamed the stash task's entry (seen 26 Nov); both mean the same task
           "StashBackpackEntry": "StashBackpackMain"}
DELIVERY_TARGET = 3
# A delivery whose recipient stands where only ziplines lead (MaaEnd's list of recipients marks
# it zipline_only; 裴令容 in Wuling's 试验园区 is the one so far). The job-taking task takes such a
# job, picks up the cargo and finds no way there; a job taken that way can't be handed on, so
# while it is in the mission list the hand-in task fails as well, on every run until the cargo
# is delivered by hand or the job runs out (10 to 23 Dec 2026: both rows failed most days).
DELIVERY_TASKS = ("DeliveryJobsMain", "SeizeDeliveryJobs")
ZIPLINE_ONLY = "delivery destination is zipline-only"   # the hand-in task giving up on it
RESOLVED = "resolved delivery job destination"          # the delivery MaaEnd sets off with
ZIPLINE_NOTE = maaend_tasks.ZIPLINE_NOTE
# MaaEnd sometimes renames a task's entry, mostly by changing this last word
# (StashBackpackMain became StashBackpackEntry); names are compared without it
ENTRY_SUFFIX = re.compile(r"(Main|Entry|Start|Schedule|Task)$")


def base_name(entry):
    return ENTRY_SUFFIX.sub("", entry)


def match_renamed(runs, fails, expected):
    """Count a task under its expected name when the log only has a renamed entry for it, and
    return the expected tasks that didn't run while unknown ones did (perhaps renamed further)."""
    known_by_base = {base_name(k): k for k in expected}
    for key in [k for k in runs if k not in expected]:
        known = known_by_base.get(base_name(key))
        if known and not runs.get(known):
            runs[known] = runs.pop(key)
            fails[known] = fails.pop(key, 0)
    if not any(k not in expected for k in runs):
        return []
    return [k for k in expected if k != "LaunchGamePC" and not runs.get(k)]


class FailureWatch(FailureShots):
    """MaaEnd's go-service.log while it runs. A task's first error line comes when it gets
    stuck (a target not found on screen); "Task failed" only once MaaEnd has given up and
    often left that screen, so the picture is taken at the error (see FailureShots)."""

    def line(self, raw):
        if not raw.startswith("{"):
            return
        try:
            rec = json.loads(raw)
        except ValueError:
            return
        msg, entry, task_id = rec.get("message", ""), rec.get("entry"), rec.get("task_id")
        if entry and task_id is not None and msg == "Checking aspect ratio before task execution":
            self.begin(task_id, ALIASES.get(entry, entry))
        elif entry and task_id is not None and "Task failed" in msg:
            self.failed(task_id, ALIASES.get(entry, entry))
        elif rec.get("level") == "error":
            self.error()


def parse_endfield_log(text, rep, interrupted=False, expected=None, labels=None):
    """Fill `rep` from MaaEnd's go-service.log (one JSON object per line).
    A run starts at "Checking aspect ratio before task execution"; any "Task failed" line
    marks it failed (some failures are only logged at debug level).
    expected: the entries the run should do, in order (from maaend_tasks.plan); without it,
    the fixed TASKS list. labels: MaaEnd's own names for them, used when ours has none."""
    expected = list(expected) if expected else TASKS
    rep.labels.update(labels or {})
    runs, fails = {}, {}
    launch = None
    deliveries = delivery_activity = 0
    current = None
    heading = None   # the delivery the job-taking task is on its way with
    stuck = None     # the destination of a delivery MaaEnd couldn't make, for want of a zipline
    recipients = {}  # destination -> the recipient's name as the game shows it
    for raw in text.splitlines():
        raw = raw.strip()
        if not raw.startswith("{"):
            continue
        try:
            rec = json.loads(raw)
        except ValueError:
            continue
        msg = rec.get("message", "")
        if rec.get("task") == "LaunchGamePC":
            if msg == "Pretask succeeded":
                launch = True
            elif launch is None:
                launch = False
            continue
        entry = rec.get("entry")
        key = ALIASES.get(entry, entry)
        if entry and msg == "Checking aspect ratio before task execution":
            runs[key] = runs.get(key, 0) + 1
            current = key
            heading = None
        elif entry and "Task failed" in msg:
            fails[key] = fails.get(key, 0) + 1
            if key == "SeizeDeliveryJobs" and heading and heading.get("zip"):
                stuck = heading.get("destination") or ""
        elif (current == "SeizeDeliveryJobs" and msg == "item quantity added from recognition"
              and rec.get("item_id") == "item_spaceship_credit"):
            deliveries += 1
            heading = None   # that one arrived
        if rec.get("component") == "AutoDeliveryResolveDestinationAction":
            if msg == RESOLVED:
                heading = rec
                if rec.get("destination") and rec.get("matchedDestination"):
                    recipients[rec["destination"]] = rec["matchedDestination"]
            elif ZIPLINE_ONLY in msg:
                stuck = rec.get("destination") or ""
        if current == "SeizeDeliveryJobs" and rec.get("component") in (
                "SeizeDeliveryJobs", "AutoDeliveryResolveDestinationAction"):
            delivery_activity += 1

    if launch is None and not runs:
        rep.note("note.no_records")
        return rep
    missing = match_renamed(runs, fails, expected)
    if "LaunchGamePC" in expected:  # not when the game is opened by a pre-action
        rep.add("LaunchGamePC", {True: R.OK, False: R.FAIL, None: R.SKIPPED}[launch])
    for key in expected:
        if key == "LaunchGamePC":
            continue
        n_runs, n_fails = runs.get(key, 0), fails.get(key, 0)
        if key == "SeizeDeliveryJobs" and n_runs:
            detail = f"{deliveries}/{DELIVERY_TARGET}"
            if n_fails:
                rep.add(key, R.FAIL, detail)
            elif deliveries >= DELIVERY_TARGET:
                rep.add(key, R.OK, detail)
            elif deliveries == 0 and delivery_activity == 0:
                rep.add(key, R.NOTHING)
            else:
                rep.add(key, R.PARTIAL, detail)
            continue
        if n_runs == 0:
            rep.add(key, R.SKIPPED)
        elif n_fails:
            # the task is in MaaEnd's list more than once: how many of those failed
            rep.add(key, R.FAIL, f"{n_fails}/{n_runs} runs" if n_runs > 1 else "")
        else:
            rep.add(key, R.OK)
    unknown = [key for key in runs if key not in expected]
    for key in unknown:
        rep.add(key, R.FAIL if fails.get(key) else R.OK, new=True)
    if unknown and missing and not interrupted:
        # a task that "didn't run" next to a new one is most likely the same task renamed
        rep.note("note.maybe_renamed", new=", ".join(unknown))
    if stuck is not None and any(t.key in DELIVERY_TASKS and t.status == R.FAIL for t in rep.tasks):
        who = recipients.get(stuck) or stuck or "?"
        rep.note(ZIPLINE_NOTE, dest=stuck, who_zh=who, who_en=who)
    if interrupted and current:
        # the task that was running when the user stopped didn't get to finish
        for task in rep.tasks:
            if task.key == current and task.status != R.FAIL:
                task.status, task.detail = R.SKIPPED, ""
    return rep


def name_recipient(rep, folder):
    """Give the zipline note the recipient's name in each language, from MaaEnd's own list
    (the log has it only as the game shows it, and not at all when the hand-in task gave up)."""
    for key, params in rep.notes:
        if key == ZIPLINE_NOTE:
            for lang, name in maaend_tasks.recipient_names(folder, params.get("dest")).items():
                params[f"who_{lang}"] = name


def kept_shots(first, merged, new_shots, limit=3):
    """The redo's failure pictures, plus the first run's for a task that is still unfinished
    and has no newer picture."""
    bad = {t.key for t in merged.tasks if t.status in maaend_tasks.REDO_STATUSES}
    newer = {key for key, _ in new_shots}
    older = [(key, path) for key, path in first.failure_shots if key in bad and key not in newer]
    return (list(new_shots) + older)[:limit]


# MaaEnd's daily rewards check the day's activity after claiming, with nodes only MaaFramework's
# own log (maafw.log, next to go-service.log) names: "reco hit [result.name=<node>]".
# DailyTaskActivityLimitReached: 今日活跃度已达上限. DailyTaskActivityFullCheck (an inverse OCR, on
# with the daily tasks' option): hit when that line is missing, so the day isn't full.
ACTIVITY_NODES = {b"DailyTaskActivityLimitReached": "activity full",
                  b"DailyTaskActivityFullCheck": "activity not full"}
ACTIVITY_HIT = b"reco hit [result.name=DailyTaskActivity"
DAILY_REWARDS = "DailyRewardStart"


def activity_from_maafw(path, since):
    """The day's activity as MaaEnd last found it in this run ("activity full" / "activity not
    full"), or "" when it didn't check. maafw.log is large, so it is read line by line."""
    found = ""
    try:
        with open(path, "rb") as f:
            for raw in f:
                if ACTIVITY_HIT not in raw:
                    continue
                try:
                    when = datetime.datetime.strptime(raw[1:20].decode("ascii"), "%Y-%m-%d %H:%M:%S")
                except ValueError:
                    continue
                if when.timestamp() < since:
                    continue   # an earlier run's line
                rest = raw.split(b"result.name=", 1)[1]
                node = rest.split(b"]", 1)[0]
                found = ACTIVITY_NODES.get(node, found)
    except OSError:
        return ""
    return found


def note_activity(rep, activity):
    """Put the day's activity on the daily rewards row: a warning when it isn't full."""
    for task in rep.tasks:
        if task.key == DAILY_REWARDS and activity and task.status in (R.OK, R.ALREADY):
            task.detail = activity
            if activity == "activity not full":
                task.status = R.WARN


def archive_log(log_dir, keep_days=14):
    """MaaEnd overwrites go-service.log on every launch, so keep a dated copy."""
    try:
        archive = app_dir() / "logs"
        archive.mkdir(exist_ok=True)
        src = os.path.join(log_dir, "go-service.log")
        if os.path.exists(src):
            stamp = datetime.datetime.now().strftime("%Y-%m-%d_%H%M")
            shutil.copy2(src, archive / f"go-service_{stamp}.log")
        cutoff = time.time() - keep_days * 86400
        for f in glob.glob(str(archive / "go-service_*.log")):
            if os.path.getmtime(f) < cutoff:
                os.remove(f)
    except OSError as e:
        print(f"log archive failed: {e}")


class Endfield(Game):
    id = "endfield"
    required = ("maaend_path", "log_dir")
    redo_from = None  # the first run's report, when this run only redoes what it left unfinished

    @staticmethod
    def redo_unfinished(rep):
        """The tasks a second, partial run would do (runner: the game's second try). Not the
        delivery tasks while a delivery MaaEnd can't make is in the way: they would only fail
        the same way again (23 Dec 2026: eight minutes of redo for nothing, day after day)."""
        left = maaend_tasks.unfinished(rep)
        if any(key == ZIPLINE_NOTE for key, _ in rep.notes):
            left = [key for key in left if key not in DELIVERY_TASKS]
        return left

    def game_exes(self):
        return ("Endfield.exe",)

    def launcher_running(self):
        return bool(gryphlink_processes())

    def launcher_key(self):
        return "endfield:gryphlink"

    def launcher_group(self):
        return "gryphlink"

    def launcher_screen(self):
        from ..updater import WindowsScreen
        return WindowsScreen(processes=gryphlink_processes, game_exes=self.game_exes())

    def steam_app(self):
        # found by the folder of the game's exe. Steam updates the game in its library also
        # when MaaEnd starts it without Steam
        path = self.cfg.get("game_path") or ""
        in_library = "/steamapps/common/" in path.replace("\\", "/").lower()
        return (None, path) if in_library or self.cfg.get("via_steam") else None

    def run(self, timeout=5400):
        timeout = self.time_for(timeout)   # less when the scheduled run must be over sooner
        path = self.cfg["maaend_path"]
        folder = os.path.dirname(path)
        log = os.path.join(self.cfg["log_dir"], "go-service.log")
        stop = failures = None
        first, args, active = self.redo_from, [path], None
        if first is not None:
            active = (toolcheck.maaend_config(self.cfg) or {}).get("lastActiveInstanceId")
            # only what the first run left unfinished, from a copy of the player's config that
            # MaaEnd runs by name and closes after (its command line: --autostart -i ... -q)
            entries = self.redo_unfinished(first)
            try:
                name = maaend_tasks.write_redo(self.cfg, entries, ALIASES)
            except (OSError, ValueError) as e:
                print(f"[{ts()}] could not write MaaEnd's redo config: {type(e).__name__}: {e}")
                name = None
            if not name:
                rep = maaend_tasks.merge_redo(first, self.new_report(), entries)
                self.failure_shots = list(first.failure_shots)
                return rep
            print(f"[{ts()}] redoing in MaaEnd: {', '.join(entries)}")
            args += ["--autostart", "-i", name, "--quit-after-run"]
        launched = time.time()
        try:
            if self.cfg.get("via_steam"):
                # MaaEnd starts the game through Steam; a Steam without admin rights would make
                # the game ask for them, a prompt nobody is there to answer
                start_steam_elevated()
            # only what this run writes: an old log left behind mustn't trigger pictures
            log_start = os.path.getsize(log) if os.path.exists(log) else 0
            print(f"[{ts()}] starting {path}")
            launched = time.time()
            subprocess.Popen(args, cwd=os.path.dirname(path))
            pause(15)
            start = time.time()
            watch = self.watch(log)
            redo_name = maaend_tasks.REDO_NAME if first is not None else None

            def so_far():
                planned, names = maaend_tasks.plan(self.cfg, ALIASES, redo_name)
                return parse_endfield_log(read_since(log, 0), self.new_report(), expected=planned, labels=names)
            self.live = so_far
            failures = FailureWatch(log, self.snap, remove_file, log_start) if self.shot_dir else None
            # MaaEnd installs an update it downloaded last time as it opens, then starts again
            # and runs the tasks on the new version. Its tasks write go-service.log, so a
            # MaaEnd gone before that is given time to come back.
            alive = ToolAlive(lambda: process_running("MaaEnd.exe") or bool(updaters_in(folder)),
                              settled=lambda: written_since(log, launched), name="MaaEnd")
            rounds = 0
            while not alive.gone() and time.time() - start < timeout:
                # every 2 s for the failure pictures; the rest every 10 s as before
                pause(2)
                rounds += 1
                if failures:
                    failures.poll()
                if rounds % 5:
                    continue
                if self.stuck(watch):
                    break
                # MaaEnd stays open after its launch step fails; don't wait out the whole timeout
                if "failed to run launcher pipeline" in read_since(log, 0):
                    print(f"[{ts()}] MaaEnd could not start the game; stopping it")
                    break
        except StopRequested as e:
            stop = e
        finally:
            if failures:
                self.failure_shots = failures.close()
            wait_for_updaters(folder)
            self.capture(["MaaEnd.exe", "Endfield.exe"])
            kill(["MaaEnd.exe", "Endfield.exe"])
            kill_processes(gryphlink_processes())
            time.sleep(5)
            archive_log(self.cfg["log_dir"])
            if first is not None:
                maaend_tasks.restore_active(self.cfg, active)
        expected, labels = maaend_tasks.plan(self.cfg, ALIASES,
                                             maaend_tasks.REDO_NAME if first is not None else None)
        rep = parse_endfield_log(read_since(log, 0), self.new_report(), interrupted=bool(stop),
                                 expected=expected, labels=labels)
        name_recipient(rep, folder)
        if first is not None:
            rep = maaend_tasks.merge_redo(first, rep, entries)
            self.failure_shots = kept_shots(first, rep, self.failure_shots)
        note_activity(rep, activity_from_maafw(os.path.join(self.cfg["log_dir"], "maafw.log"), launched))
        if stop:
            stop.report = rep  # show what was finished before the stop
            raise stop
        return rep
