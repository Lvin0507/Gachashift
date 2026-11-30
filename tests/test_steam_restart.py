import unittest
from unittest import mock

from gachashift import system


class SteamRestartTest(unittest.TestCase):
    def setUp(self):
        system._OUR_STEAM.clear()
        self.opened, self.killed = [], []

    def tearDown(self):
        system._OUR_STEAM.clear()

    def restart(self, pids, elevated):
        with mock.patch.multiple(system, pids_of=lambda name: set(pids),
                                 process_elevated=lambda pid: elevated.get(pid),
                                 process_running=lambda name: False,
                                 kill=lambda names: self.killed.append(names),
                                 pause=lambda s: None), \
                mock.patch.object(system.os, "startfile", lambda url: self.opened.append(url), create=True):
            system.restart_steam_if_running()

    def test_steam_with_admin_rights_is_left_alone(self):
        # 30 Nov: Steam restarted for the update check, then again to start the game
        self.restart({100}, {100: True})
        self.assertEqual(self.opened, [])
        self.assertIn(100, system._OUR_STEAM)   # and not asked about again this run

    def test_steam_without_admin_rights_is_restarted(self):
        self.restart({100}, {100: False})
        self.assertEqual(self.opened, ["steam://exit"])

    def test_unknown_rights_restart_to_be_safe(self):
        self.restart({100, 101}, {100: True, 101: None})
        self.assertEqual(self.opened, ["steam://exit"])

    def test_no_steam_nothing_to_do(self):
        self.restart(set(), {})
        self.assertEqual(self.opened, [])

    def test_elevation_check_never_raises(self):
        with mock.patch("ctypes.windll", None, create=True):
            self.assertIsNone(system.process_elevated(100))


if __name__ == "__main__":
    unittest.main()
