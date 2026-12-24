"""Wuthering Waves: ok-ww's DailyTask (-t DailyTask -e) and what the report says about it."""

import copy
import pathlib
import unittest
from unittest import mock

from gachashift import report as R
from gachashift.config import DEFAULT_CONFIG
from gachashift.games import wuthering as W
from gachashift.i18n import STRINGS, task_label
from gachashift.winutil import FIELDS

LOGS = pathlib.Path(__file__).parent / "logs"


def line(text, task="DailyTask"):
    return f"2026-12-05 06:10:00,000 INFO TaskExecutor {task}:{text}\n"


def info(key, value):
    return line(f"info_set {key} {value}")


def rows(text):
    rep = W.parse_daily_log(text, R.GameReport("wuthering"))
    return [(t.key, t.status, t.detail) for t in rep.tasks]


# a morning with Waveplates to spend, the garden checked and 4C echoes after (zh-CN UI)
FARMED = (line("打开每日任务") + info("current daily progress", 0) + info("total daily points", 20)
          + line("当前体力大于等于双倍, 240 >= 120", "TacetTask") + info("current_stamina", 120)
          + info("current task", "claim daily") + line("通过坐标领取每日奖励")
          + info("current task", "claim mail") + line("领取先约电台奖励")
          + info("current task", "check weekly garden") + line("检查每周乐园任务")
          + line("每周乐园任务已完成")
          + line("每日任务已完成，开始传送并刷取4C声骸")
          + line("in_realm: True", "FarmEchoTask")
          + line("每日任务已完成"))


