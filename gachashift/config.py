"""Settings live in config.json next to the program (git-ignored, holds the Telegram token).
The App edits this file; the command line just reads it.

On first run, an existing .env from the old pagent.py is migrated automatically.
"""

import copy
import datetime
import json
import os
import shutil
import sys
from pathlib import Path

ALL_DAYS = [0, 1, 2, 3, 4, 5, 6]  # Monday = 0

DEFAULT_CONFIG = {
    "language": "en",            # app language
    "report_language": "en",     # Telegram / console report language
    # remote: answer /status, /stop, /run ... from that chat (remote.py)
    "telegram": {"enabled": False, "bot_token": "", "chat_id": "", "remote": False},
    # remote: answer the same commands in one channel, through a bot of the player's own
    "discord": {"enabled": False, "webhook_url": "", "bot_token": "", "channel_id": "", "remote": False},
    "options": {
        "mute": True,            # mute while running, restore afterwards
        "dim_screen": False,     # darken the screen during the scheduled run, restore afterwards
        "dim_level": 30,         # screen brightness (%) while darkened
        "dim_manual": False,     # also darken a full run started from the Run page
        "shutdown": True,        # shut the PC down when everything is done
        "screen_off_after": False,  # with shutdown off: turn the screens off when the scheduled run is done
        "check_updates": True,   # ask GitHub for a newer release when the app opens
        "screenshots": True,     # send a screenshot of a game that didn't go well
        "report_every_task": False,  # the phone report lists every task, not "the other 14 done"
        "report_progress": True,     # ...and when it doesn't, each game's day progress stays in
        "game_news": True,       # tell the phone about pre-downloads and maintenance (news.py)
        "known_issues": True,    # tell of problems only a tool's author can fix (knownissues.py)
        "overlay": True,         # a small see-through window with the game and log while running
        "live_message": True,    # a quiet Telegram / Discord message edited as each game runs
        "update_games": False,   # check for and run client updates first (updater.py)
        # someone at the PC when the schedule fires (busy.py has what each one does)
        "busy_check": True, "busy_input_minutes": 2, "busy_fullscreen": True, "busy_sound": True,
        "busy_countdown": 60, "busy_no_answer": "later", "busy_every": 15,
        "busy_latest_hours": 3, "busy_at_latest": "ask", "busy_notify": True,
    },
    "appearance": {
        "accent": "#F4B860",
        "theme": "navy",         # one of theme.PALETTES: navy, graphite, mocha, ocean, paper, sky
        "background": "",        # an image on this PC, or empty for a plain background
        "panel_opacity": 82,     # 30-100: how solid the panels are over the background
        "game_images": {},       # game id -> image on this PC
        "game_image_focus": {},  # game id -> [x, y] from 0 to 1: the part of the image kept in view
    },
    "setup": {"test_run_done": False, "skip_telegram": False},
    "order": [],                 # game ids in the order they run; empty = the default order
    "games": {
        "endfield": {"enabled": False, "days": ALL_DAYS,
                     "maaend_path": "", "log_dir": "", "game_path": "", "via_steam": False},
        "arknights": {"enabled": False, "days": ALL_DAYS,
                      "maa_path": "", "maa_log": "", "game_exe": "Arknights.exe", "game_path": ""},
        "wuthering": {"enabled": False, "days": ALL_DAYS, "steam_client": False,
                      "okww_path": "", "log_path": "", "task": "DailyTask", "game_path": "",
                      "steam_appid": "3513350", "launcher_exe": "launcher_main.exe",
                      "start_button": [0.85, 0.86], "restart_after_update": True},
        "bluearchive": {"enabled": False, "days": ALL_DAYS, "wait_for_reset": True,
                        "baas_dir": "", "baas_exe": "", "launcher_path": "", "game_path": "",
                        "start_button": [0.852, 0.859]},
        "zzz": {"enabled": False, "days": ALL_DAYS, "wait_for_reset": True,
                "server": "asia",          # asia / america / europe
                "client": "official",      # official / steam
                "od_dir": "", "game_path": "", "steam_appid": "4162040",
                "launcher_exe": "HYP.exe", "start_button": [0.85, 0.86]},
        "starrail": {"enabled": False, "days": ALL_DAYS, "wait_for_reset": True,
                     "server": "asia",         # asia / america / europe
                     "m7_path": "",            # March7th Assistant.exe
                     "game_path": "",          # StarRail.exe (March7th Assistant starts it)
                     "time_limit": 240},       # minutes before the run is ended
        "genshin": {"enabled": False, "days": ALL_DAYS, "wait_for_reset": True,
                    "server": "asia",          # asia / america / europe
                    "bgi_path": "", "onedragon_config": "默认配置", "game_path": ""},
    },
}
# Each game's "try once more when nothing got done" switch (see runner.needs_retry). Off for
# Endfield: its tasks carry over between days (an unfinished delivery blocks the next day's
# hand-ins), so a second run there is better left to the player.
for _gid, _game in DEFAULT_CONFIG["games"].items():
    _game["retry"] = _gid != "endfield"
