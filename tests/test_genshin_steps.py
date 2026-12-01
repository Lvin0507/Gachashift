"""The Genshin report lists every step of the one-dragon run, not only the ones read in
detail (1 Dec: steps the player added to their one-dragon config never showed)."""

import pathlib
import unittest

from gachashift import report as R
from gachashift.games import genshin

LOGS = pathlib.Path(__file__).parent / "logs"


def flow(*names, off=()):
    ids = [f"id{i}" for i in range(len(names))]
    return {"TaskDefinitions": dict(zip(ids, names)),
            "TaskEnabledList": {i: name not in off for i, name in zip(ids, names)},
            "TaskOrder": ids}


def entry(time, level, source, message):
    return f"[{time}.000] [{level}] [Primary:S1:P1:T1] {source}\n{message}\n\n"


def step(n, total, *body, ended=True):
    text = entry("05:00:00", "INF", "OneDragonFlowViewModel", f"一条龙任务执行: {n}/{total}")
    text += entry("05:00:01", "INF", "TaskRunner", '→ "任务启动！"')
    text += "".join(body)
    if ended:
        text += entry("05:00:09", "INF", "TaskRunner", '→ "任务结束"')
    return text


def group(name, *scripts, n=1, total=1):
    text = entry("05:01:00", "INF", "OneDragonFlowViewModel", f"配置组任务执行: {n}/{total}")
    text += entry("05:01:00", "INF", "ScriptService", f'配置组 "{name}" 加载完成，共{len(scripts)}个脚本，开始执行')
    for script, ended, error in scripts:
        text += entry("05:01:01", "INF", "TaskRunner", f'→ 开始执行JS脚本: "{script}"')
        if error:
            text += entry("05:01:02", "ERR", "ScriptService", error)
        if ended:
            text += entry("05:01:05", "INF", "TaskRunner", f'→ 脚本执行结束: "{script}", 耗时: 0分4.000秒')
    return text


DONE = entry("05:09:00", "INF", "OneDragonFlowViewModel", "一条龙和配置组任务结束")


def parse(text, config, groups=(), stopped=False):
    rep = R.GameReport("genshin")
    return genshin.parse_bgi_log(text, rep, 10, "exited", stopped=stopped, flow=config, groups=groups)


def lines(rep, lang="zh"):
    return [(rep.label(task.key, lang), task.status, task.detail, task.new) for task in rep.tasks]


class EveryStepTest(unittest.TestCase):
    def test_own_steps_and_script_groups(self):
        config = flow("领取邮件", "合成树脂", "锄地", "领取尘歌壶奖励")
        text = (step(1, 4, entry("05:00:02", "INF", "TaskControl", '邮件："全部领取"'))
                + step(2, 4)
                + group("锄地", ("蒙德锄地", True, None), ("璃月锄地", True, "路线文件不存在"))
                + step(3, 4, ended=False) + DONE)
        rep = parse(text, config, groups=["锄地"])
        self.assertEqual(lines(rep), [
            ("邮件", R.OK, "", False),                # read in detail as before
            ("合成树脂", R.OK, "", True),
            ("蒙德锄地", R.OK, "", False),
            ("璃月锄地", R.FAIL, "路线文件不存在", False),
            ("领取尘歌壶奖励", R.FAIL, "", True),     # never said it ended
        ])
        self.assertEqual(rep.label("step:合成树脂", "en"), "Craft condensed resin")
        self.assertEqual(rep.label("script:蒙德锄地", "en"), "蒙德锄地")

    def test_steps_never_reached_after_a_stop(self):
        config = flow("领取邮件", "合成树脂", "锄地")
        text = step(1, 3, entry("05:00:02", "INF", "TaskControl", '邮件："全部领取"'))
        rep = parse(text, config, groups=["锄地"], stopped=True)
        self.assertIn(("合成树脂", R.SKIPPED, "", True), lines(rep))
        self.assertIn(("锄地", R.SKIPPED, "", False), lines(rep))

    def test_turned_off_steps_are_left_out(self):
        config = flow("领取邮件", "合成树脂", off=("合成树脂",))
        text = step(1, 1, entry("05:00:02", "INF", "TaskControl", '邮件："全部领取"')) + DONE
        self.assertEqual([name for name, *_ in lines(parse(text, config))], ["邮件"])

    def test_no_config_reads_as_before(self):
        text = step(1, 1, entry("05:00:02", "INF", "TaskControl", '邮件："全部领取"')) + DONE
        self.assertEqual(lines(parse(text, None)), [("邮件", R.OK, "", False)])

    def test_27_nov_run_adds_nothing(self):
        # mail, the "test" group (commissions + points), the reward, the domains: all read in
        # detail already, so the report is what it was
        text = (LOGS / "bettergi_2026-11-27_mondstadt.log").read_text(encoding="utf-8")
        config = flow("领取邮件", "test", "领取每日奖励", "自动秘境")
        before = lines(parse(text, None))
        self.assertEqual(lines(parse(text, config, groups=["test"])), before)

    def test_28_nov_group_name_comes_from_the_log(self):
        # the config said "commission" is a group; the folder listing wasn't available
        text = (LOGS / "bettergi_2026-11-28_no_domain.log").read_text(encoding="utf-8")
        config = flow("领取邮件", "自动秘境", "commission", "领取每日奖励")
        self.assertEqual(lines(parse(text, config)), lines(parse(text, None)))

    def test_long_error_is_cut(self):
        config = flow("合成树脂")
        text = step(1, 1, entry("05:00:02", "ERR", "TaskControl", "很长的错误" * 30)) + DONE
        detail = lines(parse(text, config))[0][2]
        self.assertEqual(len(detail), 60)
        self.assertTrue(detail.endswith("…"))


if __name__ == "__main__":
    unittest.main()
