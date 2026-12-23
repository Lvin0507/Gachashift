"""Remote control from Telegram or Discord: a small listener that starts when Windows logs in
and answers commands sent from the Telegram chat or the Discord channel set under General, and
only from there (on Discord they can also start with "!"):

    /status          what is running, when the next run is, how the last one went
    /shot            a screenshot of the PC
    /stop            stop the run (or the wait before it)
    /skip            skip today's run (stopping it if it already started)
    /skip zzz        leave one game out of the run going on, or the next one (maintenance)
    /later 07:30     today's run starts at 07:30 instead
    /run             start a full run now
    /cancel          undo /skip or /later
    /update          get Gachashift's newest code from GitHub and start again with it
    /rollback        go back to the code from before the last /update

The listener never runs games itself. It leaves notes in Gachashift's folder that the run
reads: stop.request (like the Stop button), plan.json (/skip, /later) and remote_choice.json
(start or skip while the run waits for someone to leave the PC). A run waiting on any of
these writes waiting.json, so /status can say so. /run starts the scheduled task, which has
the admin rights the games need; the listener itself has none.

Discord has no way to hand messages to a program on a home PC except its gateway, so the
listener asks for the channel's newest messages every few seconds instead. That needs the
bot's Message Content Intent (Developer Portal → Bot), or every message arrives empty.

/update and /rollback change the code the PC runs, so they are taken only from the owner's own
private chat with the Telegram bot: not from a group, and not from Discord. They wait for a
run going on to end. The code is changed by gitupdate.py; then this listener hands over to a
new one that runs the new code, and stays (with the old code put back) if that one can't
reach Telegram within a minute and a half."""

import atexit
import datetime
import json
import os
import re
import subprocess
import sys
import time

import psutil
import requests

from .config import app_dir, load_config
from .i18n import t

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE = "Gachashift remote"
# the commands, in the order /help and Telegram's menu list them; (name, example arguments)
COMMANDS = [("status", ""), ("shot", ""), ("stop", ""), ("skip", ""), ("later", "07:30"),
            ("run", ""), ("cancel", ""), ("update", ""), ("rollback", ""), ("help", "")]
POLL_SECONDS = 50          # Telegram holds each request open this long when nothing comes
DISCORD_SECONDS = 5        # how often the Discord channel is looked at
DISCORD_API = "https://discord.com/api/v10"
PREFIXES = ("/", "!")      # Discord's own "/" menu only lists registered commands
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
TAKEOVER = "GACHASHIFT_TAKEOVER"   # set for a listener started to take over from this pid
HANDOVER_SECONDS = 90      # how long a new listener gets to reach Telegram after /update
PENDING_HOURS = 24         # an /update waiting for a run to end is dropped after this long
SOON_MINUTES = 3           # this close to the scheduled run, /update waits for it instead


# ---------- notes shared with the run ----------

def plan_file():
    return app_dir() / "plan.json"


def waiting_file():
    return app_dir() / "waiting.json"


def choice_file():
    return app_dir() / "remote_choice.json"


def skip_games_file():
    return app_dir() / "skip_games.json"


def pid_file():
    return app_dir() / "remote.pid"


def running_file():
    return app_dir() / "running.json"


def pending_file():
    """/update or /rollback sent during a run: done when the run has ended."""
    return app_dir() / "update_pending.json"


def ready_file():
    """Written by a listener that took over after /update, once it has reached its chat."""
    return app_dir() / "remote_ready.json"


