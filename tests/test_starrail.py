"""Star Rail through March7th Assistant: the report comes from the run record it leaves in
logs/runs/, with a few counts from its daily log (tests/logs/m7_2026-12-02.log)."""

import copy
import datetime
import json
import os
import pathlib
import tempfile
import time
import unittest
from unittest import mock

from gachashift import report as R
from gachashift import toolcheck, toolfix
from gachashift.config import DEFAULT_CONFIG
from gachashift.games import GAMES_BY_ID, starrail

LOG = (pathlib.Path(__file__).resolve().parent / "logs" / "m7_2026-12-02.log").read_text(encoding="utf-8")

# The second run of 2 Dec as March7th Assistant would have recorded it
RECORD = {
    "schema": 1, "run_id": "20261202-175720-a1b2", "status": "failed", "task": None, "workflow": None,
    "plan": ["redemption", "activity", "power", "weekly_divergent", "forgottenhall", "purefiction",
             "apocalyptic", "reward", "daily"],
    "steps": [
        {"id": "prepare", "status": "success", "seconds": 2.0},
        {"id": "redemption", "status": "success", "seconds": 1.5},
        {"id": "support", "status": "success", "seconds": 0.1},
        {"id": "activity", "status": "success", "seconds": 8.6},
        {"id": "power", "status": "success", "seconds": 291.1},
        {"id": "weekly_divergent", "status": "success", "seconds": 1452.0},
        {"id": "forgottenhall", "status": "failed", "seconds": 38.0},
        {"id": "purefiction", "status": "skipped", "seconds": 34.8},
        {"id": "apocalyptic", "status": "skipped", "seconds": 37.0},
        {"id": "reward", "status": "success", "seconds": 55.0},
        {"id": "daily", "status": "success", "seconds": 18.0},
        {"id": "wrap_up", "status": "success", "seconds": 9.0},
    ],
    "exit_code": 1, "error": "第10层挑战失败",
}


def tasks(rep):
    return {t.key: (t.status, t.detail) for t in rep.tasks}


def new_report():
    return R.GameReport("starrail")


