"""The Run page's list of the running game's tasks (live.task_states, live.LiveTasks): what a
half-written log may and may not be taken to mean, and real logs read a piece at a time."""

import glob
import io
import os
import unittest
from contextlib import redirect_stdout

from gachashift import report as R
from gachashift.games import bluearchive, genshin, starrail, wuthering, zzz
from gachashift.live import LiveTasks, task_states

LOGS = os.path.join(os.path.dirname(__file__), "logs")


def report(game, *tasks):
    rep = R.GameReport(game)
    for key, status, *detail in tasks:
        rep.add(key, status, *detail)
    return rep


def states(rep):
    return [row["state"] for row in task_states(rep)]


class StatesTest(unittest.TestCase):
    def test_not_done_is_only_wrong_once_the_tool_has_moved_on(self):
        # a log read halfway can't tell "failed" from "not reached": both are just not done
        rep = report("arknights", ("a", R.OK), ("b", R.FAIL), ("c", R.FAIL), ("d", R.SKIPPED))
        self.assertEqual(states(rep), ["done", "running", "waiting", "waiting"])
        rep = report("arknights", ("a", R.OK), ("b", R.FAIL), ("c", R.ALREADY), ("d", R.WARN), ("e", R.FAIL))
        self.assertEqual(states(rep), ["done", "warn", "done", "running", "waiting"])
        self.assertEqual(states(report("arknights", ("a", R.FAIL), ("b", R.FAIL))), ["running", "waiting"])
        self.assertEqual(states(report("arknights", ("a", R.OK), ("b", R.NOTHING))), ["done", "done"])
        self.assertEqual(states(report("arknights")), [])

    def test_rows_carry_both_languages_and_details_only_when_settled(self):
        rep = report("wuthering", ("daily", R.OK, "points 110"), ("mail", R.FAIL, "something"))
        rows = task_states(rep)
        self.assertEqual(rows[0]["names"]["en"], rep.label("daily", "en"))
        self.assertEqual(rows[0]["names"]["zh"], rep.label("daily", "zh"))
        self.assertIn("110", rows[0]["detail"]["zh"])
        self.assertIsNone(rows[1]["detail"])   # a reason for failing isn't shown while it may still pass

    def test_a_game_that_knows_better_says_so_itself(self):
        # BAAS's own record: not due counts as done wherever it sits, the first due one left is running
        dailies = [("a", R.ALREADY), ("b", R.OK), ("c", R.FAIL), ("d", R.ALREADY), ("e", R.SKIPPED), ("f", R.FAIL)]
        rep = bluearchive.live_report(R.GameReport("bluearchive"), dailies, passed=["f"])
        self.assertEqual(states(rep), ["done", "done", "running", "done", "waiting", "warn"])
        # March7th Assistant's record names the running step
        record = {"plan": ["daily", "power", "reward"], "status": "running", "exit_code": None, "steps": [
            {"id": "daily", "status": "success"}, {"id": "power", "status": "running"}]}
        rep = starrail.live_report(record, R.GameReport("starrail"))
        self.assertEqual(dict(zip([t.key for t in rep.tasks], states(rep))),
                         {"daily": "done", "power": "running", "reward": "waiting"})
        self.assertEqual(states(starrail.live_report(None, R.GameReport("starrail"))), [])


class Game:
    id = "arknights"

    def __init__(self):
        self.asked, self.answer = 0, None

    def progress(self):
        self.asked += 1
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


