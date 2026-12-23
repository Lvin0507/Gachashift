"""Which Endfield tasks a run should do, read from MaaEnd itself instead of a list kept here.

MaaEnd describes its tasks in interface.json and the files it imports (tasks/*.json): each
task has a name, the entry that shows up in its log, and a label in each language. The config
MaaEnd runs on launch lists the tasks the player turned on. Together they say what to expect
in the log, so a task MaaEnd renames or the player turns off is never reported as "not run".
Those files are JSON with comments and trailing commas, which are removed before parsing."""

import copy
import json
import os
import re

from .. import report as R
from .. import toolcheck

LAUNCH, CLOSE = "LaunchGamePC", "MXU_KILLPROC"
# The config Gachashift writes into MaaEnd to run again only what didn't finish
REDO_NAME, REDO_ID = "Gachashift 补做", "gachashift-redo"
REDO_STATUSES = (R.FAIL, R.PARTIAL, R.SKIPPED, R.WARN)
# run again with any redo: it claims the rewards for what the redo finishes (delivery rewards)
REDO_ALWAYS = ("DailyRewards",)
# A delivery MaaEnd can't make (see endfield.ZIPLINE_ONLY). The redo leaves the delivery tasks
# alone then, so the first run's note about them is still true after it
ZIPLINE_NOTE = "note.endfield_zipline"
KEPT_NOTES = (ZIPLINE_NOTE,)
# A leading emoji in MaaEnd's labels ("🎁赠送礼物") is left out of the report
LEADING_SYMBOLS = re.compile(r"^[^\w぀-ヿ㐀-鿿]+")


def strip_jsonc(text):
    """JSON from JSON with // and /* */ comments and trailing commas."""
    out, i, n, in_string = [], 0, len(text), False
    while i < n:
        c = text[i]
        if in_string:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if c == '"':
                in_string = False
            i += 1
            continue
        if c == '"':
            in_string = True
        elif text.startswith("//", i):
            end = text.find("\n", i)
            i = n if end < 0 else end
            continue
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            i = n if end < 0 else end + 2
            continue
        out.append(c)
        i += 1
    return re.sub(r",(\s*[}\]])", r"\1", "".join(out))


_loaded = {}   # path -> (mtime, size, data): MaaEnd's task and translation files are large


def load_jsonc(path):
    """A JSON file that may have comments and trailing commas, or None. Read once per version
    of the file; what it returns is shared, so callers don't change it."""
    try:
        stat = os.stat(path)
        kept = _loaded.get(path)
        if kept and kept[:2] == (stat.st_mtime, stat.st_size):
            return kept[2]
        with open(path, encoding="utf-8-sig") as f:
            text = f.read()
        try:
            data = json.loads(text)   # most of them are plain JSON, which is far quicker to read
        except ValueError:
            data = json.loads(strip_jsonc(text))
    except (OSError, ValueError):
        return None
    _loaded[path] = (stat.st_mtime, stat.st_size, data)
    return data


def interface_entries(folder):
    """The task definitions of MaaEnd's interface.json and its imports, or None."""
    interface = load_jsonc(os.path.join(folder, "interface.json"))
    if not isinstance(interface, dict):
        return None
    tasks = list(interface.get("task") or [])
    for path in interface.get("import") or []:
        part = load_jsonc(os.path.join(folder, path))
        if isinstance(part, dict):
            tasks += part.get("task") or []
    return [t for t in tasks if isinstance(t, dict) and t.get("name")]


def interface_tasks(folder):
    """{task name: entry} from MaaEnd's interface.json and its imports, or None."""
    found = {t["name"]: t["entry"] for t in interface_entries(folder) or [] if t.get("entry")}
    return found or None


def label_keys(folder):
    """{task name: translation key}. A task can borrow another's label ("SellProduct" is shown
    as "$task.OutpostTrading.label"), so the key is taken from the task itself."""
    keys = {}
    for task in interface_entries(folder) or []:
        label = task.get("label")
        if isinstance(label, str) and label.startswith("$"):
            keys[task["name"]] = label[1:]
    return keys