class DailyLogTest(unittest.TestCase):
    def test_run_that_ends_without_the_podcast_is_complete(self):
        # ok-ww 4.0.1, 24 Dec 2026: its podcast page wasn't recognised, and the run ended with
        # another line than "每日任务已完成". The garden (done) was shown as cut off, the podcast as done
        text = (line("打开每日任务") + info("current daily progress", 0) + info("total daily points", 100)
                + info("current task", "claim daily") + line("通过坐标领取每日奖励")
                + line("领取先约电台奖励")
                + line("未识别到先约电台页面，跳过奖励领取。") + info("Warning", "未识别到先约电台页面，跳过奖励领取。")
                + info("current task", "check weekly garden") + line("检查每周乐园任务")
                + line("当前乐园进度：[6000_1.00]", "GardenTask") + line("每周乐园任务已完成")
                + line("每日任务已结束。未识别到先约电台页面，已跳过奖励领取。")
                + info("Warning", "每日任务已结束。未识别到先约电台页面，已跳过奖励领取。"))
        self.assertTrue(W.ended(text, "DailyTask"))
        found = {key: (status, detail) for key, status, detail in rows(text)}
        self.assertIn(found["garden"][0], R.CLEAN)
        self.assertEqual(found["podcast"], (R.WARN, "not claimed"))
        # every language ok-ww ships ends the run
        for end in W.DAILY_DONE_NO_PODCAST:
            self.assertTrue(W.ended(line("领取先约电台奖励") + line(end), "DailyTask"), end)
            self.assertEqual(dict((k, s) for k, s, d in rows(line("领取先约电台奖励") + line(end)))["podcast"], R.WARN)

    def test_real_run_with_points_already(self):
        text = (LOGS / "okww_daily_2026-12-04.log").read_text(encoding="utf-8")
        self.assertTrue(W.ended(text, "DailyTask"))
        self.assertEqual(rows(text), [("daily", R.ALREADY, "points 140"), ("mail", R.OK, ""),
                                      ("podcast", R.OK, "")])
        rep = W.parse_daily_log(text, R.GameReport("wuthering"))
        self.assertIn("✅之前已完成 (活跃度 140)", R.render_game(rep, "zh"))
        self.assertIn("(140 activity points)", R.render_game(rep, "en"))

    def test_points_read_again_after_claiming(self):
        # with ok-ww's "Use Echo Box for Daily Echo" the points are read again at the end
        base = (info("total daily points", 20) + info("current task", "claim daily")
                + info("current task", "claim mail"))
        self.assertEqual(rows(base + info("total daily points", 120) + line("每日任务已完成"))[1],
                         ("daily", R.OK, "points 120"))
        self.assertEqual(rows(base + info("total daily points", 60) + line("每日任务已完成"))[1],
                         ("daily", R.WARN, "points 60"))
        # read only before the Waveplates were spent: that number isn't the day's
        self.assertEqual(rows(base + line("每日任务已完成"))[1], ("daily", R.OK, ""))

    def test_an_echo_box_after_the_last_reading(self):
        # 5 Dec: 90 was read after the claim, so ok-ww opened one Echo box (one more task) and
        # claimed again, without reading a third time. The game had 110; the report said
        # "⚠️ Check (90 activity points)". The log lines are that morning's.
        text = (LOGS / "okww_daily_echo_box_2026-12-05.log").read_text(encoding="utf-8") + line("每日任务已完成")
        found = dict((key, (status, detail)) for key, status, detail in rows(text))
        self.assertEqual(found["daily"], (R.OK, "points 90+"))
        rep = W.parse_daily_log(text, R.GameReport("wuthering"))
        self.assertIn("✅ Done (90 activity points, then one more task with an Echo box and claimed again)",
                      R.render_game(rep, "en"))
        self.assertIn("活跃度 90，之后又用声骸箱完成一项并再领了一次", R.render_game(rep, "zh"))
        # too far from 100 for one more task to reach it: still a look
        base = (info("total daily points", 20) + info("current task", "claim daily")
                + info("current task", "claim mail"))
        again = info("current task", "claim daily") + line("每日任务已完成")
        self.assertEqual(rows(base + info("total daily points", 60) + again)[1], ("daily", R.WARN, "points 60+"))
        self.assertEqual(rows(base + info("total daily points", 80) + again)[1], ("daily", R.OK, "points 80+"))
        # 100 or more at the re-read: no box is opened, the number is the day's
        self.assertEqual(rows(base + info("total daily points", 100) + line("每日任务已完成"))[1],
                         ("daily", R.OK, "points 100"))

    def test_home_shows_a_floor_as_full(self):
        try:
            from gachashift.ui.home import progress_of
        except ImportError:
            self.skipTest("PySide6 isn't installed")
        self.assertEqual(progress_of({"progress": ["daily", R.OK, "points 90+"]})[0], 1.0)
        self.assertEqual(progress_of({"progress": ["daily", R.WARN, "points 60+"]})[0], 0.6)
        self.assertEqual(progress_of({"progress": ["daily", R.WARN, "points 60"]})[0], 0.6)

    def test_farmed_morning(self):
        self.assertEqual(rows(FARMED), [("stamina", R.OK, ""), ("daily", R.OK, ""), ("mail", R.OK, ""),
                                        ("podcast", R.OK, ""), ("garden", R.ALREADY, ""),
                                        ("echo4c", R.OK, "")])

    def test_garden_run_inside_the_daily_task(self):
        text = (info("total daily points", 100) + info("current task", "claim daily")
                + info("current task", "claim mail") + line("battle pass")
                + info("current task", "check weekly garden") + line("check weekly garden")
                + line("weekly garden not completed, run GardenTask")
                + line("Garden current: [6000_1.00]", "GardenTask")
                + line("Garden task completed; limit reached", "GardenTask")
                + line("Daily Task Completed"))
        self.assertEqual(rows(text)[-1], ("garden", R.OK, "max"))
        # the garden's end isn't the daily task's end
        self.assertFalse(W.ended(text.replace(line("Daily Task Completed"), ""), "DailyTask"))
        self.assertTrue(W.ended(text.replace(line("Daily Task Completed"), ""), "GardenTask"))

    def test_4c_line_is_not_the_end(self):
        cut = FARMED[:FARMED.index("in_realm")]
        self.assertFalse(W.ended(cut, "DailyTask"))
        self.assertTrue(W.ended(FARMED, "DailyTask"))
        # stopped by the time limit while farming echoes: that step is the one left unfinished
        self.assertEqual(rows(cut)[-1], ("echo4c", R.WARN, ""))

    def test_error_marks_the_step_it_was_in(self):
        text = (info("total daily points", 20) + line("当前体力大于等于双倍, 240 >= 120", "TacetTask")
                + line("exception stopped", "TaskExecutor") + "Exception: 请在大世界并在队伍中开始!\n")
        self.assertTrue(W.ended(text, "DailyTask"))
        self.assertEqual(rows(text), [("stamina", R.FAIL, "请在大世界并在队伍中开始!")])

    def test_error_before_any_step(self):
        text = (line("exception stopped", "TaskExecutor")
                + "Exception: Teleport and Farm 4C Echo requires \"Teleport to Boss\" to be enabled in Farm Echo Task.\n")
        self.assertEqual(rows(text), [("daily", R.FAIL, "Teleport and Farm 4C Echo requires \"Teleport to Boss\" "
                                                        "to be enabled in Farm Echo Task.")])

    def test_steps_that_failed_but_the_run_went_on(self):
        text = (info("total daily points", 30) + line("刷共鳴者材料失敗")
                + line("夢魘巢穴任務失敗") + info("current task", "claim daily")
                + info("current task", "claim mail") + line("領取先約電臺獎勵")
                + line("無法領取先約電臺獎勵，可能已結束") + line("每日任務已完成"))
        self.assertEqual(rows(text), [("stamina", R.FAIL, ""), ("nest", R.FAIL, ""), ("daily", R.OK, ""),
                                      ("mail", R.OK, ""), ("podcast", R.WARN, "not claimed")])

    def test_game_closed_and_no_log(self):
        text = info("total daily points", 120) + info("current task", "claim daily") + "game exited\n"
        self.assertEqual(rows(text), [("daily", R.FAIL, "game closed")])
        rep = W.parse_daily_log("", R.GameReport("wuthering"))
        self.assertEqual([(t.key, t.status) for t in rep.tasks], [("daily", R.WARN)])

    def test_garden_mode_unchanged(self):
        text = line("Garden task completed; limit reached", "GardenTask")
        rep = W.parse_log(text, R.GameReport("wuthering"), "GardenTask")
        self.assertEqual([(t.key, t.status) for t in rep.tasks], [("garden", R.OK)])


