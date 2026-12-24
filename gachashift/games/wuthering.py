"""Wuthering Waves via ok-ww: -t DailyTask -e (its daily one-dragon run) or -t GardenTask -e
(the weekly garden only).

DailyTask spends the day's 180 Waveplates on what its own page in ok-ww says (Tacet
Suppression, Forgery, Simulation or the cultivation target), claims the daily activity rewards,
the mail and the Pioneer Podcast, checks the weekly garden and runs it if it isn't done, and
can farm Nightmare Nests and 4C echoes after; those choices stay in ok-ww. Its steps are read
from the log: "info_set ..." lines are the same in every UI language, the others are listed in
each of ok-ww's languages.

ok-ww exits by itself after a successful run but stays open after a task exception, so we also
watch its log for the end of the task and always close it ourselves. The Steam build opens
Kuro's launcher (launcher_main.exe), which needs a click on its start button, so we open the
game through Steam with admin rights, click the button, and hand the running game to ok-ww."""

import os
import re
import subprocess
import time

import psutil

from .. import report as R
from ..system import (StopRequested, kill, kill_processes, launch_and_click, log_size, pause,
                      processes_in, read_since, open_steam_game, ts)
from ..toolupdate import ToolAlive, wait_for_updaters
from .base import Game

GAME_EXE = "Client-Win64-Shipping.exe"
# ok-ww writes its log in its UI language: zh-CN, zh-TW, English, Japanese, Korean, Spanish,
# from ok-ww's i18n folder (tools/check_upstream.py watches them)
DONE = ["乐园任务完成", "樂園任務完成", "Garden task completed", "楽園タスク完了", "낙원 임무 완료",
        "Tarea del jardín completada"]
CURRENT = ["当前乐园进度：", "當前樂園進度：", "Garden current: ", "現在の楽園進捗: ", "현재 낙원 진행도: ",
           "Progreso actual del jardín: "]
FAILED = "exception stopped"  # from ok-script, not translated
# progress appears as "当前乐园进度：[6000_1.00]" when full (older ok-ww: "本周游历值_1.00, 4400/6000")
PROGRESS = re.compile(r"本周游历值_[\d.]+, (\d+/\d+|已达到上限)|(?:%s)\[(\d+)_"
                      % "|".join(map(re.escape, CURRENT)))
EXCEPTION = re.compile(r"^Exception: (.+)$", re.M)
# ok-ww's job name when it gave up waiting 10 min for the game to reach the world (from its
# BaseWWTask.ensure_main, not translated). Seen on 5 Dec: a small in-game patch had finished and
# the game showed "更新完成，请重新启动游戏。" with only an 退出 button, which ok-ww doesn't know
# (it only handles "游戏即将重启" + 确认). The patch is in place by then, so the game only needs
# to be closed and started again.
LOGIN_TIMEOUT = "quit after login timeout"
RESTART_NEEDS = 300   # seconds a second start of the game is worth trying in

DAILY = "DailyTask"

# The download inside the game, before the login (22 Dec 2026: 12.58 GB after the launcher's own
# update). ok-ww gives up after 10 minutes, and closing the game then stops the download. The
# game is known to be downloading by how much it writes to the disk.
DOWNLOAD_SAMPLE = 30             # seconds between two looks
DOWNLOAD_RATE = 500_000          # bytes a second that count as downloading
DOWNLOAD_QUIET = 4               # looks in a row below that before it counts as done
DOWNLOAD_MAX = 90 * 60           # the longest wait
DOWNLOAD_THEN = 20 * 60          # kept before the run's deadline for playing afterwards


def _line_end(words):
    """One of these as the whole end of a log line ("DailyTask:每日任务已完成")."""
    return re.compile(r"(?:%s)[ \t\r]*$" % "|".join(map(re.escape, words)), re.M)


def _any(words):
    return re.compile("|".join(map(re.escape, words)))


