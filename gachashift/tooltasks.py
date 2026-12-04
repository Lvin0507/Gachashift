"""What each tool will run in the morning, read from the tool's own settings file.

Only read here: the tool's own page is where its tasks are set, and what a task does in detail
(which stage, which event) is only there. Every reader gives up quietly on a file or a shape it
doesn't know, so a tool update can at worst make the list disappear, never show a wrong one
as fact. Returns {"tasks": [(name, on), ...], "file": path} or None."""

import glob
import os
import re

from . import toolcheck
from .toolcheck import read_json


def _result(tasks, path):
    tasks = [(str(name), bool(on)) for name, on in tasks if name]
    return {"tasks": tasks, "file": path} if tasks else None


def endfield(cfg, lang):
    from .games import maaend_tasks
    folder = os.path.dirname(cfg.get("maaend_path") or "")
    instance = maaend_tasks.find_instance(toolcheck.maaend_config(cfg))
    interface = maaend_tasks.interface_tasks(folder) if folder else None
    if not isinstance(instance, dict) or interface is None:
        return None
    labels = maaend_tasks.task_labels(folder, interface)
    tasks = []
    for task in instance.get("tasks") or []:
        name = task.get("taskName", "") if isinstance(task, dict) else ""
        if not name or name.startswith("__MXU_"):
            continue   # MXU's own steps (closing the game), not the game's tasks
        shown = (labels.get(name) or {}).get(lang) or (labels.get(name) or {}).get("zh") or name
        tasks.append((shown, task.get("enabled", True)))
    return _result(tasks, toolcheck.maaend_config_path(cfg))


# MAA's own names for its task types, for a task the user never named (its "Name" is empty)
MAA_TYPES = {"StartUp": ("开始唤醒", "Wake up"), "Recruit": ("自动公招", "Recruit"),
             "Infrast": ("基建换班", "Base"), "Mall": ("信用收支", "Credit store"),
             "Fight": ("理智作战", "Sanity farming"), "Award": ("领取奖励", "Rewards"),
             "Roguelike": ("自动肉鸽", "Integrated Strategies"), "Reclamation": ("生息演算", "Reclamation Algorithm"),
             "Custom": ("自定义任务", "Custom task")}


def maa_name(task, lang):
    kind = task.get("TaskType") or ""
    known = MAA_TYPES.get(kind)
    return task.get("Name") or (known[0 if lang == "zh" else 1] if known else kind)


def arknights(cfg, lang):
    data = toolcheck.maa_config(cfg)
    current = toolcheck.maa_current(data) if isinstance(data, dict) else None
    queue = current.get("TaskQueue") if current else None
    if not isinstance(queue, list):
        return None
    return _result([(maa_name(t, lang), t.get("IsEnable", True))
                    for t in queue if isinstance(t, dict)], toolcheck.maa_config_path(cfg))


# ok-ww's DailyTask options, as its configs/DailyTask.json names them
OKWW_FARM, OKWW_EXTRA = "Which to Farm", "Additional Tasks to Run After Daily Task"
OKWW_EXTRAS = ("Check Weekly Garden", "Auto Farm all Nightmare Nest", "Merge Echo If discarded > 1000",
               "Teleport and Farm 4C Echo")
OKWW_SWITCHES = ("Farm Nightmare Nest for Daily Echo", "Use Echo Box for Daily Echo")
OKWW_ZH = {"Which to Farm": "清体力", "Check Weekly Garden": "检查每周乐园",
           "Auto Farm all Nightmare Nest": "刷完所有梦魇巢穴",
           "Merge Echo If discarded > 1000": "弃置声骸超过 1000 就融合",
           "Teleport and Farm 4C Echo": "传送刷 4C 声骸",
           "Farm Nightmare Nest for Daily Echo": "刷梦魇巢穴拿每日声骸",
           "Use Echo Box for Daily Echo": "用声骸箱补每日", "Tacet Suppression": "无音区",
           "Forgery Challenge": "凝素领域", "Simulation Challenge": "模拟领域",
           "Cultivation Target": "培养目标", "Weekly garden": "每周乐园"}


def wuthering(cfg, lang):
    def word(text):
        return OKWW_ZH.get(text, text) if lang == "zh" else text
    task = cfg.get("task") or "GardenTask"
    if task != "DailyTask":
        return _result([(word("Weekly garden"), True)], "")
    folder = toolcheck.okww_config_dir(cfg)
    path = os.path.join(folder, "DailyTask.json") if folder else ""
    data = read_json(path) if path else None
    if not isinstance(data, dict) or OKWW_FARM not in data:
        return None
    extras = data.get(OKWW_EXTRA)
    if not isinstance(extras, list):
        return None
    tasks = [(f"{word(OKWW_FARM)}: {word(str(data[OKWW_FARM]))}", True)]
    tasks += [(word(key), data.get(key)) for key in OKWW_SWITCHES if key in data]
    tasks += [(word(name), name in extras) for name in OKWW_EXTRAS]
    return _result(tasks, path)


