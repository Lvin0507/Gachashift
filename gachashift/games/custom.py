"""A game Gachashift has no module for: any program or script, run the way the player describes
it on its Games page. Gachashift starts it, decides when it is done (it exits, a line shows up
in its log, or a set time has passed), closes what it left open and reports one line: done or
failed, with the log line that says so when one was given.

Custom games live in config "games" like the others, under ids custom1, custom2, ... with
"custom": true, so the order, the weekdays, the retry switch and the history work as for any
game."""

import copy
import datetime
import os
import re
import shutil
import subprocess
import time

import psutil

from .. import report as R
from ..config import ALL_DAYS
from ..system import StopRequested, kill, kill_processes, pause, processes_in, ts
from .base import Game

PREFIX = "custom"
TASK = "run"                 # the one line of the report
LABEL = {"en": "Run", "zh": "运行"}
DONE_WHEN = ("exit", "log", "time")
DETAIL = 60                  # a log line quoted in the report is cut to this many characters
EXIT_GRACE = 60              # after the done line, seconds the program gets to close by itself
EMOJI = "🧩"

DEFAULTS = {
    "custom": True, "enabled": False, "days": ALL_DAYS,
    "name": "",
    "program": "",           # an .exe, .bat, .cmd, .ps1 or .py
    "args": "",              # added after the program, as typed
    "done_when": "exit",     # exit / log / time
    "log": "",               # a log file or a folder of logs; %Y-%m-%d and %APPDATA% are filled in
    "done_line": "",         # done_when "log": the line that says the run is over
    "success_line": "",      # optional: the run went well only if this shows up
    "fail_line": "",         # optional: the run failed if this shows up
    "max_minutes": 60,       # ended after this long; for done_when "time", the time it runs
    "close": "",             # programs to close afterwards, "Game.exe, Launcher.exe"
    "retry": False,          # a script may not be safe to run twice; the player decides
}


# ---------- the list of custom games in the config ----------

def is_custom(game_cfg):
    return isinstance(game_cfg, dict) and bool(game_cfg.get("custom"))


def custom_ids(cfg):
    return [gid for gid, game_cfg in (cfg.get("games") or {}).items() if is_custom(game_cfg)]


def add_custom(cfg):
    """A new, empty custom game at the end of the order; returns its id."""
    games = cfg.setdefault("games", {})
    n = 1
    while f"{PREFIX}{n}" in games:
        n += 1
    gid = f"{PREFIX}{n}"
    games[gid] = copy.deepcopy(DEFAULTS)
    order = cfg.get("order") or []
    if order:
        order.append(gid)
    return gid


def remove_custom(cfg, gid):
    if not is_custom(cfg.get("games", {}).get(gid)):
        return
    del cfg["games"][gid]
    cfg["order"] = [g for g in cfg.get("order") or [] if g != gid]
    cfg.get("appearance", {}).get("game_images", {}).pop(gid, None)
    cfg.get("appearance", {}).get("game_image_focus", {}).pop(gid, None)


def names(cfg):
    """game id -> the name the player gave it ("" when none yet)."""
    return {gid: (cfg["games"][gid].get("name") or "").strip() for gid in custom_ids(cfg)}


# ---------- reading the log ----------

def expand(pattern, now=None):
    """The log path for today: environment variables (%APPDATA%) and dates (%Y-%m-%d)."""
    path = os.path.expandvars((pattern or "").strip().strip('"'))
    if "%" in path:
        try:
            path = (now or datetime.datetime.now()).strftime(path)
        except ValueError:
            pass
    return path


def decode(data):
    """Logs are UTF-8 nearly always; some Chinese tools write GBK."""
    whole = data[:data.rfind(b"\n") + 1] or data   # a character cut at the end isn't an error
    for encoding in ("utf-8", "gbk"):
        try:
            whole.decode(encoding)
            return data.decode(encoding, errors="ignore")
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="ignore")


