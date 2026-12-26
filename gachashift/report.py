"""Structured results, so each game's outcome can be rendered in any language later."""

import datetime
import html
import json
import os
import re
from dataclasses import dataclass, field

import requests

from .i18n import STRINGS, game_name, t, task_label

OK, FAIL, SKIPPED, ALREADY, PARTIAL, WARN, NOTHING = (
    "ok", "fail", "skipped", "already", "partial", "warn", "nothing")
CLEAN = (OK, ALREADY, NOTHING)          # nothing to look at
SUCCESS = CLEAN + (PARTIAL,)            # at least something got done
INFO_NOTES = ("note.finished", "note.retried", "note.retried_rest", "note.updated", "note.updated_to",
              "note.updated_to_in", "note.launcher_unread",
              "note.baas_restarted", "note.tool_updated", "note.tool_updated_to",
              "note.retried_after_update", "note.bgi_scripts_updated", "note.redid",
              "note.bgi_scripts", "note.ba_popup_closed",
              "note.ba_reward_closed", "note.ba_download_ok", "note.waited_for_pc",
              "note.client_update_waited", "note.window_resized",
              "note.ww_restarted", "note.ww_downloaded")  # notes that don't mean a problem


QUIET_NOTES = ("note.hyp_closed",)   # run-level notes that are only told, not worth a look


@dataclass
class TaskResult:
    key: str              # raw task name from the tool's log (or our own id)
    status: str           # one of the constants above
    detail: str = ""      # language-neutral extra info, e.g. "3/3" or "x4"
    new: bool = False     # task the label table doesn't know yet
    redone: bool = False  # run again on its own after the other games (Endfield)
    first: str = ""       # a redone task's status in the first run
    first_detail: str = ""


@dataclass
class GameReport:
    game: str
    tasks: list = field(default_factory=list)
    notes: list = field(default_factory=list)   # (string key, params) pairs
    seconds: float = 0                          # how long the tool ran, not counting waits
    screenshot: str = ""                        # the screen before cleanup, kept if it went badly
    failure_shots: list = field(default_factory=list)  # (task key, path): taken as a task failed
    labels: dict = field(default_factory=dict)  # {task key: {lang: name}} from the tool itself

    def label(self, key, lang):
        """A task's display name: ours if we have one, else the tool's own, else its key."""
        ours = task_label(self.game, key, lang)
        if ours != key:
            return ours
        theirs = self.labels.get(key, {})
        return theirs.get(lang) or theirs.get("en") or key

    def add(self, key, status, detail="", new=False):
        self.tasks.append(TaskResult(key, status, detail, new))

    def note(self, key, **params):
        self.notes.append((key, params))


# A task that ran more than once in one run and failed some of those times, as
# "<failed>/<ran> runs": not a count of things done, so it is spelt out
FAILED_RUNS = re.compile(r"^(\d+)/(\d+) runs$")


POINTS_DETAIL = re.compile(r"^points (\d+)(\+?)$")   # "+": a floor, more was earned after the reading


def detail_text(detail, lang):
    m = FAILED_RUNS.match(detail or "")
    if m:
        return t(lang, "detail.failed_runs", failed=int(m.group(1)), ran=int(m.group(2)))
    m = POINTS_DETAIL.match(detail or "")
    if m:
        return t(lang, "detail.points_more" if m.group(2) else "detail.points", points=int(m.group(1)))
    if f"detail.{detail}" in STRINGS.get(lang, STRINGS["en"]):
        return t(lang, f"detail.{detail}")
    return detail


def status_text(status, detail, lang):
    text = t(lang, f"status.{status}")
    return f"{text} ({detail_text(detail, lang)})" if detail else text


def redo_lines(report, lang):
    """One line per redone task: its first result, then the redo's ("Delivery jobs: ❌ Failed
    (1/3) → ❌ Failed (2/3)"). Reports from before the first result was kept list nothing."""
    sep = ": " if lang == "en" else "："
    return [f"  · {report.label(task.key, lang)}{sep}"
            f"{status_text(task.first, task.first_detail, lang)} → "
            f"{status_text(task.status, task.detail, lang)}"
            for task in report.tasks if task.redone and task.first]


def minutes_of(report):
    """How long the game took, in whole minutes: what the tool said if it said, else how long
    Gachashift ran it (at least 1). None when not known."""
    for key, params in report.notes:
        if key == "note.finished":
            return params.get("minutes")
    return max(1, round(report.seconds / 60)) if report.seconds else None


def duration_text(minutes, lang):
    hours, rest = divmod(int(minutes), 60)
    return (t(lang, "time.hours", h=hours, m=f"{rest:02d}") if hours
            else t(lang, "time.minutes", m=rest))


