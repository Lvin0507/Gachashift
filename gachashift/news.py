"""Game news worth knowing before the morning run: a pre-download that has opened, and a
maintenance announced. Sent once each, as a short message before the games start, so a game
whose servers will be down can be left out with /skip <game>.

Only HoYoverse's games have a public source that says this: the HoYoPlay launcher's own API
(the one the global launcher asks). getGameBranches lists each game's current version and,
while a pre-download is open, the coming one; getGameContent has the launcher's news posts,
where the maintenance notices are. The field names follow Starward's client
(Scighost/Starward, src/Starward.Core/HoYoPlay). The other games' launchers have no stable
public equivalent, so for them the player hears of a maintenance from the game itself.

Anything that goes wrong here is printed and forgotten: news must never stop a run."""

import datetime
import json
import pathlib
import re

import requests

from .config import app_dir
from .i18n import t
from .report import short_name as game_name   # no emoji: the line has its own

HYP_API = "https://sg-hyp-api.hoyoverse.com/hyp/hyp-connect/api"
LAUNCHER_ID = "VYTpXlbWo8"   # the global HoYoPlay launcher
HOYO_GAMES = {"genshin": "gopR6Cufr3", "starrail": "4ziysqXOQ8", "zzz": "U5hbdsT9W7"}
LANGUAGES = {"en": "en-us", "zh": "zh-cn"}
# a launcher post about a maintenance or a pre-download, in the languages asked for
NEWS_TITLE = re.compile(r"maintenance|pre-?(?:download|install)|维护|維護|预下载|預下載", re.I)
NEW_POST_DAYS = 7      # the first time, only posts this recent are told
KEEP_POSTS = 300       # post ids remembered, so each is told once


def state_file():
    return app_dir() / "news.json"