class MorningOf4DecTest(unittest.TestCase):
    """4 Dec 04:52: the cultivation target couldn't be entered, the rest went on, and ok-ww closed
    the game itself, leaving Kuro's launcher open."""

    TEXT = (line("打开每日任务") + info("current daily progress", 0) + info("total daily points", 0)
            + line("info_set 鸢尾盛开之日 1/26，缺少 25 个，本周剩余 0 次", "CultivationTask")
            + line("info_set 停止原因 未进入编队页。已停止，请检查前往的副本。", "CultivationTask")
            + line("刷共鸣者材料失败 Traceback (most recent call last):")
            + "src.task.CultivationTask.CultivationError: 未进入编队页。已停止，请检查前往的副本。\n"
            + info("current task", "claim daily") + line("通过坐标领取每日奖励")
            + info("current task", "claim mail") + line("领取先约电台奖励")
            + info("current task", "check weekly garden") + line("每周乐园任务已完成")
            + line("检查领取奖励后的日常活跃度") + info("total daily points", 20)
            + line("使用 1 个声骸箱子") + info("current task", "claim daily") + line("每日任务已完成"))

    def test_rows(self):
        self.assertEqual(rows(self.TEXT)[:2], [("stamina", R.FAIL, "未进入编队页。已停止，请检查前往的副本。"),
                                               ("daily", R.WARN, "points 20+")])   # an Echo box after the reading

    def test_no_update_note_when_the_game_ran(self):
        from gachashift import runner

        class Kuro:
            launcher_left, game_started, game_ran = True, False, True
        rep = W.parse_daily_log(self.TEXT, R.GameReport("wuthering"))
        with mock.patch.object(runner.toolcheck, "check_game", lambda gid, cfg: []):
            self.assertNotIn("note.maybe_update", [k for k, _ in runner.explain(rep, {}, Kuro()).notes])
            Kuro.game_ran = False
            self.assertIn("note.maybe_update", [k for k, _ in runner.explain(rep, {}, Kuro()).notes])
            rep.notes.clear()
            Kuro.game_started = True   # Gachashift's click started it: no update was waiting
            self.assertNotIn("note.maybe_update", [k for k, _ in runner.explain(rep, {}, Kuro()).notes])


