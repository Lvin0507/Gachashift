"""The run's progress for the App's Run page (live.RunBoard), kept next to the phone's."""

import datetime
import unittest

from gachashift import live
from gachashift import report as R


class RunBoardTest(unittest.TestCase):
    def test_states_in_order(self):
        saved = []
        clock = iter([datetime.datetime(2026, 12, 4, 4, 11), datetime.datetime(2026, 12, 4, 4, 52)])
        board = live.RunBoard(saved.append, now=lambda: next(clock))
        board.plan(["endfield", "wuthering", "starrail"])
        self.assertEqual([g["state"] for g in saved[-1]], ["waiting"] * 3)
        board.running("endfield")
        rep = R.GameReport("endfield")
        rep.add("DailyRewardStart", R.OK)
        rep.add("SeizeDeliveryJobsCheckOngoingJob", R.FAIL)
        rep.seconds = 41 * 60
        board.done(rep)
        board.running("wuthering")
        board.updating("wuthering")
        board.finish("stopped")
        games = {g["game"]: g for g in saved[-1]}
        self.assertEqual(games["endfield"], {"game": "endfield", "state": "done", "at": "04:11",
                                             "outcome": "warn", "minutes": 41})
        self.assertEqual(games["wuthering"]["state"], "not_run")
        self.assertEqual(games["wuthering"]["at"], "04:52")
        self.assertEqual(games["starrail"]["state"], "not_run")
        board.done(R.GameReport("system"))   # the system's notes aren't a game

    def test_both_and_failures(self):
        calls = []

        class Phone:
            def running(self, gid, again=False):
                calls.append(("phone", gid))

        def broken(games):
            raise OSError("disk full")
        board = live.RunBoard(broken)
        live.Both(Phone(), None, board).running("zzz")   # no phone listener: None is left out   # a broken board never stops the run
        self.assertEqual(calls, [("phone", "zzz")])
        self.assertEqual(board.games["zzz"]["state"], "running")


if __name__ == "__main__":
    unittest.main()
