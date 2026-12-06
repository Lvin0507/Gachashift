"""The short report sent to phones, and the results remembered for the App's Home page."""

import datetime
import json
import pathlib
import tempfile
import unittest
from unittest import mock

from gachashift import report as R
from gachashift import runner
from gachashift.games.genshin import parse_bgi_log
from gachashift.games.zzz import parse_od_log

LOGS = pathlib.Path(__file__).parent / "logs"


def log(name):
    return (LOGS / name).read_text(encoding="utf-8")


def genshin_15_nov():
    return parse_bgi_log(log("bettergi_2026-11-15.log"), R.GameReport("genshin"), 12, "exited")


def zzz_15_nov():
    return parse_od_log(log("onedragon_2026-11-15.log"), R.GameReport("zzz"), 6)


class CompactReportTest(unittest.TestCase):
    def test_all_done_is_one_line(self):
        # the day's progress stays on the line (4 Dec: "others done" hid the activity)
        self.assertEqual(R.render_compact(zzz_15_nov(), "zh"),
                         "『⚡ 绝区零』✅ 全部完成（8 项） · 活跃度奖励：活跃度已满 · 6 分钟")
        hsr = R.GameReport("starrail")
        hsr.add("power", R.OK, "x3")
        hsr.add("daily", R.OK, "500/500")
        self.assertEqual(R.render_compact(hsr, "en"),
                         "『🚂 Honkai: Star Rail』✅ All 2 done · Daily Training: 500/500")
        # the General page's switch can leave it out
        self.assertEqual(R.render_compact(hsr, "en", progress=False), "『🚂 Honkai: Star Rail』✅ All 2 done")
        plain = R.GameReport("arknights")
        plain.add("Mall", R.OK)
        plain.add("Award", R.OK)
        self.assertEqual(R.render_compact(plain, "en"), "『🎯 Arknights』✅ All 2 done")

    def test_single_task_keeps_its_detail(self):
        rep = R.GameReport("wuthering")
        rep.add("garden", R.OK, "max")
        rep.note("note.retried")
        self.assertEqual(R.render_compact(rep, "en"),
                         "『🌊 Wuthering Waves』Weekly garden: ✅ Done (max) · second attempt")

    def test_problems_listed_rest_counted(self):
        lines = R.render_compact(genshin_15_nov(), "zh").split("\n")
        self.assertEqual(lines[:4], ["『✨ 原神』", "每日委托：⚠️部分完成 (3/4)",
                                     "每日委托奖励：❌失败 (未领取)", "✅ 其余 2 项完成"])

    def test_general_page_texts(self):
        from gachashift.i18n import STRINGS
        for lang in ("en", "zh"):
            for key in ("general.progress", "general.progress_hint", "general.needs_phone", "compact.progress"):
                self.assertIn(key, STRINGS[lang])

    def test_progress_listed_with_the_problems(self):
        ef = R.GameReport("endfield")
        ef.add("SeizeDeliveryJobsCheckOngoingJob", R.FAIL, "2/3 runs")
        ef.add("GiftOperatorMain", R.OK)
        ef.add("DailyRewardStart", R.OK, "activity full")
        lines = R.render_compact(ef, "zh").split("\n")
        self.assertEqual(len(lines), 4)
        self.assertIn("活跃度已满", lines[2])
        self.assertEqual(lines[3], "✅ 其余 1 项完成")
        self.assertEqual(R.render_compact(ef, "zh", progress=False).split("\n")[2], "✅ 其余 2 项完成")
        text = R.render_all([ef], "en", compact=True, progress=False)
        self.assertNotIn("activity full", text)
        self.assertIn("activity full", R.render_all([ef], "en", compact=True))

    def test_needs_you_comes_first(self):
        text = R.render_all([zzz_15_nov(), genshin_15_nov()], "zh", compact=True)
        self.assertTrue(text.startswith("📋 需要你处理\n• 原神：每日委托奖励没领到"))

    def test_nothing_needs_you(self):
        text = R.render_all([zzz_15_nov()], "en", compact=True)
        self.assertTrue(text.startswith("✅ Nothing needs you today"))

    def test_actions(self):
        broken = R.GameReport("arknights")
        broken.note("note.no_records")
        unset = R.GameReport("zzz")
        unset.note("note.error", error="missing settings: od_dir")
        failed = R.GameReport("endfield")
        failed.add("LaunchGamePC", R.OK)
        failed.add("DeliveryJobsMain", R.FAIL, "1/2")
        self.assertEqual(R.actions(broken, "zh"), ["明日方舟：什么都没完成，日志在“历史”页。"])
        self.assertEqual(R.actions(unset, "zh"), ["绝区零：有设置没填，请到“游戏”页补上。"])
        self.assertEqual(R.actions(failed, "zh"), ["终末地：转交委托失败"])

    def test_full_report_unchanged(self):
        # the run log (History) still lists every task
        self.assertEqual(len(R.render_all([zzz_15_nov()], "en").split("\n")), 1 + 8 + 1)


