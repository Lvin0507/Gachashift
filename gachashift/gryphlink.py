"""GRYPHLINK (the launcher of Arknights' PC client and of Endfield) and the client updates that
only it installs.

MAA starts Arknights by itself, so the launcher is never opened in a normal morning. A big
client update is downloaded by the launcher alone: until somebody opened it and pressed its
update button, the game couldn't be played.

What the launcher shows is read from its own log, not from a picture. games.log (under
AppData\\LocalLow\\Gryphline\\<id>\\logs) names the page that is open, the big button's state
in words, the version its server has, and every window it puts up. From this PC's log of
2 Nov 2026, when Arknights went from 72.0.0 to 74.0.1 by hand:

    20:36:29.572  OnMainBtnStateInfoChanged ... strState:start_game     what was installed
    20:36:29.843  OnLastestGameInfoChanged ... {"action":1, ... "version":"74.0.1"}
    20:36:29.843  OnMainBtnStateInfoChanged ... strState:update_game    once its server answered
    20:36:31.070  OnNotifyShowModalDlg bShow:true ... strTitle:update_game_msg_box    the click
    20:38:28.573  OnNotifyShowModalDlg bShow:false ... strTitle:update_game_msg_box   confirmed
    20:38:28.799  ... strState:downloading, then checking_download_zip and installing
    20:43:55.792  ... strState:start_game

So start_game straight after the page opens says nothing yet: the answer of its server comes a
moment later. The launcher opens on the page it likes (Endfield's, on this PC);
"--game=arknights --reason=4" is what its own desktop shortcut passes to open on Arknights'.

Its button texts, for reference (they are in Games.exe as a Qt translation table): 開始遊戲
start_game, 更新遊戲 update_game, 下載遊戲 download_game, 暫停下載 / 繼續下載, 校驗中, 安裝中.

Only the question it asks after the update button ("update_game_msg_box") is answered. Any
other window it puts up (its own update, an agreement, an error) is left for the player and
named in the report: an agreement is theirs to accept."""

import glob
import json
import ntpath
import os
import re
import subprocess
import time

from .system import log_size, read_since
from .updater import MAX_HOURS, MAX_NUDGES, NUDGE_AFTER, RUN_ENDING, STEP, STUCK_AFTER, LauncherUpdate

VENDORS = ("Gryphline", "Hypergryph")      # the launcher outside and inside China
NAMES = {"arknights": "arknights", "endfield": "endfield"}   # game id -> the launcher's name for it
BUTTON = (0.845, 0.865)      # the big button, as fractions of the window, when it isn't found
NEAR = 0.2
WINDOW_WAIT = 120            # seconds for its window to open (it may update itself first)
PAGE_WAIT = 60               # seconds for its server to say whether there is an update
CLICK_WAIT = 20              # seconds for a click to show in the log
TAIL = 3_000_000             # bytes of an old log that are looked through
OURS = ("update_game_msg_box",)   # the only question that is answered
WRITING = 20_000             # bytes a second written to the disk that count as downloading (its
#                              log alone, a few lines every five minutes, stays far below)

WORKING = ("downloading", "queuing_download", "checking_download_zip", "installing",
           "checking_game_complete")
PAUSED = ("download_paused", "continue_download")
STARTING = ("in_game", "prepare_start_game")

_UUID = r"([0-9a-f]{32})"
_SESSION = re.compile(r"\] enter main\s*$")
_CONFIG = re.compile(r"PrintConfig item:strProjectName: ([^,]*),.*?strGameDirName: ([^,]*), strGameUUID: " + _UUID)
_PAGE = re.compile(r"(?:_SwitchGame m_strCurUUID:[0-9a-f]*, strUUID:|OnWndGameChanged strOldGameUUId:[0-9a-f]*, "
                   r"strNewGameUUId:)" + _UUID)
_STATE = re.compile(r"OnMainBtnStateInfoChanged info:strUUID:" + _UUID + r", eDownloadBtnState:\d+, strState:(\w+)")
_LATEST = re.compile(r"OnLastestGameInfoChanged m_strUUID:" + _UUID + r", m_lastestGameInfo:(\{.*)")
_ANSWER = re.compile(r"OnQuery_ProtocolVer_LauncherVer_GameVer_Result (?:strGameUUId|m_strUUID|m_strUUId):"
                     + _UUID + r",.*?result:bRet=(\w+), nCode=(-?\d+)")
