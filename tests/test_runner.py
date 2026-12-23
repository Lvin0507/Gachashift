"""Which games are tried a second time, and how the second attempt shows in the report."""

import copy
import unittest
from unittest import mock

from gachashift import report as R
from gachashift import runner
from gachashift.config import DEFAULT_CONFIG
from gachashift.games.base import Game


def report(*statuses, notes=()):
    rep = R.GameReport("test")
    for i, status in enumerate(statuses):
        rep.add(f"task{i}", status)
    for key, params in notes:
        rep.note(key, **params)
    return rep


class NeedsRetryTest(unittest.TestCase):
    def test_nothing_done(self):
        self.assertTrue(runner.needs_retry(report(R.FAIL)))                       # 16 Nov, Wuthering Waves
        self.assertTrue(runner.needs_retry(report(notes=[("note.no_records", {}),  # 16 Nov, Arknights
                                                         ("note.no_done_marker", {"reason": "timeout"})])))
        self.assertTrue(runner.needs_retry(report(R.FAIL, R.SKIPPED, R.SKIPPED)))  # Endfield didn't launch
        self.assertTrue(runner.needs_retry(report(notes=[("note.error", {"error": "OSError: x"})])))

    def test_something_done(self):
        self.assertFalse(runner.needs_retry(report(R.OK, R.FAIL)))                # one task failed
        self.assertFalse(runner.needs_retry(report(R.OK, R.PARTIAL, R.FAIL)))     # Genshin, 3/4
        self.assertFalse(runner.needs_retry(report(notes=[("note.finished", {"minutes": 6}),
                                                          ("note.no_task_lines", {})])))
        self.assertFalse(runner.needs_retry(report(R.WARN, notes=[("note.quick_exit", {"minutes": 1})])))

    def test_missing_settings(self):
        self.assertFalse(runner.needs_retry(report(notes=[("note.error", {"error": "missing settings: od_dir"})])))


class RetryRunTest(unittest.TestCase):
    """Run fake games through run_games and look at the reports it returns."""

    def run_with(self, outcomes, only=None, minutes=1, retry_off=()):
        """outcomes: game id -> list of reports, one per attempt."""
        calls = {gid: 0 for gid in outcomes}

        def make(gid):
            class Fake(Game):
                id = gid

                def run(self):
                    calls[gid] += 1
                    return copy.deepcopy(outcomes[gid][calls[gid] - 1])
            return Fake

        cfg = copy.deepcopy(DEFAULT_CONFIG)
        for gid in outcomes:
            cfg["games"][gid] = {"enabled": True, "days": list(range(7)),
                                 "retry": gid not in retry_off}
        clock = iter(range(0, 10 ** 6, minutes * 60))
        with mock.patch.object(runner, "ordered", lambda cfg: [make(g) for g in outcomes]), \
                mock.patch.object(runner.time, "time", lambda: next(clock)):
            reports, stopped = runner.run_games(cfg, only, "en", {"mute": False}, lambda m: None)
        return reports, calls

    def test_failed_game_runs_again_after_the_others(self):
        ok = report(R.OK)
        reports, calls = self.run_with({"arknights": [report(R.FAIL), ok], "zzz": [ok]})
        self.assertEqual(calls, {"arknights": 2, "zzz": 1})
        self.assertEqual([r.tasks[0].status for r in reports], [R.OK, R.OK])  # order kept
        self.assertIn(("note.retried", {}), reports[0].notes)

    def test_still_failing_shows_the_second_attempt(self):
        reports, calls = self.run_with({"wuthering": [report(R.FAIL), report(R.FAIL)]})
        self.assertEqual(calls["wuthering"], 2)
        self.assertIn(("note.retried", {}), reports[0].notes)

    def test_partly_done_is_not_repeated(self):
        reports, calls = self.run_with({"genshin": [report(R.OK, R.FAIL)]})
        self.assertEqual(calls["genshin"], 1)

    def test_single_game_test_run_is_not_repeated(self):
        reports, calls = self.run_with({"zzz": [report(R.FAIL)]}, only="zzz")
        self.assertEqual(calls["zzz"], 1)

    def test_switched_off(self):
        reports, calls = self.run_with({"wuthering": [report(R.FAIL)]}, retry_off={"wuthering"})
        self.assertEqual(calls["wuthering"], 1)

    def test_defaults(self):
        # Endfield's tasks carry over between days, so it isn't retried unless switched on
        games = DEFAULT_CONFIG["games"]
        self.assertFalse(games["endfield"]["retry"])
        self.assertTrue(all(games[g]["retry"] for g in games if g != "endfield"))

    def test_long_first_attempt_is_not_repeated(self):
        reports, calls = self.run_with({"bluearchive": [report(R.WARN)]},
                                       minutes=runner.RETRY_MAX_MINUTES + 20)
        self.assertEqual(calls["bluearchive"], 1)


    def test_waiting_for_the_reset_does_not_count(self):
        # Blue Archive may wait up to two hours for its reset before BAAS even starts; a quick
        # failure after that wait still deserves a second try
        class Waits(Game):
            id = "bluearchive"
            reset = (9, 4)

            def run(self):
                return report(R.FAIL)

        clock = iter(range(0, 10 ** 6, 60))
        waited = lambda *a, **k: [next(clock) for _ in range(90)]  # 90 minutes go by
        with mock.patch.object(runner, "wait_for_reset", waited), \
                mock.patch.object(runner.time, "time", lambda: next(clock)):
            rep = runner.run_game(Waits, {"wait_for_reset": True}, "en")
        self.assertLess(rep.seconds, runner.RETRY_MAX_MINUTES * 60)
        self.assertTrue(runner.needs_retry(rep))