class LastResultsTest(unittest.TestCase):
    def test_saved_per_game_and_kept_for_games_that_did_not_run(self):
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder) / "last_run.json"
            path.write_text(json.dumps({"bluearchive": {"time": "2026-11-20T07:20",
                                                        "outcome": "ok", "failed": 0}}))
            note = R.GameReport("system")
            note.note("note.locked")
            with mock.patch.object(runner, "last_results_file", lambda: path):
                runner.save_last_results([zzz_15_nov(), genshin_15_nov(), note])
                saved = runner.load_last_results()
        self.assertEqual(set(saved), {"bluearchive", "zzz", "genshin", runner.RUN_KEY})
        self.assertEqual(saved[runner.RUN_KEY]["games"], ["zzz", "genshin"])
        self.assertEqual(saved[runner.RUN_KEY]["ok"], 1)
        self.assertEqual(saved["zzz"]["progress"], ["活跃度奖励", R.OK, "activity full"])
        self.assertEqual((saved["zzz"]["done"], saved["zzz"]["tasks"]), (8, 8))
        self.assertEqual(saved["zzz"]["outcome"], "ok")
        self.assertEqual((saved["genshin"]["outcome"], saved["genshin"]["failed"]), ("warn", 1))
        self.assertEqual(saved["bluearchive"]["time"], "2026-11-20T07:20")
        self.assertEqual(saved["zzz"]["time"][:10], datetime.date.today().isoformat())


if __name__ == "__main__":
    unittest.main()


class RunTimeTest(unittest.TestCase):
    """Every game says how long it took, and the report starts with the whole run's time."""

    def game(self, gid, seconds, *tasks, finished=None):
        rep = R.GameReport(gid, seconds=seconds)
        for key, status in tasks:
            rep.add(key, status)
        if finished is not None:
            rep.note("note.finished", minutes=finished)
        return rep

    def test_compact_line_has_the_time(self):
        arknights = self.game("arknights", 12 * 60 + 20, ("startup", R.OK), ("rewards", R.OK))
        self.assertTrue(R.render_compact(arknights, "en").endswith("✅ All 2 done · 12 min"))
        self.assertTrue(R.render_compact(arknights, "zh").endswith(" · 12 分钟"))

    def test_the_tools_own_time_wins(self):
        zzz = self.game("zzz", 30 * 60, ("mail", R.OK), ("coffee", R.OK), finished=8)
        self.assertTrue(R.render_compact(zzz, "en").endswith(" · 8 min"))
        self.assertNotIn("⏱️", R.render_game(zzz, "en"))   # "Finished in 8 min" says it already

    def test_full_report_and_problems_show_it_too(self):
        endfield = self.game("endfield", 65 * 60, ("SeizeDeliveryJobs", R.FAIL), ("DailyRewards", R.OK))
        self.assertIn("⏱️ Took 1 h 05 min", R.render_game(endfield, "en"))
        self.assertIn("⏱️ 用时 1 小时 05 分", R.render_compact(endfield, "zh"))

    def test_total_at_the_top(self):
        reports = [self.game("arknights", 12 * 60, ("startup", R.OK)),
                   self.game("bluearchive", 16 * 60, ("baas", R.OK)),
                   R.GameReport("system")]
        line = R.total_line(reports, "en", now=__import__("datetime").datetime(2026, 12, 1, 6, 10))
        self.assertEqual(line, "⏱️ 2 game(s) · 28 min · done at 06:10")
        self.assertTrue(R.render_all(reports, "en", compact=True).startswith("⏱️ 2 game(s) · 28 min"))

    def test_no_times_no_total(self):
        self.assertEqual(R.total_line([self.game("arknights", 0, ("startup", R.OK))], "en"), "")


