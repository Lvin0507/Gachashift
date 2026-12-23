"""Arknights via MAA (PC client). MAA starts the game but never exits on its own, so we
watch its log for the completion message and then close it.

Before MAA, Gachashift opens the game itself and waits until it is ready: MAA waits a fixed
time (60 s by default) after opening the client and then starts, so an update still being
downloaded at the title screen made every task fail (3 Dec). An update shows as the game
writing to the disk; once that has been quiet for a while, the game is at its title screen.
MAA then finds the game already open and uses it (opening it again brings no second window).
MAA also needs a 16:9 window of at least 1280x720; on 3 Dec, after an update, the game's
window came up with a 1270x688 inside, so the window is set to 1280x720 when it isn't 16:9.
It is put where nothing covers it: MAA clicks with the real mouse, so a part under the
taskbar can't be clicked (3 Dec, once resized)."""

import os
import re
import subprocess
import time

from .. import report as R
from .. import system
from ..system import (StopRequested, gryphlink_launcher, gryphlink_processes, kill, kill_processes, log_size, pause,
                      process_running, read_since, ts)
from ..toolcheck import maa_config, maa_current
from ..toolupdate import ToolAlive, updaters_in, wait_for_updaters
from .base import FailureShots, Game, remove_file

# MAA writes gui.log in its UI language. Each list holds the text in zh-CN, zh-TW, en-US,
# ja-JP and ko-KR, from MAA's Res/Localizations (tools/check_upstream.py watches them).
DONE_MARKERS = ["任务已全部完成", "任務已全部完成", "All task(s) completed", "すべてのタスクが完了しました",
                "모든 작업을 완료했습니다"]
# The end of a run in which some tasks failed (Asst.TaskQueue.CompletedWithErrors): MAA is
# done just the same, and stays open
ENDED_WITH_ERRORS = ["任务已结束，以下任务出现错误", "任務已結束，以下任務出現錯誤",
                     "The task has finished, but errors occurred", "タスクが終了しました。以下のタスクでエラーが発生しました",
                     "작업이 완료되었으나, 다음 작업들에서 오류가 발생했습니다"]
# The task that gets into the game (TaskQueue.Task.WakeUp): when it fails, every task after
# it fails too
LOGIN_TASK = ["开始唤醒", "開始喚醒", "Login", "ウェイクアップ", "로그인"]
START_WORDS = ["开始任务:", "開始任務:", "Start task:", "タスク開始:", "작업 시작:"]
COMPLETE_WORDS = ["完成任务:", "完成任務:", "Complete task:", "タスク完了:", "작업 완료:"]
RECRUIT_CONFIRM = ["已确认招募", "已確認招募", "Recruit confirm", "募集を行いました", "모집 확정"]
RECRUIT_TASK = ["自动公招", "自動公招", "Auto Recruit", "公開求人", "공개모집"]
TASK_ERROR = ["任务出错:", "任務出錯:", "Task error:", "タスクエラー:", "작업 오류:"]


# Waiting for the game before MAA
WINDOW_WAIT = 180          # seconds for the game's window to appear
QUIET_BYTES = 1_000_000    # written in one look (5 s) that still counts as quiet
QUIET_SECONDS = 30         # this long quiet: the update is done (or there was none)
MIN_WAIT = 20              # the game gets at least this long to start up
MAX_UPDATE_WAIT = 30 * 60  # an update longer than this is left to MAA and the second attempt
MAA_SIZE = (1280, 720)     # MAA needs 16:9, at least 720 high


def needs_resize(size):
    width, height = size
    return height < MAA_SIZE[1] or abs(width * 9 - height * 16) > 16


def client_path(cfg):
    """The game's exe: the Games page, else the one MAA opens."""
    path = cfg.get("game_path") or ""
    if not path:
        data = maa_config(cfg)
        current = maa_current(data) if isinstance(data, dict) else None
        start = ((current or {}).get("Gui") or {}).get("StartUpSettings") or {}
        path = start.get("PcClientPath") or ""
    return path if path and os.path.isfile(path) else ""


