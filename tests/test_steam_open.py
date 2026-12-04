"""Steam is only asked to start a game that isn't open yet (4 Dec: the launcher was still open
from an earlier look, and Steam answered the morning's request with an error window)."""

import unittest

from gachashift import system


class OpenSteamGameTest(unittest.TestCase):
    def ask(self, open_now):
        asked, restarted = [], []
        done = system.open_steam_game("3513350", ("launcher_main.exe", None, "Game.exe"),
                                      running=lambda exe: exe in open_now,
                                      restart=lambda: restarted.append(True), open_url=asked.append)
        return done, asked, restarted

    def test_nothing_open(self):
        self.assertEqual(self.ask(set()), (True, ["steam://rungameid/3513350"], [True]))

    def test_launcher_or_game_already_open(self):
        # Steam isn't restarted either: that would take the open game down with it
        self.assertEqual(self.ask({"launcher_main.exe"}), (False, [], []))
        self.assertEqual(self.ask({"Game.exe"}), (False, [], []))


if __name__ == "__main__":
    unittest.main()