class NewTaskTest(unittest.TestCase):
    """"(new task)" on the first day a task shows up, in every game (1 Dec)."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = pathlib.Path(self.dir.name) / "seen_tasks.json"

    def tearDown(self):
        self.dir.cleanup()

    def day(self, game, *keys):
        from gachashift import runner
        rep = R.GameReport(game)
        for key in keys:
            rep.add(key, R.OK, new=True)   # what a game module may have thought
        runner.mark_new_tasks([rep, R.GameReport("system")], self.path)
        return {task.key: task.new for task in rep.tasks}

    def test_only_the_first_day(self):
        self.assertEqual(self.day("genshin", "mail", "step:合成树脂"),
                         {"mail": False, "step:合成树脂": False})     # first run: remembered only
        self.assertEqual(self.day("genshin", "mail", "step:合成树脂", "script:锄地"),
                         {"mail": False, "step:合成树脂": False, "script:锄地": True})
        self.assertEqual(self.day("genshin", "mail", "script:锄地"),
                         {"mail": False, "script:锄地": False})

    def test_each_game_on_its_own(self):
        self.day("arknights", "startup")
        self.assertEqual(self.day("bluearchive", "竞技场"), {"竞技场": False})
        self.assertEqual(self.day("arknights", "startup", "reclamation"),
                         {"startup": False, "reclamation": True})

    def test_a_run_without_tasks_isnt_the_first_day(self):
        # 2 Dec: ZZZ stopped before OneDragon wrote anything, then every task of the next run
        # was "(new task)"
        self.assertEqual(self.day("zzz"), {})
        self.assertEqual(self.day("zzz", "mail", "coffee"), {"mail": False, "coffee": False})
        self.assertEqual(self.day("zzz", "mail", "coffee", "hollow"),
                         {"mail": False, "coffee": False, "hollow": True})

    def test_a_game_that_didnt_start_has_no_new_task(self):
        # 6 Dec: ZZZ didn't start after its update; "一条龙" showed as "(new task)"
        self.day("zzz", "mail", "coffee")
        rep = R.GameReport("zzz")
        rep.add("一条龙", R.FAIL)
        rep.note("note.not_started", hint="hint.steam")
        runner.mark_new_tasks([rep], self.path)
        self.assertFalse(rep.tasks[0].new)
        self.assertEqual(self.day("zzz", "mail", "coffee"), {"mail": False, "coffee": False})

    def test_unreadable_file_starts_over(self):
        self.path.write_text("not json", encoding="utf-8")
        self.assertEqual(self.day("zzz", "mail"), {"mail": False})
        self.assertIn("zzz", json.loads(self.path.read_text(encoding="utf-8")))


class EveryTaskTest(unittest.TestCase):
    """General: "List every task in the report on the phone" (2 Dec: "the other 14 done"
    doesn't tell a new player what was done)."""

    def reports(self):
        rep = R.GameReport("endfield")
        for i in range(15):
            rep.add(f"task{i}", R.OK)
        rep.add("SeizeDeliveryJobs", R.FAIL, "0/3")
        return [rep]

    def test_switch(self):
        short = R.render_all(self.reports(), "en", compact=True)
        full = R.render_all(self.reports(), "en", compact=True, every_task=True)
        self.assertIn("The other 15 done", short)
        self.assertNotIn("The other", full)
        self.assertEqual(full.count("\n✅") + full.count(": ✅"), 15)
        self.assertTrue(full.startswith("📋"))          # what needs you still comes first

    def test_long_reports_go_as_several_telegram_messages(self):
        sent = []
        reps = self.reports() * 40
        with mock.patch.object(R.requests, "post",
                               lambda url, json, timeout: sent.append(json["text"]) or mock.Mock(ok=True)):
            self.assertTrue(R.send_telegram("T", "1", reps, "en", every_task=True))
        self.assertGreater(len(sent), 1)
        self.assertTrue(all(len(text) <= 4096 for text in sent))
        self.assertTrue(sent[0].startswith("<b>"))
