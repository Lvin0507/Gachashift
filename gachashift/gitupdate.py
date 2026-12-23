"""Update a copy run from source (a git clone) from GitHub, for /update and /rollback.

The packaged Gachashift.exe updates itself (selfupdate.py). A copy run from source is a git
clone, so it is updated the way a person would: `git fetch`, then a fast-forward only. Anything
that could lose work stops it instead, with the reason:
- files of Gachashift's own changed on this PC (config.json, logs and the other files a run
  leaves are not Gachashift's own: git ignores them),
- commits on this PC that GitHub doesn't have, so the two can't simply be lined up.

Before the new code is used it is checked: every file must compile, and the listener's modules
must import. If not, the folder goes straight back to where it was.

/rollback goes back to where the last /update started (update_state.json remembers it), with
`git reset --keep`, which also refuses to touch files changed on this PC."""

import json
import os
import shutil
import subprocess
import sys
import time

from .config import app_dir

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
# what must import for the listener and the run to start at all
SMOKE_MODULES = ("gachashift.config", "gachashift.remote", "gachashift.__main__", "gachashift.runner",
                 "gachashift.report", "gachashift.games")
MAX_COMMITS = 15


class GitError(Exception):
    """An update or rollback that didn't happen. code names the reason (remote.update_<code>);
    detail is git's own words. Nothing was changed, or it was put back."""

    def __init__(self, code, detail=""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code, self.detail = code, detail.strip()


def state_file(folder=None):
    return (folder or app_dir()) / "update_state.json"


def git_exe():
    found = shutil.which("git")
    if found:
        return found
    for base in (os.environ.get("ProgramFiles", r"C:\Program Files"),
                 os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
                 os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs")):
        path = os.path.join(base, "Git", "cmd", "git.exe")
        if os.path.isfile(path):
            return path
    return None


def from_source(folder=None):
    """True for a git clone run from source; the packaged exe updates itself."""
    folder = folder or app_dir()
    return not getattr(sys, "frozen", False) and (folder / ".git").exists()


def git(folder, *args, timeout=120):
    """git's output; GitError("git_failed", its message) when it fails."""
    exe = git_exe()
    if not exe:
        raise GitError("no_git")
    # never wait for a password or a question nobody at the PC will answer
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never", LC_ALL="C", LANG="C")
    try:
        result = subprocess.run([exe, *args], cwd=str(folder), capture_output=True, text=True,
                                encoding="utf-8", errors="replace", env=env, timeout=timeout,
                                creationflags=NO_WINDOW)
    except subprocess.TimeoutExpired:
        raise GitError("git_failed", f"git {args[0]} took longer than {timeout} s")
    except OSError as e:
        raise GitError("git_failed", str(e))
    if result.returncode != 0:
        words = (result.stderr or result.stdout).strip().splitlines()
        raise GitError("git_failed", " / ".join(words[-3:]) or f"git {args[0]} failed")
    return result.stdout.strip()


def head(folder):
    return git(folder, "rev-parse", "HEAD")


def changed_files(folder):
    """Gachashift's own files that were changed on this PC (not the ignored ones a run leaves)."""
    out = git(folder, "diff", "--name-only", "HEAD")
    return [line.strip() for line in out.splitlines() if line.strip()]


def upstream(folder):
    """The GitHub branch this copy follows, such as origin/main."""
    try:
        return git(folder, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
    except GitError:
        return "origin/main"


def commits(folder, old, new):
    """"abc1234 Its title" lines from old to new, newest first."""
    out = git(folder, "log", f"--max-count={MAX_COMMITS + 1}", "--format=%h %s", f"{old}..{new}")
    return out.splitlines() if out else []


def describe(folder, rev="HEAD"):
    """"abc1234 Its title" for one commit."""
    return git(folder, "log", "-1", "--format=%h %s", rev)


def short(folder, rev):
    return git(folder, "rev-parse", "--short", rev)


def put_back(folder, rev):
    """Back to rev after new code that wouldn't start; files changed on this PC are kept."""
    git(folder, "reset", "--keep", rev)


def is_ancestor(folder, old, new):
    try:
        git(folder, "merge-base", "--is-ancestor", old, new)
        return True
    except GitError:
        return False


def check_code(folder, python=None, modules=SMOKE_MODULES, timeout=120):
    """None when the code in folder compiles and its main modules import; else what failed."""
    python = python or console_python()
    steps = [[python, "-m", "compileall", "-q", "gachashift"],
             [python, "-c", "import " + ", ".join(modules)]]
    for step in steps:
        try:
            result = subprocess.run(step, cwd=str(folder), capture_output=True, text=True,
                                    encoding="utf-8", errors="replace", timeout=timeout,
                                    creationflags=NO_WINDOW)
        except (OSError, subprocess.SubprocessError) as e:
            return str(e)
        if result.returncode != 0:
            words = (result.stderr or result.stdout).strip().splitlines()
            return " / ".join(words[-3:]) or "the check failed"
    return None


def console_python():
    """python.exe beside the pythonw.exe the listener runs on: pythonw gives no output to read."""
    exe = sys.executable
    if os.path.basename(exe).lower() == "pythonw.exe":
        console = os.path.join(os.path.dirname(exe), "python.exe")
        if os.path.exists(console):
            return console
    return exe


def requirements_changed(folder, old, new):
    return bool(git(folder, "diff", "--name-only", old, new, "--", "requirements.txt"))


def save_state(folder, before, after, clock=time.time):
    try:
        state_file(folder).write_text(json.dumps({"before": before, "after": after, "at": clock()}), encoding="utf-8")
    except OSError:
        pass


def load_state(folder=None):
    try:
        data = json.loads(state_file(folder).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) and data.get("before") else None
    except (OSError, ValueError):
        return None


def _usable(folder):
    if getattr(sys, "frozen", False):
        raise GitError("packaged")
    if not (folder / ".git").exists():
        raise GitError("not_git")
    if not git_exe():
        raise GitError("no_git")
    changed = changed_files(folder)
    if changed:
        raise GitError("local_changes", ", ".join(changed[:5]) + (" …" if len(changed) > 5 else ""))


def pull(folder=None, check=check_code):
    """Bring folder up to date with GitHub, fast-forward only.
    {"before", "after", "commits", "requirements"}; "commits" is empty when it already was.
    Raises GitError, with the folder as it was."""
    folder = folder or app_dir()
    _usable(folder)
    before = head(folder)
    branch = upstream(folder)
    remote_name, _, remote_branch = branch.partition("/")
    git(folder, "fetch", "--quiet", remote_name, remote_branch, timeout=300)
    target = git(folder, "rev-parse", branch)
    if target == before or is_ancestor(folder, target, before):
        return {"before": before, "after": before, "commits": [], "requirements": False}
    if not is_ancestor(folder, before, target):
        raise GitError("diverged", branch)
    git(folder, "merge", "--ff-only", "--quiet", target)
    problem = check(folder) if check else None
    if problem:
        git(folder, "reset", "--keep", before)
        raise GitError("broken", problem)
    save_state(folder, before, target)
    return {"before": before, "after": target, "commits": commits(folder, before, target),
            "requirements": requirements_changed(folder, before, target)}


def rollback(folder=None, check=check_code):
    """Go back to where the last /update started. {"before", "after", "commits"} where commits
    are the ones taken away. Raises GitError("nothing_to_undo") without an update to undo."""
    folder = folder or app_dir()
    _usable(folder)
    state = load_state(folder)
    if not state:
        raise GitError("nothing_to_undo")
    now = head(folder)
    back = state["before"]
    if now == back or not is_ancestor(folder, back, now):
        raise GitError("nothing_to_undo")
    taken = commits(folder, back, now)
    git(folder, "reset", "--keep", back)
    problem = check(folder) if check else None
    if problem:
        git(folder, "reset", "--keep", now)
        raise GitError("broken", problem)
    try:
        state_file(folder).unlink()
    except OSError:
        pass
    return {"before": now, "after": back, "commits": taken}