class SettingsTest(unittest.TestCase):
    def test_new_installs_run_the_daily_task_every_day(self):
        ww = copy.deepcopy(DEFAULT_CONFIG)["games"]["wuthering"]
        self.assertEqual(ww["task"], "DailyTask")
        self.assertEqual(sorted(ww["days"]), list(range(7)))
        field = dict((k, (kind, extra)) for k, kind, extra in FIELDS["wuthering"])["task"]
        self.assertEqual(field, ("choice", ["DailyTask", "GardenTask"]))

    def test_texts(self):
        for lang in ("en", "zh"):
            for key in ("choice.DailyTask", "choice.GardenTask", "f.task", "h.task"):
                self.assertIn(key, STRINGS[lang])
            for key in ("daily", "stamina", "mail", "podcast", "nest", "echo4c", "garden"):
                self.assertNotEqual(task_label("wuthering", key, lang), key)

    def test_rendered(self):
        rep = W.parse_daily_log(FARMED, R.GameReport("wuthering"))
        text = R.render_game(rep, "zh")
        for word in ("体力", "每日活跃奖励", "先约电台", "4C 声骸"):
            self.assertIn(word, text)
        self.assertEqual(R.outcome(rep), "ok")


# 5 Dec, 04:31: a small update had finished and the game showed "更新完成，请重新启动游戏。" with
# only an 退出 button; ok-ww waited 10 min for the world and gave up (lines from that morning)
STUCK_AFTER_UPDATE = (
    "2026-12-05 04:31:45,535 INFO ok.core.start_controller start_controller:starting game "
    "D:\\SteamLibrary\\steamapps\\common\\Wuthering Waves\\Wuthering Waves.exe\n"
    + line("info_set current task wait main esc=True")
    + "2026-12-05 04:42:09,868 INFO TaskExecutor TaskExecutor:submitted ExecutorJob(1, quit after login timeout, owner=None)\n"
    "2026-12-05 04:42:09,918 INFO TaskExecutor TaskExecutor:start ExecutorJob(1, quit after login timeout, owner=None)\n"
    "2026-12-05 04:42:09,919 INFO TaskExecutor TaskExecutor:end ExecutorJob(1, quit after login timeout, owner=None), cost: 0\n")


