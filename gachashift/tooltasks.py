"""What each tool will run in the morning, read from the tool's own settings file, and the
on/off switch of each task.

The tool's own page stays the reference: what a task does in detail (which stage, which event)
is only there. Every reader gives up quietly on a file or a shape it doesn't know, so a tool
update can at worst make the list disappear, never show a wrong one as fact. A switch is only
written while the tool is closed (it writes its own settings back when it closes), into a file
that still has the shape that was read, and the file is copied to <name>.gachashift-backup
before the first change.

tasks() returns {"tasks": [(name, on), ...], "keys": [key or None, ...], "file": path} or None;
a key is what set_task() takes, None for a row that is a choice rather than a switch."""

import glob
import os
import re

from . import toolcheck, toolfix
from .toolcheck import read_json
from .toolfix import FixError


def _result(tasks, path):
    """tasks: (name, on, key) each."""
    tasks = [(str(name), bool(on), key) for name, on, key in tasks if name]
    if not tasks:
        return None
    return {"tasks": [(name, on) for name, on, _ in tasks], "keys": [key for _, _, key in tasks], "file": path}


def endfield(cfg, lang):
    from .games import maaend_tasks
    folder = os.path.dirname(cfg.get("maaend_path") or "")
    instance = maaend_tasks.find_instance(toolcheck.maaend_config(cfg))
    interface = maaend_tasks.interface_tasks(folder) if folder else None
    if not isinstance(instance, dict) or interface is None:
        return None
    labels = maaend_tasks.task_labels(folder, interface)
    tasks = []
    for i, task in enumerate(instance.get("tasks") or []):
        name = task.get("taskName", "") if isinstance(task, dict) else ""
        if not name or name.startswith("__MXU_"):
            continue   # MXU's own steps (closing the game), not the game's tasks
        shown = (labels.get(name) or {}).get(lang) or (labels.get(name) or {}).get("zh") or name
        tasks.append((shown, task.get("enabled", True), (i, name)))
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
    return _result([(maa_name(t, lang), t.get("IsEnable", True), (i, t.get("TaskType") or ""))
                    for i, t in enumerate(queue) if isinstance(t, dict)], toolcheck.maa_config_path(cfg))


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
        return _result([(word("Weekly garden"), True, None)], "")
    folder = toolcheck.okww_config_dir(cfg)
    path = os.path.join(folder, "DailyTask.json") if folder else ""
    data = read_json(path) if path else None
    if not isinstance(data, dict) or OKWW_FARM not in data:
        return None
    extras = data.get(OKWW_EXTRA)
    if not isinstance(extras, list):
        return None
    tasks = [(f"{word(OKWW_FARM)}: {word(str(data[OKWW_FARM]))}", True, None)]   # a choice, not a switch
    tasks += [(word(key), data.get(key), ("switch", key)) for key in OKWW_SWITCHES if key in data]
    tasks += [(word(name), name in extras, ("extra", name)) for name in OKWW_EXTRAS]
    return _result(tasks, path)


def bluearchive(cfg, lang):
    from .games import bluearchive as ba
    found = ba.read_events(ba.event_paths(cfg.get("baas_dir") or ""))
    for path, events in found.items():   # the config BAAS runs on startup comes first
        tasks = [(e.get("event_name") or e.get("func_name"), e.get("enabled", True), (i, e.get("func_name") or ""))
                 for i, e in enumerate(events)]
        if tasks:
            return _result(tasks, path)
    return None


OD_ACTIVE = re.compile(r"-\s*idx:\s*(\d+)(?:(?!-\s*idx:)[\s\S])*?active_in_od:\s*true", re.I)
OD_APP = re.compile(r"-\s*app_id:\s*['\"]?([\w-]+)['\"]?\s*\n\s*enabled:\s*(true|false)", re.I)
OD_CONST = re.compile(r"^APP_(ID|NAME)\s*=\s*['\"](.+?)['\"]", re.M)


_od_names = {}   # OneDragon folder -> (stamp of its application folder, names)


