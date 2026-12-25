"""Runs the enabled games in order, collects their reports and sends them.
Used by both the command line (python -m gachashift) and the App."""

import datetime
import json
import os
import time

import psutil

from . import report as R
from . import toolcheck, toolupdate
from .config import app_dir, load_config
from .games import ordered
from .i18n import game_name, t
from .report import short_name as plain
from .winutil import RUN_LIMIT_HOURS
from .system import (KeepAwake, QuietMode, StopRequested, clear_stop, display_off, shutdown, ts,
                     wait_for_reset, wait_for_unlock)

SCREENSHOT_DAYS = 14  # failure screenshots are kept this long under logs/screens

# A game whose first attempt took longer than this isn't retried: it most likely hung until
# its timeout, and a second hang would hold up the morning for as long again
RETRY_MAX_MINUTES = 40

# The scheduled task is ended by Windows after RUN_LIMIT_HOURS, and a run ended that way
# sends no report and saves nothing (14 Dec 2026: the second attempt at Blue Archive began
# at 08:59 of a run started at 04:00, and at 10:00 the run was gone). So the report is kept
# clear of it: nothing is begun that wouldn't be done this long before the limit.
LIMIT_MARGIN_MINUTES = 10
BEGIN_MINUTES = 5        # a game isn't begun with less than this left: it would only be opened and closed
CUT_SLACK = 60           # seconds: a game that ended this close to the limit was ended for it
REDO_MINUTES = 15        # what a redo of a game's unfinished tasks is taken to need
SHORTEST_RETRY_MINUTES = 10
AFTER_UPDATE_MINUTES = 20   # kept for playing a game once its client update is done
# Waiting for someone at the PC ends in time for this long a run (17 Dec 2026: the wait went
# on until 07:00, which left three hours of six)
RUN_NEEDS_HOURS = 4


def run_deadline(now=None):
    """When the scheduled run must be over (seconds since the epoch): the limit of its task,
    counted from when this program was started, less the margin."""
    from .winutil import RUN_LIMIT_HOURS
    try:
        began = psutil.Process().create_time()
    except psutil.Error:
        began = now if now is not None else time.time()
    return began + RUN_LIMIT_HOURS * 3600 - LIMIT_MARGIN_MINUTES * 60


def fits(deadline, seconds, now=None):
    """True when something that takes this long would be done by the deadline (None: no limit)."""
    return deadline is None or (now if now is not None else time.time()) + seconds <= deadline


def running_file():
    """Present while a run is in progress, so the App can show a Stop button."""
    return app_dir() / "running.json"


def last_results_file():
    """Each game's most recent result, for the App's Home page."""
    return app_dir() / "last_run.json"


RUN_KEY = "_run"   # in the last results: the run as a whole, beside each game's entry


