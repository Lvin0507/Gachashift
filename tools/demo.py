"""Open the app with made-up data, for screenshots:  py -3 tools\\demo.py [--lang en] [--theme navy] [--running] [--known-issues]

Everything it shows lives in a temporary folder: a default config with all seven games on,
pretend tools (so each game's task list has something in it), a last run for Home and a log
for History. Your own config.json, pictures and paths are never read or written, the buttons
that would start a run, change the schedule or touch Windows do nothing, and nothing is sent
to Telegram or Discord. --running shows the Run page as it looks in the middle of a run.
--known-issues shows the entries of known_issues.json as a new one is told: the small window
and Home's line (GitHub isn't asked; the file beside the program is read)."""

import argparse
import copy
import datetime
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from gachashift import config  # noqa: E402

# C:\Users\Public when there is one: a path opened in a screenshot then has no user name in it
PUBLIC = os.environ.get("PUBLIC") or ""
HOME = Path(tempfile.mkdtemp(prefix="gachashift-demo-", dir=PUBLIC if os.path.isdir(PUBLIC) else None))
config.app_dir = lambda: HOME   # before anything else is imported: every module takes it from here
# The settings file's path was worked out when config was imported, and load_config and
# save_config carry it as their default. Without these three lines the demo saved its made-up
# settings over the real config.json (4 Dec).
config.CONFIG_PATH = HOME / "config.json"
config.load_config.__defaults__ = (config.CONFIG_PATH,)
config.save_config.__defaults__ = (config.CONFIG_PATH,)
REAL_CONFIG = ROOT / "config.json"


def real_config_untouched(before):
    """The demo's promise, checked rather than assumed: the real settings file is the same
    bytes (or as absent) as when the demo started."""
    return before == (REAL_CONFIG.read_bytes() if REAL_CONFIG.exists() else None)


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data if isinstance(data, str) else json.dumps(data, ensure_ascii=False, indent=2),
                    encoding="utf-8")
    return str(path)


def pretend_tools(cfg):
    """A folder per tool with just the files the Games page reads its task list from."""
    tools, games = HOME / "tools", cfg["games"]

    maaend = tools / "MaaEnd"
    names = [("DijiangRewards", "基建任务", "Dijiang rewards", True), ("SellProduct", "据点交易", "Outpost trading", True),
             ("CreditShoppingN2", "信用点购物", "Credit shopping", True), ("DeliveryJobs", "转交委托", "Delivery jobs", True),
             ("EnvironmentMonitoring", "环境监测", "Environment monitoring", True),
             ("VisitFriends", "拜访好友", "Visit friends", True), ("GiftOperator", "赠送干员礼物", "Gift operators", False),
             ("DailyRewards", "日常奖励领取", "Daily rewards", True)]
    write(maaend / "interface.json", {"task": [{"name": n, "entry": n + "Main"} for n, _, _, _ in names]})
    write(maaend / "locales" / "interface" / "zh_cn.json", {f"task.{n}.label": zh for n, zh, _, _ in names})
    write(maaend / "locales" / "interface" / "en_us.json", {f"task.{n}.label": en for n, _, en, _ in names})
    write(maaend / "config" / "mxu-MaaEnd.json", {
        "settings": {"autoStartInstanceId": "a", "autoRunOnLaunch": True},
        "instances": [{"id": "a", "name": "Daily", "tasks": [{"taskName": n, "enabled": on} for n, _, _, on in names]}]})
    games["endfield"]["maaend_path"] = write(maaend / "MaaEnd.exe", "")

    maa = tools / "MAA"
    queue = [("StartUp", True), ("Recruit", True), ("Infrast", True), ("Mall", True), ("Fight", True), ("Award", True),
             ("Roguelike", False), ("Reclamation", False)]
    write(maa / "config" / "gui.new.json", {"Current": "Default", "Configurations": {"Default": {
        "TaskQueue": [{"Name": "", "IsEnable": on, "TaskType": kind} for kind, on in queue]}}})
    games["arknights"]["maa_path"] = write(maa / "MAA.exe", "")

    okww = tools / "ok-ww"
    log = write(okww / "data" / "apps" / "ok-ww" / "working" / "logs" / "ok-ww.log", "")
    write(okww / "data" / "apps" / "ok-ww" / "working" / "configs" / "DailyTask.json", {
        "Which to Farm": "Tacet Suppression", "Farm Nightmare Nest for Daily Echo": True,
        "Use Echo Box for Daily Echo": False, "Additional Tasks to Run After Daily Task": ["Check Weekly Garden"]})
    games["wuthering"].update(okww_path=write(okww / "ok-ww.exe", ""), log_path=log, task="DailyTask")

    baas = tools / "BAAS"
    write(baas / "config" / "1" / "config.json", {"autostart": True, "name": "JP"})
    events = [("カフェ", "cafe_reward", True), ("スケジュール", "lesson", True), ("グループ", "group", True),
              ("メール", "mail", True), ("ショップ", "common_shop", True), ("戦術対抗戦", "arena", True),
              ("クラフト", "create", False), ("総力戦", "total_assault", True)]
    write(baas / "config" / "1" / "event.json", [
        {"event_name": name, "func_name": func, "enabled": on, "next_tick": 0} for name, func, on in events])
    games["bluearchive"].update(baas_dir=str(baas), baas_exe=write(baas / "BlueArchiveAutoScript.exe", ""))

    od = tools / "OneDragon"
    apps = [("email", "邮件", True), ("coffee", "咖啡店", True), ("scratch_card", "刮刮卡", True),
            ("charge_plan", "体力刷本", True), ("notorious_hunt", "恶名狩猎", True),
            ("engagement_reward", "活跃度奖励", True), ("city_fund", "丽都城募", True), ("lost_void", "迷失之地", False)]
    write(od / "config" / "one_dragon.yml", "instance_list:\n- idx: 1\n  name: '01'\n  active_in_od: true\n")
    write(od / "config" / "01" / "one_dragon" / "_group.yml",
          "app_list:\n" + "".join(f"- app_id: {a}\n  enabled: {str(on).lower()}\n" for a, _, on in apps))
    for app_id, name, _ in apps:
        write(od / "src" / "zzz_od" / "application" / app_id / f"{app_id}_const.py",
              f'APP_ID = "{app_id}"\nAPP_NAME = "{name}"\n')
    games["zzz"]["od_dir"] = str(od)

    m7 = tools / "March7thAssistant"
    write(m7 / "userdata" / "config.yaml", "power_enable: true\ndaily_enable: true\nactivity_enable: true\n"
          "reward_enable: true\nfight_enable: false\necho_of_war_enable: true\nuniverse_enable: false\n"
          "forgottenhall_enable: false\n")
    games["starrail"]["m7_path"] = write(m7 / "March7th Assistant.exe", "")

    bgi = tools / "BetterGI"
    write(bgi / "User" / "config.json", {})
    flow = [("领取邮件", True), ("合成树脂", True), ("自动秘境", True), ("每日委托", True), ("领取每日奖励", True),
            ("领取尘歌壶奖励", False)]
    write(bgi / "User" / "OneDragon" / "默认配置.json", {
        "TaskDefinitions": {str(i): name for i, (name, _) in enumerate(flow)},
        "TaskEnabledList": {str(i): on for i, (_, on) in enumerate(flow)}})
    games["genshin"]["bgi_path"] = write(bgi / "BetterGI.exe", "")


