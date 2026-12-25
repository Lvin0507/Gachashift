"""The app's pages, built off screen: none of them may flash up a window of its own (1 Dec:
opening General briefly showed a see-through window, a settings block shown before it was
put in its card)."""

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
class PagesTest(unittest.TestCase):
    def test_no_page_opens_a_window(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtCore import QEvent, QObject
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        from gachashift.games.custom import add_custom
        from gachashift.ui import window as W

        cfg = copy.deepcopy(DEFAULT_CONFIG)
        cfg["options"]["check_updates"] = False   # no network in tests
        cfg["options"]["known_issues"] = False
        add_custom(cfg)
        # the release build runs this on Windows: nothing here may look at the real PC
        with mock.patch.object(W, "load_config", lambda: copy.deepcopy(cfg)), \
                mock.patch.object(W, "scheduled_time", lambda: "05:00"), \
                mock.patch.object(W.MainWindow, "check_health", lambda self: None), \
                mock.patch.object(W, "gamma_marker", lambda: mock.Mock(exists=lambda: False)), \
                mock.patch("gachashift.remote.keep_running", lambda cfg: None):
            main = W.MainWindow()
            main.show()
            app.processEvents()
            shown = []

            class Spy(QObject):
                def eventFilter(self, obj, event):
                    if (event.type() == QEvent.Show and obj.isWidgetType() and obj.isWindow()
                            and obj is not main):
                        shown.append((page, type(obj).__name__))
                    return False
            spy = Spy()
            app.installEventFilter(spy)
            try:
                for page in ("home", "games", "run", "schedule", "history", "general", "appearance"):
                    main.show_page(page)
                    app.processEvents()
                main.open_game("custom1")
                app.processEvents()
            finally:
                app.removeEventFilter(spy)
                main.close()
        self.assertEqual(shown, [])


    def test_the_window_opens_at_every_setup_step(self):
        # 4 Dec: with a game on but its tool not set (step 2), the app closed as it opened:
        # the guide read a value the window only set after building its first page
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        from gachashift.ui import window as W

        def opens(change, schedule):
            cfg = copy.deepcopy(DEFAULT_CONFIG)
            cfg["options"]["check_updates"] = False
            cfg["options"]["known_issues"] = False
            change(cfg)
            with mock.patch.object(W, "load_config", lambda: copy.deepcopy(cfg)), \
                    mock.patch.object(W, "scheduled_time", lambda: schedule), \
                    mock.patch.object(W.MainWindow, "check_health", lambda self: None), \
                    mock.patch.object(W, "gamma_marker", lambda: mock.Mock(exists=lambda: False)), \
                    mock.patch.object(W.MainWindow, "restore_place", lambda self: None), \
                    mock.patch("gachashift.remote.keep_running", lambda cfg: None):
                main = W.MainWindow()
                main.show()
                app.processEvents()
                steps = [s["done"] for s in main.setup_steps()]
                main.close()
                return steps

        def game_on(cfg):
            cfg["games"]["arknights"]["enabled"] = True

        def picked(cfg):
            game_on(cfg)
            cfg["setup"] = {"games_picked": True}

        def ran(cfg, skip=False):
            game_on(cfg)
            cfg["setup"] = {"test_run_done": True, "skip_telegram": skip}

        self.assertEqual(opens(lambda cfg: None, None), [False] * 5)                  # step 1
        self.assertEqual(opens(game_on, None)[:2], [False, False])                    # still step 1: not confirmed
        self.assertEqual(opens(picked, None)[:2], [True, False])                      # step 2, a tool missing
        with mock.patch.object(W, "missing_items", lambda gid, cfg: []):
            self.assertEqual(opens(picked, None)[:3], [True, True, False])            # step 3
            self.assertEqual(opens(ran, None), [True, True, True, False, False])      # step 4
            self.assertEqual(opens(lambda cfg: ran(cfg, True), None)[3:], [True, False])   # step 5
            self.assertEqual(opens(lambda cfg: ran(cfg, True), "04:00"), [True] * 5)  # all done


if __name__ == "__main__":
    unittest.main()
