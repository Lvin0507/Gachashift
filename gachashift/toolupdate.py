"""Tools that update themselves.

Each tool brings itself up to date at launch, or (MAA) right after its tasks: MaaEnd installs a
waiting update and starts again, MAA hands over to MAA.Updater.exe and starts again, ok-ww's
launcher pulls the new version first, OneDragon pulls its code in the same process, BetterGI
updates its subscribed scripts. Two things follow for a run:

- A tool that disappears for a moment hasn't necessarily finished: ToolAlive gives it time to
  come back, unless its log already shows it got to work.
- Which version ran: read_version() before and after a game, and update_note() for the report
  ("MaaEnd updated itself today (v3.2.0 → v3.3.0)").

Everything here is best effort: a version that can't be read is None, never an error."""

import os
import re
import time
from collections import namedtuple

from .system import processes_in, ts

RESTART_GRACE = 90      # seconds a tool may be gone while it restarts itself after an update
UPDATER_WAIT = 180      # at most this long for an updater still copying files at cleanup
TOOL_NAMES = {"endfield": "MaaEnd", "arknights": "MAA", "wuthering": "ok-ww",
              "bluearchive": "BAAS", "zzz": "OneDragon", "starrail": "March7th Assistant",
              "genshin": "BetterGI"}
# Versions some tools carry when their build didn't set one: not worth showing
PLACEHOLDERS = {"", "0.0.0", "0.0.1", "1.0.0", "1.0.0.0", "0.0.0.0", "v0.0.0", "dev"}


# --- telling a restart from the end of a run ---------------------------------------------

def updaters_in(folder):
    """Updater processes running from the tool's folder (MAA.Updater.exe, BetterGI.update.exe)."""
    if not folder:
        return []
    return [p for p in processes_in(folder) if "updat" in (p.info.get("name") or "").lower()]


class ToolAlive:
    """Whether a tool is still at work, allowing for it restarting itself.

    running() says whether its process is there now. A tool that is gone counts as finished
    at once when settled() is true (its log shows it got to work, so this is its real exit),
    and otherwise only after `grace` seconds without it: long enough to install an update
    and start again."""

    def __init__(self, running, settled=lambda: False, grace=RESTART_GRACE, clock=time.time, name="tool"):
        self.running, self.settled, self.grace, self.clock, self.name = running, settled, grace, clock, name
        self.gone_since = None
        self.restarts = 0

    def gone(self):
        """True once the tool has finished for good."""
        if self.running():
            if self.gone_since is not None:
                self.restarts += 1
                print(f"[{ts()}] {self.name} is back (it restarted itself, probably after an update)")
            self.gone_since = None
            return False
        if self.settled():
            return True
        now = self.clock()
        if self.gone_since is None:
            self.gone_since = now
            print(f"[{ts()}] {self.name} closed before its log showed any work; "
                  f"giving it {self.grace} s in case it is restarting after an update")
        return now - self.gone_since >= self.grace


def written_since(path, when):
    """True when the file was written after `when` (a time.time() value)."""
    try:
        return os.path.getmtime(path) > when
    except OSError:
        return False


def wait_for_updaters(folder, timeout=UPDATER_WAIT, sleep=time.sleep, clock=time.time):
    """At cleanup: let an updater that is still copying files finish before the tool's
    processes are closed, so the tool isn't left half updated. Never raises."""
    try:
        end = clock() + timeout
        if updaters_in(folder):
            print(f"[{ts()}] an updater is still running in {folder}; waiting for it")
        while updaters_in(folder) and clock() < end:
            sleep(5)
    except Exception as e:
        print(f"[{ts()}] could not wait for the updater: {type(e).__name__}: {e}")


# --- which version ran ---------------------------------------------------------------------

# label: what to show ("v3.2.0"), or None; stamp: what tells two versions apart
Version = namedtuple("Version", "label stamp")

PRODUCT_VERSION = "ProductVersion\0".encode("utf-16-le")
FILE_VERSION = "FileVersion\0".encode("utf-16-le")


def _clean(label):
    label = str(label or "").strip().split("+")[0].strip()  # "0.67.0+3f2a1c" -> "0.67.0"
    return None if label.lower() in PLACEHOLDERS else label