def task_labels(folder, interface):
    """{task name: {"zh": label, "en": label}} from MaaEnd's own translations."""
    labels, keys = {}, label_keys(folder)
    for lang, file in (("zh", "zh_cn.json"), ("en", "en_us.json")):
        texts = load_jsonc(os.path.join(folder, "locales", "interface", file)) or {}
        for name in interface:
            key = keys.get(name) or f"task.{name}.label"
            text = texts.get(key) if isinstance(texts, dict) else None
            if text:
                labels.setdefault(name, {})[lang] = LEADING_SYMBOLS.sub("", text).strip()
    return labels


def task_entry(task, interface, aliases):
    """The log entry a task of MaaEnd's config shows up as, LAUNCH / CLOSE for the launch and
    close steps, or None for MaaEnd's own steps (wait, sleep, power) and unknown tasks."""
    name = task.get("taskName", "")
    if LAUNCH in name:
        return LAUNCH
    if name == "__MXU_KILLPROC__":
        return CLOSE
    if name.startswith("__MXU_") or name not in interface:
        return None
    return aliases.get(interface[name], interface[name])


def find_instance(data, name=None):
    """The instance called `name`, or the one MaaEnd runs when it starts by itself."""
    if not isinstance(data, dict):
        return None
    if name is None:
        return toolcheck.maaend_instance(data)
    return next((i for i in data.get("instances") or [] if i.get("name") == name), None)


def plan(cfg, aliases=None, instance_name=None):
    """(entries in the order they run, {entry: {lang: label}}) for the config MaaEnd runs on
    launch (or the one called instance_name), or (None, {}) when MaaEnd's files can't be read
    (the old fixed list is used)."""
    aliases = aliases or {}
    folder = os.path.dirname(cfg.get("maaend_path") or "")
    instance = find_instance(toolcheck.maaend_config(cfg), instance_name)
    interface = interface_tasks(folder) if folder else None
    if instance is None or interface is None:
        return None, {}
    names = task_labels(folder, interface)
    entries, labels = [], {}
    for task in instance.get("tasks") or []:
        if not task.get("enabled", True):
            continue
        entry = task_entry(task, interface, aliases)
        if entry is None:
            continue  # leaves no task record, or a task this MaaEnd no longer has
        name = task.get("taskName", "")
        if entry not in (LAUNCH, CLOSE) and name in names:
            labels[entry] = names[name]
        if entry not in entries:
            entries.append(entry)
    return entries, labels


def recipient_names(folder, destination):
    """{"zh": name, "en": name} of a delivery's recipient, from MaaEnd's own list of them
    (data/AutoDelivery/catalog.json), or {} when it isn't there."""
    catalog = load_jsonc(os.path.join(folder, "data", "AutoDelivery", "catalog.json"))
    for entry in (catalog.get("destinations") if isinstance(catalog, dict) else None) or []:
        if isinstance(entry, dict) and destination and entry.get("id") == destination:
            names = entry.get("name") if isinstance(entry.get("name"), dict) else {}
            return {lang: names[key] for lang, key in (("zh", "zh_cn"), ("en", "en_us")) if names.get(key)}
    return {}


def unfinished(rep):
    """The entries of a run worth running again: failed, half done, or never reached."""
    return [t.key for t in rep.tasks if t.status in REDO_STATUSES and t.key not in (LAUNCH, CLOSE)]