def ready_client(path, exe, clock=time.time, wait=pause, log=print):
    """Open the game and wait until it is done updating, with a window MAA can use.
    {"started", "waited", "written", "resized": (old, new) or None}, or None when the game
    couldn't be opened or showed no window (MAA then opens it as before)."""
    info = {"started": False, "waited": 0.0, "written": 0, "resized": None}
    system.make_dpi_aware()   # window sizes in real pixels, as MAA measures them
    if not process_running(exe):
        try:
            subprocess.Popen([path], cwd=os.path.dirname(path))
            info["started"] = True
            log(f"[{ts()}] opening {exe} before MAA")
        except OSError as e:
            log(f"[{ts()}] could not open {path}: {e}")
            return None
    begin = clock()
    hwnd = None
    while clock() - begin < WINDOW_WAIT:
        hwnd = system.main_window_of(exe)
        if hwnd:
            break
        wait(3)
    if not hwnd:
        log(f"[{ts()}] {exe} showed no window in {WINDOW_WAIT} s; leaving it to MAA")
        return None
    first = last = system.written_by(system.pids_of(exe))
    quiet_since, told = None, 0
    while clock() - begin < MAX_UPDATE_WAIT:
        wait(5)
        now = system.written_by(system.pids_of(exe))
        if now - last < QUIET_BYTES:
            quiet_since = quiet_since or clock()
            if clock() - quiet_since >= QUIET_SECONDS and clock() - begin >= MIN_WAIT:
                break
        else:
            quiet_since = None
            if now - first >= (told + 100) * 1_000_000:
                told = (now - first) // 1_000_000
                log(f"[{ts()}] {exe} is updating ({told} MB so far); MAA waits")
        last = now
    else:
        log(f"[{ts()}] {exe} still busy after {MAX_UPDATE_WAIT // 60} min; starting MAA anyway")
    info["waited"], info["written"] = clock() - begin, last - first
    hwnd = system.main_window_of(exe) or hwnd
    try:
        size = system.client_size(hwnd)
        if needs_resize(size):
            new = system.set_client_size(hwnd, *MAA_SIZE)
            info["resized"] = (size, new)
            log(f"[{ts()}] {exe}'s window was {size[0]}x{size[1]}, not 16:9: set to {new[0]}x{new[1]}")
        elif system.keep_uncovered(hwnd):
            # MAA clicks with the real mouse: a click under the taskbar would land on it
            log(f"[{ts()}] moved {exe}'s window out from under the taskbar")
    except Exception as e:   # a window that won't be measured or moved: MAA says so itself
        log(f"[{ts()}] could not check {exe}'s window: {type(e).__name__}: {e}")
    return info


def note_client(rep, info):
    if not info:
        return
    if info["written"] >= 50_000_000:
        rep.note("note.client_update_waited", minutes=max(1, round(info["waited"] / 60)),
                 mb=round(info["written"] / 1_000_000))
    if info["resized"]:
        (ow, oh), (nw, nh) = info["resized"]
        rep.note("note.window_resized", old=f"{ow}x{oh}", new=f"{nw}x{nh}")


class MaaFailures(FailureShots):
    """MAA's gui.log while it runs: "任务出错: <task>" is logged as the task gives up, and MAA
    goes on to the next one, so the picture is taken right then."""

    def line(self, raw):
        names = _names(TASK_ERROR, raw)
        if names:
            self.failed(names[0], names[0])


def _names(words, text):
    """Task names after any of the words, to the end of the line: a name can have spaces."""
    pattern = r"(?:%s)[ \u00a0]*(.+?)[ \t]*$" % "|".join(map(re.escape, words))
    return [name.split("\\n")[0].strip() for name in re.findall(pattern, text, re.M)]