# DailyTask's lines, from ok-ww's i18n: zh-CN, zh-TW, English (the msgid), Japanese, Korean, Spanish
# ok-ww 4.0.1 ends with another line when it couldn't open the Pioneer Podcast page: the run
# is complete all the same (24 Dec 2026: the garden, done, was shown as cut off)
DAILY_DONE_NO_PODCAST = [
    "每日任务已结束。未识别到先约电台页面，已跳过奖励领取。",
    "每日任務已結束。未辨識到先約電台頁面，已跳過獎勵領取。",
    "Daily tasks finished. Battle Pass rewards skipped because the page was not detected.",
    "デイリー任務が終了しました。先駆ラジオの画面を確認できなかったため、報酬の受け取りをスキップしました。",
    "일일 임무가 끝났습니다. 선약 방송국 화면을 확인할 수 없어 보상 수령을 건너뛰었습니다.",
    "Tareas diarias finalizadas. Se omitieron las recompensas del pase de batalla porque no se detectó la página."]
DAILY_DONE = _line_end(["每日任务已完成", "每日任務已完成", "Daily Task Completed", "デイリータスク完了",
                        "일일 작업 완료", "Tarea diaria completada"] + DAILY_DONE_NO_PODCAST)
PODCAST = _line_end(["领取先约电台奖励", "領取先約電臺獎勵", "battle pass", "先駆ラジオの報酬を受け取ります",
                     "선약 방송 보상을 수령합니다", "Se recogen las recompensas del pase de batalla"])
PODCAST_FAILED = _any(["无法领取先约电台奖励", "無法領取先約電臺獎勵", "can not battle pass",
                       "先駆ラジオの報酬を受け取れません", "선약 방송 보상을 수령할 수 없습니다",
                       "No se pueden recoger las recompensas del pase",
                       # 4.0.1: its page wasn't recognised, so nothing was claimed
                       "未识别到先约电台页面，跳过奖励领取", "未辨識到先約電台頁面，跳過獎勵領取",
                       "Battle Pass page not detected. Skipping rewards",
                       "先駆ラジオの画面を確認できないため、報酬の受け取りをスキップします",
                       "선약 방송국 화면을 확인할 수 없어 보상 수령을 건너뜁니다",
                       "No se detectó la página del pase de batalla"] + DAILY_DONE_NO_PODCAST)
GARDEN_ALREADY = _any(["每周乐园任务已完成", "每週樂園任務已完成", "weekly garden already completed",
                       "週間の楽園タスクは完了済みです", "주간 낙원 임무가 이미 완료되었습니다",
                       "La tarea semanal del jardín ya está completada"])
GARDEN_FAILED = _any(["乐园任务失败", "樂園任務失敗", "GardenTask Failed", "楽園タスクに失敗しました",
                      "낙원 임무 실패", "Error en la tarea del jardín"])
NEST_FAILED = _any(["梦魇巢穴任务失败", "夢魘巢穴任務失敗", "NightmareNestTask Failed",
                    "ナイトメアの巣タスクに失敗しました", "악몽의 둥지 임무 실패",
                    "Error en la tarea de nidos de pesadilla"])
FARM_FAILED = _any(["刷共鸣者材料失败", "刷共鳴者材料失敗", "CultivationTask Failed", "育成素材周回に失敗しました",
                    "육성 재료 파밍 실패", "Falló el farmeo de recursos de mejora"])
ECHO_4C = _any(["开始传送并刷取4C声骸", "開始傳送並刷取4C聲骸", "start teleport to farm 4C echo",
                "テレポートしてコスト4音骸の収集を開始します", "순간이동 후 코스트 4 에코 파밍을 시작합니다",
                "iniciando teletransporte para farmear ecos de coste 4"])
# CultivationTask's "Stop Reason" (its info_set key is translated): why it stopped farming
STOP_REASON = re.compile(r"info_set (?:停止原因|停止理由|Stop Reason|중단 사유|Motivo de parada) (.+?)\s*$", re.M)
# from ok-script's info_set, not translated
POINTS = re.compile(r"info_set total daily points (\d+)")
STEP = {"daily": re.compile(r"info_set current task claim daily\b"),
        "mail": re.compile(r"info_set current task claim mail\b"),
        "garden": re.compile(r"info_set current task check weekly garden\b")}
