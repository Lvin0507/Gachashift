"""Known issues: problems in a tool that only its author can fix, told while they last.

A tool sometimes breaks one step for a week or two (ok-ww 4.0 reporting a reward it had in
fact claimed), and until its author fixes it the morning report shows a mark nobody can do
anything about. known_issues.json, at the top of the repository, lists those: what the report
will show, and whether anything needs doing. The App shows the list once in a small window and
keeps a line on Home; the report explains the marks it knows about.

The list is read from GitHub (the main branch), so a new entry reaches every copy without a
new version of the program, and an entry taken out of the file is gone the next time anyone
looks. Without a connection the last list fetched is used, else the file beside the program.
An entry also stops showing by itself: after its "until" day, once the tool is at the
version in "fixed_in", or when the game is turned off.

Everything here is best effort: a list that can't be read is an empty one, never an error."""

import datetime
import json
import re

import requests

from .config import app_dir

URL = "https://raw.githubusercontent.com/Lvin0507/Gachashift/main/known_issues.json"
MAX_ISSUES = 12       # more than this is no longer a notice
MAX_TITLE = 90
MAX_TEXT = 420
LANGS = ("en", "zh")
ID = re.compile(r"^[a-z0-9][a-z0-9._-]{1,59}$")
DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
VERSION = re.compile(r"^v?\d+(?:\.\d+){0,3}$")
LINK = re.compile(r"^https://github\.com/[\w.-]+/[\w.-]+/(?:issues|pull|discussions|releases)/[\w./-]+$")


def bundled_file():
    """The list as it was when this copy of the program was made (or last pulled)."""
    return app_dir() / "known_issues.json"


def cache_file():
    """The list as GitHub last gave it."""
    return app_dir() / "known_issues_cache.json"


def seen_file():
    """The entries the small window has already shown."""
    return app_dir() / "known_issues_seen.json"


def _words(value, limit):
    """{"en": ..., "zh": ...} with both there, as plain one-paragraph text, or None."""
    if not isinstance(value, dict):
        return None
    out = {}
    for lang in LANGS:
        text = value.get(lang)
        if not isinstance(text, str) or not text.strip():
            return None
        out[lang] = " ".join(text.split())[:limit]
    return out


def _day(value):
    if isinstance(value, str) and DAY.match(value):
        try:
            return datetime.date.fromisoformat(value).isoformat()
        except ValueError:
            pass
    return ""


def _version(value):
    return value if isinstance(value, str) and VERSION.match(value) else ""


def parse_issue(raw, games=None):
    """One entry as the rest of the program uses it, or None when it isn't a complete one.
    games: the game ids an entry may name (all of them when not given)."""
    if not isinstance(raw, dict):
        return None
    if games is None:
        from .i18n import GAME_NAMES
        games = [gid for gid in GAME_NAMES if gid != "system"]
    issue_id, game = raw.get("id"), raw.get("game") or ""
    title, text = _words(raw.get("title"), MAX_TITLE), _words(raw.get("text"), MAX_TEXT)
    if not (isinstance(issue_id, str) and ID.match(issue_id) and title and text):
        return None
    if game and game not in games:
        return None
    link = raw.get("link")
    task = raw.get("task")
    return {"id": issue_id, "game": game, "title": title, "text": text,
            "link": link if isinstance(link, str) and LINK.match(link) else "",
            "task": task if isinstance(task, str) and game else "",
            "since": _day(raw.get("since")), "until": _day(raw.get("until")),
            "tool_from": _version(raw.get("tool_from")) if game else "",
            "fixed_in": _version(raw.get("fixed_in")) if game else ""}


def parse(data, games=None):
    """The entries of a known_issues.json that are complete, in its order, each id once."""
    raw = data.get("issues") if isinstance(data, dict) else None
    found, ids = [], set()
    for entry in raw if isinstance(raw, list) else []:
        issue = parse_issue(entry, games)
        if issue and issue["id"] not in ids:
            ids.add(issue["id"])
            found.append(issue)
    return found[:MAX_ISSUES]


