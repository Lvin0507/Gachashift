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
# Katheryne handing over the commission reward ('▶ "领取『每日委托』奖励！"'); without the "！"
# it is '"领取『每日委托』奖励" 未完成或者已领取'
REWARD_GIVEN = re.compile(r"领取『每日委托』奖励[\"”]?！")
# the Adventurer Rank points script claiming the reward for commissions that weren't done
POINTS_USED = "可以领取历练点奖励，开始执行"
DONE = "一条龙和配置组任务结束"
# BetterGI updating the scripts the player subscribed to (the commission script among them)
SCRIPTS_UPDATED = re.compile(r"自动更新订阅脚本完成: 成功 (\d+) 个")
SCRIPT_UPDATED = re.compile(r'更新脚本成功: "([^"]+)"')  # one per script: "js/AutoCommissionNova"
# The commission script lists the four commissions it found ("委托 1 | name | 已完成 | ..."),
# which newer versions log even when they can't read the reward progress
LISTED = re.compile(r"^委托 (\d) \| .*? \| (已完成|未完成|未知) \|", re.M)
# A whole row of that list: "委托 4 | 冒险家测验· | 未完成 | 未支持 | 蒙德 | 摘星崖 | 坐标: ..."
# (number, name, state, kind, region, place). The kind is 未支持 for a commission the script has
# no route for: it is never started, so nothing else in the log says why the day ended at 3/4
LISTED_ROW = re.compile(r"^委托 (\d) \| (.*?) \| (已完成|未完成|未知) \| (.*?) \| (.*?) \| (.*?) \|", re.M)
UNSUPPORTED = "未支持"
GAVE_UP = re.compile(r"^委托 [\"“]?(.+?)[\"”]? 共 (\d+) 次尝试后仍未完成", re.M)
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
# the reward screen didn't offer the resin the domain settings ask for (2 Dec: original resin
# set for 6 rewards, after condensed resin was crafted first): '...当前可用树脂选项无法满足配置。
# 你可能设置的刷取次数过多！退出秘境。'
DOMAIN_TOO_MANY = "当前可用树脂选项无法满足配置"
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

# With a new version out, the game stops at "发现新版本，请打开启动器获取最新游戏版本" before the
# login and BetterGI waits there without a word (21 and 22 Dec 2026: an hour each day). It is
# known from HoYoPlay's version, not from the picture, which changes with every version. The
# game is still opened, so that the report's picture shows it.
UPDATE_SEEN_AFTER = 120   # seconds from the start, for the game to get to that message


# --- every step of the one-dragon run ----------------------------------------------------------
#
# The log numbers the one-dragon's own steps ("一条龙任务执行: 2/4") without naming them, and
# names script groups when they load ('配置组 "锄地" 加载完成'). The names and their order are in
# the one-dragon config (TaskDefinitions, TaskEnabledList, TaskOrder): the n-th numbered step is
# the n-th enabled step that isn't a script group. Steps read in detail above keep their own
# lines; any other step, and every script in a group, gets one line from how its part of the
# log ended, so whatever the player turned on shows in the report.

STEP_START = re.compile(r"^一条龙任务执行: (\d+)/(\d+)", re.M)
GROUP_START = re.compile(r"^配置组任务执行: (\d+)/(\d+)", re.M)
GROUP_LOADED = re.compile(r"^配置组 [\"“](.+?)[\"”] 加载完成", re.M)
SCRIPT_START = re.compile(r"^→ 开始执行JS脚本: [\"“](.+?)[\"”]", re.M)
SCRIPT_END = re.compile(r"^→ 脚本执行结束: [\"“](.+?)[\"”]", re.M)
ERROR_HEADER = re.compile(r"^\[\d\d:\d\d:\d\d\.\d+\] \[ERR\][^\n]*\n([^\n]*)", re.M)
# steps and scripts read in detail above (mail, domains, the reward and its dispatches,
# commissions and the script that claims the reward with Adventurer Rank points)
DETAILED_STEPS = {"领取邮件", "自动秘境", "领取每日奖励", "每日委托"}
DETAILED_SCRIPTS = {"自动每日委托", "使用历练点完成每日委托"}
# English names for BetterGI's other own steps; any other name is shown as BetterGI has it
STEP_NAMES_EN = {"合成树脂": "Craft condensed resin", "领取尘歌壶奖励": "Serenitea Pot rewards",
                 "自动地脉花": "Ley line outcrops", "自动BOSS": "Bosses", "自动锻造": "Forging",
                 "领取纪行奖励": "Battle pass rewards"}