def total_line(reports, lang, now=None):
    """"⏱️ 6 games · 2 h 05 min · done at 06:10", or "" without times."""
    games = [r for r in reports if r.game != "system"]
    minutes = sum(round(r.seconds / 60) for r in games)
    if not games or not minutes:
        return ""
    now = now or datetime.datetime.now()
    return t(lang, "report.total", n=len(games), time=duration_text(minutes, lang),
             at=now.strftime("%H:%M"))


def render_game(report, lang):
    lines = [f"『{game_name(report.game, lang)}』"]
    for task in report.tasks:
        label = report.label(task.key, lang)
        if task.new:
            label += " " + t(lang, "note.new_task")
        if task.redone:
            label += " 🔁"
        status = status_text(task.status, task.detail, lang)
        lines.append(f"{label}: {status}" if lang == "en" else f"{label}：{status}")
    for key, params in report.notes:
        # params that are themselves string keys (e.g. "hint.steam") get translated too
        params = {k: t(lang, v) if isinstance(v, str) and v.startswith("hint.") else v
                  for k, v in params.items()}
        lines.append(t(lang, key, **params))
        if key == "note.redid":
            lines.extend(redo_lines(report, lang))
    if report.game != "system" and report.seconds and not any(k == "note.finished" for k, _ in report.notes):
        # every game says how long it took; tools that report it themselves already did
        lines.append(t(lang, "note.took", time=duration_text(minutes_of(report), lang)))
    return "\n".join(lines)


def nothing_done(report):
    """True when no task in the game got done and the tool didn't say it finished."""
    if any(task.status in SUCCESS for task in report.tasks):
        return False
    return not any(key in ("note.finished", "note.quick_exit") for key, _ in report.notes)


def outcome(report):
    """"ok" (nothing to look at), "fail" (nothing got done) or "warn" (something in between)."""
    if nothing_done(report):
        return "fail"
    clean = (all(task.status in CLEAN for task in report.tasks)
             and all(key in INFO_NOTES for key, _ in report.notes))
    return "ok" if clean else "warn"


def short_name(game, lang):
    """Game name without its emoji, for sentences."""
    name = game_name(game, lang)
    return name.split(" ", 1)[1] if " " in name and not name[0].isalnum() else name


def actions(report, lang):
    """What the player has to do by hand after this game's run, one sentence each."""
    found = _actions(report, lang)
    if any(key == "note.launcher_asks" for key, _ in report.notes):
        # what its launcher asked says more than "the update didn't finish"
        game = short_name(report.game, lang)
        general = t(lang, "action.update_failed", game=game)
        found = [t(lang, "action.launcher_asks", game=game)] + [line for line in found if line != general]
    return found


def _actions(report, lang):
    if report.game == "system":
        return []  # these notes speak for themselves at the top of the report
    game = short_name(report.game, lang)
    if outcome(report) != "ok" and any(key == "note.update_failed" for key, _ in report.notes):
        return [t(lang, "action.update_failed", game=game)]
    if outcome(report) != "ok" and any(key == "note.maybe_update" for key, _ in report.notes):
        return [t(lang, "action.update_client", game=game)]
    for key, params in report.notes:
        if key == "note.client_outdated":
            return [t(lang, "action.client_outdated", game=game, **params)]
        if key == "note.cut_for_limit":
            return [t(lang, "action.cut_for_limit", game=game)]
        if key == "note.update_run_ending":
            return [t(lang, "action.update_unfinished", game=game)]
        if key == "note.terms":
            return [t(lang, "action.accept_terms", game=game)]
        if key == "note.maintenance":
            return [t(lang, "action.maintenance", game=game)]
        if key == "note.ww_still_downloading":
            return [t(lang, "action.finish_download", game=game)]
    if outcome(report) == "fail":
        missing = any("missing settings" in str(p.get("error", "")) for _, p in report.notes)
        return [t(lang, "action.setup" if missing else "action.nothing_done", game=game)]
    found = []
    if any(key.startswith("tool.") for key, _ in report.notes):
        found.append(t(lang, "action.tool_settings", game=game))
    if any(key == "note.bgi_bag_full" for key, _ in report.notes):
        found.append(t(lang, "action.genshin_bag_full", game=game))
    zipline = next((params for key, params in report.notes if key == "note.endfield_zipline"), None)
    for task in report.tasks:
        if task.status != FAIL:
            continue
        if zipline is not None and task.key in ("DeliveryJobsMain", "SeizeDeliveryJobs"):
            # one delivery in the way of both tasks: said once, with what to do about it
            line = t(lang, "action.endfield_zipline", game=game, **zipline)
            if line not in found:
                found.append(line)
            continue
        # a few failures have a known fix; the rest get the general sentence
        special = f"action.{report.game}.{task.key}"
        if special in STRINGS.get(lang, {}) or special in STRINGS["en"]:
            found.append(t(lang, special, game=game))
        else:
            found.append(t(lang, "action.task_failed", game=game,
                           task=report.label(task.key, lang)))
    return found


