"""Check that the text Gachashift reads in each tool's log still exists in that tool's source.

Gachashift learns how a run went by finding certain lines in each tool's log. When a tool's
author rewords one of those lines, the morning report starts saying "please check" for a task
that actually went fine. This script looks for every such line in the tools' latest source on
GitHub, so a change is found the day it's published instead of the next time someone reads a
report closely. .github/workflows/upstream-watch.yml runs it every day and opens an issue.

Run it yourself with:  python tools/check_upstream.py
Exit code 0 means every string was found, 1 means something is missing or couldn't be checked.
Only the standard library is used, so it runs anywhere git is installed."""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile

# Each entry: the GitHub repo, the folders to download (kept small with a sparse checkout),
# what the strings are used for, and the exact text that must appear somewhere in those folders.
# When you change a parser, change its strings here too; tests/test_upstream.py checks that the
# parsers' own constants are listed.
WATCH = [
    {
        "repo": "MaaEnd/MaaEnd",
        "game": "Endfield",
        "used_in": "gachashift/games/endfield.py",
        "paths": ["agent/go-service", "assets/data/IconRecognition"],
        "strings": [
            "Checking aspect ratio before task execution",  # a task starts
            "Pretask succeeded",                            # the game was opened
            "Task failed",
            "failed to run launcher pipeline",              # the game could not be opened
            "item quantity added from recognition",         # delivery jobs taken
            "item_spaceship_credit",
            "AutoDeliveryResolveDestinationAction",
            '"SeizeDeliveryJobs"',
            "LaunchGamePC",
        ],
    },
    {
        # the day's activity, checked after the daily rewards are claimed (read from maafw.log)
        "repo": "MaaEnd/MaaEnd",
        "game": "Endfield",
        "used_in": "gachashift/games/endfield.py",
        "paths": ["assets/resource/pipeline/DailyRewards"],
        "strings": ['"DailyTaskActivityLimitReached"', '"DailyTaskActivityFullCheck"', '"inverse": true',
                    '"DailyRewardStart"'],
    },
    {
        "repo": "MaaXYZ/MaaFramework",
        "game": "Endfield",
        "used_in": "gachashift/games/endfield.py",
        "paths": ["source/MaaFramework/Task"],
        "strings": ['"reco hit"', "VAR(result.name)"],
    },
    {
        "repo": "MaaAssistantArknights/MaaAssistantArknights",
        "game": "Arknights",
        "used_in": "gachashift/games/arknights.py",
        "paths": ["src/MaaWpfGui/Res/Localizations"],
        "strings": [
            # zh-CN
            "任务已全部完成", "开始任务:", "完成任务:", "已确认招募", "自动公招", "任务出错:",
            # zh-TW
            "任務已全部完成", "開始任務:", "完成任務:", "已確認招募", "自動公招", "任務出錯:",
            # en-US
            "All task(s) completed", "Start task:", "Complete task:", "Recruit confirm", "Auto Recruit",
            "Task error:",
            # ja-JP
            "すべてのタスクが完了しました", "タスク開始:", "タスク完了:", "募集を行いました", "公開求人",
            "タスクエラー:",
            # ko-KR
            "모든 작업을 완료했습니다", "작업 시작:", "작업 완료:", "모집 확정", "공개모집", "작업 오류:",
            # a run that ended with failed tasks, and the login task, in the same five languages
            "任务已结束，以下任务出现错误", "任務已結束，以下任務出現錯誤",
            "The task has finished, but errors occurred", "タスクが終了しました。以下のタスクでエラーが発生しました",
            "작업이 완료되었으나, 다음 작업들에서 오류가 발생했습니다",
            "开始唤醒", "開始喚醒", "Login", "ウェイクアップ", "로그인",
        ],
    },
    {
        "repo": "ok-oldking/ok-wuthering-waves",
        "game": "Wuthering Waves",
        "used_in": "gachashift/games/wuthering.py",
        "paths": ["i18n", "src/task"],
        "strings": [
            "Garden task completed", "Garden current: ",
            "乐园任务完成", "当前乐园进度：",
            "樂園任務完成", "當前樂園進度：",
            "楽園タスク完了", "現在の楽園進捗: ",
            "낙원 임무 완료", "현재 낙원 진행도: ",
            "Tarea del jardín completada", "Progreso actual del jardín: ",
            # DailyTask: its run line, the steps' info_set names, and the lines read in zh-CN
            # (the English ones are the msgids in src/task)
            "'claim daily'", "'claim mail'", "'check weekly garden'",
            "'total daily points'",
            "Daily Task Completed", "每日任务已完成",
            "领取先约电台奖励", "无法领取先约电台奖励",
            "每周乐园任务已完成", "乐园任务失败", "梦魇巢穴任务失败", "刷共鸣者材料失败",
            "开始传送并刷取4C声骸", "'Stop Reason'", "停止原因",
        ],
    },
    {
        "repo": "ok-oldking/ok-script",
        "game": "Wuthering Waves",
        "used_in": "gachashift/games/wuthering.py",
        "paths": ["ok/task", "ok/device", "ok/util"],
        # -t takes a task's class name (DailyTask, GardenTask); info_set lines name DailyTask's steps
        "strings": ["exception stopped", "game exited", "f'info_set {key} {value}'", '"-t", "--task"'],
    },
    {
        # BAAS keeps no log file; its scheduler file says which dailies got done
        "repo": "pur1fying/blue_archive_auto_script",
        "game": "Blue Archive",
        "used_in": "gachashift/games/bluearchive.py",
        "paths": ["core"],
        "strings": [
            '"/event.json"',
            "event['next_tick'] = int(event['next_tick'])",  # written once a daily is finished
            "x['next_tick'] <= time_since_epoch",             # what is due
            "key=lambda x: x['priority']",                    # the order dailies run in
            "'func_name'", "'event_name'", "'enabled'",
            '"reward_acquired": (640, 100)',                  # where a stuck screen is tapped
        ],
    },
    {
        # Not a log line: Gachashift opens the legacy BAAS window and relies on it starting the
        # dailies by itself ("启动Baas后直接运行"). BAAS now has a new desktop app, BAAS Tauri,
        # which Gachashift doesn't open (see the next entry), so the day the legacy UI goes,
        # players would have to move and Gachashift with them.
        "repo": "pur1fying/blue_archive_auto_script",
        "game": "Blue Archive (legacy BAAS window)",
        "used_in": "gachashift/games/bluearchive.py",
        "paths": ["gui/fragments"],
        "strings": [
            "from gui.fragments.process import ProcessFragment",   # window.py, the legacy UI
            "if self.config.get('autostart'):",                    # gui/fragments/home.py
        ],
        "why": ("The legacy BAAS window, or its start-on-launch, may be gone. Gachashift needs one "
                "of them to run Blue Archive: check whether BAAS Tauri can now run on launch.\n\n"
                "旧版 BAAS 的窗口，或它“启动后直接运行”的功能，可能被移除了。Gachashift 需要靠它"
                "才能跑蔚蓝档案：请检查 BAAS Tauri 现在能不能打开就自动运行。"),
    },
    {
        # BAAS Tauri's docs said it didn't run on launch until Dec 2026; now "自动启动任务"
        # (the same `autostart` setting) starts a profile's tasks when the desktop app opens.
        # Gachashift doesn't open BAAS Tauri yet. This is what it would rely on if it did.
        "repo": "Kiramei/baas-tauri",
        "game": "Blue Archive (BAAS Tauri)",
        "used_in": "gachashift/games/bluearchive.py",
        "paths": ["docs/content/docs/zh/features"],
        "strings": ["打开桌面客户端后，自动执行此配置档的调度任务"],
        "why": ("BAAS Tauri's docs no longer say that \"自动启动任务\" runs a profile's tasks when the "
                "desktop app opens. Nothing breaks today (Gachashift opens the legacy BAAS window), "
                "but check the docs before counting on BAAS Tauri as the way forward.\n\n"
                "BAAS Tauri 的文档不再写“自动启动任务”会在打开桌面客户端后自动跑日常。现在不影响使用"
                "（Gachashift 开的是旧版 BAAS 窗口），但以后想改用 BAAS Tauri 之前，请先看它的文档。"),
    },
    {
        "repo": "OneDragon-Anything/ZenlessZoneZero-OneDragon",
        "game": "Zenless Zone Zero",
        "used_in": "gachashift/games/zzz.py",
        "paths": ["src/one_dragon/base/operation"],
        "strings": [
            "指令[ ",
            "节点 %s 返回状态",
            "执行成功 返回状态",
            "执行失败 返回状态",
            "执行应用组",
            "应用已完成 ",
            '"一条龙"',
        ],
    },
    {
        "repo": "OneDragon-Anything/ZenlessZoneZero-OneDragon",
        "game": "Zenless Zone Zero",
        "used_in": "gachashift/games/zzz.py",
        "paths": ["src/zzz_od/application/engagement_reward"],
        "strings": ["'活跃度已满'", "'活跃度未满'", "'识别活跃度'"],
    },
    {
        "repo": "babalae/better-genshin-impact",
        "game": "Genshin Impact",
        "used_in": "gachashift/games/genshin.py",
        "paths": ["BetterGenshinImpact/GameTask"],
        "strings": [
            "邮件：{Text}",
            "探索派遣：{Text}",
            "未探索完成或已领取",
            "检查每日奖励结果：{Msg}",
            "\"前往冒险家协会领取奖励\"",                 # the reward task (a config may not have it)
            "今日奖励已领取",
            "一条龙和配置组任务结束",
            "自动秘境：{Text}",                          # a domain started
            "{LogPrefix}：使用 {ResinName}，消耗：{Num}",   # a domain reward claimed
            "体力耗尽或者设置轮次已达标，结束自动秘境",
            "自动秘境：检测到树脂不足提示",
            "领奖 {report.ClaimCount}/{target} 次",          # rewards claimed of those asked for
            "当前获取焦点的窗口为: {name}，不是原神，暂停",    # paused: the game isn't in front
            "任务中断:{Msg}",
            # each step of the one-dragon run (the report lists every one)
            "一条龙任务执行: {Index}/{Count}",
            "配置组任务执行: {Index}/{Count}",
            'name + "任务结束"',                           # a step ended: '→ "任务结束"'
            '"领取『每日委托』奖励！"',                       # Katheryne gave the reward: all four done
        ],
    },
    {
        "repo": "babalae/better-genshin-impact",
        "game": "Genshin Impact",
        "used_in": "gachashift/games/genshin.py",
        "paths": ["BetterGenshinImpact/Service"],
        "strings": [
            # the scripts of a script group in the one-dragon run
            "配置组 {Name} 加载完成，共{Cnt}个脚本，开始执行",
            "→ 开始执行JS脚本: {Name}",
            "→ 脚本执行结束: {Name}",
        ],
    },
    # How each tool updates itself: the settings Home checks (tool.*_no_update), where the
    # version is read, and what tells a restart for an update from the end of a run
    # --- the task lists shown on the Games page (gachashift/tooltasks.py) ---
    {
        "repo": "MistEO/MXU",
        "game": "Endfield",
        "used_in": "gachashift/tooltasks.py",
        "why": "The Games page lists MaaEnd's tasks from the config that runs on launch and switches "
               "each task's `enabled`.",
        "paths": ["src"],
        "strings": ["taskName", "enabled: boolean", "autoStartInstanceId"],
    },
    {
        "repo": "MaaAssistantArknights/MaaAssistantArknights",
        "game": "Arknights",
        "used_in": "gachashift/tooltasks.py",
        "why": "The Games page lists MAA's task queue from gui.new.json and switches each task's "
               "`IsEnable`.",
        "paths": ["src/MaaWpfGui/Configuration"],
        "strings": ["TaskQueue", "IsEnable", "TaskType", "public string Name"],
    },
    {
        "repo": "OneDragon-Anything/ZenlessZoneZero-OneDragon",
        "game": "Zenless Zone Zero",
        "used_in": "gachashift/tooltasks.py",
        "why": "The Games page lists OneDragon's apps from config/<instance>/one_dragon/_group.yml, "
               "names them from each app's *_const.py and switches each app's `enabled`.",
        "paths": ["src/one_dragon/base/operation/application", "src/zzz_od/application/city_fund"],
        "strings": ['"_group.yml"', '"app_list"', '"app_id"', '"enabled"', "APP_ID = 'city_fund'", "APP_NAME = "],
    },
    {
        "repo": "moesnow/March7thAssistant",
        "game": "Honkai: Star Rail",
        "used_in": "gachashift/tooltasks.py",
        "why": "The Games page lists March7th Assistant's tasks from these switches in config.yaml.",
        "paths": ["assets/config"],
        "strings": ["power_enable:", "daily_enable:", "activity_enable:", "reward_enable:", "fight_enable:",
                    "echo_of_war_enable:", "currencywars_enable:", "weekly_divergent_enable:",
                    "universe_enable:", "forgottenhall_enable:", "purefiction_enable:", "asset_manager_enable:"],
    },
    {
        "repo": "ok-oldking/ok-wuthering-waves",
        "game": "Wuthering Waves",
        "used_in": "gachashift/tooltasks.py",
        "why": "The Games page lists the Daily Task's options from configs/DailyTask.json, whose keys "
               "are these option names.",
        "paths": ["src/task"],
        "strings": ["'Which to Farm'", "'Additional Tasks to Run After Daily Task'", "'Check Weekly Garden'",
                    "'Auto Farm all Nightmare Nest'", "'Merge Echo If discarded > 1000'",
                    "'Teleport and Farm 4C Echo'", "'Farm Nightmare Nest for Daily Echo'",
                    "'Use Echo Box for Daily Echo'", "'Tacet Suppression'", "'Cultivation Target'"],
    },
    {
        "repo": "babalae/better-genshin-impact",
        "game": "Genshin Impact",
        "used_in": "gachashift/tooltasks.py",
        "why": "The Games page lists a one-dragon config's tasks from these two keys.",
        "paths": ["BetterGenshinImpact/GameTask", "BetterGenshinImpact/Core/Config"],
        "strings": ["TaskEnabledList", "TaskDefinitions"],
    },
    {
        "repo": "MistEO/MXU",
        "game": "Endfield",
        "used_in": "gachashift/games/endfield.py",
        "paths": ["src"],
        "strings": [
            "getPendingUpdateInfo(result.interface.version)",  # a waiting update installs at launch
            "autoRunOnLaunch",
        ],
    },
    {
        "repo": "MaaAssistantArknights/MaaAssistantArknights",
        "game": "Arknights",
        "used_in": "gachashift/toolcheck.py",
        "paths": ["src/MaaWpfGui/Configuration/Global", "src/MaaWpfGui/Main"],
        "strings": [
            "public bool CheckOnStartup",
            "public bool AutoDownloadUpdatePackage",
            "TryApplyPendingUpdatePackage",   # a downloaded update installs at the next launch
            "MAA.Updater.exe",
        ],
    },
    {
        "repo": "ok-oldking/pyappify",
        "game": "Wuthering Waves",
        "used_in": "gachashift/toolcheck.py",
        "paths": ["src-tauri/src", "src-tauri/crates/core/src"],   # moved into the crate in Dec 2026
        "strings": [
            'UPDATE_METHOD_OPTION_MANUAL: &str = "MANUAL_UPDATE"',
            'UPDATE_METHOD_OPTION_AUTO: &str = "AUTO_UPDATE"',
            "pub current_version: Option<String>",
            'get_app_base_path(app_name).join("app.json")',
        ],
    },
    {
        "repo": "OneDragon-Anything/ZenlessZoneZero-OneDragon",
        "game": "Zenless Zone Zero",
        "used_in": "gachashift/toolcheck.py",
        "paths": ["src/one_dragon/envs", "src/one_dragon/launcher"],
        "strings": [
            "self.get('auto_update_code', True)",
            "not env_config.auto_update_code",
        ],
    },
    {
        "repo": "babalae/better-genshin-impact",
        "game": "Genshin Impact",
        "used_in": "gachashift/toolcheck.py",
        "paths": ["BetterGenshinImpact/Core/Script", "BetterGenshinImpact/Core/Config",
                  "BetterGenshinImpact/Service"],
        "strings": [
            "自动更新订阅脚本完成: 成功 {Success} 个",
            "更新脚本成功: {Path}",
            "_autoUpdateSubscribedScripts",
            "_autoUpdateBeforeCommandLineRun",
            "scriptConfig.AutoUpdateBeforeCommandLineRun",
        ],
    },
    {
        "repo": "moesnow/March7thAssistant",
        "game": "Honkai: Star Rail",
        "used_in": "gachashift/games/starrail.py",
        "paths": ["utils", "tasks", "module/overview"],
        "strings": [
            '"--non-interactive"', "'--after-finish'",          # how the run is started (main.py)
            "EXIT_FIRST_RUN_REQUIRED = 3", "EXIT_BUSY = 4", "EXIT_STOPPED = 6",
            'f"{datetime.now():%Y%m%d-%H%M%S}-{secrets.token_hex(2)}"',   # run ids sort by time
            '"plan": [],',
            'state = "failed" if result is False else "skipped" if skip else "success"',
            '"weekly_divergent"', '"forgottenhall"', '"purefiction"', '"apocalyptic"',
            'log.info(f"已结算 {waves} 次")',
            "每日实训活跃度 {activity}/{maximum}",
            'log.info(f"差分宇宙积分：{score_parts[0]} / {max_score}")',
            'log.error(f"第{level}层挑战失败")',
            'log.info(f"发现新版本：{cfg.version}  ——→  {info.version}")',
            "if not cfg.check_update:",
        ],
    },
    {
        "repo": "babalae/bettergi-scripts-list",
        "game": "Genshin Impact",
        "used_in": "gachashift/games/genshin.py",
        "paths": ["repo/js/AutoCommissionNova", "repo/js/使用历练点完成每日委托"],
        "strings": ["可以领取历练点奖励，开始执行",   # the reward claimed with points instead
                    "当前每日委托奖励进度: ", "委托执行成功：",
                    "log.info(`委托 ${commission.id} | ${commission.name || \"-\"} | ${commission.status",
                    'COMPLETED: "已完成"',
                    "执行后检查未完成（第 {attempt}/{total} 次）", "执行失败（第 {attempt}/{total} 次）",
                    "次尝试后仍未完成，跳过该委托"],
    },
]