def write_redo(cfg, entries, aliases=None):
    """Put a copy of the config MaaEnd runs on launch into its settings, with only `entries`
    (plus launching the game, claiming the daily rewards and closing) turned on. The player's
    own config and what runs on launch stay as they are; the copy is replaced each time and
    shows in MaaEnd as "Gachashift 补做". Returns its name, or None when nothing would run.
    MaaEnd must be closed (it writes this file as it exits)."""
    from .. import toolfix
    aliases = aliases or {}
    path = toolcheck.maaend_config_path(cfg)
    folder = os.path.dirname(cfg.get("maaend_path") or "")
    interface = interface_tasks(folder) if folder else None
    if not path or not os.path.isfile(path) or interface is None:
        return None
    data, layout = toolfix.load(path)
    base = find_instance(data)
    if base is None or base.get("id") == REDO_ID:
        return None
    redo = copy.deepcopy(base)
    redo["id"], redo["name"] = REDO_ID, REDO_NAME
    for policy in redo.get("schedulePolicies") or []:
        policy["enabled"] = False  # never on MaaEnd's own schedule
    wanted, any_work = set(entries), False
    for task in redo.get("tasks") or []:
        entry = task_entry(task, interface, aliases)
        keep = entry in (LAUNCH, CLOSE) or task.get("taskName") in REDO_ALWAYS or entry in wanted
        on = bool(task.get("enabled", True)) and keep
        any_work = any_work or (on and entry in wanted)
        task["enabled"] = on
        by_controller = task.get("enabledByController")
        if isinstance(by_controller, dict):
            for controller in by_controller:
                by_controller[controller] = bool(by_controller[controller]) and on
    if not any_work:
        return None
    data["instances"] = [i for i in data.get("instances") or []
                         if i.get("id") != REDO_ID and i.get("name") != REDO_NAME] + [redo]
    toolfix.save(path, data, layout, backup=False)
    return REDO_NAME


def restore_active(cfg, active):
    """MaaEnd remembers the config it last ran as the one to show (lastActiveInstanceId); after
    a redo, put back the player's, so MaaEnd opens on their own config. Never raises."""
    from .. import toolfix
    try:
        path = toolcheck.maaend_config_path(cfg)
        if not path or not os.path.isfile(path):
            return
        data, layout = toolfix.load(path)
        if active and data.get("lastActiveInstanceId") != active:
            data["lastActiveInstanceId"] = active
            toolfix.save(path, data, layout, backup=False)
    except (OSError, ValueError) as e:
        print(f"could not put back MaaEnd's last used config: {type(e).__name__}: {e}")


def merge_redo(first, redo, entries):
    """The first run's report with the tasks run again taking their new result. A task the
    redo didn't get to keeps its first result; deliveries add up across both runs."""
    merged = copy.deepcopy(first)
    again = {t.key: t for t in redo.tasks}
    redone = 0
    for task in merged.tasks:
        new = again.get(task.key)
        if task.key not in entries or new is None or new.status == R.SKIPPED:
            continue
        redone += 1
        task.redone = True
        task.first, task.first_detail = task.status, task.detail
        if task.key == "SeizeDeliveryJobs":
            task.status, task.detail = _add_deliveries(task, new)
        else:
            task.status, task.detail = new.status, new.detail
    merged.labels.update(redo.labels)
    # the first run's problem notes are about what the redo just did again; keep its news, and
    # what it says about tasks the redo left alone
    said_again = {key for key, _ in redo.notes}
    merged.notes = [n for n in merged.notes
                    if n[0] in R.INFO_NOTES or (n[0] in KEPT_NOTES and n[0] not in said_again)] + list(redo.notes)
    if redone:
        merged.note("note.redid", count=redone)
    else:
        merged.note("note.redo_none")
    return merged


def _add_deliveries(first, again, target=3):
    def done(task):
        m = re.match(r"(\d+)/\d+", task.detail or "")
        return int(m.group(1)) if m else (target if task.status == R.OK else 0)
    total = min(target, done(first) + done(again))
    if total >= target:
        return R.OK, f"{target}/{target}"
    if again.status == R.FAIL:
        return R.FAIL, f"{total}/{target}"
    return (R.PARTIAL if total else again.status), (f"{total}/{target}" if total else again.detail)