if __name__ == "__main__":
    unittest.main()


class TimeLimitTest(unittest.TestCase):
    """14 Dec 2026: Windows ended the scheduled run at its 6 hours, an hour into the second
    attempt at Blue Archive; no report came and nothing was saved."""

    def play(self, deadline, first_seconds=3600, games=("bluearchive",), notes=()):
        attempts = []

        def fake(gid):
            class Fake(Game):
                id = gid

                def run(self):
                    attempts.append(gid)
                    rep = self.new_report()
                    rep.add("baas", R.FAIL)
                    rep.seconds = first_seconds
                    for key in notes:
                        rep.note(key, hours=6)
                    return rep
            return Fake

        cfg = copy.deepcopy(DEFAULT_CONFIG)
        for gid in cfg["games"]:
            cfg["games"][gid] = {"enabled": gid in games, "days": list(range(7))}

        def run_game(game_cls, game_cfg, lang, **kw):
            rep = game_cls(game_cfg).run()
            return rep
        lines = []
        with mock.patch.object(runner, "ordered", lambda cfg: [fake(g) for g in games]), \
                mock.patch.object(runner, "run_game", run_game), \
                mock.patch.object(runner, "second_try", lambda cls, cfg, rep: "note.retried"), \
                mock.patch.object(runner.time, "time", lambda: 1000.0):
            reports, _ = runner.run_games(cfg, None, "en", {"mute": False}, lines.append,
                                          deadline=deadline)
        return attempts, reports, lines

    def test_second_attempt_that_fits_is_made(self):
        attempts, reports, _ = self.play(deadline=1000 + 3600)
        self.assertEqual(attempts, ["bluearchive"] * 2)
        self.assertIn("note.retried", [k for k, _ in reports[0].notes])

    def test_no_limit_outside_the_scheduled_run(self):
        attempts, _, _ = self.play(deadline=None)
        self.assertEqual(len(attempts), 2)

    def test_second_attempt_that_wouldnt_be_done_is_left(self):
        # 08:59, the first attempt took an hour, the run must be over by 09:50
        attempts, reports, lines = self.play(deadline=1000 + 51 * 60)
        self.assertEqual(attempts, ["bluearchive"])
        self.assertEqual(reports[0].notes[-1][0], "note.no_time_to_retry")
        self.assertIn("no second attempt", lines[-1])
        self.assertIn("6 hours", R.render_all(reports, "en"))

    def test_a_game_is_not_begun_only_to_be_closed(self):
        # four minutes left: it would be opened, closed, and shown as failed
        attempts, reports, _ = self.play(deadline=1000 + 4 * 60)
        self.assertEqual(attempts, [])
        self.assertEqual(reports[-1].notes[0][0], "note.out_of_time")
        attempts, _, _ = self.play(deadline=1000 + 6 * 60)
        self.assertEqual(attempts[:1], ["bluearchive"])

    def test_a_game_ended_for_the_limit_says_so_once(self):
        # "ended, the run's time was up" and then "not tried again, no time" said it twice
        attempts, reports, _ = self.play(deadline=1000 + 6 * 60, notes=("note.cut_for_limit",))
        self.assertEqual(attempts, ["bluearchive"])
        self.assertEqual([key for key, _ in reports[0].notes], ["note.cut_for_limit"])

    def test_games_not_reached_are_named(self):
        attempts, reports, _ = self.play(deadline=999, games=("arknights", "bluearchive"))
        self.assertEqual(attempts, [])
        key, params = reports[-1].notes[0]
        self.assertEqual(key, "note.out_of_time")
        self.assertIn("Blue Archive", params["games"])
        self.assertIn("Arknights", R.render_all(reports, "zh") + R.render_all(reports, "en"))

    def test_a_game_still_waiting_for_its_update_is_named_too(self):
        # its place in the report was empty, which read as "nothing got done"
        clock = {"now": 1000.0}

        def fake(gid):
            class Fake(Game):
                id = gid
            return Fake
        games = ("wuthering", "arknights")
        cfg = copy.deepcopy(DEFAULT_CONFIG)
        for gid in cfg["games"]:
            cfg["games"][gid] = {"enabled": gid in games, "days": list(range(7))}
        updates = mock.Mock()
        updates.failed = {}
        updates.steam_check.return_value = updates.hoyoplay_check.return_value = None

        def blocking(game):
            clock["now"] += 100   # the limit comes between the two games
            return object() if game.id == "wuthering" else None
        updates.blocking.side_effect = blocking
        with mock.patch.object(runner, "ordered", lambda cfg: [fake(g) for g in games]), \
                mock.patch.object(runner.time, "time", lambda: clock["now"]):
            reports, _ = runner.run_games(cfg, None, "en", {"mute": False}, lambda m: None,
                                          updates=updates, deadline=1050)
        self.assertEqual([rep.game for rep in reports], ["system"])
        games_left = reports[0].notes[0][1]["games"]
        self.assertIn("Wuthering Waves", games_left)
        self.assertIn("Arknights", games_left)
        self.assertNotIn("nothing got done", R.render_all(reports, "en", compact=True))

    def test_update_still_going_when_the_run_must_end(self):
        # 16 Dec 2026: the wait for Wuthering Waves' client update lasted until Windows ended
        # the run; no report came
        from gachashift.updater import RUN_ENDING
        played, waits, closed = [], [], []

        class Fake(Game):
            id = "wuthering"

            def run(self):
                played.append(1)
                return self.new_report()

        class Update:
            kind = "launcher"

            def wait(self, until=None):
                waits.append(until)
                return RUN_ENDING

        updates = mock.Mock()
        updates.take.return_value = Update()
        updates.blocking.return_value = None
        updates.failed = {}
        lines = []
        with mock.patch("gachashift.system.kill_and_wait", closed.append):
            rep = runner.after_update(Fake, {}, "en", updates, None, lambda text: None, lines.append,
                                      deadline=10000.0)
        self.assertEqual(waits, [10000.0 - runner.AFTER_UPDATE_MINUTES * 60])
        self.assertEqual(played, [])       # no time left to play it
        self.assertEqual(closed, [])       # and the launcher is left to finish the update
        self.assertEqual([k for k, _ in rep.notes], ["note.update_run_ending"])
        self.assertIn("still updating", lines[-1])
        self.assertIn("6", R.render_all([rep], "zh"))

    def test_deadline_is_the_tasks_limit_less_a_margin(self):
        from gachashift import winutil
        with mock.patch.object(runner.psutil, "Process") as process:
            process.return_value.create_time.return_value = 0.0
            self.assertEqual(runner.run_deadline(), 6 * 3600 - runner.LIMIT_MARGIN_MINUTES * 60)
        try:
            xml = winutil.task_xml(4, 0)
        except Exception:   # not on Windows: no user to name in the task
            return
        self.assertIn(f"<ExecutionTimeLimit>PT{winutil.RUN_LIMIT_HOURS}H</ExecutionTimeLimit>", xml)


