"""Telegram remote control: a small listener that starts when Windows logs in and answers
commands sent from the chat set under General, and only from that chat:

    /status          what is running, when the next run is, how the last one went
    /shot            a screenshot of the PC
    /stop            stop the run (or the wait before it)
    /skip            skip today's run (stopping it if it already started)
    /later 07:30     today's run starts at 07:30 instead
    /run             start a full run now
    /cancel          undo /skip or /later

The listener never runs games itself. It leaves notes in Gachashift's folder that the run
reads: stop.request (like the Stop button), plan.json (/skip, /later) and remote_choice.json
(start or skip while the run waits for someone to leave the PC). A run waiting on any of
these writes waiting.json, so /status can say so. /run starts the scheduled task, which has
the admin rights the games need; the listener itself has none."""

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
            ("run", ""), ("cancel", ""), ("help", "")]
POLL_SECONDS = 50          # Telegram holds each request open this long when nothing comes
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


# ---------- notes shared with the run ----------

def plan_file():
    return app_dir() / "plan.json"


def waiting_file():
    return app_dir() / "waiting.json"


def choice_file():
    return app_dir() / "remote_choice.json"


def pid_file():
    return app_dir() / "remote.pid"


def running_file():
    return app_dir() / "running.json"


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
    try:
        return bool(info) and psutil.pid_exists(int(info.get("pid", -1)))
    except (TypeError, ValueError):
        return False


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
    had = plan_file().exists()
    remove(plan_file())
    return had


def command_list(lang):
    """One line per command: "/later 07:30 · start today's run later, at the time given"."""
    return "\n".join(f"/{name}{' ' + example if example else ''} · {t(lang, 'remote.cmd.' + name)}"
                     for name, example in COMMANDS)


def help_text(lang):
    return t(lang, "remote.help") + "\n" + command_list(lang)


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
    from .system import StopRequested, clear_stop, pause, ts
    wait = wait or pause
    day = now().date()
    if read_plan(day) is None:
        return "go"
    write_json(waiting_file(), {"pid": os.getpid(), "kind": "later", "day": day.isoformat()})
    told = None
    try:
        while True:
            plan = read_plan(day)
            if plan is None:
                return "go"
            if plan.get("skip"):
                clear_plan()
                return "skip"
            if plan.get("now"):
                clear_plan()
                return "now"
            try:
                start = at_time(day, plan.get("at"))
            except (TypeError, ValueError):
                clear_plan()
                return "go"
            if now() >= start:
                clear_plan()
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
        remove(waiting_file())


# ---------- the commands ----------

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
                 start_task=default_start_task, shot=default_shot):
        self.cfg, self.lang, self.bot, self.now = cfg, lang, bot, now
        self.scheduled, self.start_task, self.shot = scheduled, start_task, shot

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
        command = parts[0].lstrip("/").split("@")[0].lower()
        handler = getattr(self, f"do_{command}", None)
        if handler is None or command == "help":
            return help_text(self.lang)
        return handler(parts[1:])

    def do_start(self, args):   # the first message to a bot is /start
        return help_text(self.lang)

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
        last = self.last_run()
        if last:
            lines.append(last)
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
            set_plan(datetime.date.fromisoformat(info["day"]), at=at)
            return self.tr("remote.postponed", day=self.tr("remote.today"), at=at)
        now = self.now()
        when = next_run(self.scheduled(), now)
        if when is None:
            return self.tr("remote.status_no_schedule")
        if at_time(when.date(), at) <= when:
            return self.tr("remote.later_earlier", at=f"{when:%H:%M}")
        set_plan(when.date(), at=at)
        return self.tr("remote.postponed", day=day_word(when, now, self.lang), at=at)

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
        return r.json().get("result", []) if r.ok else []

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


def remote_on(cfg):
    tg = cfg.get("telegram", {})
    return bool(tg.get("enabled") and tg.get("remote"))


def claim(pid_path=None):
    """True for the only listener; False when another one is already running."""
    pid_path = pid_path or pid_file()
    other = read_json(pid_path)
    if pid_alive(other) and other.get("pid") != os.getpid():
        return False
    write_json(pid_path, {"pid": os.getpid()})
    atexit.register(lambda: read_json(pid_path) == {"pid": os.getpid()} and remove(pid_path))
    return True


def listen(load=load_config, make_bot=Bot, sleep=time.sleep, rounds=None, **remote_parts):
    """The listener's loop. Settings are read again every round, so a new token or chat id
    takes effect without a restart, and turning the switch off ends it."""
    from .system import ts
    if not claim():
        print(f"[{ts()}] another listener is already running")
        return
    print(f"[{ts()}] listening for Telegram commands")
    bot, key, offset = None, None, None
    while rounds is None or rounds > 0:
        if rounds is not None:
            rounds -= 1
        cfg = load()
        if not remote_on(cfg):
            print(f"[{ts()}] remote control is off; stopping")
            return
        tg = cfg["telegram"]
        if not (tg.get("bot_token") and tg.get("chat_id")):
            sleep(60)
            continue
        try:
            if (tg["bot_token"], str(tg["chat_id"])) != key:
                key = (tg["bot_token"], str(tg["chat_id"]))
                bot = make_bot(*key)
                offset = bot.skip_old()
                bot.set_commands(cfg.get("report_language", "en"))
            updates = bot.updates(offset)
        except (requests.exceptions.RequestException, ValueError, KeyError) as e:
            print(f"[{ts()}] Telegram unreachable ({type(e).__name__}); trying again in a minute")
            key = None   # start over, old updates included, once it's back
            sleep(60)
            continue
        for update in updates:
            offset = update["update_id"] + 1
            message = update.get("message") or {}
            if str(message.get("chat", {}).get("id")) != key[1]:
                continue   # only the chat in General may give commands
            text = message.get("text") or ""
            if not text.startswith("/"):
                continue
            print(f"[{ts()}] command: {text.split()[0]}")
            try:
                answer = Remote(cfg, cfg.get("report_language", "en"), bot, **remote_parts).handle(text)
            except Exception as e:   # one bad command mustn't end the listener
                answer = f"⚠️ {type(e).__name__}: {e}"
            if answer:
                bot.reply(answer)


# ---------- starting and stopping the listener (the App's switch) ----------

def listener_command():
    """The command line that starts the listener without a window."""
    from .winutil import self_command
    program, arguments = self_command("--listen")
    if not getattr(sys, "frozen", False):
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