class RestartAfterUpdateTest(unittest.TestCase):
    def play(self, texts, left=None, **cfg):
        game = W.WutheringWaves(dict(DEFAULT_CONFIG["games"]["wuthering"], **cfg))
        if left is not None:
            game.deadline = W.time.time() + left   # the scheduled run must be over then
        logs = iter(texts)
        attempts = []

        def attempt(timeout):
            text = next(logs)
            attempts.append(timeout)
            return W.parse_log(text, game.new_report(), "DailyTask"), text

        with mock.patch.object(game, "_attempt", attempt), mock.patch.object(W, "pause", lambda s: None):
            rep = game.run()
        return rep, attempts

    def test_stuck_before_the_world_is_seen(self):
        self.assertTrue(W.never_got_in(STUCK_AFTER_UPDATE))
        self.assertFalse(W.never_got_in(FARMED))
        # a run that got as far as a task and then failed is not this case
        self.assertFalse(W.never_got_in(FARMED + STUCK_AFTER_UPDATE))

    def test_a_newer_ok_ww_logs_an_exception_too(self):
        # 22 Dec, v3.8.37: the restart didn't happen because of the "exception stopped" line
        text = (STUCK_AFTER_UPDATE + info("错误", "请在大世界并在队伍中开始!")
                + line("exception stopped", "TaskExecutor") + "Exception: 请在大世界并在队伍中开始!\n")
        self.assertTrue(W.never_got_in(text))
        rep, attempts = self.play([text, FARMED])
        self.assertEqual(len(attempts), 2)
        self.assertEqual(R.outcome(rep), "ok")

    def test_closed_and_run_again_at_once(self):
        rep, attempts = self.play([STUCK_AFTER_UPDATE, FARMED])
        self.assertEqual(len(attempts), 2)
        self.assertIn(("note.ww_restarted", {}), rep.notes)
        self.assertEqual(R.outcome(rep), "ok")
        self.assertIn("note.ww_restarted", R.INFO_NOTES)

    def test_no_longer_than_the_scheduled_run_has_left(self):
        # 90 min and then at least 10 more for the restart, wherever in the morning it began
        rep, attempts = self.play([FARMED], left=40 * 60)
        self.assertLess(abs(attempts[0] - 40 * 60), 5)
        rep, attempts = self.play([STUCK_AFTER_UPDATE, FARMED], left=20 * 60)
        self.assertEqual(len(attempts), 2)
        self.assertLessEqual(attempts[1], 20 * 60)

    def test_no_restart_with_the_run_all_but_over(self):
        rep, attempts = self.play([STUCK_AFTER_UPDATE, FARMED], left=200)
        self.assertEqual(len(attempts), 1)
        self.assertNotIn("note.ww_restarted", [k for k, _ in rep.notes])

    def test_only_once(self):
        rep, attempts = self.play([STUCK_AFTER_UPDATE, STUCK_AFTER_UPDATE, FARMED])
        self.assertEqual(len(attempts), 2)
        self.assertEqual(R.outcome(rep), "fail")   # the runner's own retry can still try later

    def test_switch_off(self):
        rep, attempts = self.play([STUCK_AFTER_UPDATE, FARMED], restart_after_update=False)
        self.assertEqual(len(attempts), 1)

    def test_a_normal_morning_runs_once(self):
        rep, attempts = self.play([FARMED])
        self.assertEqual(len(attempts), 1)
        self.assertNotIn("note.ww_restarted", [k for k, _ in rep.notes])

    def test_texts(self):
        for lang in ("en", "zh"):
            for key in ("note.ww_restarted", "f.restart_after_update", "h.restart_after_update"):
                self.assertIn(key, STRINGS[lang])
        self.assertIn("restart_after_update", [k for k, _, _ in FIELDS["wuthering"]])