def pe_version(path, max_bytes=256 << 20):
    """The version Windows shows for an exe (its ProductVersion, else FileVersion), read
    straight from the file so it works anywhere. None when there is none."""
    try:
        if os.path.getsize(path) > max_bytes:
            return None
        with open(path, "rb") as f:
            data = f.read()
    except OSError:
        return None
    for key in (PRODUCT_VERSION, FILE_VERSION):
        at = data.rfind(key)
        if at < 0:
            continue
        start = at + len(key)
        start += (-start) % 4  # the value starts on a 32-bit boundary
        end = start
        while end + 1 < len(data) and data[end:end + 2] != b"\0\0":
            end += 2
        try:
            text = data[start:end].decode("utf-16-le")
        except UnicodeDecodeError:
            continue
        label = _clean(text)
        if label and re.match(r"^v?\d", label):
            return label
    return None


def git_head(folder):
    """The commit a git checkout is on, shortened ("4be6b32"), or None."""
    if not folder:
        return None  # "" would mean the current folder: Gachashift's own checkout
    git = os.path.join(folder, ".git")
    try:
        if os.path.isfile(git):  # a worktree: "gitdir: <path>"
            with open(git, encoding="utf-8") as f:
                line = f.read().strip()
            git = os.path.normpath(os.path.join(folder, line.split(":", 1)[1].strip()))
        with open(os.path.join(git, "HEAD"), encoding="utf-8") as f:
            head = f.read().strip()
        if not head.startswith("ref:"):
            return head[:7] or None
        ref = head[4:].strip()
        path = os.path.join(git, *ref.split("/"))
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as f:
                return f.read().strip()[:7] or None
        with open(os.path.join(git, "packed-refs"), encoding="utf-8") as f:
            for line in f:
                parts = line.split()
                if len(parts) == 2 and parts[1] == ref:
                    return parts[0][:7]
    except (OSError, IndexError):
        pass
    return None


def _files_stamp(paths):
    """Size and time of the files that change when the tool updates; None if none exist."""
    found = []
    for path in paths:
        try:
            st = os.stat(path)
            found.append((os.path.basename(path), st.st_size, int(st.st_mtime)))
        except OSError:
            pass
    return tuple(found) or None


def _version(label, files=()):
    label = _clean(label)
    stamp = label or _files_stamp(files)
    return Version(label, stamp) if stamp else None


def read_version(gid, cfg):
    """The version of a game's tool as installed right now, or None."""
    from . import toolcheck
    try:
        if gid == "endfield":
            folder = os.path.dirname(cfg.get("maaend_path") or "")
            if not folder:
                return None
            from .games.maaend_tasks import load_jsonc
            interface = load_jsonc(os.path.join(folder, "interface.json")) or {}
            return _version(interface.get("version"),
                            [os.path.join(folder, "interface.json"), cfg["maaend_path"]])
        if gid == "arknights":
            exe = cfg.get("maa_path") or ""
            if not exe:
                return None
            folder = os.path.dirname(exe)
            return _version(pe_version(exe), [exe, os.path.join(folder, "MaaCore.dll")])
        if gid == "wuthering":
            path = toolcheck.okww_app_json(cfg)
            data = toolcheck.read_json(path) if path else None
            return _version((data or {}).get("current_version"))
        if gid == "bluearchive":
            return _version(git_head(cfg.get("baas_dir")))
        if gid == "zzz":
            return _version(git_head(cfg.get("od_dir")))
        if gid == "genshin":
            exe = cfg.get("bgi_path") or ""
            if not exe:
                return None
            label = pe_version(exe)
            if not label:
                config = toolcheck.read_json((toolcheck.bgi_paths(cfg) or ("",))[0]) or {}
                label = (config.get("commonConfig") or {}).get("runForVersion")
            return _version(label, [exe])
    except Exception as e:  # reading a version must never stop a run
        print(f"[{ts()}] could not read the version of {gid}'s tool: {type(e).__name__}: {e}")
    return None


UPDATE_NOTES = ("note.tool_updated", "note.tool_updated_to")


def update_note(gid, before, after):
    """(note key, params) when the tool's version changed between before and after, else None."""
    if before is None or after is None or before.stamp == after.stamp:
        return None
    tool = TOOL_NAMES.get(gid, gid)
    if before.label and after.label:
        return "note.tool_updated_to", {"tool": tool, "old": before.label, "new": after.label}
    return "note.tool_updated", {"tool": tool}