def flow_steps(flow):
    """The names of the one-dragon config's enabled steps, in their order."""
    if not isinstance(flow, dict):
        return []
    names = flow.get("TaskDefinitions") or {}
    enabled = flow.get("TaskEnabledList") or {}
    order = flow.get("TaskOrder") or list(names)
    return [str(names[i]) for i in order if i in names and enabled.get(i)]


def _parts(text):
    """[(kind, number, text)] for each step ("step") or script group ("group"), in log order."""
    marks = sorted([(m.start(), "step", int(m.group(1))) for m in STEP_START.finditer(text)]
                   + [(m.start(), "group", int(m.group(1))) for m in GROUP_START.finditer(text)])
    ends = [m[0] for m in marks[1:]] + [len(text)]
    return [(kind, n, text[start:end]) for (start, kind, n), end in zip(marks, ends)]


def _ending(part, ended, stopped):
    """(status, detail) for a part of the log: its first error, else whether it ended."""
    error = ERROR_HEADER.search(part)
    if error:
        message = error.group(1).strip()
        return R.FAIL, message if len(message) <= 60 else message[:59] + "…"
    if ended:
        return R.OK, ""
    return (R.SKIPPED if stopped else R.FAIL), ""


def _add(rep, key, name, status, detail="", new=False):
    rep.labels[key] = {"zh": name, "en": STEP_NAMES_EN.get(name, name)}
    rep.add(key, status, detail, new=new)


def add_other_steps(text, rep, flow, groups=(), stopped=False):
    """Add a line for each one-dragon step and script that isn't read in detail. groups: the
    names of BetterGI's script groups (User/ScriptGroup), to tell them from its own steps."""
    steps = flow_steps(flow)
    if not steps:
        return rep
    groups = set(groups) | set(GROUP_LOADED.findall(text))
    own = [name for name in steps if name not in groups]
    finished = DONE in text
    seen = set()
    for kind, number, part in _parts(text):
        if kind == "step":
            name = own[number - 1] if 0 < number <= len(own) else None
            if name is None or name in DETAILED_STEPS:
                continue
            seen.add(name)
            _add(rep, f"step:{name}", name, *_ending(part, TASK_ENDED in part, stopped), new=True)
            continue
        loaded = GROUP_LOADED.search(part)
        group = loaded.group(1) if loaded else None
        seen.add(group)
        starts = list(SCRIPT_START.finditer(part))
        if not starts:
            if group:
                _add(rep, f"group:{group}", group, *_ending(part, TASK_ENDED in part, stopped))
            continue
        for index, start in enumerate(starts):
            name = start.group(1)
            if name in DETAILED_SCRIPTS:
                continue
            end = starts[index + 1].start() if index + 1 < len(starts) else len(part)
            piece = part[start.start():end]
            ended = any(n == name for n in SCRIPT_END.findall(piece))
            _add(rep, f"script:{name}", name, *_ending(piece, ended, stopped))
    if not finished:
        # steps the run never got to (it was stopped, or BetterGI gave up partway)
        for name in steps:
            if name not in seen and name not in DETAILED_STEPS and name not in groups:
                _add(rep, f"step:{name}", name, R.SKIPPED, new=True)
            elif name in groups and name not in seen:
                _add(rep, f"group:{name}", name, R.SKIPPED)
    return rep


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


def script_names(paths):
    """ "js/AutoCommissionNova", "combat/全配队通用（日常向）.txt" -> "AutoCommissionNova, 全配队通用（日常向）",
    every one of them, so the report says exactly what changed."""
    names = []
    for path in paths:
        name = os.path.splitext(path.replace("\\", "/").rstrip("/").split("/")[-1])[0]
        if name and name not in names:
            names.append(name)
    return ", ".join(names)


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


def commissions_left(text):
    """[(name, why)] for the commissions the script left undone: "unsupported" when its list
    says it has no route for that one, else the number of tries it gave up after. The name
    comes with the place when the list has it ("冒险家测验·（摘星崖）"), as the script often reads
    only half of a name it doesn't know."""
    starts = [m.start() for m in LISTED_ROW.finditer(text) if m.group(1) == "1"]
    rows = LISTED_ROW.findall(text[starts[-1]:]) if starts else []   # the last time it was read
    done = {name.strip() for name in SUCCESS_NAME.findall(text)}
    done |= {name for _, name, state, _, _, _ in rows if state == "已完成"}
    places = {name: place for _, name, _, _, _, place in rows if place.strip("- ")}

    def label(name):
        return f"{name}（{places[name]}）" if name in places else name
    left = [(label(name), "unsupported") for _, name, state, kind, _, _ in rows
            if kind == UNSUPPORTED and name not in done]
    seen = {name for _, name, _, kind, _, _ in rows if kind == UNSUPPORTED}
    for name, tries in GAVE_UP.findall(text):
        if name not in done and name not in seen:
            seen.add(name)
            left.append((label(name), tries))
    return left