DAILY_POINTS = 100   # activity points the day's rewards need
ECHO_BOX_POINTS = 20  # what the task finished by opening an Echo box adds (5 Dec: 90 read, 110 in game)


def is_daily(task):
    return (task or "") == DAILY


def ended(text, task="GardenTask"):
    if is_daily(task):
        return bool(DAILY_DONE.search(text)) or FAILED in text
    return any(word in text for word in DONE) or FAILED in text


def parse_ww_log(text, rep):
    """Decide from ok-ww's own completion and failure lines, not loose keywords."""
    if not text.strip():
        rep.add("garden", R.WARN)
        rep.note("note.no_records")
        return rep
    progress = PROGRESS.findall(text)
    detail = next((a or b for a, b in reversed(progress) if a or b), "")
    if detail in ("已达到上限", "6000"):
        detail = "max"
    if any(word in text for word in DONE):
        rep.add("garden", R.OK, detail)
    elif FAILED in text:
        reasons = EXCEPTION.findall(text)
        rep.add("garden", R.FAIL, reasons[-1].strip() if reasons else "")
    elif "game exited" in text:
        rep.add("garden", R.FAIL, "game closed")
    else:
        rep.add("garden", R.WARN, detail)
    return rep


def _garden_status(text):
    """The weekly garden inside a DailyTask run: already done, run now, or failed."""
    if GARDEN_ALREADY.search(text):
        return R.ALREADY, ""
    if GARDEN_FAILED.search(text):
        return R.FAIL, ""
    garden = parse_ww_log(text, R.GameReport("wuthering")).tasks[0]
    return (garden.status, garden.detail) if garden.status == R.OK else (R.WARN, garden.detail)


def parse_daily_log(text, rep):
    """A DailyTask run: one row per step it reached, in order. Each step's start is found in
    the log; a step counts as done once a later one has started or the run says it finished.
    A run that stopped on an error marks the step it was in."""
    if not text.strip():
        rep.add("daily", R.WARN)
        rep.note("note.no_records")
        return rep
    readings = list(POINTS.finditer(text))
    first_points = int(readings[0].group(1)) if readings else None
    already = first_points is not None and first_points >= DAILY_POINTS
    # The points are read when the guidebook opens, before the Waveplates are spent, and read
    # again at the end only with ok-ww's "Use Echo Box for Daily Echo" on. A reading is the
    # day's total if nothing was farmed after it.
    claimed = STEP["daily"].search(text)
    final_points = None
    if readings and (already or (claimed and readings[-1].start() > claimed.start())):
        final_points = int(readings[-1].group(1))
    # With "Use Echo Box" on, a reading under 100 after the claim makes ok-ww open one Echo box
    # (which finishes one more task) and claim again, and that is the end: it doesn't read the
    # points a third time. So a claim after the last reading means the reading is a floor.
    claims = [m.start() for m in STEP["daily"].finditer(text)]
    more_after = (final_points is not None and not already and len(claims) > 1
                  and claims[-1] > readings[-1].start())
    starts = []   # (where in the log, step)
    m = POINTS.search(text)
    if m and not already:
        starts.append((m.start(), "stamina"))   # Waveplates are spent right after this reading
    for key, pattern in STEP.items():
        m = pattern.search(text)
        if m:
            starts.append((m.start(), key))
    for key, pattern in (("podcast", PODCAST), ("echo4c", ECHO_4C), ("nest", NEST_FAILED)):
        m = pattern.search(text)
        if m:
            starts.append((m.start(), key))
    starts.sort()
    finished = bool(DAILY_DONE.search(text))
    if not starts:
        starts = [(0, "daily")]
    last = starts[-1][1]
    reasons = EXCEPTION.findall(text)
    for _, key in starts:
        status, detail = R.OK, ""
        if key == "daily" and already:
            status, detail = R.ALREADY, f"points {final_points}"
        elif key == "daily" and more_after:
            status = R.OK if final_points + ECHO_BOX_POINTS >= DAILY_POINTS else R.WARN
            detail = f"points {final_points}+"
        elif key == "daily" and final_points is not None:
            status = R.OK if final_points >= DAILY_POINTS else R.WARN
            detail = f"points {final_points}"
        elif key == "stamina" and FARM_FAILED.search(text):
            reasons_why = STOP_REASON.findall(text)
            status, detail = R.FAIL, reasons_why[-1] if reasons_why else ""
        elif key == "nest":
            status = R.FAIL   # only seen when it failed; the run goes on without it
        elif key == "podcast" and PODCAST_FAILED.search(text):
            status, detail = R.WARN, "not claimed"
        elif key == "garden":
            status, detail = _garden_status(text[text.find("check weekly garden"):])
        if key == last and not finished:
            if FAILED in text:
                status, detail = R.FAIL, reasons[-1].strip() if reasons else ""
            elif "game exited" in text:
                status, detail = R.FAIL, "game closed"
            elif status in R.CLEAN:
                status = R.WARN   # cut off: stuck, or over the time limit
        rep.add(key, status, detail)
    return rep