class LogSource:
    """What the program wrote to its log during the run. The log may be one file, or a folder
    whose files are read where they grew (a tool that starts a new file each run)."""

    def __init__(self, pattern, now=None):
        self.pattern, self.now = pattern or "", now
        self.sizes = {}

    def files(self):
        path = expand(self.pattern, self.now() if self.now else None)
        if not path:
            return []
        if os.path.isdir(path):
            try:
                return [os.path.join(path, name) for name in os.listdir(path)
                        if os.path.isfile(os.path.join(path, name))]
            except OSError:
                return []
        return [path]

    def start(self):
        self.sizes = {}
        for path in self.files():
            try:
                self.sizes[path] = os.path.getsize(path)
            except OSError:
                pass

    def text(self):
        parts = []
        found = []
        for path in self.files():
            try:
                found.append((os.path.getmtime(path), path, os.path.getsize(path)))
            except OSError:
                continue
        for _, path, size in sorted(found):
            offset = self.sizes.get(path, 0)
            if size < offset:
                offset = 0   # the file was started over
            if size == offset:
                continue
            try:
                with open(path, "rb") as f:
                    f.seek(offset)
                    parts.append(decode(f.read()))
            except OSError:
                continue
        return "\n".join(parts)


def pattern_of(text):
    """What the player typed, as a pattern: plain text (any case), or a regular expression
    when written between slashes: /done|finished/."""
    text = (text or "").strip()
    if not text:
        return None
    if len(text) > 2 and text.startswith("/") and text.endswith("/"):
        try:
            return re.compile(text[1:-1], re.I | re.M)
        except re.error:
            pass
    return re.compile(re.escape(text), re.I)


def matching_line(pattern, text):
    """The first log line the pattern is found in, cut for the report; None if none."""
    if pattern is None:
        return None
    for line in text.splitlines():
        if pattern.search(line):
            line = line.strip()
            return line if len(line) <= DETAIL else line[:DETAIL - 1] + "…"
    return None


# ---------- starting the program and following what it starts ----------

def command(program, args=""):
    """The command line for the program: scripts go through what runs them."""
    ext = os.path.splitext(program)[1].lower()
    if ext == ".ps1":
        parts = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", program]
    elif ext in (".py", ".pyw"):
        parts = [shutil.which("py") or shutil.which("python") or "python", program]
    else:
        parts = [program]   # .exe, and .bat / .cmd, which Windows runs through cmd.exe
    line = subprocess.list2cmdline(parts)
    return line + (" " + args.strip() if args and args.strip() else "")


def running(p):
    try:
        return p.is_running() and p.status() != psutil.STATUS_ZOMBIE
    except psutil.Error:
        return False


class Started:
    """The program and everything it started. A launcher that starts the real program and
    exits is followed to that program; so are processes started from the program's folder
    during the run (one started through another process, like a tool restarting itself as
    admin). Nothing that was already running is counted or closed."""

    def __init__(self, proc, folder, since):
        self.seen = {}
        self.folder, self.since = folder, since
        try:
            first = psutil.Process(proc.pid)
            self.seen[first.pid] = first
        except psutil.Error:
            pass

    def alive(self):
        for p in list(self.seen.values()):
            if running(p):
                try:
                    for child in p.children(recursive=True):
                        self.seen.setdefault(child.pid, child)
                except psutil.Error:
                    pass
        if self.folder:
            for p in processes_in(self.folder):
                try:
                    if p.pid != os.getpid() and p.create_time() >= self.since - 1:
                        self.seen.setdefault(p.pid, p)
                except psutil.Error:
                    pass
        return [p for p in self.seen.values() if running(p)]


def names_of(procs):
    found = []
    for p in procs:
        try:
            found.append(p.name())
        except psutil.Error:
            pass
    return found


def close_names(game_cfg):
    return [name.strip() for name in re.split(r"[,，;；\n]", game_cfg.get("close") or "") if name.strip()]


# ---------- the report ----------