MAX_FILE = 5 * 1024 * 1024


def git(*args, cwd=None):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True, timeout=600)


def download(repo, paths, dest):
    """The newest commit of the repo's default branch, with only the given folders."""
    git("clone", "--depth", "1", "--filter=blob:none", "--sparse", "--quiet",
        f"https://github.com/{repo}.git", dest)
    git("sparse-checkout", "set", *paths, cwd=dest)


def missing_in(folder, strings):
    """The strings that appear in no file under folder."""
    left = list(dict.fromkeys(strings))
    for root, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if d != ".git"]
        for name in files:
            path = os.path.join(root, name)
            try:
                if os.path.getsize(path) > MAX_FILE:
                    continue
                with open(path, encoding="utf-8", errors="ignore") as f:
                    text = f.read()
            except OSError:
                continue
            left = [s for s in left if s not in text]
            if not left:
                return []
    return left


def check(watch=WATCH, fetch=download):
    """[(entry, missing strings, error or None)] for every entry with a problem."""
    problems = []
    with tempfile.TemporaryDirectory() as tmp:
        for i, entry in enumerate(watch):
            dest = os.path.join(tmp, str(i))
            try:
                fetch(entry["repo"], entry["paths"], dest)
            except (subprocess.SubprocessError, OSError) as e:
                detail = getattr(e, "stderr", "") or str(e)
                problems.append((entry, [], detail.strip().splitlines()[-1] if detail.strip() else type(e).__name__))
                continue
            missing = missing_in(dest, entry["strings"])
            if missing:
                problems.append((entry, missing, None))
            shutil.rmtree(dest, ignore_errors=True)
    return problems