class ParseTest(unittest.TestCase):
    def test_details_from_the_log(self):
        found = starrail.details_from_log(LOG)
        self.assertEqual(found["power"], "x3")
        self.assertEqual(found["daily"], "500/500")
        self.assertEqual(found["weekly_divergent"], "18000/18000")   # the last count, after the run
        self.assertEqual(found["challenge_failed"], "10")
        self.assertEqual(starrail.last_error(LOG), "第10层挑战失败")

    def test_report_from_the_record(self):
        rep = starrail.parse_record(RECORD, new_report(), 32, LOG)
        self.assertEqual(tasks(rep), {
            "redemption": (R.OK, ""), "activity": (R.OK, ""), "power": (R.OK, "x3"),
            "weekly_divergent": (R.OK, "18000/18000"), "forgottenhall": (R.FAIL, "F10"),
            "purefiction": (R.ALREADY, ""), "apocalyptic": (R.ALREADY, ""),
            "reward": (R.OK, ""), "daily": (R.OK, "500/500")})
        self.assertEqual([t.key for t in rep.tasks][:3], ["redemption", "activity", "power"])
        # every planned step ended, one of them failed: the run went through
        self.assertEqual(rep.notes, [("note.finished", {"minutes": 32})])
        text = R.render_game(rep, "zh")
        self.assertIn("混沌回忆", text)
        self.assertIn("每日实训", text)

    def test_finished(self):
        record = dict(RECORD, status="success", exit_code=0,
                      steps=[s for s in RECORD["steps"] if s["id"] != "forgottenhall"],
                      plan=[s for s in RECORD["plan"] if s != "forgottenhall"])
        rep = starrail.parse_record(record, new_report(), 32, LOG)
        self.assertEqual(rep.notes, [("note.finished", {"minutes": 32})])
        self.assertNotIn("support", tasks(rep))      # a lookup, not a task
        self.assertNotIn("wrap_up", tasks(rep))

    def test_ended_early_with_an_error(self):
        record = dict(RECORD, steps=RECORD["steps"][:7])
        rep = starrail.parse_record(record, new_report(), 30, LOG)
        self.assertEqual(rep.notes, [("note.interrupted", {"reason": "第10层挑战失败"})])
        self.assertEqual(tasks(rep)["daily"][0], R.SKIPPED)

    def test_steps_never_reached(self):
        record = dict(RECORD, status="running", exit_code=None, steps=RECORD["steps"][:6])
        rep = starrail.parse_record(record, new_report(), 30, "")
        self.assertEqual(tasks(rep)["weekly_divergent"][0], R.OK)
        self.assertEqual(tasks(rep)["daily"][0], R.SKIPPED)
        self.assertEqual(rep.notes[0][0], "note.no_done_marker")

    def test_stuck_step_ended_by_us(self):
        steps = RECORD["steps"][:5] + [{"id": "weekly_divergent", "status": "running"}]
        record = dict(RECORD, status="running", exit_code=None, steps=steps)
        self.assertEqual(tasks(starrail.parse_record(record, new_report(), 60, ""))["weekly_divergent"][0], R.FAIL)
        rep = starrail.parse_record(record, new_report(), 60, "", stopped=True)
        self.assertEqual(tasks(rep)["weekly_divergent"][0], R.SKIPPED)
        self.assertEqual(rep.notes, [])

    def test_first_use_and_busy(self):
        for code, note in ((3, "note.m7_first_run"), (4, "note.m7_busy")):
            record = {"status": "blocked", "exit_code": code, "steps": [], "plan": []}
            rep = starrail.parse_record(record, new_report(), 0, "")
            self.assertEqual(rep.notes[0][0], note)
            self.assertTrue(R.render_game(rep, "en"))

    def test_new_version(self):
        log = LOG + "2026-12-03 04:00:02,100 | INFO | 发现新版本：v2026.11.30  ——→  v2026.12.3\r\n"
        rep = starrail.parse_record(RECORD, new_report(), 32, log)
        self.assertEqual(rep.notes[0], ("note.m7_new_version", {"old": "v2026.11.30", "new": "v2026.12.3"}))
        self.assertIn("March7th Launcher", R.render_game(rep, "en"))

    def test_no_record(self):
        rep = starrail.parse_record(None, new_report(), 0, LOG)
        self.assertEqual(rep.notes, [("note.no_records", {})])


class FilesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.exe = os.path.join(self.tmp.name, "March7th Assistant.exe")
        open(self.exe, "w").close()

    def write_run(self, run_id, **fields):
        os.makedirs(starrail.runs_dir(self.exe), exist_ok=True)
        with open(os.path.join(starrail.runs_dir(self.exe), run_id + ".json"), "w", encoding="utf-8") as f:
            json.dump(dict({"task": None, "workflow": None, "steps": []}, **fields), f)

    def test_userdata_in_newer_versions(self):
        self.assertEqual(starrail.data_dir(self.exe), self.tmp.name)
        os.mkdir(os.path.join(self.tmp.name, "userdata"))
        self.assertEqual(starrail.data_dir(self.exe), os.path.join(self.tmp.name, "userdata"))
        self.assertTrue(starrail.log_path(self.exe, datetime.date(2026, 12, 2)).endswith(
            os.path.join("userdata", "logs", "2026-12-02.log")))

    def test_the_record_of_this_run(self):
        start = time.mktime((2026, 12, 2, 17, 57, 20, 0, 0, -1))
        self.write_run("20261202-165344-0000", status="stopped")        # an earlier run
        self.write_run("20261202-175720-a1b2", status="success")        # ours
        self.write_run("20261202-180000-ffff", task="daily", status="success")   # one task, not the full run
        self.write_run("20261202-180100-eeee", workflow="mine", status="success")
        self.assertEqual(starrail.run_record(self.exe, start)["status"], "success")
        self.assertIsNone(starrail.run_record(self.exe, start + 3600))

    def test_settings(self):
        game = GAMES_BY_ID["starrail"](dict(DEFAULT_CONFIG["games"]["starrail"]))
        self.assertEqual(game.missing_settings(), ["m7_path"])
        game = GAMES_BY_ID["starrail"](dict(DEFAULT_CONFIG["games"]["starrail"], m7_path=self.exe))
        self.assertEqual(game.missing_settings(), [])
        self.assertEqual(game.reset, (8, 4))
        game.cfg["server"] = "america"
        self.assertEqual(game.reset, (-5, 4))

    def test_not_started(self):
        cfg = dict(DEFAULT_CONFIG["games"]["starrail"], m7_path=self.exe)
        game = GAMES_BY_ID["starrail"](cfg)
        with mock.patch.object(starrail.subprocess, "Popen", side_effect=OSError("denied")):
            rep = game.run()
        self.assertEqual(tasks(rep)["main"][0], R.FAIL)
        self.assertEqual(rep.notes, [("note.not_started", {"hint": "hint.m7_path"})])
        self.assertIn("March7th Assistant", R.render_game(rep, "en"))