def parse_bgi_log(text, rep, minutes, reason, stopped=False, flow=None, groups=()):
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
        if done < total and REWARD_GIVEN.search(text) and POINTS_USED not in text:
            # Katheryne only gives the reward once all of them are done: BetterGI gave up on
            # one it had finished after all (1 Dec: a letter delivered, the check timed out)
            done = total
        rep.add("commissions", R.OK if done == total else R.PARTIAL, f"{done}/{total}")
        if done < total:
            # which ones, and why: the reward isn't given until they are done by hand
            left = commissions_left(text)
            # only: nothing is left but what the script has no route for. Nothing went wrong
            # then, and doing it by hand is up to the player, so the report explains it here
            # and doesn't ask for it under "Needs you" every morning (see report.actions)
            only = done + len(left) >= total and all(why == "unsupported" for _, why in left)
            for name, why in left:
                if why == "unsupported":
                    rep.note("note.bgi_commission_unsupported", name=name, only=only)
                else:
                    rep.note("note.bgi_commission_gave_up", name=name, tries=why)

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
                if DOMAIN_TOO_MANY in text:
                    rep.note("note.bgi_resin_short", done=target[0], wanted=target[1])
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

    add_other_steps(text, rep, flow, groups, stopped)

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


def one_dragon(cfg):
    """(the one-dragon config this run uses, the names of BetterGI's script groups)."""
    try:
        from ..toolcheck import bgi_paths, read_json
        paths = bgi_paths(cfg)
        if not paths:
            return None, ()
        folder = os.path.join(os.path.dirname(paths[1]), "ScriptGroup")
        groups = [n[:-5] for n in os.listdir(folder) if n.lower().endswith(".json")] if os.path.isdir(folder) else []
        return read_json(paths[2]), groups
    except Exception as e:  # the report then lists only the steps read in detail
        print(f"[{ts()}] could not read the one-dragon config: {type(e).__name__}: {e}")
        return None, ()


class Genshin(Game):
    id = "genshin"
    required = ("bgi_path",)

    def game_exes(self):
        return tuple(GAME_EXES)

    def hoyoplay_path(self):
        """Only the global client: the China one has a launcher and versions of its own."""
        path = self.cfg.get("game_path") or ""
        return path if os.path.basename(path).lower() == GAME_EXES[0].lower() else None

    @property
    def reset(self):
        return (SERVER_UTC.get(self.cfg.get("server"), 8), 4)

    def run(self, start_timeout=180, timeout=3600):
        timeout = self.time_for(timeout)   # less when the scheduled run must be over sooner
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
        outdated = self.client_outdated()
        if outdated:
            print(f"[{ts()}] genshin: version {outdated[0]} is installed, {outdated[1]} is out")
        try:
            print(f"[{ts()}] starting {exe} startOneDragon {config}")
            subprocess.Popen([exe, "startOneDragon", config], cwd=folder)
            watch = self.watch(log)

            def so_far():
                flow, groups = one_dragon(self.cfg)
                return parse_bgi_log(read_since(log, offset), self.new_report(), 0, "running",
                                     flow=flow, groups=groups)
            self.live = so_far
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
                if (outdated and time.time() - start >= UPDATE_SEEN_AFTER
                        and not STEP_START.search(read_since(log, offset))):
                    reason = "client_update"
                    break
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
        if reason == "client_update":
            rep.add("daily_reward", R.FAIL)
            rep.note("note.client_outdated", old=outdated[0], new=outdated[1])
            return rep
        flow, groups = one_dragon(self.cfg)
        rep = parse_bgi_log(text, rep, minutes_since(start), reason, stopped=bool(stop),
                            flow=flow, groups=groups)
        if reason == "done, left open":
            # it worked, but only because Gachashift closed BetterGI after a minute; a config
            # whose finishing action is empty does this (each config has its own)
            rep.note("tool.bgi_finish", config=config)
        if stop:
            stop.report = rep
            raise stop
        return rep