def never_got_in(text):
    """ok-ww waited for the game to reach the world and gave up before any task began. Newer
    versions also log the task as "exception stopped" then (v3.8.37, 22 Dec 2026), so that
    line says nothing here."""
    return LOGIN_TIMEOUT in text and not DAILY_DONE.search(text) and not any(
        pattern.search(text) for pattern in STEP.values())


def parse_log(text, rep, task="GardenTask"):
    return parse_daily_log(text, rep) if is_daily(task) else parse_ww_log(text, rep)


def written_by(exe_name):
    """Bytes the processes of this name have written so far, or None when it isn't running or
    can't be read."""
    total = None
    for p in psutil.process_iter(["name"]):
        if (p.info.get("name") or "").lower() != exe_name.lower():
            continue
        try:
            total = (total or 0) + p.io_counters().write_bytes
        except (psutil.Error, OSError):
            pass
    return total


class WutheringWaves(Game):
    id = "wuthering"
    required = ("okww_path", "log_path")

    def game_exes(self):
        return (GAME_EXE,)

    def launcher_exes(self):
        return (self.cfg.get("launcher_exe") or "launcher_main.exe",)

    def steam_app(self):
        if not self.cfg.get("steam_client"):
            return None
        return self.cfg.get("steam_appid") or "3513350", self.cfg.get("game_path") or ""

    def open_launcher(self):
        if not self.cfg.get("steam_client"):
            return None
        appid = self.cfg.get("steam_appid") or "3513350"

        launcher = self.cfg.get("launcher_exe") or "launcher_main.exe"
        return lambda: open_steam_game(appid, (launcher, GAME_EXE))

    def _open_through_steam(self):
        self.game_started = launch_and_click(
            self.open_launcher(), self.cfg.get("launcher_exe") or "launcher_main.exe",
            self.cfg["start_button"], GAME_EXE, wait_after=60, remember=self.launcher_key(),
            careful=self.clicks_carefully(), window_timeout=180)
        return self.game_started

    def run(self, timeout=5400):
        """One ok-ww run; when the game never got past its start (most often a small update that
        finished and asks for a restart), the game is closed and ok-ww runs once more at once."""
        start = time.time()
        self.download = None      # (seconds waited, bytes) for a download inside the game
        self.download_left = False   # it was still going when the wait had to end
        timeout = self.time_for(timeout)   # less when the scheduled run must be over sooner
        rep, text = self._attempt(timeout)
        if self.download_left:
            return self._note_download(rep)   # a restart now wouldn't get in either
        if not (self.cfg.get("restart_after_update", True) and never_got_in(text)):
            return self._note_download(rep)
        print(f"[{ts()}] {self.id}: the game never got past its start screen (often a finished "
              f"update asking for a restart); closed it, starting it again")
        pause(10)
        again = self.time_for(max(timeout - (time.time() - start), 600))
        if again < RESTART_NEEDS:
            return self._note_download(rep)   # the scheduled run is all but over
        rep, _ = self._attempt(again)
        rep.note("note.ww_restarted")
        return self._note_download(rep)

    def _note_download(self, rep):
        if self.download:
            seconds, size = self.download
            rep.note("note.ww_still_downloading" if self.download_left else "note.ww_downloaded",
                     gb=f"{size / 1e9:.1f}", minutes=max(1, round(seconds / 60)))
        return rep

    def wait_for_download(self):
        """Seconds spent waiting for the game's own download, 0 when it isn't downloading. The
        wait ends once the game has all but stopped writing, closes, or time is up."""
        start = time.time()
        until = start + DOWNLOAD_MAX
        if self.deadline is not None:
            until = min(until, self.deadline - DOWNLOAD_THEN)
        first = last = written_by(GAME_EXE)
        quiet, seen, looked = 0, False, start
        while last is not None and time.time() < until:
            pause(DOWNLOAD_SAMPLE)
            now, written = time.time(), written_by(GAME_EXE)
            if written is None:
                break
            busy = written - last >= DOWNLOAD_RATE * max(now - looked, 1)
            last, looked = written, now
            if busy and not seen:
                seen = True
                print(f"[{ts()}] {self.id}: the game is downloading its update; waiting for it")
            quiet = 0 if busy else quiet + 1
            if not seen or quiet >= DOWNLOAD_QUIET:
                break
        else:
            self.download_left = seen
        if not seen:
            return 0
        waited = time.time() - start
        self.download = (waited, last - first)
        print(f"[{ts()}] {self.id}: waited {round(waited / 60)} min for the download"
              + (", which is still going" if self.download_left else ""))
        return waited

    def _attempt(self, timeout):
        """(report, ok-ww's log of this attempt). The game and ok-ww are closed afterwards."""
        path, log = self.cfg["okww_path"], self.cfg["log_path"]
        task = self.cfg.get("task") or "GardenTask"
        first = "daily" if is_daily(task) else "garden"
        folder = os.path.dirname(path)
        offset = log_size(log)
        start, stop = time.time(), None
        try:
            if self.cfg.get("steam_client") and not self._open_through_steam():
                rep = self.new_report()
                rep.add(first, R.FAIL)
                rep.note("note.not_started", hint="hint.steam")
                return rep, ""
            self._play(path, task, folder, log, offset, start, timeout)
            if (is_daily(task) and never_got_in(read_since(log, offset)) and not self.download
                    and self.wait_for_download() and not self.download_left):
                # the game stays open: closing it would stop at the title screen again
                wait_for_updaters(folder)
                kill_processes(processes_in(folder))
                offset, start = log_size(log), time.time()
                self._play(path, task, folder, log, offset, start, timeout)
        except StopRequested as e:
            stop = e
        finally:
            # ok-ww stays open after a failure; never leave it running for the next game
            leftovers = [GAME_EXE, self.cfg.get("launcher_exe") if self.cfg.get("steam_client") else None]
            wait_for_updaters(folder)
            self.capture(leftovers, folder)
            kill_processes(processes_in(folder))
            kill(leftovers)
            time.sleep(5)
        text = read_since(log, offset)
        rep = parse_log(text, self.new_report(), task)
        self.game_ran = any(t.status != R.FAIL for t in rep.tasks)
        if stop:
            if not ended(text, task):
                rep = self.new_report()
                rep.add(first, R.SKIPPED)
            stop.report = rep
            raise stop
        return rep, text

    def _play(self, path, task, folder, log, offset, start, timeout):
        """Start ok-ww on the open game and wait for the end of its task."""
        print(f"[{ts()}] starting {path}")
        subprocess.Popen([path, "-t", task, "-e"], cwd=folder)
        pause(15)
        ended_at, watch = None, self.watch(log)
        self.live = lambda: parse_log(read_since(log, offset), self.new_report(), task)
        # ok-ww's launcher brings ok-ww up to date before starting it and may start itself
        # again to do so; once the task's end is in the log, ok-ww closing is the real end
        alive = ToolAlive(lambda: bool(processes_in(folder)),
                          settled=lambda: ended(read_since(log, offset), task), name="ok-ww")
        while not alive.gone() and time.time() - start < timeout:
            pause(10)
            if self.stuck(watch):
                break
            text = read_since(log, offset)
            if ended_at is None and ended(text, task):
                ended_at = time.time()
            # give ok-ww a minute to exit on its own after the task ends, then close it
            if ended_at and time.time() - ended_at > 60:
                break