class WaitTest(unittest.TestCase):
    """3 Dec: March7th Assistant finished but kept its window open, waiting for Enter."""

    def test_window_left_open_after_the_run(self):
        clock = [1000.0]
        killed = []

        class Proc:
            def poll(self):
                return None   # never exits by itself

        def pause(seconds):
            clock[0] += seconds

        def record(m7_path, since):
            done = clock[0] >= 1000 + 11 * 60
            return dict(RECORD, status="success", exit_code=0 if done else None)
        game = GAMES_BY_ID["starrail"](dict(DEFAULT_CONFIG["games"]["starrail"], m7_path="C:/M7/March7th Assistant.exe"))
        with mock.patch.multiple(starrail, pause=pause, processes_in=lambda folder: ["m7"],
                                 kill_processes=lambda procs: killed.append("m7"), kill=lambda names: None,
                                 log_size=lambda path: 0, read_since=lambda path, offset: "",
                                 run_record=record), \
                mock.patch.object(starrail.subprocess, "Popen", lambda *a, **k: Proc()), \
                mock.patch.object(starrail.time, "time", lambda: clock[0]), \
                mock.patch.object(starrail.time, "sleep", lambda s: None), \
                mock.patch.object(type(game), "capture", lambda self, *a: None), \
                mock.patch.object(type(game), "stuck", lambda self, watch: False):
            rep = game.run()
        self.assertEqual(rep.notes[-1], ("note.finished", {"minutes": rep.notes[-1][1]["minutes"]}))
        self.assertLess(clock[0] - 1000, 13 * 60)   # a minute after its record closed, not 4 hours
        self.assertEqual(killed, ["m7"])