# The row that says how far the day got, kept in the short report even when it's fine
PROGRESS_ROWS = {"endfield": "DailyRewardStart", "wuthering": "daily", "zzz": "活跃度奖励",
                 "genshin": "commissions", "starrail": "daily"}


def progress_row(report):
    """The game's day-progress row (activity full, 110 points, 500/500, 4/4), or None."""
    key = PROGRESS_ROWS.get(report.game)
    return next((task for task in report.tasks if task.key == key and task.detail), None)


def render_compact(report, lang, progress=True):
    """A game where everything is fine takes one line; otherwise only the tasks that need a
    look are listed, with a count of the rest. progress: the day's progress stays in either
    way (the General page's "Keep each game's daily progress")."""
    if report.game == "system" or outcome(report) != "ok":
        if report.game == "system":
            return render_game(report, lang)
        shown = progress_row(report) if progress else None
        listed = [task for task in report.tasks if task.status not in CLEAN or task is shown]
        rest = len(report.tasks) - len(listed)
        lines = render_game(GameReport(report.game, listed, report.notes, report.seconds), lang).split("\n")
        if rest:
            # the count goes right after the listed tasks, before the notes
            lines.insert(1 + len(listed), t(lang, "compact.rest_done", n=rest))
        return "\n".join(lines)
    notes = dict(report.notes)
    if len(report.tasks) == 1:
        # one task: show it on the same line, so details like "(max)" stay visible
        line = render_game(GameReport(report.game, report.tasks), lang).replace("\n", "")
    else:
        line = f"『{game_name(report.game, lang)}』" + (
            t(lang, "compact.all_done", n=len(report.tasks)) if report.tasks
            else t(lang, "compact.done"))
        shown = progress_row(report) if progress else None
        if shown:
            line += t(lang, "compact.progress", task=report.label(shown.key, lang),
                      detail=detail_text(shown.detail, lang))
    minutes = minutes_of(report)
    if minutes:
        line += t(lang, "compact.took", time=duration_text(minutes, lang))
    if any(key in notes for key in ("note.retried", "note.retried_rest", "note.retried_after_update",
                                    "note.redid", "note.ww_restarted")):
        line += t(lang, "compact.retried")
    if "note.tool_updated_to" in notes:
        line += t(lang, "compact.tool_updated_to", **notes["note.tool_updated_to"])
    elif "note.tool_updated" in notes:
        line += t(lang, "compact.tool_updated", **notes["note.tool_updated"])
    if "note.bgi_scripts" in notes:
        line += t(lang, "compact.bgi_scripts", **notes["note.bgi_scripts"])
    if "note.updated" in notes or "note.updated_to" in notes or "note.updated_to_in" in notes:
        line += t(lang, "compact.updated")
    if "note.baas_restarted" in notes:
        line += t(lang, "compact.restarted", task=notes["note.baas_restarted"]["task"])
    return line


def render_all(reports, lang, compact=False, every_task=False, progress=True, known=()):
    """The whole report. compact: the version sent to phones, with what needs the player
    first; the full one goes to the run log (History). every_task: the phone version still
    lists every task, rather than "the other 14 done" (General: "List every task").
    known: the known issues this run ran into (knownissues.for_run), explained before the
    games so a mark that only the tool's author can fix isn't taken for something to do."""
    total = total_line(reports, lang)
    from .knownissues import report_lines
    told = ["\n".join(report_lines(known, lang))] if known else []
    if not compact:
        return "\n\n".join(([total] if total else []) + told + [render_game(r, lang) for r in reports])
    todo = [line for r in reports for line in actions(r, lang)]
    head = (t(lang, "actions.title") + "\n" + "\n".join(f"• {line}" for line in todo)
            if todo else t(lang, "actions.none"))
    if total:
        head = total + "\n\n" + head
    games = [render_game(r, lang) if every_task else render_compact(r, lang, progress) for r in reports]
    return "\n\n".join([head] + told + games)


def chunks_of(text, limit):
    """text split between lines into pieces of at most limit characters."""
    pieces, current = [], ""
    for line in text.splitlines():
        line = line[:limit]
        if current and len(current) + len(line) + 1 > limit:
            pieces.append(current)
            current = line
        else:
            current = f"{current}\n{line}" if current else line
    if current.strip():
        pieces.append(current)
    return pieces