def read_file(path):
    """The list in a file, or None when there is no such file or it can't be read."""
    try:
        return parse(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return None


def fetch(get=requests.get, timeout=8):
    """The list on GitHub now, or None (offline, or what came back isn't the list). What came
    back is kept, for the next time there is no connection."""
    try:
        r = get(URL, timeout=timeout)
        if not r.ok:
            return None
        data = r.json()
        if not isinstance(data, dict) or not isinstance(data.get("issues"), list):
            return None
    except (requests.exceptions.RequestException, ValueError, AttributeError):
        return None
    try:
        cache_file().write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    except OSError as e:
        print(f"known issues: the list could not be kept ({e})")
    return parse(data)


def load(online=True, get=requests.get):
    """Every entry of the list: from GitHub, else as last fetched, else as it came with the
    program. Never raises."""
    try:
        found = fetch(get) if online else None
        if found is None:
            found = read_file(cache_file())
        if found is None:
            found = read_file(bundled_file())
        return found or []
    except Exception as e:   # a notice must never be in the way of the app or a run
        print(f"known issues not read: {type(e).__name__}: {e}")
        return []


def numbers(version):
    return tuple(int(n) for n in re.findall(r"\d+", str(version or "")))


def tool_version(gid, game_cfg):
    """The installed tool's version as numbers, () when it has none that can be compared
    (BAAS and OneDragon are a git commit) or it can't be read."""
    if gid in ("bluearchive", "zzz"):
        return ()
    try:
        from .toolupdate import read_version
        found = read_version(gid, game_cfg)
        label = getattr(found, "label", None)
        return numbers(label) if label and VERSION.match(str(label).strip()) else ()
    except Exception:
        return ()


def applies(issue, cfg, today=None, version=tool_version):
    """Whether an entry is worth telling on this PC today."""
    today = today or datetime.date.today()
    if issue["until"] and today.isoformat() > issue["until"]:
        return False
    gid = issue["game"]
    if not gid:
        return True
    game_cfg = cfg.get("games", {}).get(gid) or {}
    if not game_cfg.get("enabled"):
        return False
    if issue["tool_from"] or issue["fixed_in"]:
        have = version(gid, game_cfg)
        if have and issue["fixed_in"] and have >= numbers(issue["fixed_in"]):
            return False   # this PC already has the fix
        if have and issue["tool_from"] and have < numbers(issue["tool_from"]):
            return False   # ...or a version from before the problem
    return True


def active(cfg, online=True, today=None, get=requests.get, version=tool_version):
    """The entries that apply to this PC today. Never raises."""
    try:
        return [issue for issue in load(online, get) if applies(issue, cfg, today, version)]
    except Exception as e:
        print(f"known issues not checked: {type(e).__name__}: {e}")
        return []


def of_game(issues, gid):
    return [issue for issue in issues if issue["game"] == gid]


def in_report(issue, reports):
    """Whether this run's report has what the entry is about: its game ran, and when the entry
    names a task, that task's row is there with a mark on it."""
    from . import report as R
    if not issue["game"]:
        return any(rep.game != "system" for rep in reports)
    for rep in reports:
        if rep.game != issue["game"]:
            continue
        if not issue["task"]:
            return True
        if any(task.key == issue["task"] and task.status not in R.CLEAN for task in rep.tasks):
            return True
    return False


def for_run(cfg, reports, log=print, get=requests.get):
    """The entries this run's report should explain. Never raises, and asks nobody when no
    game ran."""
    try:
        if not any(rep.game != "system" for rep in reports):
            return []
        return [issue for issue in active(cfg, get=get) if in_report(issue, reports)]
    except Exception as e:
        log(f"known issues not added to the report: {type(e).__name__}: {e}")
        return []


def report_lines(issues, lang):
    """The report's known-issues block: a heading, then each entry on two lines."""
    from .i18n import t
    from .report import short_name
    if not issues:
        return []
    lines = [t(lang, "known.report_title")]
    for issue in issues:
        title = issue["title"].get(lang) or issue["title"]["en"]
        text = issue["text"].get(lang) or issue["text"]["en"]
        where = short_name(issue["game"], lang) if issue["game"] else "Gachashift"
        lines.append(t(lang, "known.report_line", game=where, title=title))
        lines.append("  " + text)
    return lines


# --- what the small window has shown ---------------------------------------------------------

def read_seen():
    try:
        data = json.loads(seen_file().read_text(encoding="utf-8"))
        return [str(i) for i in data] if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def unseen(issues):
    seen = set(read_seen())
    return [issue for issue in issues if issue["id"] not in seen]


def mark_seen(issues, keep=200):
    """Remember these as shown. An entry whose text changes enough to be told again gets a
    new id in the list."""
    seen = read_seen()
    seen += [issue["id"] for issue in issues if issue["id"] not in seen]
    try:
        seen_file().write_text(json.dumps(seen[-keep:]), encoding="utf-8")
    except OSError as e:
        print(f"known issues: could not remember what was shown ({e})")