def judge(game_cfg, ended, text, code, minutes):
    """(status, detail, notes) of a run that ended as `ended`: "exit" (the program and what
    it started closed), "done_line" (the done line showed up), "time" (the set time passed),
    "timeout" (still going at the longest time)."""
    mode = game_cfg.get("done_when") or "exit"
    notes = []
    failed = matching_line(pattern_of(game_cfg.get("fail_line")), text)
    if failed:
        return R.FAIL, failed, notes
    success_pattern = pattern_of(game_cfg.get("success_line"))
    if success_pattern is not None:
        good = matching_line(success_pattern, text)
        if good:
            return R.OK, good, notes
        notes.append(("note.custom_no_success", {"line": game_cfg["success_line"].strip()}))
        if ended == "timeout":
            notes.append(("note.timeout", {"minutes": minutes}))
        return R.FAIL, "", notes
    if mode == "log":
        done = matching_line(pattern_of(game_cfg.get("done_line")), text)
        if done:
            return R.OK, done, notes
        notes.append(("note.timeout", {"minutes": minutes}) if ended == "timeout" else
                     ("note.custom_no_done", {"line": (game_cfg.get("done_line") or "").strip()}))
        return R.FAIL, "", notes
    if ended == "timeout":
        notes.append(("note.timeout", {"minutes": minutes}))
        return R.FAIL, "", notes
    if ended == "exit" and code not in (0, None):
        notes.append(("note.custom_exit_code", {"code": code}))
        return R.FAIL, "", notes
    return R.OK, "", notes


def custom_class(gid):
    """The game class for one custom game id (kept, so the same id gives the same class)."""
    cls = _CLASSES.get(gid)
    if cls is None:
        cls = _CLASSES[gid] = type(f"Custom_{gid}", (CustomGame,), {"id": gid})
    return cls


_CLASSES = {}


class CustomGame(Game):
    id = PREFIX
    required = ("program",)

    def missing_settings(self):
        missing = [key for key in self.required if not self.cfg.get(key)]
        if (self.cfg.get("done_when") or "exit") == "log":
            missing += [key for key in ("log", "done_line") if not self.cfg.get(key)]
        return missing

    def game_exes(self):
        return tuple(close_names(self.cfg))

    def new_report(self):
        rep = R.GameReport(self.id)
        rep.labels[TASK] = dict(LABEL)
        return rep

    def run(self, poll=2.0):
        c = self.cfg
        program = c["program"].strip().strip('"')
        mode = c.get("done_when") or "exit"
        try:
            limit = max(1, int(c.get("max_minutes") or DEFAULTS["max_minutes"])) * 60
        except (TypeError, ValueError):
            limit = DEFAULTS["max_minutes"] * 60
        limit = self.time_for(limit)   # less when the scheduled run must be over sooner
        folder = os.path.dirname(program)
        log = LogSource(c.get("log") or "")
        log.start()
        rep = self.new_report()
        start = time.time()
        line = command(program, c.get("args") or "")
        print(f"[{ts()}] starting {line}")
        try:
            proc = subprocess.Popen(line, cwd=folder or None)
        except OSError as e:
            print(f"[{ts()}] {self.id}: could not start: {e}")
            rep.add(TASK, R.FAIL, str(e)[:DETAIL])
            rep.note("note.not_started", hint="hint.custom")
            return rep
        started = Started(proc, folder, start)
        done_pattern = pattern_of(c.get("done_line")) if mode == "log" else None
        ended, done_at, stop, alive = "timeout", None, None, []
        try:
            while True:
                pause(poll)
                alive = started.alive()
                now = time.time()
                if done_pattern is not None and done_at is None and matching_line(done_pattern, log.text()):
                    done_at = now
                    print(f"[{ts()}] {self.id}: the done line is in the log")
                if done_at is not None and (not alive or now - done_at > EXIT_GRACE):
                    ended = "done_line"
                    break
                if not alive:
                    ended = "exit"
                    break
                if now - start >= limit:
                    ended = "time" if mode == "time" else "timeout"
                    break
        except StopRequested as e:
            stop, ended = e, "stopped"
        finally:
            alive = started.alive()
            names = close_names(c)
            self.capture(names + names_of(alive))
            kill_processes(alive)
            kill(names)
            time.sleep(2)
        minutes = round((time.time() - start) / 60)
        text = log.text()
        print(f"[{ts()}] {self.id} ended: {ended}")
        if stop:
            rep.add(TASK, R.SKIPPED)
            stop.report = rep
            raise stop
        status, detail, notes = judge(c, ended, text, proc.poll() if ended == "exit" else None, minutes)
        rep.add(TASK, status, detail)
        for key, params in notes:
            rep.note(key, **params)
        if not text.strip() and (c.get("log") or "").strip() and (
                mode == "log" or c.get("success_line") or c.get("fail_line")):
            # most likely the wrong file or folder: the lines it was given can't be seen
            rep.note("note.custom_no_log", path=expand(c["log"]))
        return rep