class AgreementTest(unittest.TestCase):
    """23 Dec 2026: after 4.8 the game asked to accept its updated user agreement. March7th
    Assistant doesn't know that notice; Gachashift says so and never clicks it."""

    def run_game(self, shown_from, deadline=None, stuck_from=40 * 60):
        clock, clicks = [1000.0], []

        class Proc:
            def poll(self):
                return None

        def pause(seconds):
            clock[0] += seconds

        def shown(picture):
            return clock[0] - 1000 >= shown_from
        game = GAMES_BY_ID["starrail"](dict(DEFAULT_CONFIG["games"]["starrail"], m7_path="C:/M7/March7th Assistant.exe"))
        game.deadline, self.game = deadline, game
        with mock.patch.multiple(starrail, pause=pause, processes_in=lambda folder: ["m7"],
                                 kill_processes=lambda procs: None, kill=lambda names: None,
                                 log_size=lambda path: 0, read_since=lambda path, offset: "",
                                 run_record=lambda m7_path, since: None,
                                 main_window_of=lambda exe: 1,
                                 grab_client=lambda hwnd, max_width: ("picture", max_width)), \
                mock.patch.object(starrail.sr_popup, "agreement_shown", shown), \
                mock.patch.object(starrail.subprocess, "Popen", lambda *a, **k: Proc()), \
                mock.patch.object(starrail.time, "time", lambda: clock[0]), \
                mock.patch.object(starrail.time, "sleep", lambda s: None), \
                mock.patch.object(type(game), "capture", lambda self, *a: None), \
                mock.patch.object(type(game), "client_outdated", lambda self: None), \
                mock.patch.object(type(game), "stuck", lambda self, watch: clock[0] - 1000 >= stuck_from):
            rep = game.run()
        return rep, clock[0] - 1000

    def test_agreement_ends_the_game_and_is_left_to_the_player(self):
        from gachashift import runner
        rep, seconds = self.run_game(shown_from=90)
        self.assertIn(("note.terms", {}), rep.notes)
        self.assertLess(seconds, 3 * 60)              # not March7th Assistant's whole wait
        self.assertIn("decide yourself", R.actions(rep, "en")[0])
        self.assertFalse(runner.needs_retry(rep))

    def test_its_four_hours_end_when_the_scheduled_run_must(self):
        # 240 min counted from its own start: begun at 08:30 of a run that Windows ends at
        # 10:00, it was still going then and no report came
        from gachashift import runner
        rep, seconds = self.run_game(shown_from=10 ** 9, deadline=1000 + 50 * 60, stuck_from=10 ** 9)
        self.assertLess(abs(seconds - 50 * 60), 120)
        self.assertEqual(self.game.cut_at, 1000 + 50 * 60)
        self.assertIn(("note.timeout", {"minutes": 50}), rep.notes)
        with mock.patch("builtins.print", lambda *a, **k: None):
            self.assertTrue(runner.cut_for_limit(rep, self.game, now=1000 + 50 * 60))
        self.assertEqual([key for key, _ in rep.notes if key in ("note.timeout", "note.cut_for_limit")],
                         ["note.cut_for_limit"])

    def test_with_time_enough_it_keeps_its_own_limit(self):
        rep, seconds = self.run_game(shown_from=10 ** 9, deadline=1000 + 6 * 3600, stuck_from=10 ** 9)
        self.assertLess(abs(seconds - 240 * 60), 120)
        self.assertIsNone(self.game.cut_at)
        self.assertIn(("note.timeout", {"minutes": 240}), rep.notes)

    def test_without_it_nothing_changes(self):
        rep, seconds = self.run_game(shown_from=10 ** 9)
        self.assertNotIn("note.terms", [key for key, _ in rep.notes])
        self.assertGreaterEqual(seconds, 40 * 60)

    def test_a_look_that_fails_is_nothing(self):
        game = GAMES_BY_ID["starrail"](dict(DEFAULT_CONFIG["games"]["starrail"]))

        def broken(exe):
            raise OSError("no window")
        with mock.patch.object(starrail, "main_window_of", broken):
            self.assertFalse(game.agreement_asked())


class ToolSettingsTest(unittest.TestCase):
    CONFIG = "# 检测更新\ncheck_update: false # 是否检查更新\nauto_update: false\nforgottenhall_enable: true\n"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.exe = os.path.join(self.tmp.name, "March7th Assistant.exe")
        os.makedirs(os.path.join(self.tmp.name, "userdata"))
        self.file = os.path.join(self.tmp.name, "userdata", "config.yaml")
        with open(self.file, "w", encoding="utf-8", newline="") as f:
            f.write(self.CONFIG.replace("\n", "\r\n"))
        self.cfg = copy.deepcopy(DEFAULT_CONFIG["games"]["starrail"])
        self.cfg["m7_path"] = self.exe

    def test_updates_turned_back_on(self):
        self.assertEqual(toolcheck.check_game("starrail", self.cfg), ["tool.m7_no_update"])
        toolfix.fix("starrail", "tool.m7_no_update", self.cfg, running=lambda gid, cfg: False)
        with open(self.file, encoding="utf-8", newline="") as f:
            text = f.read()
        self.assertEqual(text, self.CONFIG.replace("check_update: false", "check_update: true").replace("\n", "\r\n"))
        self.assertEqual(toolcheck.check_game("starrail", self.cfg), [])

    def test_nothing_else_needed(self):
        self.assertEqual(toolcheck.check_m7("check_update: true\n"), [])
        self.assertEqual(toolcheck.check_m7("check_update: true\nauto_update: false\n"), [])   # unused
        self.assertEqual(toolcheck.check_m7(None), [])


if __name__ == "__main__":
    unittest.main()