def last_run():
    """Yesterday morning as Home shows it: six games fine, one that needs a look."""
    now = datetime.datetime.now().replace(hour=5, minute=32).isoformat(timespec="minutes")
    rows = {"endfield": ("ok", 0, 9, 9, 2460, ["DailyRewardStart", "ok", "activity full"]),
            "arknights": ("ok", 0, 6, 6, 600, None),
            "wuthering": ("ok", 0, 7, 7, 780, ["daily", "ok", "points 110"]),
            "bluearchive": ("ok", 0, 14, 14, 840, None),
            "zzz": ("ok", 0, 8, 8, 420, ["活跃度奖励", "ok", "activity full"]),
            "genshin": ("check", 0, 5, 6, 1320, ["commissions", "warn", "3/4"]),
            "starrail": ("ok", 0, 6, 6, 480, ["daily", "ok", "500/500"])}
    results = {gid: {"time": now, "outcome": outcome, "failed": failed, "done": done, "tasks": tasks,
                     "seconds": seconds, "progress": progress}
               for gid, (outcome, failed, done, tasks, seconds, progress) in rows.items()}
    results["_run"] = {"time": now, "games": list(rows), "ok": 6, "seconds": sum(r[4] for r in rows.values())}
    return results


LOG = """[04:00:02] Gachashift v{version}: 7 games to run
[04:00:05] Endfield: starting MaaEnd
[04:41:10] Endfield: done, 9 of 9 tasks, activity full
[04:41:20] Arknights: starting MAA
[04:51:24] Arknights: done, 6 of 6 tasks
[04:51:40] Wuthering Waves: starting ok-ww
[05:04:48] Wuthering Waves: done, daily 110 points
[05:05:00] Blue Archive: starting BAAS
[05:19:07] Blue Archive: done, 14 of 14 tasks
[05:19:20] Zenless Zone Zero: starting OneDragon
[05:26:31] Zenless Zone Zero: done, activity full
[05:26:45] Genshin Impact: starting BetterGI
[05:31:02] Genshin Impact: commission 3 done, going to commission 4
"""


