"""One message per channel (Telegram, Discord) that follows the run: sent without a sound
when the run starts, then edited as each game starts and ends. Edits don't notify, so the
phone stays quiet until the report itself arrives. Turned off with "live_message" in General.

Every network call fails soft: a channel that can't be reached is left alone for the rest
of the run, and nothing here can stop the run."""

import datetime
import urllib.parse

import requests

from . import report as R
from .i18n import t

# Discord's "don't notify" message flag
SUPPRESS_NOTIFICATIONS = 1 << 12
ICONS = {"ok": "✅", "warn": "⚠️", "fail": "❌"}


def clock(when=None):
    return (when or datetime.datetime.now()).strftime("%H:%M")


def webhook_message_url(webhook_url, message_id):
    """The webhook's URL for one of its messages, keeping a thread_id query if there is one."""
    parts = urllib.parse.urlsplit(webhook_url)
    path = parts.path.rstrip("/") + f"/messages/{message_id}"
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, path, parts.query, ""))


def with_query(url, **params):
    parts = urllib.parse.urlsplit(url)
    query = urllib.parse.parse_qsl(parts.query) + list(params.items())
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, parts.path,
                                    urllib.parse.urlencode(query), ""))


class Telegram:
    def __init__(self, token, chat_id, post=requests.post):
        self.base = f"https://api.telegram.org/bot{token}"
        self.chat_id, self.post = chat_id, post
        self.message_id = None

    def show(self, text):
        if self.message_id is None:
            r = self.post(f"{self.base}/sendMessage", json={
                "chat_id": self.chat_id, "text": text, "disable_notification": True}, timeout=15)
            if r.ok:
                self.message_id = r.json()["result"]["message_id"]
            return r.ok
        r = self.post(f"{self.base}/editMessageText", json={
            "chat_id": self.chat_id, "message_id": self.message_id, "text": text}, timeout=15)
        # "message is not modified" is fine: nothing new to show
        return r.ok or "not modified" in r.text


class Discord:
    def __init__(self, webhook_url, post=requests.post, patch=requests.patch):
        self.url, self.post, self.patch = webhook_url, post, patch
        self.message_id = None

    def show(self, text):
        text = text[:2000]
        if self.message_id is None:
            r = self.post(with_query(self.url, wait="true"),
                          json={"content": text, "flags": SUPPRESS_NOTIFICATIONS}, timeout=15)
            if r.ok:
                self.message_id = r.json()["id"]
            return r.ok
        return self.patch(webhook_message_url(self.url, self.message_id),
                          json={"content": text}, timeout=15).ok


def channels(cfg, post=requests.post, patch=requests.patch):
    found = []
    tg, dc = cfg.get("telegram", {}), cfg.get("discord", {})
    if tg.get("enabled") and tg.get("bot_token") and tg.get("chat_id"):
        found.append(Telegram(tg["bot_token"], tg["chat_id"], post))
    if dc.get("enabled") and dc.get("webhook_url"):
        found.append(Discord(dc["webhook_url"], post, patch))
    return found


class LiveMessage:
    """The run as one message: a line on top, then a row per game in the order they run."""

    def __init__(self, cfg, lang, now=datetime.datetime.now, links=None):
        self.lang, self.now = lang, now
        self.links = channels(cfg) if links is None else links
        self.started = now()
        self.rows = {}           # game id -> row text, in the order they run
        self.ended = set()       # games with a result
        self.head = t(lang, "live.title", at=clock(self.started))

    def name(self, gid):
        return R.short_name(gid, self.lang)

    def text(self):
        return "\n".join([self.head, ""] + list(self.rows.values()))

    def send(self):
        for link in list(self.links):
            try:
                if not link.show(self.text()):
                    raise RuntimeError("refused")
            except Exception as e:
                print(f"Live message: {type(link).__name__} gave up ({type(e).__name__})")
                self.links.remove(link)   # one failure is enough to stop trying this run

    # --- what the runner reports ---

    def plan(self, gids):
        self.rows = {gid: t(self.lang, "live.waiting", game=self.name(gid)) for gid in gids}
        self.send()

    def running(self, gid, again=False):
        key = "live.retrying" if again else "live.running"
        self.ended.discard(gid)
        self.rows[gid] = t(self.lang, key, game=self.name(gid), at=clock(self.now()))
        self.send()

    def updating(self, gid):
        self.rows[gid] = t(self.lang, "live.updating", game=self.name(gid))
        self.send()

    def done(self, rep):
        if rep.game == "system":
            return
        minutes = R.minutes_of(rep)
        took = t(self.lang, "live.took", time=R.duration_text(minutes, self.lang)) if minutes else ""
        self.rows[rep.game] = f"{ICONS.get(R.outcome(rep), '⚠️')} {self.name(rep.game)}{took}"
        self.ended.add(rep.game)
        self.send()

    def finish(self, how):
        """how: "done", "stopped" or "error"."""
        end = self.now()
        minutes = max(1, round((end - self.started).total_seconds() / 60))
        self.head = t(self.lang, f"live.{how}", at=clock(end), time=R.duration_text(minutes, self.lang))
        # games that never got a result say so instead of waiting forever
        for gid in self.rows:
            if gid not in self.ended:
                self.rows[gid] = t(self.lang, "live.not_run", game=self.name(gid))
        self.send()


