"""The day's activity where a tool says it: ZZZ's 活跃度奖励 row (OneDragon) and Endfield's
daily rewards row (MaaEnd, from maafw.log). Wuthering Waves' points are in test_wuthering_daily."""

import pathlib
import unittest

from gachashift import report as R

LOGS = pathlib.Path(__file__).parent / "logs"


class ZZZActivityTest(unittest.TestCase):
    """OneDragon's 活跃度奖励 checks the day's activity after claiming."""

    def od(self, check):
        from gachashift.games.zzz import parse_od_log
        text = ("[06:00:00.000] [operation.py 451] [INFO]: 指令[ 执行应用组 一条龙 ] 节点 运行应用 返回状态 Success\n"
                "[06:00:01.000] [operation.py 451] [INFO]: 指令[ 活跃度奖励 ] 节点 检测游戏窗口 返回状态 Success\n"
                f"[06:00:02.000] [operation.py 451] [INFO]: 指令[ 活跃度奖励 ] 节点 查看奖励结果 -> 识别活跃度 返回状态 {check}\n"
                "[06:00:03.000] [operation.py 700] [INFO]: 指令[ 活跃度奖励 ] 执行成功 返回状态 Success\n")
        rep = parse_od_log(text, R.GameReport("zzz"), 5)
        return [(t.key, t.status, t.detail) for t in rep.tasks]

    def test_full_and_not_full(self):
        self.assertEqual(self.od("活跃度已满"), [("活跃度奖励", R.OK, "activity full")])
        self.assertEqual(self.od("活跃度未满"), [("活跃度奖励", R.WARN, "activity not full")])

    def test_not_full_fails_the_app(self):
        from gachashift.games.zzz import parse_od_log
        text = ("[06:00:00.000] [operation.py 451] [INFO]: 指令[ 执行应用组 一条龙 ] 节点 运行应用 返回状态 Success\n"
                "[06:00:01.000] [operation.py 451] [INFO]: 指令[ 活跃度奖励 ] 节点 检测游戏窗口 返回状态 Success\n"
                "[06:00:02.000] [operation.py 451] [INFO]: 指令[ 活跃度奖励 ] 节点 查看奖励结果 -> 识别活跃度 返回状态 活跃度未满\n"
                "[06:00:03.000] [operation.py 702] [ERROR]: 指令[ 活跃度奖励 ] 执行失败 返回状态 活跃度未满\n")
        rep = parse_od_log(text, R.GameReport("zzz"), 5)
        self.assertEqual([(t.key, t.status, t.detail) for t in rep.tasks],
                         [("活跃度奖励", R.WARN, "activity not full")])

    def test_already_done_means_full(self):
        # 4 Dec 13:08, a second run that day: OneDragon skips the app once the activity was full
        from gachashift.games.zzz import parse_od_log
        text = ("[13:07:38.075] [operation.py 451] [INFO]: 指令[ 执行应用组 one_dragon ] 节点 检测游戏窗口 返回状态 Success\n"
                "[13:08:23.239] [operation.py 451] [INFO]: 指令[ 执行应用组 one_dragon ] 节点 执行应用 -> 执行应用 "
                "返回状态 应用已完成 活跃度奖励\n"
                "[13:08:43.529] [operation.py 451] [INFO]: 指令[ 执行应用组 one_dragon ] 节点 执行应用 -> 执行应用 "
                "返回状态 应用已完成 丽都周纪 (领奖励)\n")
        rep = parse_od_log(text, R.GameReport("zzz"), 5)
        rows = {t.key: (t.status, t.detail) for t in rep.tasks}
        self.assertEqual(rows["活跃度奖励"], (R.ALREADY, "activity full"))
        self.assertEqual(rows["丽都周纪 (领奖励)"], (R.ALREADY, ""))

    def test_real_log(self):
        from gachashift.games.zzz import parse_od_log
        rep = parse_od_log((LOGS / "onedragon_2026-11-15.log").read_text(encoding="utf-8"),
                           R.GameReport("zzz"), 5)
        row = next(t for t in rep.tasks if t.key == "活跃度奖励")
        self.assertEqual((row.status, row.detail), (R.OK, "activity full"))
        self.assertIn("活跃度已满", R.render_game(rep, "zh"))


