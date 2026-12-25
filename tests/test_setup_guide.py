"""Home's setup guide at every step, in a window that opens straight onto it (4 Dec: the app
didn't open while the guide was at "where each tool is", which read a value set after the
first page was built)."""

import copy
import os
import unittest
from unittest import mock

from gachashift.config import DEFAULT_CONFIG

try:
    import PySide6  # noqa: F401
    HAVE_QT = True
except ImportError:
    HAVE_QT = False


@unittest.skipUnless(HAVE_QT, "PySide6 isn't installed")
class SetupGuideTest(unittest.TestCase):
    def open_at(self, cfg, schedule=None, missing=()):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication, QPushButton
        app = QApplication.instance() or QApplication([])
        from gachashift.ui import home, window as W
        needs = lambda gid, game_cfg: list(missing)   # noqa: E731
        with mock.patch.object(W, "load_config", lambda: copy.deepcopy(cfg)), \
                mock.patch.object(W, "scheduled_time", lambda: schedule), \
                mock.patch.object(W.MainWindow, "check_health", lambda self: None), \
                mock.patch.object(W.MainWindow, "restore_place", lambda self: None), \
                mock.patch.object(W, "gamma_marker", lambda: mock.Mock(exists=lambda: False)), \
                mock.patch.object(W, "missing_items", needs), mock.patch.object(home, "missing_items", needs), \
                mock.patch.object(home, "load_last_results", lambda: {}), \
                mock.patch("gachashift.remote.keep_running", lambda cfg: None):
            main = W.MainWindow()
            main.show()
            app.processEvents()
            try:
                steps = [s["done"] for s in main.setup_steps()]
                texts = {b.text() for b in main.findChildren(QPushButton)}
            finally:
                main.close()
        return steps, texts

    def config(self, **setup):
        cfg = copy.deepcopy(DEFAULT_CONFIG)
        cfg["language"] = "en"
        cfg["options"]["check_updates"] = False
        cfg["options"]["known_issues"] = False
        cfg["setup"] = dict({"test_run_done": False, "skip_telegram": False}, **setup)
        return cfg

    def test_every_step_opens(self):
        cfg = self.config()
        steps, texts = self.open_at(cfg)                       # nothing chosen yet
        self.assertEqual(steps, [False] * 5)
        self.assertIn("Next", texts)

        cfg["games"]["arknights"]["enabled"] = True
        steps, texts = self.open_at(cfg, missing=["maa_path"])  # one game on, not confirmed
        self.assertFalse(steps[0])

        cfg["setup"]["games_picked"] = True
        steps, texts = self.open_at(cfg, missing=["maa_path"])  # its tool still to find
        self.assertEqual(steps[:2], [True, False])
        self.assertIn("Find tools", texts)
        self.assertIn("Open its page", texts)

        steps, texts = self.open_at(cfg)                        # found: the test run is next
        self.assertEqual(steps[:3], [True, True, False])
        self.assertIn("Go to the Run page", texts)

        cfg["setup"]["test_run_done"] = True
        steps, texts = self.open_at(cfg)
        self.assertEqual(steps[:4], [True, True, True, False])
        self.assertTrue({"Telegram", "Discord", "Skip"} <= texts)

        cfg["setup"]["skip_telegram"] = True
        steps, texts = self.open_at(cfg)
        self.assertEqual(steps, [True, True, True, True, False])
        self.assertIn("Choose the time", texts)

        steps, texts = self.open_at(cfg, schedule="04:00")      # all done: no guide
        self.assertEqual(steps, [True] * 5)
        self.assertNotIn("Choose the time", texts)


if __name__ == "__main__":
    unittest.main()
