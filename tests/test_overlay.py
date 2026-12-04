import os
import tempfile
import unittest
from unittest import mock

from gachashift import overlay


class LogTailTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, "run.log")
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("from an earlier run\n")

    def tearDown(self):
        self.dir.cleanup()

    def write(self, text):
        with open(self.path, "a", encoding="utf-8", newline="") as f:
            f.write(text)

    def test_only_new_lines_and_only_the_last_few(self):
        tail = overlay.LogTail(self.path, lines=3)
        self.assertEqual(tail.read(), [])
        self.write("".join(f"[06:0{i}] line {i}\n" for i in range(5)))
        self.assertEqual(tail.read(), ["[06:02] line 2", "[06:03] line 3", "[06:04] line 4"])

    def test_half_written_line_waits(self):
        tail = overlay.LogTail(self.path)
        self.write("[06:00] tapping the pop-")
        self.assertEqual(tail.read(), [])
        self.write("up's ×\r\n\n")
        self.assertEqual(tail.read(), ["[06:00] tapping the pop-up's ×"])

    def test_new_file_starts_from_its_top(self):
        tail = overlay.LogTail(self.path)
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("new day\n")
        self.assertEqual(tail.read(), ["new day"])

    def test_missing_file(self):
        self.assertEqual(overlay.LogTail(os.path.join(self.dir.name, "none.log")).read(), [])


class LayoutTest(unittest.TestCase):
    def test_right_edge_halfway_down(self):
        self.assertEqual(overlay.place((0, 0, 1920, 1040), (400, 170), 12), (1508, 435))

    def test_short_lines(self):
        self.assertEqual(overlay.short("[13:55:33] tapping the pop-up's ×"), "13:55:33 tapping the pop-up's ×")
        self.assertEqual(overlay.short("BAAS dailies: x"), "BAAS dailies: x")
        self.assertEqual(len(overlay.short("[13:55:33] " + "a" * 300)), 160)

    def test_elapsed(self):
        self.assertEqual(overlay.elapsed_text(75), "1:15")
        self.assertEqual(overlay.elapsed_text(3725), "1:02:05")

    def test_capture_exclusion(self):
        user32 = mock.Mock()
        user32.SetWindowDisplayAffinity.return_value = 1
        with mock.patch("ctypes.windll", mock.Mock(user32=user32), create=True):
            self.assertTrue(overlay.exclude_from_capture(42))
        user32.SetWindowDisplayAffinity.assert_called_with(42, 0x11)
        with mock.patch("ctypes.windll", None, create=True):
            self.assertFalse(overlay.exclude_from_capture(42))


try:
    import PySide6  # noqa: F401  (the test machine only installs what the tests need)
    HAVE_QT = True
except ImportError:
    HAVE_QT = False


@unittest.skipUnless(HAVE_QT, "PySide6 isn't installed")
class WindowTest(unittest.TestCase):
    """The window itself, drawn off screen."""

    def setUp(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, "run.log")
        open(self.path, "w").close()

    def tearDown(self):
        self.dir.cleanup()

    def make(self, hidden_from_screenshots, hint=""):
        clock = [100.0]
        with mock.patch.object(overlay, "exclude_from_capture", lambda hwnd: hidden_from_screenshots):
            win = overlay.RunOverlay("Starting...", self.path, clock=lambda: clock[0], hint=hint)
        return win, clock

    def test_says_how_to_stop(self):
        from PySide6.QtWidgets import QLabel
        win, _ = self.make(True, hint="Hold Ctrl+Alt+Shift+S to stop")
        texts = [label.text() for label in win.window.findChildren(QLabel)]
        self.assertIn("Hold Ctrl+Alt+Shift+S to stop", texts)
        win.close()

    def test_shows_game_time_and_log(self):
        win, clock = self.make(True)
        self.assertIsNotNone(win.window)
        with open(self.path, "a", encoding="utf-8") as f:
            f.write("[13:55:33] the screen has been still for 60 s; tapping the pop-up's ×\n")
        clock[0] += 75
        win.status("Running Blue Archive (4/6)")
        self.assertEqual(win.title.text(), "Gachashift · Running Blue Archive (4/6) · 1:15")
        self.assertIn("tapping the pop-up", win.log.text())
        win.close()
        self.assertIsNone(win.window)

    def test_not_shown_where_screenshots_would_see_it(self):
        win, _ = self.make(False)
        self.assertIsNone(win.window)
        win.status("Running Blue Archive (4/6)")   # and nothing breaks
        win.refresh()


class TasksLineTest(unittest.TestCase):
    def test_one_line_for_the_running_game(self):
        row = lambda state, en, zh: {"state": state, "names": {"en": en, "zh": zh}, "detail": None}   # noqa: E731
        shown = {"game": "genshin", "rows": [row("done", "Mail", "邮件"), row("warn", "Resin", "树脂"),
                                             row("running", "Daily commissions", "每日委托"),
                                             row("waiting", "Expeditions", "探索派遣")]}
        self.assertEqual(overlay.tasks_line(shown, "zh"), "✓ 1/4 · ⚠ 1 · ● 每日委托")
        self.assertEqual(overlay.tasks_line(shown, "en"), "✓ 1/4 · ⚠ 1 · ● Daily commissions")
        ended = {"game": "genshin", "rows": [row("done", "Mail", "邮件"), row("done", "Resin", "树脂")]}
        self.assertEqual(overlay.tasks_line(ended, "en"), "✓ 2/2")
        for nothing in (None, {}, {"game": "x", "rows": []}):
            self.assertEqual(overlay.tasks_line(nothing, "en"), "")


if __name__ == "__main__":
    unittest.main()