class SecondAttemptTest(unittest.TestCase):
    """4 Dec: OneDragon updated itself and ZZZ ran again; the second found the activity rewards
    already claimed, so what the first read about the activity is kept."""

    def test_carried(self):
        from gachashift.runner import carry_details
        first, second = R.GameReport("zzz"), R.GameReport("zzz")
        first.add("活跃度奖励", R.OK, "activity full")
        first.add("丽都城募", R.FAIL, "未找到 成长任务")
        first.add("咖啡店", R.WARN, "activity not full")
        second.add("活跃度奖励", R.ALREADY)
        second.add("丽都城募", R.ALREADY)
        second.add("咖啡店", R.ALREADY)
        carry_details(first, second)
        self.assertEqual([(t.key, t.status, t.detail) for t in second.tasks],
                         [("活跃度奖励", R.ALREADY, "activity full"), ("丽都城募", R.ALREADY, ""),
                          ("咖啡店", R.WARN, "activity not full")])


class EndfieldActivityTest(unittest.TestCase):
    """MaaEnd checks the day's activity after its daily rewards; only maafw.log names the node."""

    HIT = ("[{when}][INF][Px31256][Tx1901][PipelineTask.cpp][L386][MaaNS::TaskNS::PipelineTask::recognize_list] "
           "reco hit [result.name={node}] [result.box=[388,552,329,19]]\n")

    def maafw(self, *hits):
        import tempfile
        folder = tempfile.mkdtemp()
        path = pathlib.Path(folder) / "maafw.log"
        filler = "[2026-12-03 06:42:13.199][DBG][Px31256][Tx1901][Context.cpp][L375] found in override\n"
        path.write_text(filler + "".join(self.HIT.format(when=w, node=n) for w, n in hits) + filler,
                        encoding="utf-8")
        return str(path)

    def since(self, text):
        import datetime
        return datetime.datetime.strptime(text, "%Y-%m-%d %H:%M:%S").timestamp()

    def test_full(self):
        from gachashift.games import endfield as E
        # 3 Dec, the redo run: the limit reached after claiming (the line from that maafw.log)
        path = self.maafw(("2026-12-03 06:42:13.400", "DailyTaskActivityLimitNotReached"),
                          ("2026-12-03 06:42:13.643", "DailyTaskActivityLimitReached"))
        self.assertEqual(E.activity_from_maafw(path, self.since("2026-12-03 06:37:00")), "activity full")

    def test_not_full_and_old_lines(self):
        from gachashift.games import endfield as E
        path = self.maafw(("2026-12-02 06:42:00.000", "DailyTaskActivityLimitReached"),
                          ("2026-12-03 06:42:14.000", "DailyTaskActivityFullCheck"))
        self.assertEqual(E.activity_from_maafw(path, self.since("2026-12-03 06:37:00")), "activity not full")
        self.assertEqual(E.activity_from_maafw(path, self.since("2026-12-03 07:00:00")), "")
        self.assertEqual(E.activity_from_maafw(path + ".gone", 0), "")

    def test_on_the_daily_rewards_row(self):
        from gachashift.games import endfield as E
        rep = R.GameReport("endfield")
        rep.add("DailyRewardStart", R.OK)
        rep.add("GiftOperatorMain", R.OK)
        E.note_activity(rep, "activity not full")
        self.assertEqual([(t.key, t.status, t.detail) for t in rep.tasks],
                         [("DailyRewardStart", R.WARN, "activity not full"), ("GiftOperatorMain", R.OK, "")])
        rep = R.GameReport("endfield")
        rep.add("DailyRewardStart", R.FAIL, "x")
        E.note_activity(rep, "activity full")
        self.assertEqual((rep.tasks[0].status, rep.tasks[0].detail), (R.FAIL, "x"))
        rep = R.GameReport("endfield")
        rep.add("DailyRewardStart", R.OK)
        E.note_activity(rep, "activity full")
        self.assertIn("日常奖励领取：✅", R.render_game(rep, "zh").replace(" ", ""))
        self.assertIn("活跃度已满", R.render_game(rep, "zh"))


if __name__ == "__main__":
    unittest.main()