def report(problems):
    lines = ["Gachashift's daily check found text that its log parsers look for, but that no "
             "longer appears in the tool's latest source. The tool's author probably reworded a "
             "log line, so the morning report may now say \"please check\" for tasks that went "
             "fine.", "",
             "每日检查发现：Gachashift 读取日志时依赖的文字，在工具最新的源码里找不到了。"
             "工具作者大概改了日志的写法，战报可能会把成功的任务写成“请检查”。", ""]
    for entry, missing, error in problems:
        lines.append(f"### {entry['game']}: [{entry['repo']}](https://github.com/{entry['repo']})")
        lines.append(f"Used in `{entry['used_in']}`. Looked in: "
                     + ", ".join(f"`{p}`" for p in entry["paths"]))
        if entry.get("why"):
            lines.append(entry["why"])
        if error:
            lines.append(f"- Could not download the source: `{error}`")
        for s in missing:
            lines.append(f"- [ ] `{s}`")
        lines.append("")
    lines += ["**To fix**: search the tool's repo for the new wording, update the parser and "
              "`tools/check_upstream.py`, then run the *Upstream watch* workflow again. "
              "It closes this issue when everything is found.", "",
              "**修复方法**：在工具的仓库里找到新的写法，同时改解析器和 `tools/check_upstream.py`，"
              "再手动运行一次 *Upstream watch*，全部找到后会自动关闭这个 issue。"]
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", help="write the issue text here when something is missing")
    args = parser.parse_args(argv)
    problems = check()
    if not problems:
        print("Every watched string was found.")
        return 0
    text = report(problems)
    print(text)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(text)
    return 1


if __name__ == "__main__":
    sys.exit(main())