class OrderTest(unittest.TestCase):
    def ids(self, cfg):
        from gachashift.games import ordered
        return [g.id for g in ordered(cfg)]

    def test_default(self):
        self.assertEqual(self.ids({}), ["endfield", "arknights", "wuthering", "bluearchive", "zzz", "genshin",
                                         "starrail"])

    def test_saved_order_with_a_game_it_does_not_know_yet(self):
        # an order saved before Genshin and Star Rail existed: they follow at the end
        cfg = {"order": ["zzz", "endfield", "nosuchgame", "zzz", "arknights", "wuthering", "bluearchive"]}
        self.assertEqual(self.ids(cfg), ["zzz", "endfield", "arknights", "wuthering", "bluearchive", "genshin",
                                         "starrail"])

    def test_move(self):
        from gachashift.games import move
        cfg = {}
        move(cfg, "genshin", -1)
        self.assertEqual(self.ids(cfg)[-3:], ["genshin", "zzz", "starrail"])
        move(cfg, "endfield", -1)  # already first: stays
        self.assertEqual(self.ids(cfg)[0], "endfield")

    def test_runs_in_that_order(self):
        ran = []

        def make(gid):
            class Fake(Game):
                id = gid

                def run(self):
                    ran.append(gid)
                    return report(R.OK)
            return Fake

        from gachashift.games import GAMES
        fakes = {g.id: make(g.id) for g in GAMES}
        cfg = copy.deepcopy(DEFAULT_CONFIG)
        for gid in fakes:
            cfg["games"][gid] = {"enabled": True, "days": list(range(7))}
        cfg["order"] = ["genshin", "zzz"]
        with mock.patch.dict("gachashift.games.GAMES_BY_ID", fakes), \
                mock.patch("gachashift.games.GAMES", list(fakes.values())):
            runner.run_games(cfg, None, "en", {"mute": False}, lambda m: None)
        self.assertEqual(ran[:2], ["genshin", "zzz"])
        self.assertEqual(len(ran), 7)