def parse_maa_log(text, reason, rep):
    started = _names(START_WORDS, text)
    finished = set(_names(COMPLETE_WORDS, text))
    errored = set(_names(TASK_ERROR, text))
    recruits = sum(text.count(word) for word in RECRUIT_CONFIRM)
    if not started:
        rep.note("note.no_records")
    for name in dict.fromkeys(started):  # keep order, drop repeats
        detail = f"x{recruits}" if name in RECRUIT_TASK and name in finished else ""
        # a task cut short by a stop didn't fail; it just didn't get to finish
        unfinished = R.SKIPPED if reason == "stopped" and name not in errored else R.FAIL
        rep.add(name, R.OK if name in finished else unfinished, detail)
    if errored & set(LOGIN_TASK) and not finished:
        # 3 Dec: the game was still updating at its title screen, MAA's login gave up and
        # every task after it failed; the second attempt after the other games is the fix
        rep.note("note.maa_login_failed")
    if reason not in ("done", "stopped"):
        rep.note("note.no_done_marker", reason=reason)
    return rep


class Arknights(Game):
    id = "arknights"
    required = ("maa_path", "maa_log")

    def game_exes(self):
        return (self.cfg.get("game_exe") or "Arknights.exe",)

    def launcher_running(self):
        return bool(gryphlink_processes())

    def launcher_key(self):
        return "arknights:gryphlink"

    def gryphlink_game(self):
        path = client_path(self.cfg)
        return path if path and gryphlink_launcher(path) else None

    def launcher_group(self):
        return "gryphlink"

    def launcher_screen(self):
        from ..updater import WindowsScreen
        return WindowsScreen(processes=gryphlink_processes, game_exes=self.game_exes())

    def run(self, timeout=1800):
        timeout = self.time_for(timeout)   # less when the scheduled run must be over sooner
        path, log = self.cfg["maa_path"], self.cfg["maa_log"]
        offset = log_size(log)
        folder = os.path.dirname(path)
        reason, stop, failures = "timeout", None, None
        # MAA hands over to MAA.Updater.exe to install an update (at launch, or once its tasks
        # are done) and is started again by it, so a gap only counts once it lasts
        alive = ToolAlive(lambda: process_running("MAA.exe") or bool(updaters_in(folder)), name="MAA")
        client = None
        try:
            game = client_path(self.cfg)
            if game:
                client = ready_client(game, self.game_exes()[0])
                offset = log_size(log)   # MAA's log from here on
            print(f"[{ts()}] starting {path}")
            subprocess.Popen([path], cwd=os.path.dirname(path))
            start = time.time()
            watch = self.watch(log)
            self.live = lambda: parse_maa_log(read_since(log, offset), "running", self.new_report())
            failures = MaaFailures(log, self.snap, remove_file, offset) if self.shot_dir else None
            rounds = 0
            while time.time() - start < timeout:
                # every 3 s for the failure pictures; the rest every 15 s as before
                pause(3)
                rounds += 1
                if failures:
                    failures.poll()
                if rounds % 5:
                    continue
                if self.stuck(watch):
                    reason = "stalled"
                    break
                if any(m in read_since(log, offset) for m in DONE_MARKERS + ENDED_WITH_ERRORS):
                    reason = "done"
                    break
                if alive.gone():
                    reason = "exited"
                    break
            pause(10)  # let MAA finish writing its log
        except StopRequested as e:
            stop, reason = e, "stopped"
        finally:
            if failures:
                self.failure_shots = failures.close()
            wait_for_updaters(folder)
            # the Arknights PC client can bring up GRYPHLINK too
            leftovers = ["MAA.exe", self.cfg.get("game_exe") or "Arknights.exe"]
            self.capture(leftovers)
            kill(leftovers)
            kill_processes(gryphlink_processes())
            time.sleep(3)
        rep = parse_maa_log(read_since(log, offset), reason, self.new_report())
        note_client(rep, client)
        if stop:
            stop.report = rep
            raise stop
        return rep