def read_state():
    try:
        data = json.loads(state_file().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def write_state(state):
    try:
        state_file().write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    except OSError as e:
        print(f"could not save the game news state: {e}")


def _data(response):
    body = response.json() if response.ok else {}
    if not isinstance(body, dict) or body.get("retcode") not in (0, None):
        raise ValueError(f"HoYoPlay answered {body.get('retcode') if isinstance(body, dict) else '?'}")
    return body.get("data") or {}


def branch_versions(gids, branch_name, get=requests.get):
    """{game id: version} HoYoPlay has for this branch: "main" (what is out now) or
    "pre_download" (what is coming, while its pre-download is open)."""
    params = [("launcher_id", LAUNCHER_ID), ("language", "en-us")]
    params += [("game_ids[]", HOYO_GAMES[g]) for g in gids]
    data = _data(get(f"{HYP_API}/getGameBranches", params=params, timeout=10))
    by_hyp_id = {hyp: gid for gid, hyp in HOYO_GAMES.items()}
    found = {}
    for branch in data.get("game_branches") or []:
        if not isinstance(branch, dict):
            continue
        gid = by_hyp_id.get((branch.get("game") or {}).get("id"))
        coming = branch.get(branch_name)
        if gid in gids and isinstance(coming, dict) and coming.get("tag"):
            found[gid] = str(coming["tag"])
    return found


def predownloads(gids, get=requests.get):
    """{game id: coming version} for each game whose pre-download is open."""
    return branch_versions(gids, "pre_download", get)


def numbers(version):
    return tuple(int(n) for n in re.findall(r"\d+", str(version)))


def installed_version(game_path):
    """The version HoYoPlay installed: it keeps it in config.ini, next to the game's exe."""
    try:
        text = (pathlib.Path(game_path).parent / "config.ini").read_text(encoding="utf-8", errors="replace")
    except (OSError, TypeError):
        return None
    found = re.search(r"^game_version=([\d.]+)", text, re.M)
    return found.group(1) if found else None


def client_outdated(gid, game_path, get=requests.get):
    """(installed, current version) when a game installed through the global HoYoPlay is older
    than what HoYoPlay has out now, else None (also when either can't be read)."""
    installed = installed_version(game_path)
    if not installed:
        return None
    try:
        current = branch_versions([gid], "main", get).get(gid)
    except (AttributeError, TypeError, ValueError, requests.exceptions.RequestException) as e:
        print(f"{gid}: client version not checked ({type(e).__name__})")
        return None
    if current and numbers(installed) < numbers(current):
        return installed, current
    return None


def posts(gid, lang, get=requests.get):
    """The launcher's news posts for one game: [{id, title, link, date}]."""
    params = {"launcher_id": LAUNCHER_ID, "language": LANGUAGES.get(lang, "en-us"),
              "game_id": HOYO_GAMES[gid]}
    data = _data(get(f"{HYP_API}/getGameContent", params=params, timeout=10))
    found = (data.get("content") or {}).get("posts") or []
    return [p for p in found if isinstance(p, dict) and p.get("id") and p.get("title")]


def post_age_days(date_text, today):
    """Days since a post's date ("12/01" or "2026-12-01"), or None when it can't be read."""
    m = re.match(r"^(?:(\d{4})[-/])?(\d{1,2})[-/](\d{1,2})$", str(date_text or "").strip())
    if not m:
        return None
    year = int(m.group(1) or today.year)
    try:
        day = datetime.date(year, int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None
    if not m.group(1) and day > today:
        day = day.replace(year=year - 1)   # "12/30" read in January
    return (today - day).days


def news(cfg, lang, get=requests.get, today=None, state=None):
    """(lines to send, new state). Each pre-download version and each post is told once."""
    today = today or datetime.date.today()
    state = dict(state if state is not None else read_state())
    told_pre = dict(state.get("predownload") or {})
    seen = list(state.get("posts") or [])
    first_look = set(state.get("looked") or [])
    gids = [g for g in HOYO_GAMES if cfg.get("games", {}).get(g, {}).get("enabled")]
    lines = []
    if not gids:
        return lines, state
    try:
        for gid, version in predownloads(gids, get).items():
            if told_pre.get(gid) != version:
                told_pre[gid] = version
                lines.append(t(lang, "news.predownload", game=game_name(gid, lang), version=version))
    except (requests.exceptions.RequestException, ValueError, TypeError, AttributeError) as e:
        print(f"game news: pre-downloads not checked ({type(e).__name__}: {e})")
    for gid in gids:
        try:
            found = posts(gid, lang, get)
        except (requests.exceptions.RequestException, ValueError, TypeError, AttributeError) as e:
            print(f"game news: {gid} posts not checked ({type(e).__name__}: {e})")
            continue
        for post in found:
            key = f"{gid}:{post['id']}"
            if key in seen:
                continue
            seen.append(key)
            if not NEWS_TITLE.search(str(post["title"])):
                continue
            age = post_age_days(post.get("date"), today)
            if gid not in first_look and (age is None or age > NEW_POST_DAYS):
                continue   # the first look at a game: old posts aren't news
            date = f" ({post['date']})" if post.get("date") else ""
            lines.append(t(lang, "news.post", game=game_name(gid, lang), title=str(post["title"]).strip(),
                           date=date, link=str(post.get("link") or "")).rstrip())
        first_look.add(gid)
    state.update(predownload=told_pre, posts=seen[-KEEP_POSTS:], looked=sorted(first_look))
    return lines, state


def send_news(cfg, lang, log=print, get=requests.get):
    """Tell Telegram / Discord what's new, once, before the games start."""
    try:
        before = read_state()
        lines, state = news(cfg, lang, get, state=before)
    except Exception as e:   # never in the way of the run
        log(f"game news not checked: {type(e).__name__}: {e}")
        return []
    if state != before:
        write_state(state)
    if lines:
        text = t(lang, "news.head") + "\n" + "\n".join(lines) + "\n" + t(lang, "news.skip_hint")
        log(text)
        try:
            from .report import send_text
            send_text(cfg, text)
        except Exception as e:
            log(f"game news not sent: {type(e).__name__}")
    return lines