def od_app_names(folder):
    """{app id: name} from OneDragon's own source, which every install carries."""
    stamp = _stamp(os.path.join(folder, "src", "zzz_od", "application"))
    if folder in _od_names and _od_names[folder][0] == stamp:
        return _od_names[folder][1]
    names = {}
    for path in glob.glob(os.path.join(folder, "src", "zzz_od", "application", "**", "*_const.py"), recursive=True):
        try:
            with open(path, encoding="utf-8") as f:
                found = dict(OD_CONST.findall(f.read()))
        except OSError:
            continue
        if "ID" in found and "NAME" in found:
            names[found["ID"]] = found["NAME"]
    _od_names[folder] = (stamp, names)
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
    return _result([(names.get(app, app), on.lower() == "true", app) for app, on in apps], path)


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
            tasks.append((zh if lang == "zh" else en, m.group(1).lower() == "true", key))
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
    return _result([(names.get(tid, tid), on, tid) for tid, on in enabled.items()], paths[2] if paths else "")


READERS = {"endfield": endfield, "arknights": arknights, "wuthering": wuthering, "bluearchive": bluearchive,
           "zzz": zzz, "starrail": starrail, "genshin": genshin}
# the setting that says where each tool is, for "Open the tool"
TOOL_PATHS = {"endfield": "maaend_path", "arknights": "maa_path", "wuthering": "okww_path",
              "bluearchive": "baas_exe", "zzz": "od_dir", "starrail": "m7_path", "genshin": "bgi_path"}


_read = {}   # (game, language, its settings) -> (stamp of the file, result)


def _stamp(path):
    try:
        stat = os.stat(path)
        return stat.st_mtime, stat.st_size
    except (OSError, TypeError, ValueError):
        return None


def tasks(gid, cfg, lang="en"):
    """What this game's tool is set to run, or None when it can't be told. A list is kept until
    the file it was read from changes, so opening a game's page doesn't read it all again."""
    reader = READERS.get(gid)
    if reader is None:
        return None
    try:
        key = (gid, lang, repr(sorted((k, v) for k, v in cfg.items() if isinstance(v, str))))
        kept = _read.get(key)
        if kept and kept[1] is not None and kept[0] == _stamp(kept[1]["file"]):
            return kept[1]
        found = reader(cfg, lang)
        _read[key] = (_stamp(found["file"]) if found else None, found)
        return found
    except Exception as e:   # an unknown shape is "can't tell", never a crash
        print(f"tool tasks ({gid}): {type(e).__name__}: {e}")
        return None


def warm(games_cfg, lang):
    """Read every tool's list once (in the background, at startup), so that the first visit to
    a game's page is as quick as the later ones."""
    for gid in READERS:
        if isinstance(games_cfg.get(gid), dict):
            tasks(gid, games_cfg[gid], lang)


# --- turning one task on or off -----------------------------------------------------------

CHANGED = "tasks.changed"   # the file no longer looks like the list that was shown
_backed_up = set()          # files already copied aside since the app started


def _backup(path):
    """True the first time a file is changed, so the copy is what it was before any switch
    here was touched (a copy on every change would soon be a copy of our own edits)."""
    first = path not in _backed_up
    _backed_up.add(path)
    return first


def _edit_json(path, change):
    if not path or not os.path.isfile(path):
        raise FixError("fix.no_file")
    data, layout = toolfix.load(path)
    change(data)
    toolfix.save(path, data, layout, backup=_backup(path))


def _edit_text(path, pattern, on):
    """Swap the one true/false that `pattern` captures between group 1 and group 3."""
    if not path or not os.path.isfile(path):
        raise FixError("fix.no_file")
    with open(path, encoding="utf-8", newline="") as f:
        text = f.read()
    if len(pattern.findall(text)) != 1:
        raise FixError(CHANGED)
    new = pattern.sub(lambda m: m.group(1) + _same_case(m.group(2), on) + m.group(3), text)
    toolfix.save_text(path, new, backup=_backup(path))


def _same_case(old, on):
    word = "true" if on else "false"
    return word.capitalize() if old[:1].isupper() else word