class WatcherTest(unittest.TestCase):
    def setUp(self):
        self.now, self.saved = 1000.0, []
        self.tasks = LiveTasks(self.saved.append, every=10, clock=lambda: self.now)
        self.game = Game()

    def test_asks_every_few_seconds_and_saves_only_changes(self):
        self.tasks.pump()                       # no game yet
        self.tasks.watch(self.game)
        for _ in range(50):                     # many pumps within the first seconds
            self.tasks.pump()
        self.assertEqual(self.game.asked, 0)
        self.now += 10
        self.tasks.pump()                       # nothing logged yet: nothing saved
        self.assertEqual((self.game.asked, self.saved), (1, []))
        self.game.answer = report("arknights", ("a", R.OK), ("b", R.FAIL))
        self.now += 10
        self.tasks.pump()
        self.now += 10
        self.tasks.pump()                       # the same again
        self.assertEqual(self.game.asked, 3)
        self.assertEqual(len(self.saved), 1)
        self.assertEqual([r["state"] for r in self.saved[0]["rows"]], ["done", "running"])
        self.assertEqual(self.saved[0]["game"], "arknights")

    def test_the_end_shows_how_it_really_went(self):
        self.tasks.watch(self.game)
        final = report("arknights", ("a", R.OK), ("b", R.FAIL), ("c", R.SKIPPED))
        self.tasks.ended(final)
        self.assertEqual([r["state"] for r in self.saved[-1]["rows"]], ["done", "warn", "warn"])
        self.assertFalse(hasattr(final, "live_states"))   # the real report is left as it was
        self.now += 100
        self.tasks.pump()
        self.assertEqual(self.game.asked, 0)    # nobody is asked after the end
        self.tasks.ended(R.GameReport("system"))
        self.tasks.ended(None)
        self.assertEqual(len(self.saved), 1)

    def test_nothing_here_can_stop_a_run(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.tasks.watch(self.game)
            self.game.answer = ValueError("half a line")
            self.now += 10
            self.tasks.pump()
            self.now += 10
            self.tasks.pump()                   # and it isn't asked again
            broken = LiveTasks(lambda shown: 1 / 0, every=0, clock=lambda: self.now)
            other = Game()
            other.answer = report("arknights", ("a", R.OK))
            broken.watch(other)
            broken.pump()
            broken.ended(other.answer)
        self.assertEqual(self.game.asked, 1)
        self.assertIn("ValueError", out.getvalue())


def pieces(text, steps=40):
    """The log as it grew: its first lines, then more, up to all of it."""
    lines = text.splitlines(keepends=True)
    step = max(1, len(lines) // steps)
    return ["".join(lines[:n]) for n in range(step, len(lines), step)] + [text]


def read(name):
    with open(os.path.join(LOGS, name), encoding="utf-8") as f:
        return f.read()


class RealLogsTest(unittest.TestCase):
    """Each parser on real logs cut off at forty places: it must cope with any of them, show
    one running task at most, never un-finish a task, and print nothing (it is asked every
    ten seconds)."""

    def follow(self, name, parse):
        done_before, out = set(), io.StringIO()
        for text in pieces(read(name)):
            with redirect_stdout(out):
                rep = parse(text)
            rows = task_states(rep)
            now = [row["state"] for row in rows]
            self.assertLessEqual(now.count("running"), 1, name)
            done = {task.key for task, state in zip(rep.tasks, now) if state == "done"}
            self.assertLessEqual(done_before, done, f"{name}: a finished task was taken back")
            done_before = done
        self.assertEqual(out.getvalue(), "", name)
        return rep, now

    def test_okww(self):
        rep, now = self.follow("okww_daily_2026-12-04.log",
                               lambda text: wuthering.parse_log(text, R.GameReport("wuthering"), "DailyTask"))
        self.assertIn("done", now)
        self.follow("okww_2026-11-13.log", lambda text: wuthering.parse_log(text, R.GameReport("wuthering")))

    def test_onedragon(self):
        for path in glob.glob(os.path.join(LOGS, "onedragon_*.log")):
            rep, now = self.follow(os.path.basename(path), lambda text: zzz.parse_od_log(text, R.GameReport("zzz"), 0))
            self.assertIn("done", now)

    def test_bettergi(self):
        for path in glob.glob(os.path.join(LOGS, "bettergi_*.log")):
            self.follow(os.path.basename(path),
                        lambda text: genshin.parse_bgi_log(text, R.GameReport("genshin"), 0, "running"))


if __name__ == "__main__":
    unittest.main()
