"""Genshin Impact via BetterGI's one-dragon run (一条龙).

`BetterGI.exe startOneDragon <config>` starts the game itself and runs the config's tasks.
Set the config's finishing action to close both the game and BetterGI: BetterGI exiting is
how we know the run is over. If that setting is off, the log's own end line is used instead.

BetterGI writes one log file per day, holding every run of that day, so only what was
written after we started counts."""

import datetime
import os
import re
import subprocess
import time

from .. import report as R
from ..system import (StopRequested, bring_to_front, kill, log_size, main_window_of, pause,
                      process_running, read_since, seconds_since_input, ts)
from ..toolupdate import ToolAlive, updaters_in, wait_for_updaters
from .base import FailureShots, Game, LiveLog, minutes_since, remove_file
from .zzz import SERVER_UTC

TOOL_EXE = "BetterGI.exe"
GAME_EXES = ["GenshinImpact.exe", "YuanShen.exe"]  # global / China client

# The log file quotes values ("全部领取"); BetterGI's console output doesn't. Accept both.
MAIL = re.compile(r"邮件：[\"“]?([^\"”\r\n]+)")
PROGRESS = re.compile(r"当前每日委托奖励进度: (\d+)/(\d+)")
SUCCESS_NAME = re.compile(r"委托执行成功：[\"“]?([^\"”\r\n]+)")
DISPATCH_CLAIMED = re.compile(r"探索派遣：[\"“]?全部领取")
DISPATCH_NOTHING = re.compile(r"探索派遣[\"”]? 未探索完成或已领取")
DAILY = re.compile(r"检查每日奖励结果：[\"“]?([^\"”\r\n]+)")
CLAIMED = "今日奖励已领取"
REWARD_TASK = "前往冒险家协会领取奖励"  # the one-dragon task that claims the commission reward
DONE = "一条龙和配置组任务结束"
# BetterGI updating the scripts the player subscribed to (the commission script among them)
SCRIPTS_UPDATED = re.compile(r"自动更新订阅脚本完成: 成功 (\d+) 个")
SCRIPT_UPDATED = re.compile(r'更新脚本成功: "([^"]+)"')  # one per script: "js/AutoCommissionNova"
SHOWN_SCRIPTS = 4
# The commission script lists the four commissions it found ("委托 1 | name | 已完成 | ..."),
# which newer versions log even when they can't read the reward progress
LISTED = re.compile(r"^委托 (\d) \| .*? \| (已完成|未完成|未知) \|", re.M)
# Domains (自动秘境), which spend the resin
DOMAIN = re.compile(r"自动秘境任务：执行|自动秘境[\"”]?：")
# one domain reward claimed; older BetterGI: '"自动秘境"：使用 "原粹树脂", 数量：20',
# newer: '自动秘境：使用 原粹树脂，消耗：20'
DOMAIN_CLAIMED = re.compile(r"自动秘境[\"”]?：使用 [\"“]?[^\"”，,\r\n]+[\"”]?[,，] ?(?:数量|消耗)：\d+")
# 0.67: '一条龙配置内"未选择"需要刷的秘境，跳过' (no domain chosen in the config)
DOMAIN_UNSET = re.compile(r"需要刷的秘境[，,]\s*跳过")
DOMAIN_ENDED = ("体力耗尽或者设置轮次已达标，结束自动秘境",  # resin used up, or the set rounds done
                "自动秘境：检测到树脂不足提示")             # no resin to start with
# With a set number of rewards ("指定领奖次数"): '自动秘境："原粹树脂" 刷取 1/6' after each one,
# and at the end '当前刷取情况："原粹树脂(1/6)"' (one pair per kind of resin)
DOMAIN_PROGRESS = re.compile(r"自动秘境：[\"“]?[^\"”\r\n]+[\"”]? 刷取 (\d+)/(\d+)")
DOMAIN_TALLY = re.compile(r"当前刷取情况：[\"“]?([^\"”\r\n]+)")
TALLY_PAIR = re.compile(r"\((\d+)/(\d+)\)")
# newer BetterGI sums it up in the task's result instead: "领奖 6/6 次"
DOMAIN_RESULT = re.compile(r"领奖 (\d+)/(\d+) 次")
# BetterGI only acts while the game is the foreground window; otherwise it logs this every
# second and, after a while, gives up on the task
PAUSED = re.compile(r"当前获取焦点的窗口为: ?(.+?)，不是原神，暂停")
INTERRUPTED = "任务中断:"


