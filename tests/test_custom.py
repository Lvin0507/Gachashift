"""Custom games: any program or script, run the way its Games page describes."""

import copy
import datetime
import os
import tempfile
import unittest
from unittest import mock

from gachashift import report as R
from gachashift.config import DEFAULT_CONFIG
from gachashift.games import custom as C
from gachashift.games import game_class, move, ordered
from gachashift.system import StopRequested


def game(**settings):
    return dict(C.DEFAULTS, program=r"D:\Tools\M7\March7th Assistant.exe", **settings)


class ListTest(unittest.TestCase):
    def setUp(self):
        self.cfg = copy.deepcopy(DEFAULT_CONFIG)

    def test_added_at_the_end_and_named(self):
        gid = C.add_custom(self.cfg)
        self.assertEqual(gid, "custom1")
        self.assertEqual(C.add_custom(self.cfg), "custom2")
        self.assertEqual([g.id for g in ordered(self.cfg)][-2:], ["custom1", "custom2"])
        self.assertIs(game_class(self.cfg, "custom1"), game_class(self.cfg, "custom1"))
        self.assertEqual(R.short_name("custom1", "zh"), "自定义游戏 1")
        self.cfg["games"]["custom1"]["name"] = "Star Rail"
        ordered(self.cfg)
        self.assertEqual(R.game_name("custom1", "en"), "🧩 Star Rail")

    def test_order_and_removal(self):
        gid = C.add_custom(self.cfg)
        move(self.cfg, gid, -1)
        self.assertEqual(self.cfg["order"][-2:], [gid, "starrail"])
        self.cfg["appearance"]["game_images"][gid] = "x.png"
        C.remove_custom(self.cfg, gid)
        self.assertNotIn(gid, self.cfg["games"])
        self.assertNotIn(gid, self.cfg["order"])
        self.assertNotIn(gid, self.cfg["appearance"]["game_images"])
        self.assertIsNone(game_class(self.cfg, gid))
        C.remove_custom(self.cfg, "genshin")          # never a built-in game
        self.assertIn("genshin", self.cfg["games"])
        self.assertEqual(C.add_custom(self.cfg), "custom1")   # the id is free again

    def test_runs_on_its_days(self):
        from gachashift import runner
        gid = C.add_custom(self.cfg)
        self.cfg["games"][gid].update(enabled=True)
        todo = runner.games_to_run(self.cfg, None, "en", log=lambda m: None)
        self.assertEqual([g.id for g in todo], [gid])

    def test_missing_settings(self):
        from gachashift.winutil import missing_items
        self.assertEqual(missing_items("custom1", dict(C.DEFAULTS)), ["program"])
        missing = missing_items("custom1", game(done_when="log"))
        self.assertEqual(missing, ["log", "done_line", "program"])   # the program isn't on this PC


class LinesTest(unittest.TestCase):
    def test_plain_text_and_regular_expressions(self):
        text = "12:00 start\n12:05 ALL TASKS FINISHED\n"
        self.assertEqual(C.matching_line(C.pattern_of("all tasks finished"), text), "12:05 ALL TASKS FINISHED")
        self.assertEqual(C.matching_line(C.pattern_of("/fini(sh|ed)/"), text), "12:05 ALL TASKS FINISHED")
        self.assertEqual(C.matching_line(C.pattern_of("[done]"), "[done]"), "[done]")  # not a regex
        self.assertIsNone(C.matching_line(C.pattern_of(""), text))
        self.assertIsNone(C.matching_line(C.pattern_of("error"), text))
        long = C.matching_line(C.pattern_of("x"), "x" * 100)
        self.assertEqual(len(long), C.DETAIL)
        self.assertTrue(long.endswith("…"))

    def test_command(self):
        self.assertEqual(C.command(r"C:\M7\M7.exe", "-auto"), r"C:\M7\M7.exe -auto")
        self.assertEqual(C.command(r"C:\My Tools\run.bat"), r'"C:\My Tools\run.bat"')
        self.assertTrue(C.command(r"C:\x\daily.ps1").startswith("powershell.exe -NoProfile -ExecutionPolicy Bypass -File"))
        self.assertTrue(C.command(r"C:\x\daily.py").endswith(r"C:\x\daily.py"))

    def test_close_names(self):
        self.assertEqual(C.close_names({"close": "StarRail.exe, launcher.exe；HYP.exe"}),
                         ["StarRail.exe", "launcher.exe", "HYP.exe"])


class LogTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()

    def write(self, name, data, mode="ab"):
        with open(os.path.join(self.dir, name), mode) as f:
            f.write(data)

    def test_one_file_only_new_lines(self):
        self.write("tool.log", "yesterday\n".encode())
        log = C.LogSource(os.path.join(self.dir, "tool.log"))
        log.start()
        self.write("tool.log", "任务完成\n".encode())
        self.assertEqual(log.text().strip(), "任务完成")

    def test_folder_and_date_in_the_name(self):
        now = lambda: datetime.datetime(2026, 12, 2, 5, 0)  # noqa: E731
        self.write("old.log", b"old\n")
        log = C.LogSource(os.path.join(self.dir, "%Y-%m-%d.log"), now=now)
        self.assertEqual(log.files(), [os.path.join(self.dir, "2026-12-02.log")])
        log.start()
        self.write("2026-12-02.log", b"started\n")
        self.assertEqual(log.text().strip(), "started")
        folder = C.LogSource(self.dir)
        folder.start()
        self.write("new.log", b"fresh\n")
        self.write("old.log", b"more\n")
        self.assertEqual(sorted(folder.text().split()), ["fresh", "more"])

    def test_gbk(self):
        self.write("gbk.log", "全部完成\n".encode("gbk"))
        log = C.LogSource(os.path.join(self.dir, "gbk.log"))
        self.assertEqual(log.text().strip(), "全部完成")


class JudgeTest(unittest.TestCase):
    def judge(self, ended="exit", text="", code=0, **settings):
        return C.judge(game(**settings), ended, text, code, 12)

    def test_exit(self):
        self.assertEqual(self.judge(), (R.OK, "", []))
        self.assertEqual(self.judge(code=2), (R.FAIL, "", [("note.custom_exit_code", {"code": 2})]))
        self.assertEqual(self.judge(ended="timeout", code=None),
                         (R.FAIL, "", [("note.timeout", {"minutes": 12})]))

    def test_log(self):
        self.assertEqual(self.judge("done_line", "a\nAll done\n", None, done_when="log", done_line="all done"),
                         (R.OK, "All done", []))
        status, _, notes = self.judge("exit", "a\n", 0, done_when="log", done_line="all done")
        self.assertEqual((status, notes), (R.FAIL, [("note.custom_no_done", {"line": "all done"})]))

    def test_time(self):
        self.assertEqual(self.judge("time", code=None, done_when="time"), (R.OK, "", []))

    def test_success_and_fail_lines(self):
        self.assertEqual(self.judge(text="Error: no stamina\nDone", fail_line="error", success_line="done"),
                         (R.FAIL, "Error: no stamina", []))
        self.assertEqual(self.judge(text="Done", success_line="done"), (R.OK, "Done", []))
        self.assertEqual(self.judge(text="", success_line="done"),
                         (R.FAIL, "", [("note.custom_no_success", {"line": "done"})]))
        # a success line outweighs an exit code: the tool said it went well
        self.assertEqual(self.judge(text="Done", code=1, success_line="done")[0], R.OK)


class FakeStarted:
    def __init__(self, alive):
        self.alive_for = alive   # how many looks the program stays open

    def alive(self):
        self.alive_for -= 1
        return [mock.Mock(**{"name.return_value": "tool.exe"})] if self.alive_for > 0 else []