# Endfield instead runs again only the tasks that didn't finish (runner.second_try)
DEFAULT_CONFIG["games"]["endfield"]["redo_failed"] = True


def app_dir():
    """Folder of the .exe when frozen by PyInstaller, otherwise the project folder."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent


CONFIG_PATH = app_dir() / "config.json"


def _merge(defaults, saved):
    """Fill in keys added in newer versions without touching the user's values."""
    out = copy.deepcopy(defaults)
    for key, value in saved.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


def load_config(path=CONFIG_PATH):
    path = Path(path)
    if path.exists():
        with open(path, encoding="utf-8") as f:
            return _merge(DEFAULT_CONFIG, json.load(f))
    cfg = migrate_from_env(path.with_name(".env"))
    if cfg:
        save_config(cfg, path)
        print(f"Migrated settings from .env to {path.name}")
        return cfg
    return copy.deepcopy(DEFAULT_CONFIG)


BACKUPS_KEPT = 5


def backup_config(path, today=None):
    """Before the first save of a day, copy the settings as they are to
    config.backup-<date>.json beside them, and keep the newest few. Whatever goes wrong with
    the settings later (4 Dec: a demo wrote its made-up ones over the real file), the ones
    from before that day are still there."""
    path = Path(path)
    today = today or datetime.date.today()
    copy_to = path.with_name(f"{path.stem}.backup-{today:%Y-%m-%d}{path.suffix}")
    try:
        if not path.exists() or copy_to.exists():
            return
        shutil.copy2(path, copy_to)
        old = sorted(path.parent.glob(f"{path.stem}.backup-*{path.suffix}"))[:-BACKUPS_KEPT]
        for stale in old:
            stale.unlink()
    except OSError as e:
        print(f"Settings not backed up: {e}")


def save_config(cfg, path=CONFIG_PATH):
    backup_config(path)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


def migrate_from_env(env_path):
    """Build a config from the old pagent.py .env, so existing setups keep working."""
    if not Path(env_path).exists():
        return None
    try:
        from dotenv import dotenv_values
    except ImportError:
        return None
    env = dotenv_values(env_path)
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    off = lambda key: bool(env.get(key)) and os.path.exists(env[key])
    g = cfg["games"]

    if env.get("TG_BOT_TOKEN"):
        cfg["telegram"] = {"enabled": True, "bot_token": env["TG_BOT_TOKEN"],
                           "chat_id": env.get("TG_CHAT_ID", "")}
    if env.get("MAA_END_PATH"):
        g["endfield"].update(enabled=True, maaend_path=env["MAA_END_PATH"],
                             log_dir=env.get("MAA_LOG_DIR", ""))
    if env.get("MAA_ARK_PATH"):
        g["arknights"].update(enabled=not off("ARK_SWITCH_FILE"), maa_path=env["MAA_ARK_PATH"],
                              maa_log=env.get("MAA_ARK_LOG", ""))
    if env.get("OK_WW_PATH"):
        g["wuthering"].update(enabled=not off("WW_SWITCH_FILE"), okww_path=env["OK_WW_PATH"],
                              log_path=env.get("WW_LOG_PATH", ""))
    if env.get("BAAS_DIR"):
        g["bluearchive"].update(enabled=not off("BA_SWITCH_FILE"), baas_dir=env["BAAS_DIR"],
                                baas_exe=env.get("BAAS_EXE", ""),
                                launcher_path=env.get("BA_LAUNCHER_PATH", ""))
    if env.get("ZZZ_OD_DIR"):
        g["zzz"].update(enabled=not off("ZZZ_SWITCH_FILE"), od_dir=env["ZZZ_OD_DIR"],
                        client="steam" if env.get("ZZZ_STEAM_APPID") else "official",
                        steam_appid=env.get("ZZZ_STEAM_APPID") or "4162040")
    return cfg