def send_telegram(token, chat_id, reports, lang, every_task=False, progress=True, known=()):
    """Send the report; fall back to plain text if Telegram rejects the HTML. A message holds
    4096 characters, so a long report (every task listed) goes as several."""
    title = t(lang, "report.title", date=datetime.datetime.now().strftime("%m-%d"))
    body = render_all(reports, lang, compact=True, every_task=every_task, progress=progress, known=known)
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    sent = True
    for i, piece in enumerate(chunks_of(body, 3800)):
        text = (f"<b>{html.escape(title)}</b>\n\n" if i == 0 else "") + html.escape(piece)
        try:
            r = requests.post(url, json={"chat_id": chat_id, "text": text, "parse_mode": "HTML"}, timeout=15)
            if not r.ok:
                plain = html.unescape(re.sub(r"</?b>", "", text))
                sent = requests.post(url, json={"chat_id": chat_id, "text": plain}, timeout=15).ok and sent
        except requests.exceptions.RequestException as e:
            print(f"Telegram failed: {type(e).__name__}")
            return False
    return sent


def send_text(cfg, text):
    """Send one plain message to every channel that is turned on (used when there is no
    report to send, e.g. after a crash). Never raises: it may run while handling an error."""
    tg, dc = cfg.get("telegram", {}), cfg.get("discord", {})
    try:
        if tg.get("enabled") and tg.get("bot_token") and tg.get("chat_id"):
            requests.post(f"https://api.telegram.org/bot{tg['bot_token']}/sendMessage",
                          json={"chat_id": tg["chat_id"], "text": text}, timeout=15)
        if dc.get("enabled") and dc.get("webhook_url"):
            requests.post(dc["webhook_url"], json={"content": text[:2000]}, timeout=15)
    except Exception as e:
        print(f"Could not send the message: {type(e).__name__}")


def send_photos(cfg, photos):
    """Send (caption, image path) pairs to every channel that is turned on, after the report.
    Never raises: a picture that can't be sent mustn't stop the run from finishing."""
    tg, dc = cfg.get("telegram", {}), cfg.get("discord", {})
    for caption, path in photos:
        try:
            if tg.get("enabled") and tg.get("bot_token") and tg.get("chat_id"):
                with open(path, "rb") as f:
                    requests.post(f"https://api.telegram.org/bot{tg['bot_token']}/sendPhoto",
                                  data={"chat_id": tg["chat_id"], "caption": caption},
                                  files={"photo": f}, timeout=60)
            if dc.get("enabled") and dc.get("webhook_url"):
                with open(path, "rb") as f:
                    requests.post(dc["webhook_url"], data={"payload_json": json.dumps({"content": caption})},
                                  files={"file": (os.path.basename(path), f, "image/jpeg")}, timeout=60)
        except Exception as e:
            print(f"Could not send the screenshot: {type(e).__name__}")


# Discord card colours: everything fine, something to look at, something didn't get done
CARD_OK, CARD_WARN, CARD_FAIL = 0x7BD3A0, 0xE8C27C, 0xEF7D7D


def card_colour(reports):
    """The colour of the worst result: red if any game got nothing done, yellow for anything
    else worth a look (including notes such as a stop or the lock screen), green otherwise."""
    games = [r for r in reports if r.game != "system"]
    if any(outcome(r) == "fail" for r in games):
        return CARD_FAIL
    if any(outcome(r) != "ok" for r in games) or any(
            key not in QUIET_NOTES for r in reports if r.game == "system" for key, _ in r.notes):
        return CARD_WARN
    return CARD_OK


def discord_cards(reports, lang, limit=4000, every_task=False, progress=True, known=()):
    """The report as Discord embeds (one per message), coloured by card_colour. A card holds
    up to 4096 characters, so a long report is split between lines over several cards."""
    title = t(lang, "report.title", date=datetime.datetime.now().strftime("%m-%d"))
    colour = card_colour(reports)
    chunks = chunks_of(render_all(reports, lang, compact=True, every_task=every_task, progress=progress,
                                  known=known), limit)
    cards = [{"description": chunk, "color": colour} for chunk in chunks]
    if cards:
        cards[0]["title"] = title
    return cards


def send_discord(webhook_url, reports, lang, every_task=False, progress=True, known=()):
    """Send the report to a Discord channel through a webhook, as coloured cards."""
    try:
        for card in discord_cards(reports, lang, every_task=every_task, progress=progress, known=known):
            r = requests.post(webhook_url, json={"embeds": [card]}, timeout=15)
            if not r.ok:
                print(f"Discord failed: HTTP {r.status_code}")
                return False
        return True
    except requests.exceptions.RequestException as e:
        print(f"Discord failed: {type(e).__name__}")
        return False