def read_json(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def write_json(path, data):
    try:
        path.write_text(json.dumps(data), encoding="utf-8")
        return True
    except OSError as e:
        print(f"Could not write {path.name}: {e}")
        return False


def remove(path):
    try:
        path.unlink()
    except OSError:
        pass


def pid_alive(info):
    """True while the process a pid file names is running. With "created" in it, another
    process that got the same number (after a restart of the PC, say) doesn't count."""
    try:
        pid = int(info.get("pid", -1)) if info else -1
        if not psutil.pid_exists(pid):
            return False
        created = info.get("created")
        return created is None or abs(psutil.Process(pid).create_time() - created) < 2
    except psutil.NoSuchProcess:
        return False
    except psutil.Error:
        return True
    except (TypeError, ValueError):
        return False


def own_process():
    """What a note says of the process that wrote it: pid_alive tells it from another one
    that later got the same number."""
    info = {"pid": os.getpid()}
    try:
        info["created"] = psutil.Process().create_time()
    except psutil.Error:
        pass
    return info


def read_plan(day):
    """Today's /skip or /later, or None. A note left from an earlier day is thrown away."""
    plan = read_json(plan_file())
    if not plan:
        return None
    if plan.get("date") == day.isoformat():
        return plan
    if plan.get("date", "") < day.isoformat():
        remove(plan_file())
    return None


def set_plan(day, **fields):
    return write_json(plan_file(), dict(fields, date=day.isoformat()))


def clear_plan():
    had = plan_file().exists() or skip_games_file().exists() or pending_file().exists()
    remove(plan_file())
    remove(skip_games_file())
    remove(pending_file())
    return had


def pending_update(clock=time.time):
    """"update" or "rollback" waiting for a run to end, or None."""
    data = read_json(pending_file())
    if not data:
        return None
    if data.get("what") not in ("update", "rollback") or clock() - float(data.get("at", 0)) > PENDING_HOURS * 3600:
        remove(pending_file())
        return None
    return data["what"]


# /skip <game>: for the run going on, or else the next one; a note older than this is stale
SKIP_GAMES_HOURS = 30
GAME_WORDS = {
    "endfield": ("endfield", "ef", "终末地", "終末地", "明日方舟终末地"),
    "arknights": ("arknights", "ak", "maa", "明日方舟", "方舟"),
    "wuthering": ("wuthering", "wuwa", "ww", "鸣潮", "鳴潮"),
    "bluearchive": ("bluearchive", "ba", "baas", "蔚蓝档案", "碧蓝档案", "蔚藍檔案", "ブルアカ"),
    "zzz": ("zzz", "zenless", "绝区零", "絕區零"),
    "starrail": ("starrail", "hsr", "sr", "m7", "星铁", "崩铁", "星穹铁道", "崩坏星穹铁道"),
    "genshin": ("genshin", "gi", "ys", "原神"),
}


def game_from_word(cfg, word):
    """The game id a word names ("zzz", "星铁", a custom game's id or name), or None."""
    from .games import ordered
    word = word.strip().lower().replace(" ", "").replace(":", "").replace("：", "")
    for gid, words in GAME_WORDS.items():
        if word in words:
            return gid
    for game_cls in ordered(cfg):
        name = str(cfg["games"].get(game_cls.id, {}).get("name") or "").lower().replace(" ", "")
        if word in (game_cls.id, name):
            return game_cls.id
    return None


def skipped_games(clock=time.time):
    """The games left out with /skip <game>, for the run going on or the next one."""
    data = read_json(skip_games_file())
    if not data or clock() - float(data.get("at", 0)) > SKIP_GAMES_HOURS * 3600:
        return []
    return [g for g in data.get("games", []) if isinstance(g, str)]


def skip_game(gid, clock=time.time):
    games = skipped_games(clock)
    if gid not in games:
        games.append(gid)
    return write_json(skip_games_file(), {"games": games, "at": clock()})


def run_ended():
    """A full run is over: its /skip <game> notes are used up."""
    remove(skip_games_file())


def command_list(lang, prefix="/"):
    """One line per command: "/later 07:30 · start today's run later, at the time given"."""
    return "\n".join(f"{prefix}{name}{' ' + example if example else ''} · {t(lang, 'remote.cmd.' + name)}"
                     for name, example in COMMANDS)


def help_text(lang, prefix="/"):
    head = "remote.help" if prefix == "/" else "remote.help_discord"
    return t(lang, head) + "\n" + command_list(lang, prefix)


def take_choice():
    """"start" or "skip" sent while the run waits for the PC, once; None otherwise."""
    if not choice_file().exists():
        return None
    choice = (read_json(choice_file()) or {}).get("choice")
    remove(choice_file())
    return choice


def parse_time(text):
    """"7:30", "07:30" or "0730" -> (7, 30), or None."""
    m = re.fullmatch(r"(\d{1,2}):?(\d{2})", (text or "").strip())
    if not m:
        return None
    hour, minute = int(m.group(1)), int(m.group(2))
    return (hour, minute) if hour < 24 and minute < 60 else None


def at_time(day, text):
    hour, minute = parse_time(text)
    return datetime.datetime.combine(day, datetime.time(hour, minute))


# ---------- used by the scheduled run ----------

def wait_for_plan(log=print, now=datetime.datetime.now, wait=None):
    """Before the scheduled run: "skip" after /skip, "now" after /run (start without asking
    whoever is at the PC), else "go", once a /later time has come. /run, /cancel or a new
    /later sent while waiting are seen within half a minute."""
    from .system import KeepAwake, StopRequested, clear_stop, pause, ts
    wait = wait or pause
    day = now().date()
    if read_plan(day) is None:
        return "go"
    write_json(waiting_file(), dict(own_process(), kind="later", day=day.isoformat()))
    told = None
    awake = KeepAwake().__enter__()   # a PC that went to sleep here would start at no time at all
    try:
        while True:
            plan = read_plan(day)
            if plan is None:
                return "go"
            if plan.get("skip"):
                clear_plan()
                return "skip"
            # only the plan is used up here: a /skip <game> sent with it is for the run
            # that now starts (/skip ba and then /run used to play Blue Archive all the same)
            if plan.get("now"):
                remove(plan_file())
                return "now"
            try:
                start = at_time(day, plan.get("at"))
            except (TypeError, ValueError):
                remove(plan_file())
                return "go"
            if now() >= start:
                remove(plan_file())
                return "go"
            if told != plan.get("at"):
                told = plan.get("at")
                log(f"[{ts()}] postponed from Telegram: starting at {told}")
            wait(min(30, max(1, (start - now()).total_seconds())))
    except StopRequested:
        clear_stop()
        clear_plan()
        return "skip"
    finally:
        awake.__exit__(None, None, None)
        remove(waiting_file())


# ---------- the commands ----------

def latest_later(scheduled_start):
    """The latest a postponed run can begin. It waits inside the scheduled task, which Windows
    ends RUN_LIMIT_HOURS after the scheduled time whatever it is doing: a run put off past that
    never started, and nothing said so."""
    from .winutil import RUN_LIMIT_HOURS
    return scheduled_start + datetime.timedelta(hours=RUN_LIMIT_HOURS - 1)

def next_run(scheduled, now):
    """When the scheduled task next fires, from its "HH:MM"; None without a schedule."""
    if not parse_time(scheduled or ""):
        return None
    today = at_time(now.date(), scheduled)
    return today if now < today else today + datetime.timedelta(days=1)


def day_word(when, now, lang):
    if when.date() == now.date():
        return t(lang, "remote.today")
    if when.date() == now.date() + datetime.timedelta(days=1):
        return t(lang, "remote.tomorrow")
    return f"{when:%m-%d}"


def default_scheduled():
    from .winutil import scheduled_time
    return scheduled_time()


def default_start_task():
    from .winutil import TASK_NAME
    try:
        result = subprocess.run(["schtasks", "/run", "/tn", TASK_NAME], capture_output=True, text=True,
                                creationflags=NO_WINDOW, timeout=30)
        return result.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def default_shot():
    from .system import capture_screen
    return capture_screen(str(app_dir() / "logs" / "screens" / "remote_shot.jpg"))


class Remote:
    """Answers one command. The parts that touch Windows are parameters, for the tests."""

    def __init__(self, cfg, lang, bot, now=datetime.datetime.now, scheduled=default_scheduled,
                 start_task=default_start_task, shot=default_shot, prefix="/", owner=False,
                 updater=None):
        self.cfg, self.lang, self.bot, self.now, self.prefix = cfg, lang, bot, now, prefix
        self.scheduled, self.start_task, self.shot = scheduled, start_task, shot
        # owner: sent from the owner's private Telegram chat, which /update and /rollback need
        self.owner, self.updater = owner, updater
        self.undo = None   # after /update or /rollback changed the code: where it was before

    def tr(self, key, **kwargs):
        return t(self.lang, key, **kwargs)

    def state(self):
        """("running", info), ("busy", info), ("later", info) or ("idle", None)."""
        run = read_json(running_file())
        if pid_alive(run):
            return "running", run
        waiting = read_json(waiting_file())
        if pid_alive(waiting):
            return waiting.get("kind", "busy"), waiting
        return "idle", None

    def handle(self, text):
        parts = text.strip().split()
        if not parts:
            return None
        command = parts[0].lstrip("".join(PREFIXES)).split("@")[0].lower()
        handler = getattr(self, f"do_{command}", None)
        if handler is None or command == "help":
            return help_text(self.lang, self.prefix)
        return handler(parts[1:])

    def do_start(self, args):   # the first message to a bot is /start
        return help_text(self.lang, self.prefix)

    def do_status(self, args):
        now = self.now()
        kind, info = self.state()
        lines = []
        if kind == "running":
            lines.append(self.tr("remote.status_running", now=info.get("now") or self.tr("tray.starting"),
                                 started=str(info.get("started", ""))[-8:-3] or "?"))
        elif kind == "busy":
            lines.append(self.tr("remote.status_busy", latest=info.get("latest", "?")))
        elif kind == "later":
            plan = read_plan(datetime.date.fromisoformat(info.get("day", now.date().isoformat()))) or {}
            lines.append(self.tr("remote.status_later", at=plan.get("at", "?")))
        else:
            when = next_run(self.scheduled(), now)
            if when is None:
                lines.append(self.tr("remote.status_no_schedule"))
            else:
                plan = read_plan(when.date()) or {}
                key = ("remote.status_next_skip" if plan.get("skip") else
                       "remote.status_next_later" if plan.get("at") else "remote.status_next")
                lines.append(self.tr(key, day=day_word(when, now, self.lang), at=f"{when:%H:%M}",
                                     later=plan.get("at", "")))
        left_out = skipped_games()
        if left_out:
            from .i18n import game_name
            lines.append(self.tr("remote.status_skip_games",
                                 games=", ".join(game_name(g, self.lang) for g in left_out)))
        waiting = pending_update()
        if waiting:
            lines.append(self.tr(f"remote.status_{waiting}_waiting"))
        last = self.last_run()
        if last:
            lines.append(last)
        version = self.version_line()
        if version:
            lines.append(version)
        return "\n".join(lines)

    def last_run(self):
        from . import report as R
        from .games import ordered
        try:
            results = json.loads((app_dir() / "last_run.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return ""
        icons = {"ok": "✅", "warn": "⚠️", "fail": "❌"}
        rows = []
        for game_cls in ordered(self.cfg):
            entry = results.get(game_cls.id)
            if entry:
                when = str(entry.get("time", ""))[5:16].replace("T", " ")
                rows.append(f"{icons.get(entry.get('outcome'), '⚠️')} {R.short_name(game_cls.id, self.lang)} · {when}")
        return self.tr("remote.status_last") + "\n" + "\n".join(rows) if rows else ""

    def do_shot(self, args):
        path = self.shot()
        if not path:
            return self.tr("remote.shot_failed")
        if not self.bot.photo(path, self.tr("remote.shot_caption", at=f"{self.now():%H:%M}")):
            return self.tr("remote.shot_failed")
        return None

    def do_stop(self, args):
        from .system import stop_file
        kind, _ = self.state()
        if kind == "idle":
            return self.tr("remote.nothing_running")
        stop_file().touch()
        return self.tr("remote.stopping")

    def do_skip(self, args):
        from .system import stop_file
        if args:
            return self.skip_one(" ".join(args))
        kind, info = self.state()
        if kind == "running":
            stop_file().touch()
            return self.tr("remote.stopping")
        if kind == "busy":
            write_json(choice_file(), {"choice": "skip"})
            return self.tr("remote.skipped")
        if kind == "later":
            set_plan(datetime.date.fromisoformat(info["day"]), skip=True)
            return self.tr("remote.skipped")
        now = self.now()
        when = next_run(self.scheduled(), now)
        if when is None:
            return self.tr("remote.status_no_schedule")
        set_plan(when.date(), skip=True)
        return self.tr("remote.will_skip", day=day_word(when, now, self.lang), at=f"{when:%H:%M}")

    def skip_one(self, word):
        """/skip zzz: one game left out (its servers are down for maintenance, say)."""
        from .i18n import game_name
        gid = game_from_word(self.cfg, word)
        if gid is None:
            return self.tr("remote.skip_which", word=word)
        skip_game(gid)
        kind, _ = self.state()
        key = "remote.skip_game_now" if kind in ("running", "busy", "later") else "remote.skip_game_next"
        return self.tr(key, game=game_name(gid, self.lang), prefix=self.prefix)

    def do_later(self, args):
        if not args or not parse_time(args[0]):
            return self.tr("remote.later_usage")
        hour, minute = parse_time(args[0])
        at = f"{hour:02d}:{minute:02d}"
        kind, info = self.state()
        if kind == "running":
            return self.tr("remote.already_running")
        if kind == "busy":
            return self.tr("remote.later_busy")
        if kind == "later":
            day = datetime.date.fromisoformat(info["day"])
            began = self.scheduled()
            if parse_time(began or "") and at_time(day, at) > latest_later(at_time(day, began)):
                return self.too_late(at_time(day, began))
            set_plan(day, at=at)
            return self.tr("remote.postponed", day=self.tr("remote.today"), at=at)
        now = self.now()
        when = next_run(self.scheduled(), now)
        if when is None:
            return self.tr("remote.status_no_schedule")
        if at_time(when.date(), at) <= when:
            return self.tr("remote.later_earlier", at=f"{when:%H:%M}")
        if at_time(when.date(), at) > latest_later(when):
            return self.too_late(when)
        set_plan(when.date(), at=at)
        return self.tr("remote.postponed", day=day_word(when, now, self.lang), at=at)

    def too_late(self, scheduled_start):
        from .winutil import RUN_LIMIT_HOURS
        return self.tr("remote.later_too_late", at=f"{scheduled_start:%H:%M}", hours=RUN_LIMIT_HOURS,
                       latest=f"{latest_later(scheduled_start):%H:%M}", prefix=self.prefix)

    def do_run(self, args):
        """Through the scheduled task, which has the admin rights the games need. It is told
        not to ask whoever is at the PC: the run was asked for."""
        kind, info = self.state()
        if kind == "running":
            return self.tr("remote.already_running")
        if kind == "busy":
            write_json(choice_file(), {"choice": "start"})
            return self.tr("remote.starting")
        if kind == "later":
            set_plan(datetime.date.fromisoformat(info["day"]), now=True)
            return self.tr("remote.starting")
        if not self.scheduled():
            return self.tr("remote.status_no_schedule")
        set_plan(self.now().date(), now=True)
        if self.start_task():
            return self.tr("remote.starting")
        clear_plan()
        return self.tr("remote.start_failed")

    def do_cancel(self, args):
        return self.tr("remote.cancelled" if clear_plan() else "remote.nothing_planned")

    # ----- /update and /rollback -----

    def git(self):
        if self.updater is None:
            from . import gitupdate
            self.updater = gitupdate
        return self.updater

    def version_line(self):
        """"Version: abc1234 Its title" for a copy run from source; "" otherwise."""
        try:
            if not self.git().from_source(app_dir()):
                return ""
            return self.tr("remote.status_version", version=self.git().describe(app_dir()))
        except Exception:
            return ""

    def run_soon(self):
        when = next_run(self.scheduled(), self.now())
        return when is not None and (when - self.now()).total_seconds() < SOON_MINUTES * 60

    def change_code(self, what):
        """/update or /rollback: refused, put off until the run has ended, or done now."""
        if not self.owner:
            return self.tr("remote.update_owner_only")
        try:
            if not self.git().from_source(app_dir()):
                return self.tr("remote.update_not_git")
        except Exception as e:
            return self.tr("remote.update_git_failed", detail=said(e))
        kind, _ = self.state()
        if kind != "idle" or self.run_soon():
            write_json(pending_file(), {"what": what, "at": time.time()})
            return self.tr(f"remote.{what}_queued")
        return self.change_code_now(what)

    def change_code_now(self, what):
        """The answer; self.undo is set when the code changed and the listener must restart."""
        git = self.git()
        folder = app_dir()
        try:
            result = git.pull(folder) if what == "update" else git.rollback(folder)
        except git.GitError as e:
            return self.tr(f"remote.update_{e.code}", detail=e.detail)
        if not result["commits"]:
            return self.tr("remote.update_latest", version=git.describe(folder))
        self.undo = result["before"]
        shown = result["commits"][:git.MAX_COMMITS]
        lines = [self.tr(f"remote.{what}_done", old=git.short(folder, result["before"]),
                         new=git.short(folder, result["after"]), count=len(shown))]
        lines += [f"• {line}" for line in shown]
        if len(result["commits"]) > len(shown):
            lines.append("• …")
        if result.get("requirements"):
            lines.append(self.tr("remote.update_requirements"))
        lines.append(self.tr("remote.update_restarting"))
        return "\n".join(lines)

    def do_update(self, args):
        return self.change_code("update")

    def do_rollback(self, args):
        return self.change_code("rollback")


# ---------- Telegram ----------

class Bot:
    def __init__(self, token, chat_id, get=requests.get, post=requests.post):
        self.base = f"https://api.telegram.org/bot{token}"
        self.chat_id, self.get, self.post = str(chat_id), get, post

    def updates(self, offset, timeout=POLL_SECONDS):
        params = {"timeout": timeout, "allowed_updates": json.dumps(["message"])}
        if offset is not None:
            params["offset"] = offset
        r = self.get(f"{self.base}/getUpdates", params=params, timeout=timeout + 15)
        if not r.ok:
            # a refusal comes back at once: without this the listener asked again right
            # away, hundreds of times a second, for as long as the token stayed wrong
            raise ValueError(f"Telegram answered {r.status_code}")
        return r.json().get("result", [])

    def set_commands(self, lang):
        """The menu Telegram shows when "/" is typed, with what each command does."""
        commands = [{"command": name, "description": t(lang, "remote.cmd." + name)[:256]}
                    for name, _ in COMMANDS]
        try:
            return self.post(f"{self.base}/setMyCommands", json={"commands": commands}, timeout=15).ok
        except requests.exceptions.RequestException:
            return False

    def skip_old(self):
        """The offset after whatever was sent while the listener wasn't running: an old /stop
        or /run shouldn't act hours later."""
        r = self.get(f"{self.base}/getUpdates", params={"offset": -1, "timeout": 0}, timeout=15)
        found = r.json().get("result", []) if r.ok else []
        return found[-1]["update_id"] + 1 if found else None

    def reply(self, text):
        try:
            return self.post(f"{self.base}/sendMessage", json={"chat_id": self.chat_id, "text": text},
                             timeout=15).ok
        except requests.exceptions.RequestException:
            return False

    def photo(self, path, caption):
        try:
            with open(path, "rb") as f:
                return self.post(f"{self.base}/sendPhoto", data={"chat_id": self.chat_id, "caption": caption},
                                 files={"photo": f}, timeout=60).ok
        except (OSError, requests.exceptions.RequestException):
            return False


# ---------- Discord ----------

class DiscordBot:
    """A bot in one channel, over Discord's REST API (no gateway: see the top of this file)."""

    def __init__(self, token, channel_id, get=requests.get, post=requests.post):
        self.channel = f"{DISCORD_API}/channels/{channel_id}"
        self.headers = {"Authorization": f"Bot {token}",
                        "User-Agent": "DiscordBot (https://github.com/Lvin0507/Gachashift, 1)"}
        self.get, self.post = get, post

    def messages(self, after=None, limit=50):
        params = {"limit": limit}
        if after:
            params["after"] = after
        r = self.get(f"{self.channel}/messages", params=params, headers=self.headers, timeout=15)
        if r.status_code in (401, 403, 404):
            raise ValueError(f"Discord answered {r.status_code}: check the bot token, the channel ID "
                             "and that the bot can see that channel")
        found = r.json() if r.ok else []
        return sorted((m for m in found if isinstance(m, dict)), key=lambda m: int(m.get("id", 0)))

    def skip_old(self):
        """The newest message now: commands sent while the listener wasn't running are left."""
        found = self.messages(limit=1)
        return found[-1]["id"] if found else "0"

    def set_commands(self, lang):
        return True   # Discord's "/" menu is for registered commands, which need the gateway

    def reply(self, text):
        try:
            return self.post(f"{self.channel}/messages", json={"content": text[:2000]},
                             headers=self.headers, timeout=15).ok
        except requests.exceptions.RequestException:
            return False

    def photo(self, path, caption):
        try:
            with open(path, "rb") as f:
                return self.post(f"{self.channel}/messages", headers=self.headers, timeout=60,
                                 data={"payload_json": json.dumps({"content": caption[:2000]})},
                                 files={"files[0]": (os.path.basename(path), f)}).ok
        except (OSError, requests.exceptions.RequestException):
            return False


def find_chat_id(token, get=requests.get):
    """(chat id, name) of the newest message sent to the bot, for setting up; (None, "")
    when there is none. Raises on a wrong token or no connection."""
    r = get(f"https://api.telegram.org/bot{token}/getUpdates", params={"timeout": 0}, timeout=15)
    body = r.json()
    if not body.get("ok"):
        raise ValueError(body.get("description") or "Telegram refused the token")
    for update in reversed(body.get("result") or []):
        message = update.get("message") or update.get("channel_post") or {}
        chat = message.get("chat") or {}
        if chat.get("id") is not None:
            name = chat.get("title") or chat.get("username") or chat.get("first_name") or ""
            return str(chat["id"]), name
    return None, ""


def telegram_remote(cfg):
    tg = cfg.get("telegram", {})
    return bool(tg.get("enabled") and tg.get("remote"))


def discord_remote(cfg):
    # one switch for all of Discord: off stops its remote control too
    dc = cfg.get("discord", {})
    return bool(dc.get("enabled") and dc.get("remote"))


def remote_on(cfg):
    return telegram_remote(cfg) or discord_remote(cfg)


def claim(pid_path=None):
    """True for the only listener; False when another one is already running."""
    pid_path = pid_path or pid_file()
    other = read_json(pid_path)
    if pid_alive(other) and other.get("pid") not in (os.getpid(), taking_over()):
        return False
    mine = hold(pid_path)
    atexit.register(lambda: (read_json(pid_path) or {}).get("pid") == mine["pid"] and remove(pid_path))
    return True


def hold(pid_path=None):
    """Write this process into the pid file as the listener."""
    mine = {"pid": os.getpid(), "created": psutil.Process().create_time()}
    write_json(pid_path or pid_file(), mine)
    return mine


def taking_over():
    """The pid of the listener this one was started to take over from (/update), or None."""
    try:
        return int(os.environ.get(TAKEOVER, ""))
    except ValueError:
        return None


class Channel:
    """One place commands come from: the bot, where it has read up to, and when to try again
    after it couldn't be reached."""

    def __init__(self, name, make):
        self.name, self.make = name, make
        self.key = self.bot = self.offset = None
        self.retry_at = 0
        self.warned = False

    def connect(self, key, lang):
        if key != self.key:
            self.key, self.warned = key, False
            self.bot = self.make(*key)
            self.offset = self.bot.skip_old()
            self.bot.set_commands(lang)

    def drop(self, now):
        self.key = None   # start over, old messages skipped, once it's back
        self.retry_at = now + 60


def telegram_commands(channel, discord_too):
    """The commands sent from the chat in General since the last look."""
    # with Discord to look at as well, Telegram can't hold the request open for long
    updates = (channel.bot.updates(channel.offset, timeout=DISCORD_SECONDS) if discord_too
               else channel.bot.updates(channel.offset))
    found = []
    for update in updates:
        channel.offset = update["update_id"] + 1
        message = update.get("message") or {}
        if str(message.get("chat", {}).get("id")) != channel.key[1]:
            continue   # only the chat in General may give commands
        text = message.get("text") or ""
        if text.startswith("/"):
            found.append((text, from_owner(message, channel.key[1])))
    return found


def from_owner(message, chat_id):
    """True for a message the owner wrote in their own private chat with the bot: there the
    chat's id is the person's. In a group anyone in it could have written it."""
    chat, sender = message.get("chat") or {}, message.get("from") or {}
    return (chat.get("type") == "private" and not sender.get("is_bot")
            and str(sender.get("id")) == str(chat.get("id")) == str(chat_id))


def discord_commands(channel, lang):
    """The commands posted in the channel in General since the last look."""
    found = []
    for message in channel.bot.messages(channel.offset):
        channel.offset = message["id"]
        if (message.get("author") or {}).get("bot"):
            continue   # its own answers, and other bots
        text = (message.get("content") or "").strip()
        if text.startswith(PREFIXES):
            found.append((text, False))
        elif not text and not message.get("attachments") and not channel.warned:
            # a message with nothing in it: the bot isn't allowed to read messages
            channel.warned = True
            channel.bot.reply(t(lang, "remote.discord_intent"))
    return found


def said(error):
    """An error as the log and a reply may show it. What requests says of a failed connection
    holds the address, and Telegram's address holds the bot's token: only its kind is kept."""
    if isinstance(error, requests.exceptions.RequestException):
        return type(error).__name__
    return f"{type(error).__name__}: {error}"


def listen(load=load_config, make_bot=Bot, make_discord=DiscordBot, sleep=time.sleep, rounds=None,
           clock=time.time, hand_over=None, restart_app=None, **remote_parts):
    """The listener's loop. Settings are read again every round, so a new token, chat or
    channel takes effect without a restart, and turning the switches off ends it."""
    from .system import ts
    if not claim():
        print(f"[{ts()}] another listener is already running")
        return
    print(f"[{ts()}] listening for commands")
    took_over = taking_over() is not None   # after /update: the old listener waits to hear
    restart = (hand_over or globals()["hand_over"], restart_app or globals()["restart_app"])
    telegram, discord = Channel("Telegram", make_bot), Channel("Discord", make_discord)
    while rounds is None or rounds > 0:
        if rounds is not None:
            rounds -= 1
        try:
            cfg = load()
        except (OSError, ValueError) as e:
            # read just as the App was saving them, or damaged: not a reason to stop listening
            print(f"[{ts()}] settings not readable ({type(e).__name__}); trying again shortly")
            sleep(DISCORD_SECONDS)
            continue
        if not remote_on(cfg):
            print(f"[{ts()}] remote control is off; stopping")
            return
        lang = cfg.get("report_language", "en")
        tg, dc = cfg.get("telegram", {}), cfg.get("discord", {})
        active = []
        if telegram_remote(cfg) and tg.get("bot_token") and tg.get("chat_id"):
            active.append((telegram, (tg["bot_token"], str(tg["chat_id"])), "/"))
        if discord_remote(cfg) and dc.get("bot_token") and dc.get("channel_id"):
            active.append((discord, (dc["bot_token"], str(dc["channel_id"])), "!"))
        polled = False
        for channel, key, prefix in active:
            if clock() < channel.retry_at:
                continue
            try:
                channel.connect(key, lang)
                texts = (discord_commands(channel, lang) if channel is discord
                         else telegram_commands(channel, any(c is discord for c, _, _ in active)))
                polled = polled or channel is telegram
            except (requests.exceptions.RequestException, ValueError, KeyError, TypeError) as e:
                print(f"[{ts()}] {channel.name} unreachable ({said(e)}); trying again in a minute")
                channel.drop(clock())
                continue
            if took_over:
                took_over = False
                write_json(ready_file(), {"pid": os.getpid()})
                print(f"[{ts()}] took over after an update")
            for text, owner in texts:
                print(f"[{ts()}] {channel.name} command: {text.split()[0]}")
                remote = Remote(cfg, lang, channel.bot, prefix=prefix, owner=owner, **remote_parts)
                try:
                    answer = remote.handle(text)
                except Exception as e:   # one bad command mustn't end the listener
                    answer = f"⚠️ {said(e)}"
                if answer:
                    channel.bot.reply(answer)
                if remote.undo and code_changed(remote, *restart):
                    return
            what = pending_update(clock) if channel is telegram else None
            if what:
                # /update or /rollback sent during a run: now, if the run has ended
                remote = Remote(cfg, lang, channel.bot, prefix=prefix, owner=True, **remote_parts)
                if remote.state()[0] == "idle" and not remote.run_soon():
                    remove(pending_file())
                    print(f"[{ts()}] the run has ended: /{what} now")
                    try:
                        answer = remote.change_code_now(what)
                    except Exception as e:
                        answer = f"⚠️ {said(e)}"
                    channel.bot.reply(answer)
                    if remote.undo and code_changed(remote, *restart):
                        return
        if not active:
            sleep(60)
        elif not polled:
            # Telegram's long request is the wait; without it, wait here
            sleep(DISCORD_SECONDS)


# ---------- after /update or /rollback: the new code takes over ----------

def code_changed(remote, hand_over, restart_app):
    """The code in Gachashift's folder is new: a new listener is started on it, and the App
    too if it is open. True when the new listener has taken over and this one should end. If
    it doesn't come up, the code is put back and this listener stays."""
    from .system import ts
    git, folder = remote.git(), app_dir()
    if hand_over():
        print(f"[{ts()}] a new listener has taken over; this one ends")
        lines = [remote.tr("remote.update_restarted", version=_try(lambda: git.describe(folder), "?"))]
        app = _try(restart_app, False)
        if app is not None:
            lines.append(remote.tr("remote.update_app_restarted" if app else "remote.update_app_not_restarted"))
        remote.bot.reply("\n".join(lines))
        return True
    print(f"[{ts()}] the new listener didn't come up; putting the code back")
    put_back = _try(lambda: git.put_back(folder, remote.undo) or True, False)
    hold()   # the pid file may name the one that didn't make it
    remote.bot.reply(remote.tr("remote.update_restart_failed" if put_back else "remote.update_restart_failed_kept",
                               version=_try(lambda: git.describe(folder), "?")))
    return False


def _try(action, otherwise):
    try:
        return action()
    except Exception as e:
        print(f"{type(e).__name__}: {e}")
        return otherwise


def listener_args():
    """listener_command() as a list of arguments."""
    program, _ = listener_command()
    if getattr(sys, "frozen", False):
        return [program, "run", "--listen"]
    return [program, str(app_dir() / "Gachashift.py"), "run", "--listen"]


def hand_over(wait=HANDOVER_SECONDS, sleep=time.sleep, clock=time.time, command=None):
    """Start a new listener to take this one's place, and wait until it has reached its chat.
    True once it has; False (and it is ended) when it hasn't within `wait` seconds. While
    waiting this listener asks Telegram nothing: two asking at once are both refused."""
    remove(ready_file())
    env = dict(os.environ, **{TAKEOVER: str(os.getpid())})
    try:
        started = subprocess.Popen(command or listener_args(), cwd=str(app_dir()), env=env,
                                   creationflags=NO_WINDOW, close_fds=True)
    except OSError as e:
        print(f"Could not start the new listener: {e}")
        return False

    def successor():
        holder = read_json(pid_file())
        return holder if holder and holder.get("pid") != os.getpid() and pid_alive(holder) else None

    until = clock() + wait
    while clock() < until:
        new, ready = successor(), read_json(ready_file())
        if new and ready and ready.get("pid") == new.get("pid"):
            remove(ready_file())
            return True
        if started.poll() is not None and not new:
            break   # it ended without ever listening
        sleep(1)
    new = successor()
    for pid in {started.pid, new.get("pid") if new else None} - {None, os.getpid()}:
        try:
            psutil.Process(pid).kill()
        except psutil.Error:
            pass
    try:
        started.wait(timeout=10)
    except subprocess.SubprocessError:
        pass
    remove(ready_file())
    return False


def app_processes():
    """The App's processes, when it is open from this folder (python -m gachashift.ui)."""
    here = os.path.normcase(str(app_dir()))
    found = []
    for process in psutil.process_iter(["pid", "cmdline"]):
        try:
            if "gachashift.ui" not in (process.info["cmdline"] or []) or process.pid == os.getpid():
                continue
            try:
                if os.path.normcase(process.cwd()) != here:
                    continue   # another copy of Gachashift
            except psutil.AccessDenied:
                pass
            found.append(process)
        except psutil.Error:
            continue
    return found


def restart_app():
    """Close the App and open it again, so its window shows the new code too. None when it
    isn't open (it is left closed), True when it was opened again, False when it couldn't be."""
    open_now = app_processes()
    if not open_now:
        return None
    try:
        for process in open_now:
            process.terminate()
        _, left = psutil.wait_procs(open_now, timeout=10)
        for process in left:
            process.kill()
        bat = app_dir() / "Gachashift App.bat"
        flags = NO_WINDOW | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        if os.name == "nt" and bat.exists():
            subprocess.Popen(["cmd", "/c", str(bat)], cwd=str(app_dir()), creationflags=flags, close_fds=True)
        else:
            program, _ = listener_command()
            subprocess.Popen([program, "-m", "gachashift.ui"], cwd=str(app_dir()), creationflags=flags,
                             close_fds=True)
        return True
    except (OSError, psutil.Error) as e:
        print(f"Could not restart the App: {e}")
        return False


# ---------- starting and stopping the listener (the App's switch) ----------

def listener_command():
    """The command line that starts the listener without a window, from any folder: Windows
    runs it at login outside Gachashift's, where `python -m gachashift` finds nothing and ends
    without a word (23 Dec 2026: no command was answered after a restart)."""
    from .winutil import self_command
    program, arguments = self_command("--listen")
    if not getattr(sys, "frozen", False):
        arguments = f'"{app_dir() / "Gachashift.py"}" run --listen'
        quiet = os.path.join(os.path.dirname(program), "pythonw.exe")
        if os.path.exists(quiet):
            program = quiet
    return program, arguments


def set_autostart(on):
    """Start the listener whenever Windows logs in (the user's own Run key: no admin)."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            if on:
                program, arguments = listener_command()
                winreg.SetValueEx(key, RUN_VALUE, 0, winreg.REG_SZ, f'"{program}" {arguments}')
            else:
                try:
                    winreg.DeleteValue(key, RUN_VALUE)
                except FileNotFoundError:
                    pass
        return True
    except OSError as e:
        print(f"Could not change the start at login: {e}")
        return False


def refresh_autostart():
    """Put right a start at login written before 23 Dec 2026, which only worked from
    Gachashift's folder. True when it was changed."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            now = winreg.QueryValueEx(key, RUN_VALUE)[0]
    except (ImportError, OSError):
        return False   # off, or not Windows
    return "-m gachashift" in now and set_autostart(True)


def listener_running():
    return pid_alive(read_json(pid_file()))


def start_listener():
    if listener_running():
        return True
    program, arguments = listener_command()
    try:
        subprocess.Popen(f'"{program}" {arguments}', cwd=str(app_dir()), creationflags=NO_WINDOW,
                         close_fds=True)
        return True
    except OSError as e:
        print(f"Could not start the listener: {e}")
        return False


def stop_listener():
    info = read_json(pid_file())
    if pid_alive(info):
        try:
            psutil.Process(int(info["pid"])).terminate()
        except psutil.Error:
            pass
    remove(pid_file())


def turn_on():
    return set_autostart(True) and start_listener()


def turn_off():
    set_autostart(False)
    stop_listener()
    return True


def keep_running(cfg):
    """When the App opens: the listener should be running if the switch is on (after an
    update, or if it was closed)."""
    if remote_on(cfg) and not listener_running():
        start_listener()
