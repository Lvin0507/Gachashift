"""Arknights: the game is opened before MAA and waited for while it updates, and its window
is made 16:9 for MAA (3 Dec: an update at the title screen outlasted MAA's 60 s wait, and the
window came up 1270x688)."""

import json
import os
import tempfile
import unittest
from unittest import mock

from gachashift import report as R
from gachashift.games import arknights

MB = 1_000_000


class Game:
    """The game as Gachashift sees it: when its window shows, what it writes, its size."""

    def __init__(self, window_at=10, writes=(), size=(1270, 688), running=False, resizable=True):
        self.clock = [0.0]
        self.window_at, self.writes, self.size = window_at, list(writes), size
        self.running, self.resizable, self.opened, self.moved = running, resizable, [], []
        self.total = 0

    def now(self):
        return self.clock[0]

    def wait(self, seconds):
        self.clock[0] += seconds

    def written(self, pids):
        # writes: (until second, MB per 5 s)
        rate = next((mb for until, mb in self.writes if self.clock[0] <= until), 0)
        self.total += rate * MB
        return self.total

    def patches(self):
        def set_size(hwnd, w, h):
            if self.resizable:
                self.size = (w, h)
            return self.size
        return [mock.patch.object(arknights, "process_running", lambda exe: self.running or bool(self.opened)),
                mock.patch.object(arknights.subprocess, "Popen", lambda *a, **k: self.opened.append(a[0])),
                mock.patch.object(arknights.system, "main_window_of",
                                  lambda exe: 77 if self.clock[0] >= self.window_at else None),
                mock.patch.object(arknights.system, "pids_of", lambda exe: {1}),
                mock.patch.object(arknights.system, "written_by", self.written),
                mock.patch.object(arknights.system, "client_size", lambda hwnd: self.size),
                mock.patch.object(arknights.system, "set_client_size", set_size),
                mock.patch.object(arknights.system, "keep_uncovered", lambda hwnd: self.moved.append(hwnd) or False)]

    def ready(self):
        patches = self.patches()
        for p in patches:
            p.start()
        try:
            return arknights.ready_client("D:/AK/Arknights.exe", "Arknights.exe", clock=self.now,
                                          wait=self.wait, log=lambda m: None)
        finally:
            for p in patches:
                p.stop()


class ReadyTest(unittest.TestCase):
    def test_update_is_waited_for(self):
        game = Game(writes=[(400, 20)])   # 20 MB every 5 s for the first 400 s
        info = game.ready()
        self.assertEqual(len(game.opened), 1)
        self.assertGreaterEqual(info["waited"], 400 + arknights.QUIET_SECONDS)
        self.assertLess(info["waited"], 400 + 60)
        self.assertGreater(info["written"], 1000 * MB)
        rep = R.GameReport("arknights")
        arknights.note_client(rep, info)
        self.assertEqual([k for k, _ in rep.notes], ["note.client_update_waited", "note.window_resized"])
        self.assertIn("1270x688", R.render_game(rep, "en"))
        self.assertEqual(R.outcome(rep), "fail")   # no tasks here; the notes alone aren't problems
        self.assertTrue(all(k in R.INFO_NOTES for k, _ in rep.notes))

    def test_no_update_costs_little(self):
        game = Game(writes=[], size=(1920, 1080))
        info = game.ready()
        self.assertLess(info["waited"], arknights.MIN_WAIT + arknights.QUIET_SECONDS + 15)
        self.assertIsNone(info["resized"])
        rep = R.GameReport("arknights")
        arknights.note_client(rep, info)
        self.assertEqual(rep.notes, [])

    def test_window_sizes(self):
        self.assertTrue(arknights.needs_resize((1270, 688)))
        self.assertTrue(arknights.needs_resize((960, 540)))     # 16:9 but too small
        self.assertTrue(arknights.needs_resize((1280, 800)))
        self.assertFalse(arknights.needs_resize((1280, 720)))
        self.assertFalse(arknights.needs_resize((2560, 1440)))

    def test_already_open_is_used(self):
        game = Game(running=True, window_at=0, size=(1280, 720))
        info = game.ready()
        self.assertEqual(game.opened, [])
        self.assertFalse(info["started"])

    def test_no_window_leaves_it_to_maa(self):
        game = Game(window_at=10 ** 9)
        self.assertIsNone(game.ready())

    def test_endless_update_has_a_limit(self):
        game = Game(writes=[(10 ** 9, 20)])
        info = game.ready()
        self.assertLessEqual(info["waited"], arknights.MAX_UPDATE_WAIT + 5)

    def test_cannot_be_opened(self):
        game = Game()
        with mock.patch.object(arknights.subprocess, "Popen", side_effect=OSError("denied")), \
                mock.patch.object(arknights, "process_running", lambda exe: False):
            self.assertIsNone(arknights.ready_client("D:/AK/Arknights.exe", "Arknights.exe",
                                                     clock=game.now, wait=game.wait, log=lambda m: None))


class PlaceTest(unittest.TestCase):
    """Where the window goes (outer size 1296x759 for a 1280x720 inside)."""

    def test_left_of_the_progress_window(self):
        from gachashift import system
        # 1920x1080 with a 48 px taskbar at the bottom
        x, y = system.placed((1296, 759), (0, 0, 1920, 1032))
        self.assertEqual((x, y), (72, 136))
        self.assertLessEqual(x + 1296, 1920 - system.OVERLAY_ROOM)
        self.assertLessEqual(y + 759, 1032)                       # clear of the taskbar

    def test_small_screen_centres_it(self):
        from gachashift import system
        self.assertEqual(system.placed((1296, 759), (0, 0, 1536, 824)), (120, 32))
        # bigger than the screen: the top left corner stays on it
        self.assertEqual(system.placed((1296, 759), (0, 0, 1280, 680)), (0, 0))

    def test_second_screen(self):
        from gachashift import system
        self.assertEqual(system.placed((1296, 759), (1920, 0, 4480, 1400)), (1920 + 392, 320))


class PathTest(unittest.TestCase):
    def test_from_the_games_page_or_maa(self):
        with tempfile.TemporaryDirectory() as root:
            exe = os.path.join(root, "Arknights.exe")
            open(exe, "w").close()
            self.assertEqual(arknights.client_path({"game_path": exe}), exe)
            maa = os.path.join(root, "MAA", "MAA.exe")
            os.makedirs(os.path.join(root, "MAA", "config"))
            with open(os.path.join(root, "MAA", "config", "gui.new.json"), "w", encoding="utf-8") as f:
                json.dump({"Current": "Default", "Configurations": {"Default": {
                    "Gui": {"StartUpSettings": {"PcClientPath": exe}}}}}, f)
            self.assertEqual(arknights.client_path({"maa_path": maa}), exe)
            self.assertEqual(arknights.client_path({"maa_path": maa, "game_path": exe + ".gone"}), "")
            self.assertEqual(arknights.client_path({}), "")


if __name__ == "__main__":
    unittest.main()