class InGameDownloadTest(unittest.TestCase):
    """22 Dec: 12.58 GB inside the game, 3.39 GB of it done when ok-ww gave up."""

    def wait(self, rates, deadline=None):
        """wait_for_download with the game writing at these bytes a second (None: closed)."""
        game = W.WutheringWaves(dict(DEFAULT_CONFIG["games"]["wuthering"]))
        game.download, game.download_left, game.deadline = None, False, deadline
        clock, total, left = [0.0], [10 ** 9], iter(rates)

        def pause(seconds):
            clock[0] += seconds
            rate = next(left, 0)
            total[0] = None if rate is None else total[0] + rate * seconds

        with mock.patch.object(W.time, "time", lambda: clock[0]), mock.patch.object(W, "pause", pause), \
                mock.patch.object(W, "written_by", lambda exe: total[0]):
            return game.wait_for_download(), game

    def test_not_downloading(self):
        waited, game = self.wait([1000])
        self.assertEqual((waited, game.download), (0, None))

    def test_waits_until_it_is_done(self):
        waited, game = self.wait([5_800_000] * 50)
        self.assertEqual(waited, (50 + W.DOWNLOAD_QUIET) * W.DOWNLOAD_SAMPLE)
        self.assertFalse(game.download_left)
        self.assertEqual(game.download[1], 5_800_000 * 50 * W.DOWNLOAD_SAMPLE)

    def test_a_short_pause_is_not_the_end(self):
        waited, _ = self.wait([5_800_000] * 5 + [0, 0] + [5_800_000] * 5)
        self.assertEqual(waited, (12 + W.DOWNLOAD_QUIET) * W.DOWNLOAD_SAMPLE)

    def test_ends_in_time_for_the_run(self):
        waited, game = self.wait([5_800_000] * 1000, deadline=W.DOWNLOAD_THEN + 600)
        self.assertEqual(waited, 600)
        self.assertTrue(game.download_left)
        waited, game = self.wait([5_800_000] * 1000)
        self.assertEqual(waited, W.DOWNLOAD_MAX)

    def test_no_time_left_or_game_closed(self):
        self.assertEqual(self.wait([5_800_000] * 9, deadline=0)[0], 0)
        waited, game = self.wait([5_800_000] * 3 + [None])
        self.assertEqual(waited, 4 * W.DOWNLOAD_SAMPLE)
        self.assertFalse(game.download_left)

    def attempt(self, logs, downloading, left=False):
        """A whole _attempt with ok-ww's log given for each time it is started."""
        game = W.WutheringWaves(dict(DEFAULT_CONFIG["games"]["wuthering"], steam_client=False,
                                     okww_path="D:/ok-ww/ok-ww.exe", log_path="log", task="DailyTask"))
        starts, killed = [], []

        def wait():
            if downloading:
                game.download, game.download_left = (1500, 9 * 10 ** 9), left
                return 1500
            return 0

        def play(*args):
            starts.append(1)

        with mock.patch.object(game, "_play", play), mock.patch.object(game, "wait_for_download", wait), \
                mock.patch.object(game, "capture", lambda *a: None), \
                mock.patch.object(W, "read_since", lambda log, offset: logs[len(starts) - 1]), \
                mock.patch.object(W, "log_size", lambda log: 0), \
                mock.patch.object(W, "processes_in", lambda folder: []), \
                mock.patch.object(W, "wait_for_updaters", lambda folder: None), \
                mock.patch.object(W, "kill", lambda names: killed.append(names)), \
                mock.patch.object(W, "pause", lambda s: None), mock.patch.object(W.time, "sleep", lambda s: None):
            return game.run(), len(starts), len(killed)

    def test_played_after_the_download_without_closing_the_game(self):
        rep, starts, killed = self.attempt([STUCK_AFTER_UPDATE, FARMED], True)
        self.assertEqual((starts, killed), (2, 1))   # closed once, at the very end
        self.assertEqual(R.outcome(rep), "ok")
        self.assertIn(("note.ww_downloaded", {"gb": "9.0", "minutes": 25}), rep.notes)

    def test_restarted_when_the_download_wants_it(self):
        rep, starts, killed = self.attempt([STUCK_AFTER_UPDATE, STUCK_AFTER_UPDATE, FARMED], True)
        self.assertEqual((starts, killed), (3, 2))
        self.assertEqual(R.outcome(rep), "ok")

    def test_still_downloading_is_said_and_not_restarted(self):
        rep, starts, _ = self.attempt([STUCK_AFTER_UPDATE], True, left=True)
        self.assertEqual(starts, 1)
        self.assertIn("note.ww_still_downloading", [k for k, _ in rep.notes])
        self.assertNotIn("note.ww_still_downloading", R.INFO_NOTES)
        self.assertIn("下载完", R.actions(rep, "zh")[0])

    def test_texts(self):
        for lang in ("en", "zh"):
            for key in ("note.ww_downloaded", "note.ww_still_downloading"):
                self.assertIn("9.0", STRINGS[lang][key].format(gb="9.0", minutes=25))


if __name__ == "__main__":
    unittest.main()