def load_last_results():
    try:
        return json.loads(last_results_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_last_results(reports):
    """Remember how each game that ran just now went; games that didn't run keep their
    earlier result."""
    results = load_last_results()
    now = datetime.datetime.now().isoformat(timespec="minutes")
    games = [rep for rep in reports if rep.game != "system"]
    for rep in games:
        progress = R.progress_row(rep)
        results[rep.game] = {"time": now, "outcome": R.outcome(rep),
                             "failed": sum(task.status == R.FAIL for task in rep.tasks),
                             # for Home's tile: how many tasks went fine, the day's progress, how long
                             "done": sum(task.status in R.CLEAN for task in rep.tasks),
                             "tasks": len(rep.tasks), "seconds": round(rep.seconds),
                             "progress": [progress.key, progress.status, progress.detail] if progress else None}
    if games:
        # the run as a whole, for Home's summary
        results[RUN_KEY] = {"time": now, "games": [rep.game for rep in games],
                            "ok": sum(R.outcome(rep) == "ok" for rep in games),
                            "seconds": round(sum(rep.seconds for rep in games))}
    try:
        last_results_file().write_text(json.dumps(results, indent=2), encoding="utf-8")
    except OSError as e:
        print(f"Could not save the results for Home: {e}")


def game_runs_file():
    """Each game's last few runs with every task, for the report on the game's own page."""
    return app_dir() / "game_runs.json"


GAME_RUNS_KEPT = 14   # runs per game: two weeks of mornings, a week of dots and some to spare


def load_game_runs():
    try:
        runs = json.loads(game_runs_file().read_text(encoding="utf-8"))
        return runs if isinstance(runs, dict) else {}
    except (OSError, ValueError):
        return {}


def game_run_entry(rep, now):
    """One game's run as the Games page shows it later: in both languages, as the tool's own
    task names (and the actions) can't be worked out again without its report."""
    def jsonable(params):
        return {k: v if isinstance(v, (str, int, float, bool)) or v is None else str(v)
                for k, v in params.items()}
    langs = ("zh", "en")
    return {"time": now, "outcome": R.outcome(rep), "seconds": round(rep.seconds),
            "minutes": R.minutes_of(rep),
            "tasks": [{"status": task.status,
                       "name": {lang: rep.label(task.key, lang) for lang in langs},
                       "detail": {lang: R.detail_text(task.detail, lang) for lang in langs} if task.detail else None}
                      for task in rep.tasks],
            "notes": [[key, jsonable(params)] for key, params in rep.notes],
            "todo": {lang: todo_of(rep, lang) for lang in langs}}


def todo_of(rep, lang):
    """The report's actions, less the plain "<task> failed": the page lists those tasks already."""
    game = R.short_name(rep.game, lang)
    plain = {t(lang, "action.task_failed", game=game, task=rep.label(task.key, lang)) for task in rep.tasks}
    return [line for line in R.actions(rep, lang) if line not in plain]


def save_game_runs(reports, now=None):
    """Add this run to each game's list; the oldest go once there are more than GAME_RUNS_KEPT."""
    games = [rep for rep in reports if rep.game != "system"]
    if not games:
        return
    runs = load_game_runs()
    now = now or datetime.datetime.now().isoformat(timespec="minutes")
    for rep in games:
        try:
            entry = game_run_entry(rep, now)
        except Exception as e:   # the page's report is a nicety: never lose the run over it
            print(f"Could not keep {rep.game}'s run for its page: {e}")
            continue
        runs[rep.game] = ((runs.get(rep.game) or []) + [entry])[-GAME_RUNS_KEPT:]
    try:
        game_runs_file().write_text(json.dumps(runs, ensure_ascii=True, indent=1), encoding="utf-8")
    except OSError as e:
        print(f"Could not save the runs for the Games page: {e}")


def seen_tasks_file():
    """Every task each game's report has listed so far, to tell a new one."""
    return app_dir() / "seen_tasks.json"


NOT_STARTED_NOTES = ("note.not_started", "note.baas_not_started")


def mark_new_tasks(reports, path=None):
    """A task is marked "(new task)" on the first day it shows up in its game's report, and
    only then: in every game, whatever the game module thought. A game seen for the first
    time is only remembered, or everything in it would be new. Never raises."""
    path = path or seen_tasks_file()
    try:
        seen = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(seen, dict):
            seen = {}
    except (OSError, ValueError):
        seen = {}
    for rep in reports:
        if rep.game == "system":
            continue
        if any(key in NOT_STARTED_NOTES for key, _ in rep.notes):
            # the game never started: its one line (ZZZ's 一条龙, BAAS) stands in for the
            # whole run and is not a task of its own (6 Dec: "One-dragon run (new task)")
            for task in rep.tasks:
                task.new = False
            continue
        # a game with no task list yet (stopped, or nothing in its log) is first seen on the
        # first run that has one (2 Dec: a ZZZ run stopped early made the next one all new)
        known = set(seen.get(rep.game) or [])
        first_time = not known
        for task in rep.tasks:
            task.new = not first_time and task.key not in known
        if rep.tasks:
            seen[rep.game] = sorted(known | {task.key for task in rep.tasks})
    try:
        path.write_text(json.dumps(seen, indent=2, ensure_ascii=False), encoding="utf-8")
    except OSError as e:
        print(f"Could not remember the tasks seen: {e}")


def run_alive(info):
    """True while the run a running.json names is going on. The file of a run that was cut
    off stays behind, and after a restart of the PC another program often has its process
    number: by the number alone that run looked alive, the App kept showing Stop and /run
    answered "already going" until the next morning."""
    from .remote import pid_alive
    return isinstance(info, dict) and pid_alive(info)


def unfinished_run():
    """When the last run was cut off (power loss, crash, the process killed), its running.json
    is still there and its process is gone. Returns when it started ("11-20 07:00"), or None."""
    path = running_file()
    try:
        info = json.loads(path.read_text())
        # the file is rewritten as each game starts (for /status), so its own time is the
        # last game's; "since" is when the run began
        started = (datetime.datetime.fromisoformat(info["since"]) if info.get("since")
                   else datetime.datetime.fromtimestamp(path.stat().st_mtime))
    except (OSError, ValueError, TypeError):
        return None
    if run_alive(info):
        return None  # still running (the App checks this before starting another run)
    return started.strftime("%m-%d %H:%M")


def due_today(game_cfg):
    return game_cfg.get("enabled") and datetime.datetime.today().weekday() in game_cfg.get("days", [])


def screenshot_folder():
    return app_dir() / "logs" / "screens"


LIVE_TASKS = None   # live.LiveTasks while a run is going on


def run_game(game_cls, game_cfg, lang, wait_reset=True, shots=None, updates=None, redo=None,
             deadline=None):
    """Run one game, turning any unexpected error into a report instead of a crash.
    shots: folder for the screenshot taken before cleanup, or None for no screenshot.
    redo: the game's first report, for a second run that only does what it left unfinished.
    updates: the run's updater.Updates when updates are handled; an update the game's
    launcher started is attached to the report as rep.update.
    deadline: when the run must be over (run_deadline), or None."""
    game = game_cls(game_cfg)
    game.deadline = deadline
    game.shot_dir = shots
    game.updater = updates
    if redo is not None:
        game.redo_from = redo
    rep = R.GameReport(game.id)
    missing = game.missing_settings()
    if missing:
        rep.note("note.error", error="missing settings: " + ", ".join(missing))
        return rep
    try:
        if wait_reset and game.reset and game_cfg.get("wait_for_reset", True):
            offset, hour = game.reset
            wait_for_reset(offset, hour, on_wait=lambda m: print(
                f"[{ts()}] " + t(lang, "log.wait_reset", game=game_name(game.id, lang), minutes=m)))
        # the tool's version before and after: tools update themselves as they start
        before = toolupdate.read_version(game.id, game_cfg)
        started = time.time()
        if LIVE_TASKS is not None:
            LIVE_TASKS.watch(game)   # the App's Run page lists its tasks as the tool gets through them
        try:
            rep = game.run()
        finally:
            if LIVE_TASKS is not None:
                LIVE_TASKS.ended(rep)
            rep.seconds = time.time() - started
            rep.screenshot = game.shot or ""
            rep.failure_shots = list(game.failure_shots)
        note_tool_update(rep, game.id, before, game_cfg)
        cut_for_limit(rep, game)
        if game.stalled:
            rep.note("note.stalled", minutes=game.stalled)
        rep.update = game.update
        return explain(rep, game_cfg, game)
    except StopRequested:
        raise  # not an error: the whole run stops
    except Exception as e:
        print(f"[{ts()}] {game.id} failed: {e}")
        rep.note("note.error", error=f"{type(e).__name__}: {e}")
        rep.screenshot = game.shot or ""
        rep.failure_shots = list(game.failure_shots)
        return explain(rep, game_cfg, game)


def cut_for_limit(rep, game, now=None):
    """Say so when the game was ended because the scheduled run had to be over, not because
    its own longest time had passed: "timed out after 37 min" read as a game that hung."""
    cut_at = getattr(game, "cut_at", None)
    now = now if now is not None else time.time()
    if cut_at is None or now < cut_at - CUT_SLACK or R.outcome(rep) == "ok":
        return False
    rep.notes = [(key, params) for key, params in rep.notes if key != "note.timeout"]
    rep.note("note.cut_for_limit", hours=RUN_LIMIT_HOURS)
    print(f"[{ts()}] {game.id}: ended before its own longest time, the scheduled run's time is nearly up")
    return True


def note_tool_update(rep, gid, before, game_cfg):
    """Add "the tool updated itself today" when its version changed during the game."""
    note = toolupdate.update_note(gid, before, toolupdate.read_version(gid, game_cfg))
    if note:
        key, params = note
        print(f"[{ts()}] {gid}: its tool updated itself ({params.get('old', '?')} -> {params.get('new', '?')})")
        rep.note(key, **params)


def explain(rep, game_cfg, game=None):
    """When a game didn't go well, add what would explain it: a launcher left open without
    its game (usually a client update), and the tool's settings that differ from ours."""
    if R.outcome(rep) != "ok":
        # a game that started or was played had no update waiting: a tool that closes the
        # game itself leaves the launcher open behind it (4 Dec: ok-ww, Kuro's launcher)
        ran = game is not None and (game.game_started or game.game_ran)
        if game is not None and game.launcher_left and not ran and not getattr(rep, "update", None):
            rep.note("note.maybe_update")
        noted = {key for key, _ in rep.notes}
        for key in toolcheck.check_game(rep.game, game_cfg):
            if key not in noted:
                rep.note(key)
    return rep


def remove_file(path):
    if path:
        try:
            os.remove(path)
        except OSError:
            pass


# Notes that say the run itself ended badly: the screen at the end shows why
END_SHOT_NOTES = ("note.error", "note.stalled", "note.timeout", "note.cut_for_limit", "note.not_started", "note.no_records",
                  "note.no_done_marker", "note.maybe_update", "note.update_failed",
                  "note.baas_not_started", "note.baas_stopped_after_work", "note.baas_stuck_at",
                  "note.baas_stopped_at", "note.baas_closed_with_dailies", "note.baas_stuck_twice",
                  "note.locked")


def end_shot_wanted(rep):
    """The picture taken at the end is worth sending when the game ended badly: nothing got
    done, the run went wrong (a timeout, a crash, a client update), or the last task failed.
    A task that failed earlier, with later ones done, says nothing about the end: the screen
    has long moved on (tools that report failures as they happen get their own pictures)."""
    if R.outcome(rep) == "fail":
        return True
    if any(key in END_SHOT_NOTES for key, _ in rep.notes):
        return True
    ran = [task for task in rep.tasks if task.status not in (R.SKIPPED, R.NOTHING)]
    return bool(ran) and ran[-1].status == R.FAIL


def discard_pictures(rep):
    remove_file(rep.screenshot)
    rep.screenshot = ""
    for _, path in rep.failure_shots:
        remove_file(path)
    rep.failure_shots = []


def screenshots_to_send(reports, stopped, lang):
    """(caption, path) for each picture worth sending: one per failed task where the tool says
    so while it runs, then the screen at the end when the game ended badly. The rest, and every
    picture of a run the user stopped, are deleted."""
    photos = []
    for rep in reports:
        game = R.short_name(rep.game, lang)
        if stopped or R.outcome(rep) == "ok":
            discard_pictures(rep)
            continue
        for key, path in rep.failure_shots:
            photos.append((t(lang, "photo.task_failed", game=game, task=rep.label(key, lang)), path))
        if rep.screenshot and end_shot_wanted(rep):
            photos.append((t(lang, "photo.caption", game=game), rep.screenshot))
        elif rep.screenshot:
            remove_file(rep.screenshot)
            rep.screenshot = ""
    return photos


def prune_screenshots(keep_days=SCREENSHOT_DAYS):
    folder = screenshot_folder()
    cutoff = time.time() - keep_days * 86400
    for old in folder.glob("*.jpg") if folder.exists() else []:
        if old.stat().st_mtime < cutoff:
            remove_file(old)


# The tool stopped partway through its own list: a second run picks up what is left (BAAS
# skips what it already did). 27 Nov: BAAS got stuck after 4 min, and the second run did 11
# more minutes of dailies.
# BAAS stopped partway: a second run does only what is left, since BAAS skips finished dailies
RETRY_NOTES = ("note.baas_stopped_after_work", "note.baas_stuck_at", "note.baas_stopped_at")
# what the run log says before each kind of second attempt
RETRY_LOGS = {"note.retried": "log.retry", "note.retried_rest": "log.retry_rest",
              "note.retried_after_update": "log.retry_update", "note.redid": "log.redo"}


def stuck_partway(rep):
    return any(key in RETRY_NOTES for key, _ in rep.notes)


def tool_updated(rep):
    return any(key in toolupdate.UPDATE_NOTES for key, _ in rep.notes)


def failed_after_update(rep):
    """The tool updated itself during the game and something failed: the update (a restart,
    a new first-run screen) may be what got in the way, so the game gets a second try on the
    new version, even when other tasks worked."""
    return tool_updated(rep) and (R.nothing_done(rep) or any(task.status == R.FAIL for task in rep.tasks))


def retry_reason(rep):
    """The note a second attempt gets, or None when the game isn't tried again."""
    if needs_retry(rep) and rep.seconds < RETRY_MAX_MINUTES * 60:
        return "note.retried_rest" if stuck_partway(rep) else "note.retried"
    if failed_after_update(rep):
        return "note.retried_after_update"
    return None


def second_try(game_cls, game_cfg, rep):
    """How a game gets a second go after the others, or None: "note.redid" to run only the
    tasks it left unfinished (Endfield, whose tasks shouldn't be done twice), else the
    retry_reason when the game's retry switch is on."""
    redo = getattr(game_cls, "redo_unfinished", None)
    if redo and game_cfg.get("redo_failed", True) and redo(rep):
        return "note.redid"
    if game_cfg.get("retry", True):
        return retry_reason(rep)
    return None


def needs_retry(rep):
    """True when nothing in the game got done: the game didn't start, the tool left no records,
    or its only task failed. Those are usually one-off (a client update, a slow first launch)
    and pass on a second try. A run where some tasks worked and some failed isn't repeated:
    the failures there are usually the same every time."""
    if stuck_partway(rep):
        return True
    if not R.nothing_done(rep):
        return False
    if any(key in ("note.client_outdated", "note.terms") for key, _ in rep.notes):
        return False   # it needs an update first, or the player's own answer
    # a setting that was never filled in won't fix itself on a second try
    return not any("missing settings" in str(params.get("error", "")) for _, params in rep.notes)


def games_to_run(cfg, only, lang, log):
    """The game classes this run will play, in order, logging why the others are skipped."""
    todo = []
    for game_cls in ordered(cfg):
        gid = game_cls.id
        game_cfg = cfg["games"].get(gid, {})
        if only:
            if gid == only:
                todo.append(game_cls)
        elif not game_cfg.get("enabled"):
            log(t(lang, "log.skip_off", game=game_name(gid, lang)))
        elif not due_today(game_cfg):
            log(t(lang, "log.skip_day", game=game_name(gid, lang)))
        else:
            todo.append(game_cls)
    return todo


def make_updates(opts, log):
    if not opts.get("update_games"):
        return None
    from .updater import Updates
    return Updates(log=lambda text: log(f"[{ts()}] {text}"))


class NoLive:
    """Stands in for live.LiveMessage when there is no progress message."""

    def __getattr__(self, name):
        return lambda *args, **kwargs: None


def own_exes(cfg):
    """The games and launchers of the enabled games: what a run opens."""
    from .games import ordered
    names = set()
    for game_cls in ordered(cfg):
        game_cfg = cfg["games"].get(game_cls.id, {})
        if game_cfg.get("enabled"):
            try:
                game = game_cls(game_cfg)
                names.update(n for n in (*game.game_exes(), *game.launcher_exes()) if n)
            except Exception:
                pass
    return names


def close_left_over(cfg, log, idle=None, running=None, close=None):
    """After a run Windows ended, the games and launchers it had open are still there (16 Dec
    2026: Blue Archive's launcher, stretched past the screen, which then counted as someone
    playing full screen for two mornings). Closed before the next run, unless someone has
    used the keyboard or mouse in the last half hour. Returns the names closed."""
    from .busy import LEFT_OVER_MINUTES
    from .system import kill_and_wait, process_running, seconds_since_input
    idle, running = idle or seconds_since_input, running or process_running
    close = close or kill_and_wait
    try:
        if idle() < LEFT_OVER_MINUTES * 60:
            return []
        found = sorted(n for n in own_exes(cfg) if running(n))
        if found:
            log(f"[{ts()}] left open by the run that never finished, closing: {', '.join(found)}")
            close(found)
        return found
    except Exception as e:   # never in the way of the run
        log(f"[{ts()}] could not close what the last run left open: {type(e).__name__}: {e}")
        return []


def launcher_names(cfg):
    """Every launcher the enabled games may open."""
    from .games import ordered
    names = set()
    for game_cls in ordered(cfg):
        game_cfg = cfg["games"].get(game_cls.id, {})
        if game_cfg.get("enabled"):
            try:
                names.update(n for n in game_cls(game_cfg).launcher_exes() if n)
            except Exception:
                pass
    return names


HYP_NOTES = {"closed": "note.hyp_closed", "busy": "note.hyp_busy", "open": "note.hyp_not_closed"}


def close_idle_hoyoplay(cfg, log):
    """Before a full run: a HoYoPlay left open and doing nothing is closed (see
    hoyoplay.close_if_idle). Never in a run of one game: the player may be using it.
    Returns the note for the top of the report, or None when it wasn't open."""
    from . import hoyoplay
    folders = [os.path.dirname(path) for path in
               ((cfg.get("games", {}).get(gid) or {}).get("game_path") for gid in hoyoplay.BIZ) if path]
    try:
        result = hoyoplay.close_if_idle(folders, log=lambda text: log(f"[{ts()}] {text}"))
    except Exception as e:   # never a reason for the run not to start
        log(f"[{ts()}] could not check the HoYoPlay left open: {type(e).__name__}: {e}")
        return None
    key = HYP_NOTES.get(result)
    if not key:
        return None
    rep = R.GameReport("system")
    rep.note(key)
    return rep


def run_games(cfg, only, lang, opts, log, *args, **kwargs):
    """The games, with the launchers the player already had open left alone throughout (see
    system.note_already_open)."""
    from .system import forget_already_open, note_already_open
    already = note_already_open(launcher_names(cfg))
    if already:
        log(f"[{ts()}] already open before the run, so left alone: {', '.join(already)}")
    try:
        return _run_games(cfg, only, lang, opts, log, *args, **kwargs)
    finally:
        forget_already_open()


def _run_games(cfg, only, lang, opts, log, dim=False, shots=None, status=None, updates=None, live=None,
               deadline=None):
    """Run every game that is enabled and due today (or just `only`) and return their reports.
    In a full run, a game where nothing got done is tried once more after all the others.
    With updates handled ("Update games first"), a game whose client is updating is played
    after the others, once its update is done.
    status: called with a short line about what is running now (the tray icon).
    live: the progress message on the phone (live.LiveMessage), told as each game starts and ends.
    deadline: when the run must be over (run_deadline, the scheduled run), or None."""
    from .remote import skipped_games
    status = status or (lambda text: None)
    live = live or NoLive()
    reports, retry, later = [], [], []
    updates = updates if updates is not None else make_updates(opts, log)
    with QuietMode(mute=opts.get("mute", True), dim=dim,
                   dim_level=opts.get("dim_level", 30) / 100) as quiet:
        quiet.screen_on()   # only now, with the screens already dimmed
        todo = games_to_run(cfg, only, lang, log)
        live.plan([g.id for g in todo])
        try:
            if updates:
                status(t(lang, "tray.checking_updates"))
                updates.before_run([g(cfg["games"].get(g.id, {})) for g in todo])
            for number, game_cls in enumerate(todo, 1):
                gid = game_cls.id
                game_cfg = cfg["games"].get(gid, {})
                if not fits(deadline, BEGIN_MINUTES * 60):
                    # Windows is about to end the run: say so while a report can still go out
                    # with the games still waiting for an update: the place kept for one is
                    # empty, and read as "nothing got done" in a game that was never begun
                    waiting = [g for index, g, _, _ in later if getattr(reports[index], "waiting", False)]
                    left = ", ".join(game_name(g.id, lang) for g in waiting + todo[number - 1:])
                    log(f"[{ts()}] " + t(lang, "log.out_of_time", games=left))
                    reports = played(reports)
                    rep = R.GameReport("system")
                    rep.note("note.out_of_time", games=left, hours=RUN_LIMIT_HOURS)
                    reports.append(rep)
                    retry, later = [], []
                    break
                if not only and gid in skipped_games():
                    # /skip <game> from the phone (its servers down for maintenance, say);
                    # read again before each game, so it works for a run already going
                    log(f"[{ts()}] " + t(lang, "log.skipped_game", game=game_name(gid, lang)))
                    rep = R.GameReport("system")
                    rep.note("note.skipped_game", game=game_name(gid, lang))
                    reports.append(rep)
                    continue
                if updates:
                    # an update out since the check before the run (Steam's and HoYoPlay's:
                    # another launcher's shows itself when the game is started)
                    if not updates.steam_check(game_cls(game_cfg)):
                        updates.hoyoplay_check(game_cls(game_cfg))
                if updates and updates.blocking(game_cls(game_cfg)):
                    log(f"[{ts()}] " + t(lang, "log.after_update", game=game_name(gid, lang)))
                    placeholder = R.GameReport(gid)  # filled in once it has run
                    placeholder.waiting = True
                    reports.append(placeholder)
                    later.append((len(reports) - 1, game_cls, game_cfg, 0))
                    live.updating(gid)
                    continue
                status(t(lang, "tray.running", game=plain(gid, lang), n=number, total=len(todo)))
                live.running(gid)
                # a single-game test run shouldn't sit waiting for a reset
                try:
                    reports.append(run_game(game_cls, game_cfg, lang, wait_reset=not only,
                                            shots=shots, updates=updates, deadline=deadline))
                except StopRequested as stop:
                    # the game closed its own tool and game on the way out and, where it could,
                    # attached what it finished before the stop; keep that and earlier reports
                    if getattr(stop, "report", None):
                        reports.append(stop.report)
                    reports.append(stopped_report())
                    return played(reports), True
                failed = updates.failed.pop(gid, None) if updates else None
                if failed:
                    reports[-1].notes.insert(0, ("note.update_failed", {"reason": failed}))
                launcher_notes(reports[-1], updates, gid)
                if not getattr(reports[-1], "update", None) and updates and not_started(reports[-1]):
                    # the game didn't start: Steam may have an update it wanted first
                    reports[-1].update = updates.steam_check(game_cls(game_cfg))
                if getattr(reports[-1], "update", None):
                    later.append((len(reports) - 1, game_cls, game_cfg, 1))
                    live.updating(gid)
                else:
                    live.done(reports[-1])
                    # a test run of one game has someone watching it; they can just run it again
                    if not only and second_try(game_cls, game_cfg, reports[-1]):
                        retry.append((len(reports) - 1, game_cls, game_cfg))

            while later:
                index, game_cls, game_cfg, attempts = later.pop(0)
                rep = after_update(game_cls, game_cfg, lang, updates, shots, status, log,
                                   deadline=deadline)
                if getattr(rep, "update", None) and attempts < 2:
                    # the launcher had another update once Steam's was done: wait for that too
                    later.append((index, game_cls, game_cfg, attempts + 1))
                discard_pictures(reports[index])
                reports[index] = rep
                if not getattr(rep, "update", None):
                    live.done(rep)
        except StopRequested as stop:
            if getattr(stop, "report", None):
                reports.append(stop.report)
            reports.append(stopped_report())
            return played(reports), True
        finally:
            if updates:
                updates.finish_all()

        for index, game_cls, game_cfg in retry:
            # "nothing got done", "got stuck partway" or "failed as its tool updated itself":
            # the report says which
            why = second_try(game_cls, game_cfg, reports[index]) or "note.retried"
            redo = why == "note.redid"
            needed = REDO_MINUTES * 60 if redo else max(reports[index].seconds, SHORTEST_RETRY_MINUTES * 60)
            if not fits(deadline, needed):
                log(f"[{ts()}] " + t(lang, "log.no_time_to_retry", game=game_name(game_cls.id, lang)))
                if not any(key == "note.cut_for_limit" for key, _ in reports[index].notes):
                    reports[index].note("note.no_time_to_retry", hours=RUN_LIMIT_HOURS)   # it says so already
                continue
            first_updates = [(k, p) for k, p in reports[index].notes if k in toolupdate.UPDATE_NOTES]
            log(f"[{ts()}] " + t(lang, RETRY_LOGS[why], game=game_name(game_cls.id, lang)))
            status(t(lang, "tray.retrying", game=plain(game_cls.id, lang)))
            live.running(game_cls.id, again=True)
            try:
                rep = run_game(game_cls, game_cfg, lang, wait_reset=False, shots=shots,
                               redo=reports[index] if redo else None, deadline=deadline)
            except StopRequested as stop:
                if getattr(stop, "report", None):
                    if not redo:  # a redo's report already says what was redone
                        stop.report.note(why)
                    reports[index] = stop.report
                reports.append(stopped_report())
                return reports, True
            if redo:
                # the first run's results are kept for what went well, and so is its time;
                # its pictures only where the redo still needs them
                rep.seconds += reports[index].seconds
                kept = {path for _, path in rep.failure_shots}
                remove_file(reports[index].screenshot)
                for _, path in reports[index].failure_shots:
                    if path not in kept:
                        remove_file(path)
                reports[index] = rep
                live.done(rep)
                continue
            # the second attempt is what the game is in now, so it replaces the first; the
            # update happened in the first, so its note is carried over
            for note in first_updates:
                if note not in rep.notes:
                    rep.notes.append(note)
            carry_details(reports[index], rep)
            rep.note(why)
            discard_pictures(reports[index])
            reports[index] = rep
            live.done(rep)
    return reports, False


def not_started(rep):
    """The game never started (its launcher or Steam didn't open it)."""
    return any(key == "note.not_started" for key, _ in rep.notes)


def carry_details(first, second):
    """A task the second attempt found already done keeps what the first attempt read about
    it (4 Dec: ZZZ's activity full, read by the first, lost when the second found the
    rewards already claimed)."""
    before = {task.key: task for task in first.tasks}
    for task in second.tasks:
        old = before.get(task.key)
        if task.status == R.ALREADY and not task.detail and old and old.detail \
                and old.status in (R.OK, R.ALREADY, R.WARN):
            task.detail = old.detail
            if old.status == R.WARN:
                task.status = R.WARN


def played(reports):
    """The reports without the places kept for games that never got to run."""
    return [r for r in reports if not getattr(r, "waiting", False)]


def after_update(game_cls, game_cfg, lang, updates, shots, status, log, deadline=None):
    """Wait for the game's update (or the one in its launcher), then run the game. With a
    deadline (run_deadline), the wait ends in time for the game to be played before it; an
    update still going then is left to go on, and the game isn't played today (16 Dec 2026:
    the wait for Wuthering Waves' update lasted until Windows ended the run, and no report
    came)."""
    from .updater import RUN_ENDING
    until = None if deadline is None else deadline - AFTER_UPDATE_MINUTES * 60
    game = game_cls(game_cfg)
    own = updates.take(game.id)
    other = updates.blocking(game)
    note = None
    for update in (u for u in (own, other) if u):
        status(t(lang, "tray.waiting_update", game=plain(game.id, lang)))
        log(f"[{ts()}] " + t(lang, "log.waiting_update", game=game_name(game.id, lang)))
        result = update.wait() if until is None else update.wait(until=until)
        if result == RUN_ENDING:
            log(f"[{ts()}] " + t(lang, "log.update_run_ending", game=game_name(game.id, lang)))
            rep = game.new_report()
            rep.note("note.update_run_ending", hours=RUN_LIMIT_HOURS)
            return rep
        if update is own:
            source = "hint.update_steam" if update.kind == "steam" else "hint.update_launcher"
            versions = getattr(update, "was", None) and getattr(update, "target", None)
            where = getattr(update, "where", None)   # a launcher other than HoYoPlay
            done = (("note.updated_to_in", {"where": where, "old": update.was, "new": update.target,
                                            "minutes": update.minutes()}) if versions and where
                    else ("note.updated_to", {"old": update.was, "new": update.target, "minutes": update.minutes()})
                    if versions else ("note.updated", {"source": source, "minutes": update.minutes()}))
            note = (done
                    if result == "done" else ("note.update_failed", {"reason": result}))
            if result != "done" and getattr(update, "asked", "") and hasattr(updates, "notes"):
                updates.notes.setdefault(game.id, []).append(("note.launcher_asks", {"text": update.asked}))
        # close what the update left open (the launcher, or the game Steam started after
        # updating), so the game starts the usual way
        # and wait until they are gone: one still closing looks open to the next start
        from .system import kill_and_wait
        kill_and_wait(list(game.launcher_exes()) + list(game.game_exes()))
    status(t(lang, "tray.running_after_update", game=plain(game.id, lang)))
    rep = run_game(game_cls, game_cfg, lang, wait_reset=False, shots=shots, updates=updates,
                   deadline=deadline)
    if note:
        rep.notes.insert(0, note)
    failed = updates.failed.pop(game.id, None)
    if failed:
        rep.notes.insert(0, ("note.update_failed", {"reason": failed}))
    launcher_notes(rep, updates, game.id)
    return rep


def launcher_notes(rep, updates, gid):
    """What the check of the game's launcher has to say in its report (see Updates.notes)."""
    notes = getattr(updates, "notes", None) or {}
    for note in reversed(notes.pop(gid, [])):
        if note not in rep.notes:
            rep.notes.insert(0, note)


def stopped_report():
    rep = R.GameReport("system")
    rep.note("note.stopped")
    return rep


def run_all(cfg=None, only=None, allow_shutdown=True, send=True, ask_first=False, log=print,
            tray=False, dim=False, shutdown_after=False):
    """Run the games, then send the report and (optionally) shut down.
    ask_first: for scheduled runs, ask before starting if someone is using the PC.
    tray: show a tray icon with the game that is running and a way to stop.
    dim: darken the screen even though this isn't the scheduled run (Run page's switch).
    shutdown_after: shut down when done whatever General says (Run page's switch, for a run
    started before going to sleep). A stopped run never shuts down."""
    cfg = cfg or load_config()
    lang = cfg.get("report_language", "en")
    opts = cfg["options"]
    clear_stop()  # an old request must not stop this run

    waited, left_closed = 0, []
    cut_off = None if only else unfinished_run()
    if cut_off and ask_first:
        left_closed = close_left_over(cfg, log)
    if ask_first:
        from .busy import SKIP, wait_for_free_pc
        from .remote import wait_for_plan
        plan = wait_for_plan(log)
        if plan == "skip":     # /skip from Telegram, before or during a /later
            log(f"[{ts()}] " + t(lang, "log.skipped_remote"))
            if send:
                R.send_text(cfg, t(lang, "remote.skipped_note"))
            return []
        # /run from Telegram: asked for, so nobody at the PC is asked
        choice, waited = (None, 0) if plan == "now" else wait_for_free_pc(
            cfg, lang, log, own=own_exes(cfg), start_by=run_deadline() - RUN_NEEDS_HOURS * 3600)
        if choice == SKIP:
            log(f"[{ts()}] " + t(lang, "log.skipped_by_user"))
            return []

    reports, stopped, notices = [], False, []
    if waited >= 60:
        rep = R.GameReport("system")
        rep.note("note.waited_for_pc", minutes=round(waited / 60), at=datetime.datetime.now().strftime("%H:%M"))
        notices.append(rep)
    if cut_off:
        rep = R.GameReport("system")
        rep.note("note.previous_unfinished", started=cut_off)
        if left_closed:
            rep.note("note.left_open_closed", programs=", ".join(left_closed))
        notices.append(rep)
    if send and not only and opts.get("game_news", True):
        # before the games, so a maintenance coming up can still be met with /skip <game>
        from .news import send_news
        send_news(cfg, lang, log)
    from .remote import own_process
    running = dict(own_process(), started=ts(), only=only,
                   since=datetime.datetime.now().isoformat(timespec="seconds"))
    running_file().write_text(json.dumps(running))
    icon = overlay = None
    if tray:
        from .tray import RunTray
        icon = RunTray(lang)
        if opts.get("overlay", True):
            from . import system
            from .overlay import RunOverlay
            overlay = RunOverlay(t(lang, "tray.starting"),
                                 hint=t(lang, "overlay.stop_hint", keys=system.STOP_KEYS_TEXT))

    def save_running(**changes):
        running.update(changes)
        try:
            running_file().write_text(json.dumps(running))
        except OSError:
            pass

    # every wait of the run passes through the pump: the tray icon and the small window when
    # there are any, and a look at how far the running game's tool has got
    global LIVE_TASKS
    from . import system
    from .live import LiveTasks

    def show_tasks(shown):
        save_running(tasks=shown)        # the App's Run page
        if overlay:
            overlay.tasks(shown, lang)   # and the small window over the game
    LIVE_TASKS = LiveTasks(show_tasks)
    watchers = [LIVE_TASKS.pump] + ([icon.pump] if icon else []) + ([overlay.refresh] if overlay else [])
    system.set_pump(lambda: [look() for look in watchers])

    live, finished = None, False
    if send and not only and opts.get("live_message", True):
        from .live import LiveMessage
        live = LiveMessage(cfg, lang)
    from .live import Both, RunBoard
    # the App's Run page shows the same progress, from running.json
    live = Both(live, RunBoard(lambda games: save_running(games=games)))

    def status(text):
        """What is running now, for the tray icon, the progress window and /status."""
        if icon:
            icon.status(text)
        if overlay:
            overlay.status(text)
        save_running(now=text)
    try:
        # On the lock screen no tool can see or click anything, so report it instead of hanging
        if not only and not wait_for_unlock():
            rep = R.GameReport("system")
            rep.note("note.locked")
            reports.append(rep)
        else:
            # only the scheduled run darkens the screen; someone is watching any other run
            # a test run has someone watching, so it takes no pictures
            shots = None if only or not opts.get("screenshots", True) else str(screenshot_folder())
            with KeepAwake():
                if not only:
                    told = close_idle_hoyoplay(cfg, log)
                    if told:
                        notices.append(told)
                reports, stopped = run_games(cfg, only, lang, opts, log, shots=shots,
                                             dim=dim or (ask_first and opts.get("dim_screen", False)),
                                             status=status, live=live,
                                             deadline=run_deadline() if ask_first else None)
        finished = True
    except StopRequested:  # stopped while waiting for the lock screen to clear
        stopped = finished = True
        reports.append(stopped_report())
    finally:
        if live:
            live.finish("stopped" if stopped else "done" if finished else "error")
        if overlay:
            overlay.close()
        if icon:
            icon.close()
        system.set_pump(None)
        LIVE_TASKS = None
        try:
            running_file().unlink()
        except FileNotFoundError:
            pass
        clear_stop()
        if not only:
            from .remote import run_ended
            run_ended()   # /skip <game> was for this run

    reports = notices + reports  # a note about the last run goes above this run's games
    mark_new_tasks(reports)
    save_last_results(reports)
    save_game_runs(reports)
    known = []
    if send and opts.get("known_issues", True):
        # a mark that only the tool's author can fix is explained, not left to be wondered at
        from .knownissues import for_run
        known = for_run(cfg, reports, log)
    text = R.render_all(reports, lang, known=known)
    log("\n" + text + "\n")
    tg = cfg["telegram"]
    if send and tg.get("enabled") and tg.get("bot_token") and tg.get("chat_id") and reports:
        R.send_telegram(tg["bot_token"], tg["chat_id"], reports, lang,
                        every_task=opts.get("report_every_task", False),
                        progress=opts.get("report_progress", True), known=known)
    dc = cfg.get("discord", {})
    if send and dc.get("enabled") and dc.get("webhook_url") and reports:
        R.send_discord(dc["webhook_url"], reports, lang, every_task=opts.get("report_every_task", False),
                       progress=opts.get("report_progress", True), known=known)
    photos = screenshots_to_send(reports, stopped, lang)
    if send and photos:
        R.send_photos(cfg, photos)
    prune_screenshots()
    if not stopped and (shutdown_after or (allow_shutdown and opts.get("shutdown", True))):
        shutdown()
    elif not stopped and allow_shutdown and opts.get("screen_off_after", False):
        # the PC stays on (for tomorrow's run, say, while away), but nobody needs the screen lit:
        # turn it off once the report is out; it comes back at the next touch of the mouse
        display_off()
    return reports