class GameTimeTest(unittest.TestCase):
    """16 Dec 2026 and the review of 23 Dec: each game's longest time was counted from its own
    start (Star Rail 240 min, Wuthering Waves 90 and a restart). Late in the morning that
    reached past the 6 hours Windows gives the scheduled run, and a run ended by Windows
    sends no report."""

    def game(self, deadline):
        game = Game({})
        game.deadline = deadline
        return game

    def test_a_games_own_time_when_there_is_enough(self):
        with mock.patch.object(runner.time, "time", lambda: 1000.0):
            for deadline in (None, 1000 + 3600, 1000 + 7200):
                game = self.game(deadline)
                self.assertEqual(game.time_for(3600), 3600)
                self.assertIsNone(game.cut_at)

    def test_only_what_the_run_has_left(self):
        with mock.patch.object(runner.time, "time", lambda: 1000.0):
            game = self.game(1000 + 1500)
            self.assertEqual(game.time_for(3600), 1500)
            self.assertEqual(game.cut_at, 2500)
            self.assertEqual(self.game(900).time_for(3600), 0)   # never less than nothing

    def test_every_game_asks(self):
        import pathlib
        folder = pathlib.Path(runner.__file__).parent / "games"
        for name in ("arknights", "bluearchive", "custom", "endfield", "genshin", "starrail", "wuthering", "zzz"):
            self.assertIn("self.time_for(", (folder / f"{name}.py").read_text(encoding="utf-8"), name)

    def cut(self, status=R.PARTIAL, now=2500.0, notes=(("note.timeout", {"minutes": 25}),)):
        game = self.game(2500.0)
        game.cut_at = 2500.0
        rep = R.GameReport("starrail")
        rep.add("main", status)
        for key, params in notes:
            rep.note(key, **params)
        with mock.patch("builtins.print", lambda *a, **k: None):
            return runner.cut_for_limit(rep, game, now=now), rep

    def test_the_report_says_time_ran_out_not_that_it_hung(self):
        said, rep = self.cut()
        self.assertTrue(said)
        self.assertEqual(rep.notes, [("note.cut_for_limit", {"hours": 6})])
        for lang, words, todo in (("en", "6 hours", "by hand"), ("zh", "6 小时", "手动")):
            self.assertIn(words, R.render_game(rep, lang))
            self.assertIn(todo, R.actions(rep, lang)[0])
        self.assertTrue(runner.end_shot_wanted(rep))   # the picture of where it was goes along

    def test_a_game_that_finished_is_left_as_it_is(self):
        said, rep = self.cut(status=R.OK, notes=())
        self.assertFalse(said)
        self.assertEqual(rep.notes, [])

    def test_one_that_ended_long_before_was_not_cut(self):
        said, rep = self.cut(now=2500.0 - 600)
        self.assertFalse(said)
        self.assertEqual([key for key, _ in rep.notes], ["note.timeout"])

    def test_a_game_with_time_enough_is_never_said_to_be_cut(self):
        rep = R.GameReport("starrail")
        rep.add("main", R.FAIL)
        self.assertFalse(runner.cut_for_limit(rep, self.game(None), now=10 ** 10))

    def test_run_game_says_it(self):
        clock = {"now": 1000.0}

        class Late(Game):
            id = "starrail"

            def missing_settings(self):
                return []

            def run(self):
                clock["now"] += self.time_for(240 * 60)   # goes on for as long as it may
                rep = self.new_report()
                rep.add("main", R.PARTIAL)
                rep.note("note.timeout", minutes=30)
                return rep
        with mock.patch.object(runner.time, "time", lambda: clock["now"]), \
                mock.patch.object(runner.toolupdate, "read_version", lambda gid, cfg: None), \
                mock.patch.object(runner, "explain", lambda rep, cfg, game: rep), \
                mock.patch("builtins.print", lambda *a, **k: None):
            rep = runner.run_game(Late, {}, "en", wait_reset=False, deadline=1000 + 30 * 60)
        self.assertEqual(clock["now"], 1000 + 30 * 60)   # ended as the run had to, not 4 hours on
        self.assertEqual([key for key, _ in rep.notes], ["note.cut_for_limit"])