class RunTest(unittest.TestCase):
    """The run loop with the program and the clock faked."""

    def run_game(self, settings, alive=3, code=0, log_lines=(), stop_at=None):
        tmp = tempfile.mkdtemp()
        path = os.path.join(tmp, "tool.log")
        open(path, "w").close()
        cfg = game(log=path, **settings)
        lines = list(log_lines)
        clock = {"now": 1000.0, "looks": 0}

        def pause(seconds):
            clock["now"] += seconds
            clock["looks"] += 1
            if stop_at and clock["looks"] >= stop_at:
                raise StopRequested()
            if lines:
                with open(path, "a", encoding="utf-8") as f:
                    f.write(lines.pop(0) + "\n")
        popen = mock.Mock()
        popen.return_value.poll.return_value = code
        killed = []
        g = C.custom_class("custom1")(cfg)
        with mock.patch.object(C.subprocess, "Popen", popen), \
                mock.patch.object(C, "Started", lambda *a: FakeStarted(alive)), \
                mock.patch.object(C, "pause", pause), \
                mock.patch.object(C, "kill", lambda names: killed.append(list(names))), \
                mock.patch.object(C, "kill_processes", lambda procs: None), \
                mock.patch.object(C.time, "time", lambda: clock["now"]), \
                mock.patch.object(C.time, "sleep", lambda s: None):
            rep = g.run()
        return rep, popen, killed

    def test_closes_by_itself(self):
        rep, popen, killed = self.run_game({"args": "-daily", "close": "StarRail.exe"})
        self.assertEqual([(t.key, t.status) for t in rep.tasks], [("run", R.OK)])
        self.assertIn("-daily", popen.call_args[0][0])
        self.assertEqual(killed, [["StarRail.exe"]])
        self.assertEqual(rep.label("run", "zh"), "运行")

    def test_done_line_then_closed_after_a_minute(self):
        rep, _, _ = self.run_game({"done_when": "log", "done_line": "/finished/"}, alive=10 ** 6,
                                  log_lines=["working", "all finished"])
        self.assertEqual(rep.tasks[0].status, R.OK)
        self.assertEqual(rep.tasks[0].detail, "all finished")

    def test_longest_time(self):
        rep, _, _ = self.run_game({"max_minutes": 1}, alive=10 ** 6)
        self.assertEqual(rep.tasks[0].status, R.FAIL)
        self.assertEqual(rep.notes, [("note.timeout", {"minutes": 1})])

    def test_fail_line_with_a_log_that_never_moved(self):
        # the fail line could never be seen: done, but worth a look at the log setting
        rep, _, _ = self.run_game({"fail_line": "error"})
        self.assertEqual(rep.tasks[0].status, R.OK)
        self.assertEqual([k for k, _ in rep.notes], ["note.custom_no_log"])
        self.assertEqual(R.outcome(rep), "warn")

    def test_stopped(self):
        with self.assertRaises(StopRequested) as caught:
            self.run_game({}, alive=10 ** 6, stop_at=2)
        self.assertEqual(caught.exception.report.tasks[0].status, R.SKIPPED)

    def test_program_missing(self):
        g = C.custom_class("custom1")(game())
        with mock.patch.object(C.subprocess, "Popen", side_effect=FileNotFoundError("not found")):
            rep = g.run()
        self.assertEqual(rep.tasks[0].status, R.FAIL)
        self.assertEqual(rep.notes, [("note.not_started", {"hint": "hint.custom"})])
        text = R.render_game(rep, "en")
        self.assertIn("check the program on its Games page", text)


class TextsTest(unittest.TestCase):
    def test_every_text_in_both_languages(self):
        from gachashift.i18n import CUSTOM_STRINGS
        self.assertEqual(set(CUSTOM_STRINGS["en"]), set(CUSTOM_STRINGS["zh"]))
        from gachashift.winutil import CUSTOM_FIELDS
        for key, kind, extra in CUSTOM_FIELDS:
            if key != "retry":
                self.assertIn(f"f.{key}", CUSTOM_STRINGS["en"])
                self.assertIn(f"h.{key}", CUSTOM_STRINGS["en"])
            for value in extra or ():
                self.assertIn(f"choice.{value}", CUSTOM_STRINGS["en"])


if __name__ == "__main__":
    unittest.main()