_VERSION = re.compile(r"OnGameVerChanged strGameUUId:" + _UUID + r", strGameVer:([^\s,]*)")
_MODAL = re.compile(r"OnNotifyShowModalDlg bShow:(true|false), m_nShowModalDlgCount:\d+, strTitle:(\w*)")
_MESSAGE = re.compile(r"show msg box wnd, title:(.*?), strContent:(.*)$")


def log_file(home=None):
    """The launcher's games.log (the one written last, when there are several), or None."""
    home = home or os.path.expanduser("~")
    found = []
    for vendor in VENDORS:
        found += glob.glob(os.path.join(home, "AppData", "LocalLow", vendor, "*", "logs", "games.log"))
    return max(found, key=os.path.getmtime) if found else None


def tail(path, size=TAIL):
    """The end of a log that is already there."""
    return read_since(path, max(0, log_size(path) - size)) if path else ""


def _head(path):
    try:
        with open(path, "rb") as f:
            return f.read(64)
    except OSError:
        return b""


def _bytes(path, offset):
    try:
        with open(path, "rb") as f:
            f.seek(offset)
            return f.read()
    except OSError:
        return b""


class Follower:
    """Hands out what is added to the launcher's log, a call at a time. The log is replaced
    when it reaches 20 MB (games.log becomes games.1.log), and installing an update writes
    4 MB a minute, so what was added is read from both."""

    def __init__(self, path, offset=None):
        self.path = path
        self.offset = (os.path.getsize(path) if os.path.exists(path) else 0) if offset is None else offset
        self.head = _head(path)
        self.rest = b""

    def new(self):
        """The whole lines added since the last call."""
        head = _head(self.path)
        try:
            size = os.path.getsize(self.path)
        except OSError:
            return ""
        data = b""
        if size < self.offset or (self.head and head[:len(self.head)] != self.head):
            data = _bytes(self.path[:-len(".log")] + ".1.log", self.offset)
            self.offset = 0
        added = _bytes(self.path, self.offset)
        self.offset += len(added)
        self.head = head
        data = self.rest + data + added
        cut = data.rfind(b"\n") + 1
        data, self.rest = data[:cut], data[cut:]
        return data.decode("utf-8", errors="ignore")


def session_start(path, size=TAIL):
    """Where in the log the launcher that is open now started (its last "enter main"), or the
    start of the part looked through."""
    base = max(0, (os.path.getsize(path) if os.path.exists(path) else 0) - size)
    data = _bytes(path, base)
    at = data.rfind(b"] enter main")
    return base + (data.rfind(b"\n", 0, at) + 1 if at >= 0 else 0)


def games(text):
    """{uuid: (the launcher's name for the game, its usual folder name)} as the launcher lists
    them each time it starts."""
    return {uuid: (name.strip(), folder.strip()) for name, folder, uuid in _CONFIG.findall(text)}


def game_uuid(game_path, text="", name=""):
    """The launcher's id of the game installed at game_path: the name of the folder it keeps in
    the game's launcher_tmp, else what its log lists under that name."""
    folder = os.path.join(os.path.dirname(game_path or ""), "launcher_tmp")
    try:
        ids = [n for n in os.listdir(folder) if re.fullmatch(_UUID, n) and os.path.isdir(os.path.join(folder, n))]
    except OSError:
        ids = []
    if len(ids) == 1:
        return ids[0]
    listed = games(text)
    named = [uuid for uuid, (project, _) in listed.items() if project == name]
    if len(named) == 1 and (not ids or named[0] in ids):
        return named[0]
    return ""


class Status:
    """What the log says about one game since the launcher started."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.page = None        # the uuid of the page that is open
        self.state = None       # the big button on the game's page: start_game, update_game, ...
        self.answered = False   # its server said whether there is an update
        self.version = ""       # installed
        self.target = ""        # what its server has
        self.action = None      # 1 when its server says to update
        self.modals = []        # the windows it has put up and not closed, by their names
        self.message = ""       # the text of the last message box
        self.patched = 0        # files it has patched while installing

    @property
    def asking(self):
        """The name of a window it is waiting behind, that isn't answered here."""
        for name in self.modals:
            if name not in OURS:
                return name or "?"
        return ""