def running_now(lang):
    """A run that began 91 minutes ago, five games in and busy with the sixth."""
    since = datetime.datetime.now() - datetime.timedelta(minutes=91)
    at = lambda minutes: f"{since + datetime.timedelta(minutes=minutes):%H:%M}"   # noqa: E731
    done = [("endfield", 0, 41), ("arknights", 41, 10), ("wuthering", 51, 13), ("bluearchive", 65, 14), ("zzz", 79, 7)]
    games = [{"game": g, "state": "done", "at": at(start), "outcome": "ok", "minutes": m} for g, start, m in done]
    games += [{"game": "genshin", "state": "running", "at": at(86)}, {"game": "starrail", "state": "waiting"}]
    steps = [("Mail", "邮件", "done"), ("Craft condensed resin", "合成浓缩树脂", "done"),
             ("Domains (resin)", "秘境（树脂）", "done"), ("Daily commissions", "每日委托", "running"),
             ("Commission reward", "委托奖励", "waiting"), ("Expeditions", "探索派遣", "waiting")]
    tasks = {"game": "genshin", "rows": [{"state": state, "names": {"en": en, "zh": zh}, "detail": None}
                                         for en, zh, state in steps]}
    tasks["rows"][2]["detail"] = {"en": "6/6", "zh": "6/6"}
    return {"pid": os.getpid(), "since": since.isoformat(timespec="seconds"), "games": games, "tasks": tasks,
            "now": "原神：每日委托" if lang == "zh" else "Genshin Impact: daily commissions"}


def main():
    args = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    args.add_argument("--lang", default="zh", choices=("zh", "en"))
    args.add_argument("--theme", default=None, help="navy, graphite, mocha, ocean, paper or sky")
    args.add_argument("--running", action="store_true", help="show the Run page in the middle of a run")
    args.add_argument("--known-issues", action="store_true", help="show known_issues.json's entries as new")
    args = args.parse_args()

    from gachashift import __version__
    before = REAL_CONFIG.read_bytes() if REAL_CONFIG.exists() else None
    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg["language"] = args.lang
    cfg["options"]["check_updates"] = False
    cfg["setup"] = {"test_run_done": True, "skip_telegram": True, "games_picked": True}
    if args.theme:
        cfg["appearance"]["theme"] = args.theme
    for game in cfg["games"].values():
        game["enabled"] = True
    pretend_tools(cfg)
    write(HOME / "last_run.json", last_run())
    write(HOME / "logs" / f"gachashift_{datetime.date.today():%Y-%m-%d}.log", LOG.format(version=__version__))
    if args.running:
        # plain ASCII, as the run itself writes it: the app used to read this file in Windows'
        # own encoding, where UTF-8 Chinese doesn't decode and the run looked like no run at all
        write(HOME / "running.json", json.dumps(running_now(args.lang)))

    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication
    from gachashift import remote
    from gachashift.ui import games as games_page, home as home_page, schedule as schedule_page, window as W

    nothing = lambda *a, **k: None   # noqa: E731
    remote.keep_running = nothing                    # no listener for Telegram or Discord
    W.load_config = lambda: copy.deepcopy(cfg)
    W.save_config = lambda new: config.save_config(new, HOME / "config.json")   # by name, whatever the default
    W.scheduled_time = lambda: "04:00"               # Windows' task list isn't asked
    for page in (W, games_page, home_page):          # every pretend tool counts as set up
        page.missing_items = lambda gid, game_cfg: []
    schedule_page.run_schtasks_elevated = lambda *a, **k: False
    for name in ("check_health", "check_updates", "check_known_issues", "start_preflight", "find_tools",
                 "install_update", "stop_run"):
        setattr(W.MainWindow, name, nothing)
    W.MainWindow.start_run = lambda self, *options: self.set_status("demo: nothing is run", "accent")

    app = QApplication(sys.argv[:1])
    icon = ROOT / "assets" / "gachashift.ico"
    if icon.exists():
        app.setWindowIcon(QIcon(str(icon)))
    window = W.MainWindow()
    window.setWindowTitle(window.windowTitle() + "  (demo)")
    window.show()
    if args.running:
        window.show_page("run", animate=False)
    if args.known_issues:
        from PySide6.QtCore import QTimer
        from gachashift import knownissues
        listed = knownissues.read_file(ROOT / "known_issues.json") or []
        # every pretend tool is the version the entry is about; once the window is up and in front
        QTimer.singleShot(600, lambda: window.on_issues_found(
            [i for i in listed if knownissues.applies(i, window.cfg, version=lambda *a: ())]))
    try:
        code = app.exec()
    finally:
        shutil.rmtree(HOME, ignore_errors=True)
        if not real_config_untouched(before):
            print("WARNING: config.json changed while the demo was open. The demo is not meant to touch it; "
                  "look at the config.backup-<date>.json files beside it.")
    sys.exit(code)


if __name__ == "__main__":
    main()