class RunBoard:
    """The run's progress for the App's Run page: the same calls as LiveMessage, kept as data
    in running.json instead of a message. write(games) saves the list."""

    def __init__(self, write, now=datetime.datetime.now):
        self.write, self.now = write, now
        self.games = {}   # game id -> {"state", "at", "outcome", "minutes"}, in the order they run

    def _save(self):
        try:
            self.write([dict(game=gid, **row) for gid, row in self.games.items()])
        except Exception as e:   # the board must never stop a run
            print(f"Run board not saved: {type(e).__name__}")

    def plan(self, gids):
        self.games = {gid: {"state": "waiting"} for gid in gids}
        self._save()

    def running(self, gid, again=False):
        self.games[gid] = {"state": "retrying" if again else "running", "at": clock(self.now())}
        self._save()

    def updating(self, gid):
        self.games[gid] = dict(self.games.get(gid, {}), state="updating")
        self._save()

    def done(self, rep):
        if rep.game == "system":
            return
        row = self.games.get(rep.game, {})
        self.games[rep.game] = {"state": "done", "at": row.get("at") or clock(self.now()),
                                "outcome": R.outcome(rep), "minutes": R.minutes_of(rep) or 0}
        self._save()

    def finish(self, how):
        for row in self.games.values():
            if row["state"] != "done":
                row["state"] = "not_run"
        self._save()


class Both:
    """Pass the runner's progress calls on to several listeners (the phone and the App)."""

    def __init__(self, *listeners):
        self.listeners = [x for x in listeners if x is not None]

    def __getattr__(self, name):
        def call(*args, **kwargs):
            for listener in self.listeners:
                getattr(listener, name)(*args, **kwargs)
        return call


# --- the tasks of the game that is running now, for the App's Run page ----------------------

DONE, WARN, RUNNING, WAITING = "done", "warn", "running", "waiting"


def task_states(report):
    """Where each task of a game stands while its tool is still working, from a report parsed
    from the log so far. Such a report can't tell "failed" from "not reached yet" (both are
    simply not done), so a task counts as gone wrong only once the tool has finished a later
    one; the first task after that is the one running, and the rest are waiting.
    A game that knows better gives its own states as report.live_states."""
    states = getattr(report, "live_states", None)
    if states is None:
        clean = [task.status in R.CLEAN for task in report.tasks]
        last_clean = max((i for i, ok in enumerate(clean) if ok), default=-1)
        states, running = [], False
        for i, ok in enumerate(clean):
            if ok:
                states.append(DONE)
            elif i < last_clean:
                states.append(WARN)
            elif not running:
                states.append(RUNNING)
                running = True
            else:
                states.append(WAITING)
    rows = []
    for task, state in zip(report.tasks, states):
        shown = state in (DONE, WARN) and task.detail
        rows.append({"state": state,
                     "names": {lang: report.label(task.key, lang) for lang in ("en", "zh")},
                     "detail": {lang: R.detail_text(task.detail, lang) for lang in ("en", "zh")} if shown else None})
    return rows


class LiveTasks:
    """Asks the running game how far its tool has got, every few seconds, and saves the answer
    when it changed. pump() is called many times a second from every wait of the run, so it
    does nothing most of the time; whatever goes wrong here must never stop a run."""

    def __init__(self, save, every=10, clock=None):
        import time
        self.save, self.every, self.clock = save, every, clock or time.time
        self.game, self.last, self.shown = None, 0, None

    def watch(self, game):
        """The game about to run."""
        self.game, self.last = game, self.clock()   # the first look comes after `every` seconds

    def ended(self, report):
        """The game is over: its list now says how each task really went, with nothing left
        "running". It stays up until the next game has a list of its own."""
        self.game = None
        try:
            if report is None or report.game == "system" or not report.tasks:
                return
            report.live_states = [DONE if task.status in R.CLEAN else WARN for task in report.tasks]
            self.shown = {"game": report.game, "rows": task_states(report), "ended": True}
            del report.live_states
            self.save(self.shown)
        except Exception as e:
            print(f"live tasks not saved: {type(e).__name__}: {e}")

    def pump(self):
        if self.game is None or self.clock() - self.last < self.every:
            return
        self.last = self.clock()
        try:
            report = self.game.progress()
            rows = task_states(report) if report is not None and report.tasks else None
        except Exception as e:
            print(f"live tasks ({getattr(self.game, 'id', '?')}): {type(e).__name__}: {e}")
            self.game = None   # not again for this game
            return
        shown = {"game": self.game.id, "rows": rows} if rows else None
        if shown is not None and shown != self.shown:
            self.shown = shown
            try:
                self.save(shown)
            except Exception as e:
                print(f"live tasks not saved: {type(e).__name__}: {e}")