def read(text, uuid, status=None):
    """Status of the game `uuid` from the launcher's log lines; `status` is one read so far,
    which the lines are added to."""
    status = status or Status()
    for line in text.splitlines():
        if _SESSION.search(line):
            status.reset()   # started again (it does after updating itself)
            continue
        if "Execute patch msg" in line:
            status.patched += 1   # thousands of these a minute while it installs
            continue
        found = _PAGE.search(line)
        if found:
            status.page = found.group(1)
            continue
        found = _STATE.search(line)
        if found:
            if found.group(1) == uuid:
                status.state = found.group(2)
            continue
        found = _MODAL.search(line)
        if found:
            if found.group(1) == "true":
                status.modals.append(found.group(2))
            elif found.group(2) in status.modals:
                status.modals.remove(found.group(2))
            continue
        found = _MESSAGE.search(line)
        if found:
            status.message = found.group(2).strip()
            continue
        if uuid not in line:
            continue
        found = _LATEST.search(line)
        if found:
            _latest(status, found.group(2))
            continue
        found = _ANSWER.search(line)
        if found:
            if found.group(2) == "true" and found.group(3) == "200":
                status.answered = True
            continue
        found = _VERSION.search(line)
        if found and found.group(2):
            status.version = found.group(2)
    return status


def _latest(status, text):
    try:
        info = json.loads(text.strip())
    except ValueError:
        # the line was cut, or more follows the braces: the two values are enough
        action = re.search(r'"action":(\d+)', text)
        version = re.search(r'"version":"([^"]*)"', text)
        info = {"action": int(action.group(1)) if action else None,
                "version": version.group(1) if version else ""}
    if isinstance(info, dict):
        status.action = info.get("action")
        status.target = str(info.get("version") or "")


def verdict(status, uuid):
    """One word for what the launcher shows for the game:
    asking      a window is up that isn't answered here (status.asking names it)
    wrong_page  another game's page is open
    no_update   start_game, after its server answered that there is nothing to update
    update      update_game
    question    the question after the update button is up
    working     downloading, checking or installing
    paused      a download that was paused
    started     the game is starting or running
    unknown     nothing readable yet (its server hasn't answered, or a state not known here)"""
    if status.asking:
        return "asking"
    if status.modals:
        return "question"
    if status.page and status.page != uuid:
        return "wrong_page"
    if status.state == "update_game":
        return "update"
    if status.state in WORKING:
        return "working"
    if status.state in PAUSED:
        return "paused"
    if status.state in STARTING:
        return "started"
    if status.state == "start_game" and status.answered and status.page == uuid and status.action != 1:
        # action 1 is its server saying "update": the button follows in the same moment
        return "no_update"
    return "unknown"


def transferred(processes):
    """Bytes written so far by the launcher's processes, or None when Windows won't say."""
    total, seen = 0, False
    for p in processes():
        try:
            total += p.io_counters().write_bytes
            seen = True
        except Exception:   # psutil.Error (it runs elevated and this may not), or it just closed
            continue
    return total if seen else None


def folder_state(folder):
    """(files, their size, the newest change) of what the launcher is downloading."""
    files, size, newest, folders = 0, 0, 0, [folder]
    while folders:
        try:
            with os.scandir(folders.pop()) as entries:
                for entry in entries:
                    if entry.is_dir(follow_symlinks=False):
                        folders.append(entry.path)
                    else:
                        info = entry.stat(follow_symlinks=False)
                        files, size, newest = files + 1, size + info.st_size, max(newest, info.st_mtime)
        except OSError:
            continue
    return files, size, newest