# Read while BetterGI runs, for the failure pictures. Each entry is a header line with the
# level, then the message on the next line.
HEADER = re.compile(r"^\[\d\d:\d\d:\d\d\.\d+\] \[(\w+)\]")
COMMISSION_START = re.compile(r"^执行委托：(.+?) \| ")
# an attempt that failed; newer versions also check afterwards ("执行后检查未完成")
COMMISSION_FAILED = re.compile(r"^委托 [\"“]?(.+?)[\"”]? (?:执行失败|执行后检查未完成)（第 (\d+)/(\d+) 次）")
COMMISSION_GAVE_UP = re.compile(r"^委托 [\"“]?(.+?)[\"”]? 共 \d+ 次尝试后仍未完成")
COMMISSION_DONE = re.compile(r"^委托执行成功：[\"“]?(.+?)[\"”]?$")
WIPED = "存在角色被击败"   # the party fell; BetterGI revives them and tries again
REWARD_MISSED = re.compile(r"^检查每日奖励结果：[\"“]?未领取")
TASK_ENDED = '→ "任务结束"'


class BetterGIFailures(FailureShots):
    """BetterGI's log while it runs. A commission is one task (picture keyed by its name), the
    domains another. A fallen party or an error takes a picture at once; it is kept if the
    commission fails its last attempt or the domains end without using up the resin, and
    deleted if they get past it. A commission reward left unclaimed gets a picture too."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.level = ""

    def line(self, raw):
        header = HEADER.match(raw)
        if header:
            self.level = header.group(1)
            return
        level, self.level = self.level, ""
        current = self.current[0] if self.current else None
        m = COMMISSION_START.match(raw)
        if m:
            if current != m.group(1):   # a second attempt is the same commission
                self.begin(m.group(1), m.group(1))
            return
        m = COMMISSION_FAILED.match(raw)
        if m:
            name, attempt, attempts = m.group(1), int(m.group(2)), int(m.group(3))
            if attempt >= attempts:
                self.failed(name, name)
            else:
                self.error()
            return
        m = COMMISSION_GAVE_UP.match(raw)
        if m:
            self.failed(m.group(1), m.group(1))
            return
        m = COMMISSION_DONE.match(raw)
        if m:
            self.succeeded(m.group(1))
            return
        if DOMAIN.search(raw) and current != "domain":
            self.begin("domain", "domain")
            current = "domain"
        if any(end in raw for end in DOMAIN_ENDED) and current == "domain":
            self.succeeded("domain")
            self.current = None
        elif raw == TASK_ENDED:
            # one of the one-dragon's tasks is over; what follows belongs to the next one
            if current == "domain":
                self.failed("domain", "domain")   # ended without using up the resin
            self.finish_current()
            self.current = None
        elif REWARD_MISSED.match(raw):
            self.begin("daily_reward", "daily_reward")
            self.failed("daily_reward", "daily_reward")
        elif WIPED in raw or level == "ERR":
            self.error()


def log_path(bgi_dir, day):
    return os.path.join(bgi_dir, "log", f"better-genshin-impact{day:%Y%m%d}.log")


def domain_target(text):
    """(rewards claimed, rewards asked for) when the domains were set to a number of rewards,
    else None. The end tally covers every kind of resin; the last progress line otherwise."""
    tally = DOMAIN_TALLY.findall(text)
    if tally:
        pairs = [(int(a), int(b)) for a, b in TALLY_PAIR.findall(tally[-1])]
        if pairs:
            return sum(a for a, _ in pairs), sum(b for _, b in pairs)
    for pattern in (DOMAIN_PROGRESS, DOMAIN_RESULT):
        found = pattern.findall(text)
        if found:
            return int(found[-1][0]), int(found[-1][1])
    return None


class FocusWatch(LiveLog):
    """Brings the game back to the front when BetterGI pauses because another window took the
    focus (a notification, a program's pop-up), but only when nobody has used the PC for a
    while: someone testing at the PC is left alone."""

    IDLE = 120     # seconds without keyboard or mouse
    EVERY = 10     # seconds between two tries

    def __init__(self, path, offset, bring_back, idle=seconds_since_input, clock=time.time):
        super().__init__(path, offset)
        self.bring_back, self.idle, self.clock = bring_back, idle, clock
        self.window, self.last_try, self.tries = None, None, 0

    def line(self, raw):
        m = PAUSED.search(raw)
        if m:
            self.window = m.group(1)

    def check(self):
        self.window = None
        self.poll()
        now = self.clock()
        if self.window is None or self.idle() < self.IDLE:
            return
        if self.last_try is not None and now - self.last_try < self.EVERY:
            return
        self.last_try, self.tries = now, self.tries + 1
        print(f"[{ts()}] BetterGI is paused: {self.window} is in front; bringing Genshin back")
        self.bring_back()


def bring_game_back():
    for exe in GAME_EXES:
        hwnd = main_window_of(exe)
        if hwnd:
            return bring_to_front(hwnd)
    return False


def script_names(paths, shown=SHOWN_SCRIPTS):
    """ "js/AutoCommissionNova", "combat/全配队通用（日常向）.txt" -> "AutoCommissionNova, 全配队通用（日常向）",
    the first few only."""
    names = []
    for path in paths:
        name = os.path.splitext(path.replace("\\", "/").rstrip("/").split("/")[-1])[0]
        if name and name not in names:
            names.append(name)
    text = ", ".join(names[:shown])
    return text + (", …" if len(names) > shown else "")


def count_commissions(text):
    """(done, total) of today's four commissions, or None if the script didn't run.
    The progress line is only logged when the commission page is read, usually before the
    commissions run, and the list of commissions likewise; the ones that finished after it
    are added."""
    succeeded = len(set(SUCCESS_NAME.findall(text)))
    found = []
    progress = PROGRESS.findall(text)
    if progress:
        first, total = int(progress[0][0]), int(progress[0][1])
        found.append((max(int(progress[-1][0]), min(total, first + succeeded)), total))
    starts = [m.start() for m in LISTED.finditer(text) if m.group(1) == "1"]
    if starts:
        # the last time the list was read, and what finished after it
        rest = text[starts[-1]:]
        listed = dict(LISTED.findall(rest))
        total = len(listed)
        before = sum(1 for state in listed.values() if state == "已完成")
        after = len(set(SUCCESS_NAME.findall(rest)))
        found.append((min(total, before + after), total))
    return max(found) if found else None


def parse_bgi_log(text, rep, minutes, reason, stopped=False):
    """Report the outcome of each step from the lines BetterGI writes when a step ends.
    The daily commission reward is the line that matters: it is claimed either by doing all
    four commissions or by spending Adventurer Rank points for the ones the script can't do."""
    if not text.strip():
        rep.note("note.no_records")
        return rep

    scripts = sum(int(n) for n in SCRIPTS_UPDATED.findall(text))
    if scripts:
        rep.note("note.bgi_scripts", count=scripts, scripts=script_names(SCRIPT_UPDATED.findall(text)))

    mail = MAIL.findall(text)
    if mail:
        rep.add("mail", R.OK)

    commissions = count_commissions(text)
    if commissions:
        done, total = commissions
        rep.add("commissions", R.OK if done == total else R.PARTIAL, f"{done}/{total}")

    if DISPATCH_CLAIMED.search(text):
        rep.add("dispatch", R.OK)
    elif DISPATCH_NOTHING.search(text):
        rep.add("dispatch", R.NOTHING)

    if DOMAIN_UNSET.search(text) and not DOMAIN.search(text):
        rep.add("domain", R.FAIL)
        rep.note("tool.bgi_domain")
    elif DOMAIN.search(text):
        rounds = len(DOMAIN_CLAIMED.findall(text))
        target = domain_target(text)
        detail = f"{target[0]}/{target[1]}" if target else (f"×{rounds}" if rounds else "")
        if any(end in text for end in DOMAIN_ENDED):
            if target and 0 < target[0] < target[1]:
                status = R.PARTIAL   # not enough resin for the rewards that were asked for
            else:
                status = R.OK if rounds or (target and target[0]) else R.NOTHING
            rep.add("domain", status, detail if status != R.NOTHING else "")
        elif stopped:
            rep.add("domain", R.SKIPPED)
        else:
            # BetterGI moved on without saying the resin was used up: an error or a wipe
            rep.add("domain", R.PARTIAL if rounds else R.FAIL, detail)

    daily = DAILY.findall(text)
    if daily:
        result = daily[-1].strip()
        rep.add("daily_reward", R.OK if result == CLAIMED else R.FAIL,
                "" if result == CLAIMED else result)
    elif not (commissions or REWARD_TASK in text):
        pass  # a config without commissions (only domains, say): no reward to ask about
    elif stopped:
        rep.add("daily_reward", R.SKIPPED)
    else:
        rep.add("daily_reward", R.WARN)

    paused = PAUSED.findall(text)
    if paused and (INTERRUPTED in text or any(t.status not in R.CLEAN for t in rep.tasks)):
        # about one line a second while paused
        rep.note("note.bgi_focus", seconds=len(paused), window=paused[-1])

    if stopped:
        return rep
    if DONE in text:
        rep.note("note.finished", minutes=minutes)
    else:
        rep.note("note.no_done_marker", reason=reason)
    return rep


class Genshin(Game):
    id = "genshin"
    required = ("bgi_path",)

    @property
    def reset(self):
        return (SERVER_UTC.get(self.cfg.get("server"), 8), 4)

    def run(self, start_timeout=180, timeout=3600):
        exe = self.cfg["bgi_path"]
        folder = os.path.dirname(exe)
        config = self.cfg.get("onedragon_config") or "默认配置"
        day = datetime.date.today()
        log = log_path(folder, day)
        # start clean, so the exit we wait for belongs to this run
        kill([TOOL_EXE, *GAME_EXES])
        offset = log_size(log)
        start, reason, saw_bgi, ended_at, stop = time.time(), "timeout", False, None, None
        failures = None
        try:
            print(f"[{ts()}] starting {exe} startOneDragon {config}")
            subprocess.Popen([exe, "startOneDragon", config], cwd=folder)
            watch = self.watch(log)
            failures = BetterGIFailures(log, self.snap, remove_file, offset) if self.shot_dir else None
            focus = FocusWatch(log, offset, bring_game_back)
            # BetterGI updates only its scripts by itself, in the same process; its own update
            # needs a click. The grace still covers an updater someone started.
            alive = ToolAlive(lambda: process_running(TOOL_EXE) or bool(updaters_in(folder)),
                              settled=lambda: DONE in read_since(log, offset), name="BetterGI")
            rounds = 0
            while time.time() - start < timeout:
                # every 3 s for the failure pictures; the rest every 15 s as before
                pause(3)
                rounds += 1
                if failures:
                    failures.poll()
                focus.check()
                if rounds % 5:
                    continue
                if self.stuck(watch):
                    reason = "stalled"
                    break
                if process_running(TOOL_EXE):
                    saw_bgi = True
                if saw_bgi:
                    if alive.gone():
                        reason = "exited"  # the finishing action closed it: the run is over
                        break
                elif time.time() - start > start_timeout:
                    reason = "not_started"
                    break
                # if the finishing action isn't set, BetterGI stays open after its end line
                if ended_at is None and DONE in read_since(log, offset):
                    ended_at = time.time()
                if ended_at and time.time() - ended_at > 60:
                    reason = "done, left open"
                    break
        except StopRequested as e:
            stop, reason = e, "stopped"
        finally:
            if failures:
                self.failure_shots = failures.close()
            wait_for_updaters(folder)
            self.capture([TOOL_EXE, *GAME_EXES])
            kill([TOOL_EXE, *GAME_EXES])
            time.sleep(3)
        print(f"[{ts()}] Genshin ended: {reason}")

        text = read_since(log, offset)
        today = datetime.date.today()
        if today != day:  # crossed midnight: the rest is in the next day's file
            text += "\n" + read_since(log_path(folder, today), 0)
        rep = self.new_report()
        if reason == "not_started":
            rep.add("daily_reward", R.FAIL)
            rep.note("note.not_started", hint="hint.bgi")
            return rep
        rep = parse_bgi_log(text, rep, minutes_since(start), reason, stopped=bool(stop))
        if reason == "done, left open":
            # it worked, but only because Gachashift closed BetterGI after a minute; a config
            # whose finishing action is empty does this (each config has its own)
            rep.note("tool.bgi_finish", config=config)
        if stop:
            stop.report = rep
            raise stop
        return rep