def _flip(item, field, on):
    """Set a switch that must already be a plain true/false (missing counts as on)."""
    if not isinstance(item, dict) or not isinstance(item.get(field, True), bool):
        raise FixError(CHANGED)
    item[field] = on


def _at(items, index, field, expected):
    """The item at `index`, when it is still the one the list showed."""
    if not isinstance(items, list) or not 0 <= index < len(items) or not isinstance(items[index], dict) \
            or (items[index].get(field) or "") != expected:
        raise FixError(CHANGED)
    return items[index]


def set_endfield(cfg, key, on):
    from .games import maaend_tasks

    def change(data):
        instance = maaend_tasks.find_instance(data)
        _flip(_at((instance or {}).get("tasks"), key[0], "taskName", key[1]), "enabled", on)
    _edit_json(toolcheck.maaend_config_path(cfg), change)


def set_arknights(cfg, key, on):
    def change(data):
        current = toolcheck.maa_current(data) if isinstance(data, dict) else None
        _flip(_at((current or {}).get("TaskQueue"), key[0], "TaskType", key[1]), "IsEnable", on)
    _edit_json(toolcheck.maa_config_path(cfg), change)


def set_wuthering(cfg, key, on):
    kind, name = key
    folder = toolcheck.okww_config_dir(cfg)

    def change(data):
        if not isinstance(data, dict) or OKWW_FARM not in data:
            raise FixError(CHANGED)
        if kind == "switch":
            if name not in data:
                raise FixError(CHANGED)
            return _flip(data, name, on)
        extras = data.get(OKWW_EXTRA)
        if not isinstance(extras, list) or not all(isinstance(e, str) for e in extras):
            raise FixError(CHANGED)
        if on and name not in extras:
            extras.append(name)
        elif not on:
            extras[:] = [e for e in extras if e != name]
    _edit_json(os.path.join(folder, "DailyTask.json") if folder else "", change)


def set_bluearchive(cfg, key, on):
    from .games import bluearchive as ba
    found = ba.read_events(ba.event_paths(cfg.get("baas_dir") or ""))
    path = next((p for p, events in found.items() if events), "")   # the file the list was read from
    _edit_json(path, lambda data: _flip(_at(data, key[0], "func_name", key[1]), "enabled", on))


def set_zzz(cfg, key, on):
    path = (zzz(cfg, "zh") or {}).get("file") or ""
    pattern = re.compile(rf"(-\s*app_id:\s*['\"]?{re.escape(key)}['\"]?[ \t]*\r?\n\s*enabled:\s*)(true|false)()", re.I)
    _edit_text(path, pattern, on)


def set_starrail(cfg, key, on):
    if key not in {k for k, _, _ in M7_TASKS}:
        raise FixError(CHANGED)
    _edit_text(toolcheck.m7_config_path(cfg), re.compile(rf"(^{key}:[ \t]*)(true|false)(\b)", re.M | re.I), on)


def set_genshin(cfg, key, on):
    paths = toolcheck.bgi_paths(cfg)

    def change(data):
        enabled = data.get("TaskEnabledList") if isinstance(data, dict) else None
        if not isinstance(enabled, dict) or key not in enabled:
            raise FixError(CHANGED)
        _flip(enabled, key, on)
    _edit_json(paths[2] if paths else "", change)


WRITERS = {"endfield": set_endfield, "arknights": set_arknights, "wuthering": set_wuthering,
           "bluearchive": set_bluearchive, "zzz": set_zzz, "starrail": set_starrail, "genshin": set_genshin}


def set_task(gid, cfg, key, on, running=toolfix.tool_running):
    """Turn one task of the tool on or off. Returns None when done, or an i18n key saying
    why not; nothing is written unless the file still has the shape the list was read from."""
    writer = WRITERS.get(gid)
    if writer is None or key is None:
        return "fix.choose_in_tool"
    if running(gid, cfg):
        return "fix.tool_running"
    try:
        writer(cfg, key, bool(on))
    except FixError as e:
        return str(e)
    except Exception as e:   # an unknown shape: leave the file alone
        print(f"could not switch a task of {gid}: {type(e).__name__}: {e}")
        return "fix.failed"
    return None