class GryphlinkUpdate(LauncherUpdate):
    """One game's update in GRYPHLINK. The launcher is opened by open() (or was brought up by
    the game: attach()), looked at with check(), and begin() and wait() see the update through.

    screen: its windows (updater.WindowsScreen; tests pass a fake). log: its games.log.
    feed: gives what was added to that log since it was last called, for tests."""

    where = "hint.update_gryphlink"   # for the report's "updated in ..."

    def __init__(self, gid, game_path, launcher, log, screen, clock=time.time, sleep=None,
                 run=subprocess.Popen, feed=None, close=None, written=None, folder=None):
        super().__init__(gid, screen, f"{gid}:gryphlink", "gryphlink", clock=clock, sleep=sleep)
        self.game_path, self.launcher, self.log, self.run = game_path, launcher, log, run
        self.name = NAMES.get(gid, gid)
        self.uuid = ""
        self.was = self.target = None   # the versions, for the report
        self.asked = ""                 # what the launcher asked that wasn't answered
        self._follower = None
        self._feed = feed or (lambda: self._follower.new() if self._follower else "")
        self._status, self._early = Status(), ""
        self._close = close or self._kill
        self._written = written or (lambda: transferred(lambda: _processes(self.screen)))
        self._folder = folder or (lambda: folder_state(os.path.join(os.path.dirname(game_path), "launcher_tmp")))
        self._last = None

    @staticmethod
    def _kill():
        from .system import gryphlink_processes, kill_processes
        kill_processes(gryphlink_processes())

    def close(self):
        self._close()

    # -- reading --
    def status(self):
        fresh = self._feed()
        if not self.uuid:
            # the game's id isn't known until the launcher has listed its games
            self._early += fresh
            self.uuid = game_uuid(self.game_path, self._early, self.name)
            if not self.uuid:
                return self._status
            fresh, self._early = self._early, ""
        status = read(fresh, self.uuid, self._status)
        if status.version and not self.was and status.state not in WORKING:
            self.was = status.version
        if status.target:
            self.target = status.target
        if status.asking:
            self.asked = status.message if "msg_box" in status.modals and status.message else status.asking
        return status

    def look(self):
        status = self.status()
        return verdict(status, self.uuid) if self.uuid else "unknown"

    def busy(self):
        """True when the launcher got on with the update since the last call: another state,
        files patched, its download folder changed, or enough written to the disk. Its log
        says nothing while it downloads (2 Nov: silent from 20:38:36 to 20:42:30)."""
        status = self.status()
        now = (self.clock(), (status.state, status.patched), self._folder(), self._written())
        last, self._last = self._last, now
        if last is None:
            return False
        if now[1] != last[1] or now[2] != last[2]:
            return True
        seconds = now[0] - last[0]
        return (now[3] is not None and last[3] is not None and seconds > 0
                and now[3] - last[3] >= WRITING * seconds)

    # -- opening --
    def open(self):
        """Start the launcher on the game's page. False when it couldn't be started."""
        old = tail(self.log)
        self.uuid = self.uuid or game_uuid(self.game_path, old, self.name)
        self.name = games(old).get(self.uuid, ("", ""))[0] or self.name   # as the launcher calls the game
        if self.log:
            self._follower = Follower(self.log)
        try:
            self.run([self.launcher, f"--game={self.name}", "--reason=4"], cwd=ntpath.dirname(self.launcher))   # a Windows path, wherever this runs
        except OSError as e:
            print(f"{self.gid}: could not open GRYPHLINK: {e}")
            return False
        return True

    def attach(self):
        """The launcher is open already (the game brought it up): read from where it started."""
        if self.log:
            self._follower = Follower(self.log, session_start(self.log))

    def check(self, window_wait=WINDOW_WAIT, page_wait=PAGE_WAIT):
        """What the launcher shows for the game, once it has settled: a verdict() word, or
        "no_window". The same answer twice, five seconds apart, counts: start_game is what it
        shows until its server answers."""
        began, shown, last = self.clock(), None, None
        while True:
            found = self.look()
            if shown is None and self.screen.window():
                shown = self.clock()
            # a window of its own can be up before the main one is shown at all (its own
            # update, 23 Dec 2026 20:47), so that is read from the log without waiting for it
            if found == last and (found == "asking" or (shown is not None and found not in ("unknown", "wrong_page"))):
                return found
            now = self.clock()
            if shown is None and now - began >= window_wait:
                return found if found == "asking" else "no_window"
            if shown is not None and now - shown >= page_wait:
                return found
            last = found
            self.sleep(5)

    # -- updating --
    def _spot(self, pic):
        from .buttonfind import far_apart, find_button
        spot = find_button(*pic) if pic else None
        return spot if spot and not far_apart(spot, BUTTON, NEAR) else BUTTON

    def _after(self, wanted, wait=CLICK_WAIT):
        """Wait until the log shows one of the wanted verdicts, or "asking"; else the last."""
        began = self.clock()
        while True:
            found = self.look()
            if found in wanted or found == "asking" or self.clock() - began >= wait:
                return found
            self.sleep(2)

    def _answer(self, hwnd, windows_before, enter):
        """Say yes to the question after the update button: its button, or Enter."""
        from .buttonfind import far_apart, find_button, find_panel_button
        from .updater import DIALOG_AREA
        new = [d for d in self.screen.dialogs(hwnd) if d not in windows_before]
        target, spot = (new[0] if new else hwnd), None
        if not enter:
            if new and self.screen.front(target):
                pic = self.screen.picture(target)
                spot = find_button(*pic, area=(0.0, 0.3, 1.0, 1.0)) if pic else None
            elif not new:
                pic = self._picture()[1]
                spot = (find_panel_button(*pic, area=DIALOG_AREA) or find_button(*pic, area=DIALOG_AREA)) if pic else None
                if spot and not far_apart(spot, self.position, 0.08):
                    spot = None
        if spot:
            print(f"{self.gid}: GRYPHLINK asks whether to update now; clicking its button")
            self.screen.click(target, *spot)
        else:
            print(f"{self.gid}: GRYPHLINK asks whether to update now; pressing Enter")
            self.screen.enter(target)

    def begin(self):
        """Press the update button and see the download start. "downloading", or the key of
        why it didn't."""
        self.started = self.clock()
        found = self.look()
        if found == "working":
            return self._downloading(self.screen.window())   # going already: a click would pause it
        if found == "asking":
            return self.finish("hint.update_asks")
        if found not in ("update", "paused", "question"):
            return self.finish("hint.update_no_button")
        hwnd, pic = self._picture()
        if pic is None:
            return self.finish("hint.update_no_window")
        self.position = self._spot(pic)
        for enter in (False, True):
            windows_before = set(self.screen.dialogs(hwnd))
            if found != "question":
                self.screen.click(hwnd, *self.position)
                found = self._after(("question", "working", "started", "no_update"))
            if found == "question":
                self._answer(hwnd, windows_before, enter)
                self.sleep(3)   # the download is logged a moment after the question closes
                found = self._after(("working", "started", "no_update", "update"))
            if found == "working":
                self.busy()
                return self._downloading(self.screen.window() or hwnd)
            if found == "asking":
                return self.finish("hint.update_asks")
            if found in ("started", "no_update") or self.screen.game_running():
                # nothing to download after all; a game the click started is started the
                # usual way later
                from .system import kill
                kill([n for n in getattr(self.screen, "game_exes", ()) if n])
                return self.finish("done")
            hwnd, pic = self._picture()
            if pic is None:
                return self.finish("hint.update_no_window")
        return self.finish("hint.update_no_progress")

    def finish(self, result):
        super().finish(result)
        # one still downloading when the run ends is left to go on
        if result not in (RUN_ENDING, "hint.update_too_long"):
            self.close()
        return result

    def wait(self, deadline_hours=MAX_HOURS, until=None):
        """Wait until the button says start again. "done", or the key of why not."""
        if self.result:
            return self.result
        moved = paused = self.clock()
        gone = None
        ready = False
        while True:
            now = self.clock()
            if until is not None and now >= until:
                return self.finish(RUN_ENDING)
            if now - self.started >= deadline_hours * 3600:
                return self.finish("hint.update_too_long")
            found = self.look()
            if found == "started" or self.screen.game_running():
                return self.finish("done")
            if self._status.state == "start_game" and not self._status.modals:
                if ready:
                    return self.finish("done")
                ready = True       # twice: it shows start_game for a moment before update_game
                self.sleep(5)
                continue
            ready = False
            if found == "asking":
                return self.finish("hint.update_asks")
            if not self.screen.pids():
                gone = gone or now
                if now - gone > 120:
                    return self.finish("hint.update_no_window")
            else:
                gone = None
            if self.busy():
                moved = now
            if found != "paused":
                paused = now
            elif now - paused >= NUDGE_AFTER and self.nudges < MAX_NUDGES:
                # a download that stopped (the connection dropped): its button goes on with it
                hwnd, pic = self._picture()
                if pic is not None:
                    self.nudges += 1
                    print(f"{self.gid}: the download is paused; clicking the button to go on")
                    self.screen.click(hwnd, *(self.position or self._spot(pic)))
                    self.screen.minimize(hwnd)
                paused = now
            if now - moved >= STUCK_AFTER:
                return self.finish("hint.update_stuck" if found in ("working", "paused") else "hint.update_no_progress")
            self.sleep(STEP)


def _processes(screen):
    import psutil
    found = []
    for pid in screen.pids():
        try:
            found.append(psutil.Process(pid))
        except Exception:
            continue
    return found
