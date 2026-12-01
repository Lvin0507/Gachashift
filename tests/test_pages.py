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


if __name__ == "__main__":
    unittest.main()