def bluearchive(cfg, lang):
    from .games import bluearchive as ba
    found = ba.read_events(ba.event_paths(cfg.get("baas_dir") or ""))
    for path, events in found.items():   # the config BAAS runs on startup comes first
        tasks = [(e.get("event_name") or e.get("func_name"), e.get("enabled", True)) for e in events]
        if tasks:
            return _result(tasks, path)
    return None


OD_ACTIVE = re.compile(r"-\s*idx:\s*(\d+)(?:(?!-\s*idx:)[\s\S])*?active_in_od:\s*true", re.I)
OD_APP = re.compile(r"-\s*app_id:\s*['\"]?([\w-]+)['\"]?\s*\n\s*enabled:\s*(true|false)", re.I)
OD_CONST = re.compile(r"^APP_(ID|NAME)\s*=\s*['\"](.+?)['\"]", re.M)


def od_app_names(folder):
    """{app id: name} from OneDragon's own source, which every install carries."""
    names = {}
    for path in glob.glob(os.path.join(folder, "src", "zzz_od", "application", "**", "*_const.py"), recursive=True):
        try:
            with open(path, encoding="utf-8") as f:
                found = dict(OD_CONST.findall(f.read()))
        except OSError:
            continue
        if "ID" in found and "NAME" in found:
            names[found["ID"]] = found["NAME"]
    return names


def zzz(cfg, lang):
    folder = cfg.get("od_dir") or ""
    text = toolcheck.onedragon_file(cfg)
    if not folder or not text:
        return None
    active = OD_ACTIVE.search(text)
    index = int(active.group(1)) if active else 1
    path = os.path.join(folder, "config", f"{index:02d}", "one_dragon", "_group.yml")
    try:
        with open(path, encoding="utf-8-sig") as f:
            apps = OD_APP.findall(f.read())
    except OSError:
        return None
    names = od_app_names(folder)
    return _result([(names.get(app, app), on.lower() == "true") for app, on in apps], path)


# March7th Assistant's task switches in config.yaml, in the order its task page lists them
M7_TASKS = (("power_enable", "清体力", "Trailblaze Power"), ("daily_enable", "每日实训", "Daily Training"),
            ("activity_enable", "活动", "Events"), ("reward_enable", "领取奖励", "Rewards"),
            ("fight_enable", "锄大地", "Overworld farming"), ("echo_of_war_enable", "历战余响", "Echo of War"),
            ("currencywars_enable", "货币战争", "Currency Wars"),
            ("weekly_divergent_enable", "差分宇宙", "Divergent Universe"),
            ("universe_enable", "模拟宇宙", "Simulated Universe"),
            ("forgottenhall_enable", "混沌回忆", "Forgotten Hall"),
            ("purefiction_enable", "虚构叙事", "Pure Fiction"),
            ("asset_manager_enable", "资产管理", "Asset management"))


def starrail(cfg, lang):
    text = toolcheck.m7_config(cfg)
    if not text:
        return None
    tasks = []
    for key, zh, en in M7_TASKS:
        m = re.search(rf"^{key}:[ \t]*(true|false)\b", text, re.M | re.I)
        if m:
            tasks.append((zh if lang == "zh" else en, m.group(1).lower() == "true"))
    return _result(tasks, toolcheck.m7_config_path(cfg))


def genshin(cfg, lang):
    files = toolcheck.bgi_files(cfg)
    flow = (files or {}).get("flow")
    if not isinstance(flow, dict):
        return None
    names, enabled = flow.get("TaskDefinitions"), flow.get("TaskEnabledList")
    if not isinstance(names, dict) or not isinstance(enabled, dict):
        return None
    paths = toolcheck.bgi_paths(cfg)
    return _result([(names.get(tid, tid), on) for tid, on in enabled.items()], paths[2] if paths else "")


READERS = {"endfield": endfield, "arknights": arknights, "wuthering": wuthering, "bluearchive": bluearchive,
           "zzz": zzz, "starrail": starrail, "genshin": genshin}
# the setting that says where each tool is, for "Open the tool"
TOOL_PATHS = {"endfield": "maaend_path", "arknights": "maa_path", "wuthering": "okww_path",
              "bluearchive": "baas_exe", "zzz": "od_dir", "starrail": "m7_path", "genshin": "bgi_path"}


def tasks(gid, cfg, lang="en"):
    """What this game's tool is set to run, or None when it can't be told."""
    reader = READERS.get(gid)
    if reader is None:
        return None
    try:
        return reader(cfg, lang)
    except Exception as e:   # an unknown shape is "can't tell", never a crash
        print(f"tool tasks ({gid}): {type(e).__name__}: {e}")
        return None
