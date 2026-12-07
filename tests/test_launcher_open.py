"""A launcher the player already had open when the run began is left alone (2 Dec: HoYoPlay
was downloading Star Rail, and the morning run would have closed it after ZZZ, or clicked
its download button as if it were ZZZ's update)."""

import copy
import unittest
from unittest import mock

from gachashift import report as R
from gachashift import runner, system, updater
from gachashift.config import DEFAULT_CONFIG
from gachashift.games.zzz import ZenlessZoneZero


class Proc:
    def __init__(self, pid, name):
        self.pid, self.info = pid, {"name": name}
        self.killed = False

    def kill(self):
        self.killed = True


class Processes(unittest.TestCase):
    """psutil's process list, faked."""

    def setUp(self):
        self.procs = [Proc(10, "HYP.exe"), Proc(11, "explorer.exe")]
        patcher = mock.patch.object(system.psutil, "process_iter", lambda attrs=None: list(self.procs))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(system.forget_already_open)


class AlreadyOpenTest(Processes):
    def test_left_alone_until_the_run_ends(self):
        self.assertEqual(system.note_already_open(["HYP.exe", "BlueArchive Launcher.exe"]), ["HYP.exe"])
        self.assertTrue(system.opened_before("hyp.exe"))
        self.assertFalse(system.running_since_start("HYP.exe"))
        self.procs.append(Proc(20, "HYP.exe"))          # a second one, opened by the run
        self.assertTrue(system.running_since_start("HYP.exe"))
        system.kill(["HYP.exe"])
        self.assertEqual([p.killed for p in self.procs], [False, False, True])
        system.forget_already_open()
        self.assertFalse(system.opened_before("HYP.exe"))
        self.assertNotIn(10, system._PROTECTED)

    def test_zzz_on_steam(self):
        cfg = dict(DEFAULT_CONFIG["games"]["zzz"], client="steam", od_dir="od")
        game = ZenlessZoneZero(cfg)
        self.assertFalse(game.launcher_was_open())
        self.assertFalse(game.clicks_carefully())
        system.note_already_open(["HYP.exe"])
        self.assertTrue(game.launcher_was_open())
        self.assertTrue(game.clicks_carefully())       # no click on another game's page
        self.assertFalse(game.launcher_running())      # so not "left open: an update?"
        # HoYoPlay didn't show ZZZ's start button: the report says why, not "check Steam"
        with mock.patch.object(game, "_open_through_steam", lambda: False):
            rep = game.run()
        self.assertEqual(rep.notes, [("note.not_started", {"hint": "hint.launcher_busy"})])
        self.assertIn("already open", R.render_game(rep, "en"))

    def test_steam_zzz_has_no_launcher_updates(self):
        # 1, 4, 6 and 7 Dec: HoYoPlay's button, not looking like the learned start button,
        # was taken for an update with none anywhere (Steam updates the game)
        cfg = dict(DEFAULT_CONFIG["games"]["zzz"], client="steam", od_dir="od",
                   launcher_exe="HYP.exe", steam_appid="4162040")
        game = ZenlessZoneZero(cfg)
        logs = []
        updates = updater.Updates(log=logs.append)
        game.updater = updates
        self.assertFalse(game.launcher_updates())
        self.assertFalse(game.clicks_carefully())      # the start button is simply clicked
        self.assertIsNone(updates.start_in_run(game))
        with mock.patch.object(updater, "steam_manifest", lambda *a: None), \
                mock.patch.object(game, "open_launcher",
                                  lambda: mock.Mock(side_effect=AssertionError("opened"))):
            updates.before_run([game])
        self.assertEqual(updates.pending, {})
        self.assertIn("not its launcher", logs[-1])
        game.launcher_left = True
        with mock.patch.object(updates, "start_in_run", side_effect=AssertionError("looked")), \
                mock.patch("gachashift.games.base.process_running", lambda n: n == "HYP.exe"):
            game.check_launcher()
        self.assertIsNone(game.update)
        system.note_already_open(["HYP.exe"])
        self.assertTrue(game.clicks_carefully())       # the player's may be on another game

    def test_official_zzz_has_no_launcher(self):
        system.note_already_open(["HYP.exe"])
        self.assertFalse(ZenlessZoneZero(dict(DEFAULT_CONFIG["games"]["zzz"])).launcher_was_open())


class WindowTest(Processes):
    def test_the_launcher_the_run_opened_comes_first(self):
        # 2 Dec: Steam's ZZZ opened its own HoYoPlay next to the one downloading Star Rail
        system.note_already_open(["HYP.exe"])
        windows = {10: [(100, 900)], 20: [(200, 500)]}
        with mock.patch.object(system, "windows_of",
                               lambda pids: sorted((w for pid in pids for w in windows.get(pid, [])),
                                                   key=lambda w: -w[1])):
            with mock.patch.object(system, "pids_of", lambda name: [10]):
                self.assertEqual(system.main_window_of("HYP.exe"), 100)   # only the player's
            with mock.patch.object(system, "pids_of", lambda name: [10, 20]):
                self.assertEqual(system.main_window_of("HYP.exe"), 200)   # the run's, though smaller
            windows[20] = []
            with mock.patch.object(system, "pids_of", lambda name: [10, 20]):
                self.assertIsNone(system.main_window_of("HYP.exe"))      # wait for its window


class UpdateCheckTest(Processes):
    def test_not_checked_for_an_update(self):
        cfg = dict(DEFAULT_CONFIG["games"]["zzz"], client="steam")
        game = ZenlessZoneZero(cfg)
        opened, logged = [], []
        system.note_already_open(["HYP.exe"])
        # a launcher that updates its game (ZZZ on Steam has none: Steam updates it)
        with mock.patch.object(ZenlessZoneZero, "steam_app", lambda self: None), \
                mock.patch.object(ZenlessZoneZero, "launcher_updates", lambda self: True), \
                mock.patch.object(ZenlessZoneZero, "open_launcher", lambda self: lambda: opened.append(1)), \
                mock.patch.object(updater, "start_button", lambda key: ((0.5, 0.5), "look")):
            updater.Updates(log=logged.append).before_run([game])
        self.assertEqual(opened, [])
        self.assertIn("already open", logged[-1])


class RunGamesTest(Processes):
    def test_noted_for_the_run_and_forgotten_after(self):
        cfg = copy.deepcopy(DEFAULT_CONFIG)
        cfg["games"]["zzz"].update(enabled=True, client="steam")
        seen, logged = [], []

        def inner(*args, **kwargs):
            seen.append(system.opened_before("HYP.exe"))
            return [], False
        with mock.patch.object(runner, "_run_games", inner):
            runner.run_games(cfg, None, "en", {}, logged.append)
        self.assertEqual(seen, [True])
        self.assertFalse(system.opened_before("HYP.exe"))
        self.assertIn("HYP.exe", logged[0])

    def test_launchers_of_enabled_games_only(self):
        cfg = copy.deepcopy(DEFAULT_CONFIG)
        self.assertEqual(runner.launcher_names(cfg), set())
        cfg["games"]["zzz"].update(enabled=True, client="steam")
        self.assertEqual(runner.launcher_names(cfg), {"HYP.exe"})


if __name__ == "__main__":
    unittest.main()
