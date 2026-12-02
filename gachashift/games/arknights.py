"""Arknights via MAA (PC client). MAA starts the game but never exits on its own, so we
watch its log for the completion message and then close it."""

import os
import re
import subprocess
import time

from .. import report as R
from ..system import (StopRequested, gryphlink_processes, kill, kill_processes, log_size, pause,
                      process_running, read_since, ts)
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

    def launcher_group(self):
        return "gryphlink"

    def launcher_screen(self):
        from ..updater import WindowsScreen
        return WindowsScreen(processes=gryphlink_processes, game_exes=self.game_exes())

    def run(self, timeout=1800):
        path, log = self.cfg["maa_path"], self.cfg["maa_log"]
        offset = log_size(log)
        folder = os.path.dirname(path)
        reason, stop, failures = "timeout", None, None
        # MAA hands over to MAA.Updater.exe to install an update (at launch, or once its tasks
        # are done) and is started again by it, so a gap only counts once it lasts
        alive = ToolAlive(lambda: process_running("MAA.exe") or bool(updaters_in(folder)), name="MAA")
        try:
            print(f"[{ts()}] starting {path}")
            subprocess.Popen([path], cwd=os.path.dirname(path))
            start = time.time()
            watch = self.watch(log)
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
        if stop:
            stop.report = rep
            raise stop
        return rep
