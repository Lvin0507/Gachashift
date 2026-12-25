"""Each game's last runs, kept for its page (6 Dec: Home said "something to look at" for Star
Rail and nowhere said what)."""

import copy
import datetime
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gachashift import report as R
from gachashift import runner
from gachashift.config import DEFAULT_CONFIG

try:
    import PySide6  # noqa: F401
    HAVE_QT = True
except ImportError:
    HAVE_QT = False


def star_rail(fail=(), notes=()):
    rep = R.GameReport("starrail", seconds=480)
    for step in ("redemption", "echo", "power", "daily"):
        rep.add(step, R.FAIL if step in fail else R.OK, "500/500" if step == "daily" else "")
    for key, params in notes:
        rep.note(key, **params)
    rep.note("note.finished", minutes=8)
    return rep


class SavedRunsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        patcher = mock.patch.object(runner, "app_dir", lambda: Path(self.tmp.name))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.tmp.cleanup)

    def test_a_run_keeps_every_task_in_both_languages(self):
        runner.save_game_runs([R.GameReport("system"), star_rail(
            fail=["echo"], notes=[("note.m7_new_version", {"old": "v2.7", "new": "v2.8"})])],
            now="2026-12-06T06:18")
        entry = runner.load_game_runs()["starrail"][0]
        self.assertEqual(entry["time"], "2026-12-06T06:18")
        self.assertEqual(entry["outcome"], "warn")
        self.assertEqual(entry["minutes"], 8)
        echo = entry["tasks"][1]
        self.assertEqual((echo["status"], echo["name"]["zh"], echo["name"]["en"]), ("fail", "历战余响", "Echo of War"))
        self.assertEqual(entry["tasks"][3]["detail"], {"zh": "500/500", "en": "500/500"})
        self.assertIn(["note.m7_new_version", {"old": "v2.7", "new": "v2.8"}], entry["notes"])
        # "Echo of War failed" is the task's own line already: no second sentence for it
        self.assertEqual(entry["todo"], {"zh": [], "en": []})
        self.assertNotIn("system", runner.load_game_runs())

    def test_a_known_fix_is_kept_as_what_to_do(self):
        rep = R.GameReport("genshin", seconds=600)
        rep.add("commissions", R.OK, "4/4")
        rep.add("daily_reward", R.FAIL)
        runner.save_game_runs([rep], now="2026-12-06T06:18")
        todo = runner.load_game_runs()["genshin"][0]["todo"]["zh"]
        self.assertEqual(len(todo), 1)
        self.assertIn("凯瑟琳", todo[0])

    def test_only_the_last_two_weeks_are_kept(self):
        for day in range(1, 21):
            runner.save_game_runs([star_rail()], now=f"2026-11-{day:02d}T06:00")
        runs = runner.load_game_runs()["starrail"]
        self.assertEqual(len(runs), runner.GAME_RUNS_KEPT)
        self.assertEqual(runs[-1]["time"], "2026-11-20T06:00")

    def test_a_broken_file_is_no_runs(self):
        runner.game_runs_file().write_text("{nope", encoding="utf-8")
        self.assertEqual(runner.load_game_runs(), {})
        runner.save_game_runs([star_rail()], now="2026-12-06T06:18")
        self.assertEqual(len(runner.load_game_runs()["starrail"]), 1)


@unittest.skipUnless(HAVE_QT, "PySide6 isn't installed")
class GamePageCardTest(unittest.TestCase):
    def test_the_page_says_what_to_look_at_and_each_day_shows_its_run(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication, QLabel, QPushButton
        app = QApplication.instance() or QApplication([])
        from gachashift.ui import lastrun
        from gachashift.ui import window as W

        today = datetime.datetime.now().replace(hour=6, minute=18, second=0, microsecond=0)
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(runner, "app_dir", lambda: Path(tmp)):
            runs = [runner.game_run_entry(star_rail(), (today - datetime.timedelta(days=2)).isoformat()),
                    runner.game_run_entry(star_rail(fail=["echo"], notes=[
                        ("note.m7_new_version", {"old": "v2.7", "new": "v2.8"})]),
                        (today - datetime.timedelta(days=1)).isoformat())]
            runner.game_runs_file().write_text(json.dumps({"starrail": runs}), encoding="utf-8")
            cfg = copy.deepcopy(DEFAULT_CONFIG)
            cfg["options"]["check_updates"] = False
            cfg["options"]["known_issues"] = False
            cfg["language"] = "zh"
            with mock.patch.object(W, "load_config", lambda: copy.deepcopy(cfg)), \
                    mock.patch.object(W, "scheduled_time", lambda: "05:00"), \
                    mock.patch.object(W.MainWindow, "check_health", lambda self: None), \
                    mock.patch.object(W, "gamma_marker", lambda: mock.Mock(exists=lambda: False)), \
                    mock.patch("gachashift.remote.keep_running", lambda cfg: None):
                main = W.MainWindow()
                try:
                    self.assertIsNone(lastrun.card(main, "arknights"))   # never ran: no card
                    card = lastrun.card(main, "starrail")
                    texts = lambda: [w.text() for w in card.findChildren(QLabel)]   # noqa: E731
                    self.assertIn("最近一次", texts())
                    self.assertTrue(any("1 项失败" in t for t in texts()))
                    self.assertIn("历战余响：❌失败", texts())
                    self.assertTrue(any("v2.8" in t for t in texts()))
                    self.assertTrue(any("其他 3 项都完成" in b.text() for b in card.findChildren(QPushButton)))
                    dots = [d for d in card.findChildren(lastrun.DayDot) if not d.empty]
                    self.assertEqual(len(card.findChildren(lastrun.DayDot)), 7)
                    self.assertEqual(len(dots), 2)
                    dots[0].picked.emit()   # the day before: all fine
                    app.processEvents()
                    self.assertIn("那一次", texts())
                    self.assertTrue(any("都完成了" in t for t in texts()))
                    self.assertFalse(any("v2.8" in t for t in texts()))

                    shown = {}
                    main.show_page = lambda name, **kw: shown.setdefault("page", name)
                    lastrun.open_log(main, runs[0])
                    self.assertEqual((shown["page"], main.history_date),
                                     ("history", f"{today - datetime.timedelta(days=2):%Y-%m-%d}"))
                finally:
                    main.close()


if __name__ == "__main__":
    unittest.main()
