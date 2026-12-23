"""How a Blue Archive run is judged: from BAAS's own record of finished dailies (event.json)
when it can be read, otherwise from the BAAS processes Gachashift can see."""

import json
import os
import tempfile
import unittest
from unittest import mock

from gachashift import report as R
from gachashift import runner
from gachashift.games import bluearchive
from gachashift.games.base import Game


class P:
    def __init__(self, name):
        self.info = {"name": name}


BAAS = [P("BlueArchiveAutoScript.exe")]
RUNNING = [P("BlueArchiveAutoScript.exe"), P("pythonw.exe")]


class Runs:
    def play(self, sightings, frozen_from=None, events=None, tap_unfreezes=False, stop_at=None,
             notice=None, notice_stays=False, popup="close", can_skip=True, notice_moves=False,
             blocked=None):
        """sightings: what is running in the BAAS folder at each look; the last one stays.
        frozen_from: seconds after the start from which nothing on the screen moves.
        events: seconds since the start -> event.json contents; None means no event.json.
        tap_unfreezes: the tap on a still screen gets things moving again.
        stop_at: seconds after the start at which the player presses Stop.
        notice: (from, to) seconds after the start during which the game shows a notice
        BAAS doesn't know; while it shows, nothing else moves. Tapping its × closes it,
        unless notice_stays. popup: "close" (a pop-up with a ×, found once the screen has been
        still), "download" (the download asked about before the login), "staying" (the same, but with notice_moves: things keep moving on the screen
        around it) or "reward" (the 報酬獲得！ screen, checked on every look). can_skip: whether
        turning a daily off in event.json works (self.skipped: the dailies turned off, with
        the time; self.restored: how often they were turned back on)."""
        clock = [1000.0]
        looks = iter(sightings)
        last = [sightings[-1]]
        frame = [0]
        self.taps, self.starts, self.closed = [], [], []
        self.skipped, self.restored = [], 0

        def skip_daily(found, name):
            if can_skip:
                self.skipped.append((name, elapsed()))
            return can_skip

        def restore_skipped():
            self.restored += 1

        def notice_up():
            return (notice is not None and notice[0] <= elapsed() < notice[1]
                    and (notice_stays or not self.closed))

        def elapsed():
            return clock[0] - 1000

        def processes_in(folder):
            last[0] = next(looks, last[0])
            return last[0]

        def pause(seconds):
            clock[0] += seconds
            if stop_at is not None and elapsed() >= stop_at:
                raise bluearchive.StopRequested()

        def fingerprint():
            if notice_up() and not notice_moves:
                return (0,) * 4
            if frozen_from is not None and elapsed() >= frozen_from and not (tap_unfreezes and self.taps):
                return (0,) * 4
            frame[0] += 1
            return (10 + frame[0] * 10 % 200,) * 4   # something moves between two looks

        def tap(game):
            self.taps.append(elapsed())
            return True

        def close(kind):
            def tap(game):
                if popup != kind or not notice_up():
                    return False
                self.closed.append(elapsed())
                return True
            return tap

        def close_known(game):
            if popup not in ("reward", "download") or not notice_up():
                return None
            self.closed.append(elapsed())
            return popup

        def read_events(paths):
            return {"event.json": events(elapsed())} if events else {}

        def blocked_by(game):
            # blocked: (kind, from) - a screen nobody should tap, seconds after the start
            return blocked[0] if blocked and elapsed() >= blocked[1] else None

        game = bluearchive.BlueArchive({"baas_dir": "C:/BAAS", "launcher_path": "C:/BA/launcher.exe",
                                        "start_button": [0.85, 0.86]})
        with mock.patch.multiple(bluearchive, launch_and_click=lambda *a, **k: True,
                                 set_windowed=lambda: None, processes_in=processes_in, pause=pause,
                                 kill=lambda names: None, kill_processes=lambda procs: None,
                                 screen_fingerprint=fingerprint, event_paths=lambda folder: ["event.json"],
                                 read_events=read_events, skip_daily=skip_daily,
                                 restore_skipped=restore_skipped), \
                mock.patch.object(bluearchive.BlueArchive, "tap_popup", tap), \
                mock.patch.object(bluearchive.BlueArchive, "close_known", close_known), \
                mock.patch.object(bluearchive.BlueArchive, "blocked_by", blocked_by), \
                mock.patch.object(bluearchive.BlueArchive, "tap_close", close("close")), \
                mock.patch.object(bluearchive.BlueArchive, "close_staying", close("staying")), \
                mock.patch.object(bluearchive.subprocess, "Popen",
                                  lambda *a, **k: self.starts.append(elapsed())), \
                mock.patch.object(bluearchive.subprocess, "CREATE_NEW_CONSOLE", 16, create=True), \
                mock.patch.object(bluearchive.time, "time", lambda: clock[0]), \
                mock.patch.object(bluearchive.time, "sleep", lambda s: None), \
                mock.patch.object(Game, "capture", lambda self, *a: None):
            self.game = game
            return game.run()


MIN = 60


class PopupTapTest(unittest.TestCase):
    """What close_known and tap_close tap, given what the game shows."""

    def game(self):
        return bluearchive.BlueArchive({"baas_dir": "C:/BAAS", "launcher_path": "C:/BA/launcher.exe"})

    def patched(self, taps, **more):
        return mock.patch.multiple(bluearchive, main_window_of=lambda exe: 1,
                                   grab_client=lambda hwnd, max_width: ("picture", max_width),
                                   click_in_window=lambda hwnd, x, y: taps.append((x, y)) or True,
                                   **more)

    def rewards(self, shows, times):
        clock, taps, results, game = [0.0], [], [], self.game()
        with self.patched(taps), mock.patch.object(bluearchive.time, "time", lambda: clock[0]):
            for shown, at in zip(shows, times):
                clock[0] = at
                found = ("reward", (0.5, 0.88)) if shown else None
                with mock.patch.object(bluearchive.ba_popup, "find", lambda picture: found):
                    results.append(game.close_known())
        return results, taps

    def test_reward_is_left_to_baas_at_first(self):
        results, taps = self.rewards([True, True, True], [0, 2, 15])
        self.assertEqual(results, [None, None, "reward"])   # still there after REWARD_WAIT
        self.assertEqual(taps, [(0.5, 0.88)])

    def test_reward_that_went_away_starts_over(self):
        # BAAS tapped the first one away; the next reward screen is a new one
        results, taps = self.rewards([True, False, True, True], [0, 2, 15, 17])
        self.assertEqual(results, [None, None, None, None])
        self.assertEqual(taps, [])

    def test_download_gets_its_ok(self):
        # 10 Dec: 必要なコンポーネントをダウンロードします。 with キャンセル and OK
        clock, taps, results, game = [0.0], [], [], self.game()
        found = ("download", bluearchive.ba_popup.OK_AT)
        with self.patched(taps), mock.patch.object(bluearchive.time, "time", lambda: clock[0]), \
                mock.patch.object(bluearchive.ba_popup, "find", lambda picture: found):
            for clock[0] in (0, 2, 15):
                results.append(game.close_known())
        self.assertEqual(results, [None, None, "download"])
        self.assertEqual(taps, [bluearchive.ba_popup.OK_AT])

    def blocked(self, shows, times):
        clock, taps, results, game = [0.0], [], [], self.game()
        with self.patched(taps), mock.patch.object(bluearchive.time, "time", lambda: clock[0]):
            for shown, at in zip(shows, times):
                clock[0] = at
                with mock.patch.object(bluearchive.ba_popup, "blocked", lambda picture: shown):
                    results.append(game.blocked_by())
        return results, taps

    def test_maintenance_must_stay_and_is_never_tapped(self):
        results, taps = self.blocked(["maintenance"] * 3, [100, 115, 130])
        self.assertEqual(results, [None, None, "maintenance"])
        self.assertEqual(taps, [])

    def test_terms_that_went_away_start_over(self):
        results, _ = self.blocked(["terms", None, "terms", "terms"], [100, 115, 130, 145])
        self.assertEqual(results, [None, None, None, None])

    def test_blocked_is_not_looked_for_on_every_round(self):
        results, _ = self.blocked(["terms"] * 4, [100, 102, 104, 106])
        self.assertEqual(results, [None] * 4)

    def test_cross_is_tapped_where_it_is(self):
        taps, seen = [], []

        def find_close(picture):
            seen.append(picture)
            return 0.71, 0.19
        with self.patched(taps), mock.patch.object(bluearchive.ba_popup, "find_close", find_close):
            self.assertTrue(self.game().tap_close())
        self.assertEqual(taps, [(0.71, 0.19)])
        self.assertEqual(seen, [("picture", bluearchive.ba_popup.CLOSE_GRAB_WIDTH)])  # full size

    def test_no_cross_no_tap(self):
        taps = []
        with self.patched(taps), mock.patch.object(bluearchive.ba_popup, "find_close", lambda p: None):
            self.assertFalse(self.game().tap_close())
        self.assertEqual(taps, [])

    def crosses(self, sightings, times):
        clock, taps, results, game = [0.0], [], [], self.game()
        with self.patched(taps), mock.patch.object(bluearchive.time, "time", lambda: clock[0]):
            for at, when in zip(sightings, times):
                clock[0] = when
                with mock.patch.object(bluearchive.ba_popup, "find_close", lambda picture: at):
                    results.append(game.close_staying())
        return results, taps

    def test_cross_that_stays_is_tapped(self):
        # 8 Dec: the 通知 with its × at 926, 120, seen on every look for an hour
        at = (926 / 1280, 120 / 720)
        results, taps = self.crosses([at] * 3, [100, 130, 160])
        self.assertEqual(results, [False, False, True])
        self.assertEqual(taps, [at])

    def test_cross_is_not_looked_for_on_every_round(self):
        looks = []
        game = self.game()
        with self.patched([]), mock.patch.object(bluearchive.time, "time", lambda: 100.0), \
                mock.patch.object(bluearchive.ba_popup, "find_close", lambda p: looks.append(p)):
            game.close_staying()
            game.close_staying()
        self.assertEqual(len(looks), 1)

    def test_cross_that_went_or_moved_starts_over(self):
        a, b = (0.72, 0.17), (0.87, 0.26)
        # BAAS closed it; another pop-up with its × elsewhere; each is a new one
        results, taps = self.crosses([a, None, a, b, b], [100, 130, 160, 190, 220])
        self.assertEqual(results, [False] * 5)
        self.assertEqual(taps, [])

    def test_look_that_fails_is_nothing(self):
        def broken(hwnd, max_width):
            raise OSError("no screen")
        with mock.patch.multiple(bluearchive, main_window_of=lambda exe: 1, grab_client=broken):
            self.assertIsNone(self.game().close_known())
            self.assertFalse(self.game().tap_close())
            with mock.patch.object(bluearchive.time, "time", lambda: 100.0):
                self.assertFalse(self.game().close_staying())


class BlueArchiveTest(Runs, unittest.TestCase):
    """No event.json found: the timing decides."""

    def test_long_run_then_stuck_counts_as_done(self):
        # 27 Nov: BAAS did its dailies, then stood on a rewards screen; the report said
        # "nothing got done" and ran it a second time
        rep = self.play([BAAS] + [RUNNING] * 1000, frozen_from=32 * MIN)
        self.assertEqual([(t.key, t.status) for t in rep.tasks], [("baas", R.PARTIAL)])
        key, params = rep.notes[0]
        self.assertEqual(key, "note.baas_stopped_after_work")
        self.assertAlmostEqual(params["minutes"], 32, delta=1)
        self.assertEqual(len(self.taps), 1)   # tapped once before giving up
        self.assertEqual(len(self.starts), 1)  # with no record, BAAS isn't started again
        # and the general "nothing moved" note applies
        self.assertEqual(self.game.stalled, bluearchive.STILL_MINUTES + bluearchive.AFTER_TAP_MINUTES)
        self.assertFalse(R.nothing_done(rep))

    def test_27_nov_first_attempt(self):
        # BAAS worked about 4 min, then stood still: partly done, run again for the rest
        rep = self.play([BAAS] + [RUNNING] * 1000, frozen_from=4 * MIN)
        self.assertEqual([(t.key, t.status) for t in rep.tasks], [("baas", R.PARTIAL)])
        self.assertTrue(runner.needs_retry(rep))

    def test_stuck_soon_after_starting_is_not_done(self):
        rep = self.play([BAAS] + [RUNNING] * 1000, frozen_from=2 * MIN)
        self.assertEqual([(t.key, t.status) for t in rep.tasks], [("baas", R.WARN)])
        self.assertTrue(R.nothing_done(rep))

    def test_tap_gets_it_moving(self):
        rep = self.play([BAAS] + [RUNNING] * 120 + [[]], frozen_from=10 * MIN, tap_unfreezes=True)
        self.assertEqual([(t.key, t.status) for t in rep.tasks], [("baas", R.OK)])
        self.assertEqual(len(self.taps), 1)
        # after the still minutes
        self.assertAlmostEqual(self.taps[0], (10 + bluearchive.STILL_MINUTES) * MIN, delta=30)

    def test_popup_is_closed_after_a_still_minute(self):
        # 27-29 Nov: the 同行実習 notice at login stopped BAAS until Gachashift gave up on it;
        # 30 Nov: another notice did the same
        rep = self.play([BAAS] + [RUNNING] * 120 + [[]], notice=(30, 10 ** 6))
        self.assertEqual(len(self.closed), 1)
        # a minute after the screen stopped, not after the minutes of the blind tap
        self.assertLess(self.closed[0], 30 + bluearchive.CLOSE_AFTER + 30)
        self.assertEqual(self.taps, [])           # no blind tap needed
        self.assertEqual(len(self.starts), 1)     # nor a restart
        self.assertEqual([(t.key, t.status) for t in rep.tasks], [("baas", R.OK)])
        self.assertIn(("note.ba_popup_closed", {"count": 1}), rep.notes)
        self.assertEqual(R.outcome(rep), "ok")   # closing it isn't a problem

    def test_popup_is_closed_while_the_screen_keeps_moving(self):
        # 8 Dec: the 通知 about an event ending stayed for the hour; the screen around it
        # never stood still, so nothing was tapped and no daily got done
        rep = self.play([BAAS] + [RUNNING] * 120 + [[]], notice=(30, 10 ** 6), popup="staying",
                        notice_moves=True)
        self.assertEqual(len(self.closed), 1)
        self.assertEqual(self.taps, [])
        self.assertEqual(len(self.starts), 1)
        self.assertIn(("note.ba_popup_closed", {"count": 1}), rep.notes)
        self.assertEqual(R.outcome(rep), "ok")

    def test_reward_screen_is_tapped_away(self):
        # 30 Nov: BAAS stayed on the café's 報酬獲得！ and the tap high up hit the game behind
        rep = self.play([BAAS] + [RUNNING] * 120 + [[]], notice=(5 * MIN, 10 ** 6), popup="reward")
        self.assertEqual(len(self.closed), 1)
        self.assertEqual(self.taps, [])
        self.assertIn(("note.ba_reward_closed", {"count": 1}), rep.notes)
        self.assertNotIn("note.ba_popup_closed", [k for k, _ in rep.notes])

    def test_maintenance_ends_the_game_early_and_says_so(self):
        # 23 Dec: 定期メンテナンス中 until 21:00; nothing to wait an hour for
        rep = self.play([BAAS] + [RUNNING] * 400, blocked=("maintenance", 60))
        self.assertEqual([(t.key, t.status) for t in rep.tasks], [("baas", R.FAIL)])
        self.assertEqual(rep.notes, [("note.maintenance", {})])
        self.assertEqual(self.taps + self.closed, [])
        self.assertLess(rep.seconds or 0, 5 * MIN)
        self.assertIn("maintenance", R.actions(rep, "en")[0])
        self.assertTrue(runner.needs_retry(rep))     # it may be over after the other games

    def test_terms_end_the_game_early_and_are_left_to_the_player(self):
        rep = self.play([BAAS] + [RUNNING] * 400, blocked=("terms", 60))
        self.assertEqual(rep.notes, [("note.terms", {})])
        self.assertEqual(self.taps + self.closed, [])
        self.assertIn("decide yourself", R.actions(rep, "en")[0])
        self.assertFalse(runner.needs_retry(rep))    # the player has to answer first

    def test_download_before_the_login_gets_ok_not_the_cross(self):
        # 10 Dec: the × (キャンセル) was tapped eight times and the game asked again each time
        rep = self.play([BAAS] + [RUNNING] * 120 + [[]], notice=(30, 10 ** 6), popup="download")
        self.assertEqual(len(self.closed), 1)
        self.assertEqual(self.taps, [])
        self.assertIn(("note.ba_download_ok", {"count": 1}), rep.notes)
        self.assertNotIn("note.ba_popup_closed", [k for k, _ in rep.notes])
        self.assertEqual(R.outcome(rep), "ok")

    def test_cross_that_wont_close_leaves_the_usual_handling(self):
        # something that only looks like a ×: one tap each time the screen stops, then the
        # blind tap and the restart go on as before
        rep = self.play([BAAS] + [RUNNING] * 1000, notice=(30, 10 ** 6), notice_stays=True)
        self.assertLessEqual(len(self.closed), bluearchive.MAX_POPUP_TAPS)
        gaps = [b - a for a, b in zip(self.closed, self.closed[1:])]
        self.assertTrue(all(gap >= bluearchive.POPUP_GAP for gap in gaps))
        self.assertGreaterEqual(len(self.taps), 1)   # the blind tap still came
        self.assertEqual(rep.tasks[0].status, R.WARN)

    def test_restart_while_updating_is_not_an_exit(self):
        # BAAS closes and starts again when it updates itself: a short gap isn't the end
        rep = self.play([BAAS, RUNNING] + [[]] * 10 + [BAAS] + [RUNNING] * 200 + [[]])
        self.assertEqual([(t.key, t.status) for t in rep.tasks], [("baas", R.OK)])

    def test_baas_closed_within_seconds(self):
        # nothing due: BAAS came and went between two looks, its task runner never seen
        rep = self.play([BAAS, []])
        self.assertEqual([(t.key, t.status) for t in rep.tasks], [("baas", R.WARN)])
        self.assertEqual(rep.notes[0][0], "note.baas_closed_early")
        self.assertNotIn("note.not_started", [k for k, _ in rep.notes])

    def test_quick_run_is_caught_by_frequent_looks(self):
        rep = self.play([BAAS, RUNNING, RUNNING, BAAS, []])
        self.assertEqual(rep.notes[0][0], "note.quick_exit")

    def test_full_run(self):
        rep = self.play([BAAS] + [RUNNING] * 100 + [[]])
        self.assertEqual([(t.key, t.status) for t in rep.tasks], [("baas", R.OK)])
        self.assertEqual(self.taps, [])

    def test_baas_never_starts_its_tasks(self):
        rep = self.play([BAAS])
        self.assertEqual([(t.key, t.status) for t in rep.tasks], [("baas", R.FAIL)])
        self.assertEqual(rep.notes[0][0], "note.baas_not_started")

    def test_texts_exist(self):
        from gachashift.i18n import STRINGS
        for lang in ("en", "zh"):
            for key in ("note.baas_closed_early", "note.baas_not_started", "note.maintenance",
                        "note.terms", "action.maintenance", "action.accept_terms"):
                self.assertIn(key, STRINGS[lang], (lang, key))


def daily(name, priority, tick, func=None, enabled=True):
    return {"enabled": enabled, "priority": priority, "next_tick": tick, "event_name": name,
            "func_name": func or name}


DUE, DONE = 900, 10 ** 6   # next_tick before the run (which starts at 1000) and once finished
# the dailies BAAS has switched on in the player's config, in BAAS's order (lowest first)
NAMES = ["竞技场", "咖啡厅", "日程", "查收邮箱", "悬赏通缉", "普通关清体力", "自动制造", "收集奖励"]


def dailies(ticks):
    """event.json with BAAS's own restart (not a daily), a switched-off daily, and NAMES."""
    found = [daily("凌晨四点重启", -2, ticks.get("restart", DUE), func="restart"),
             daily("总力战", 13, DUE, enabled=False)]
    return found + [daily(name, i, ticks.get(name, DUE)) for i, name in enumerate(NAMES)]


def schedule(done_at, already=()):
    """event.json as time goes on: done_at {daily: seconds after the start it is finished}."""
    def events(elapsed):
        ticks = {name: DONE for name in already}
        ticks.update({name: DONE for name, when in done_at.items() if elapsed >= when})
        return dailies(ticks)
    return events


def every(minutes, names, offset=0):
    return {name: (offset + minutes * (i + 1)) * MIN for i, name in enumerate(names)}


class DailyRecordTest(Runs, unittest.TestCase):
    """BAAS's event.json, read while BAAS runs."""

    def tasks(self, rep):
        return [(t.key, t.status) for t in rep.tasks]

    def test_everything_done(self):
        rep = self.play([BAAS] + [RUNNING] * 100 + [[]], events=schedule(every(2, NAMES)))
        self.assertEqual(self.tasks(rep), [(name, R.OK) for name in NAMES])
        self.assertEqual([k for k, _ in rep.notes], ["note.finished"])
        self.assertEqual(R.outcome(rep), "ok")
        self.assertFalse(runner.end_shot_wanted(rep))
        self.assertFalse(runner.needs_retry(rep))
        self.assertEqual((self.taps, len(self.starts)), ([], 1))

    def test_tap_closes_the_reward_popup(self):
        # 27 Nov: rewards claimed, then BAAS stood on 報酬獲得 waiting for a touch
        done = every(1, NAMES[:-1])
        done["收集奖励"] = 17 * MIN   # BAAS goes on once the pop-up is gone
        rep = self.play([BAAS] + [RUNNING] * 100 + [[]], frozen_from=9 * MIN, tap_unfreezes=True,
                        events=schedule(done))
        self.assertEqual(self.tasks(rep), [(name, R.OK) for name in NAMES])
        self.assertEqual(len(self.taps), 1)
        self.assertEqual(len(self.starts), 1)
        self.assertEqual(R.outcome(rep), "ok")

    def test_stuck_twice_on_the_same_daily(self):
        # the tap doesn't help, BAAS is started again, and stops at the same place: that
        # daily is left for today (here the last one, so nothing is left after it)
        rep = self.play([BAAS] + [RUNNING] * 1000, frozen_from=9 * MIN,
                        events=schedule(every(1, NAMES[:-1])))
        self.assertEqual(self.tasks(rep), [(n, R.OK) for n in NAMES[:-1]] + [("收集奖励", R.FAIL)])
        self.assertEqual(rep.notes[0], ("note.baas_passed", {"task": "收集奖励"}))
        self.assertEqual(self.game.stalled, 0)   # the note above says it all
        self.assertEqual([name for name, _ in self.skipped], ["收集奖励"])
        self.assertEqual(self.restored, 2)        # at the start, and once the run is over
        self.assertFalse(runner.needs_retry(rep))   # the same again later wouldn't help
        self.assertEqual(R.actions(rep, "zh"), ["蔚蓝档案：收集奖励失败"])

    def test_stuck_twice_and_it_cannot_be_turned_off(self):
        rep = self.play([BAAS] + [RUNNING] * 1000, frozen_from=9 * MIN,
                        events=schedule(every(1, NAMES[:-1])), can_skip=False)
        self.assertEqual(rep.notes, [("note.baas_stuck_twice", {"task": "收集奖励"})])
        self.assertEqual((len(self.taps), len(self.starts)), (2, 2))
        self.assertTrue(runner.end_shot_wanted(rep))
        self.assertFalse(runner.needs_retry(rep))

    def test_daily_stuck_twice_is_left_and_the_rest_done(self):
        # 2 Dec: BAAS stuck at a daily, so 收集奖励 after it was never reached. Now the
        # daily is turned off for the run, and the ones after it still get done
        def events(elapsed):
            done = every(2, NAMES[:2])
            if self.skipped:   # BAAS started again without 日程: the rest follow
                done.update(every(2, NAMES[3:], offset=self.skipped[0][1] / MIN))
            return schedule(done)(elapsed)
        rep = self.play([BAAS] + [RUNNING] * 400 + [[]], events=events)
        self.assertEqual(self.tasks(rep), [("竞技场", R.OK), ("咖啡厅", R.OK), ("日程", R.FAIL)] +
                         [(n, R.OK) for n in NAMES[3:]])
        self.assertEqual(rep.notes, [("note.baas_passed", {"task": "日程"}),
                                     ("note.finished", {"minutes": rep.notes[1][1]["minutes"]})])
        self.assertEqual(len(self.starts), 3)
        self.assertEqual(self.restored, 2)
        self.assertEqual(R.actions(rep, "zh"), ["蔚蓝档案：日程失败"])
        self.assertIn("跳过", R.render_game(rep, "zh"))
        self.assertFalse(runner.needs_retry(rep))

    def test_going_round_in_circles_is_restarted(self):
        # the screen keeps moving, but no daily gets finished: BAAS is looking for something
        # it won't find. Starting it again (what the player did by hand) gets it past
        done = every(2, NAMES[:2])
        done.update(every(2, NAMES[2:], offset=25))   # only after the restart at 24 min
        rep = self.play([BAAS] + [RUNNING] * 250 + [[]], events=schedule(done))
        self.assertEqual(self.tasks(rep), [(name, R.OK) for name in NAMES])
        self.assertEqual(len(self.starts), 2)
        self.assertAlmostEqual(self.starts[1], 24 * MIN, delta=30)   # 20 min after 咖啡厅
        self.assertEqual([k for k, _ in rep.notes], ["note.baas_restarted", "note.finished"])
        self.assertEqual(rep.notes[0][1], {"task": "日程"})
        self.assertEqual(R.outcome(rep), "ok")
        # 28 Nov: the runner then added "nothing moved for 20 min, ended early" as well
        self.assertEqual(self.game.stalled, 0)
        line = R.render_compact(rep, "zh")
        self.assertTrue(line.startswith("『📘 蔚蓝档案』✅ 全部完成（8 项）"), line)
        self.assertIn("卡在「日程」后重开过 BAAS", line)

    # looks before the restart at 24 min (each look takes 2 s in the first minute, then 15 s)
    BEFORE_RESTART = [BAAS] + [RUNNING] * 121

    def test_slow_to_come_back_after_the_restart(self):
        done = every(2, NAMES[:2])
        done.update(every(2, NAMES[2:], offset=28))
        rep = self.play(self.BEFORE_RESTART + [BAAS] * 40 + [RUNNING] * 120 + [[]], events=schedule(done))
        self.assertEqual(self.tasks(rep), [(name, R.OK) for name in NAMES])
        self.assertEqual(rep.notes[0], ("note.baas_restarted", {"task": "日程"}))

    def test_never_comes_back_after_the_restart(self):
        rep = self.play(self.BEFORE_RESTART + [BAAS] * 400, events=schedule(every(2, NAMES[:2])))
        self.assertEqual(self.tasks(rep)[2], ("日程", R.FAIL))
        self.assertEqual(rep.notes, [("note.baas_stuck_at", {"task": "日程"})])
        self.assertTrue(runner.needs_retry(rep))   # later, with the game started afresh

    def test_going_round_in_circles_at_the_first_daily_twice(self):
        # 28 Nov: after an account transfer, BAAS kept moving in 竞技场 without finishing it,
        # before and after being started again
        rep = self.play([BAAS] + [RUNNING] * 1000, events=schedule({}))
        self.assertEqual(self.tasks(rep)[:2], [("竞技场", R.FAIL), ("咖啡厅", R.FAIL)])
        # 竞技场 left for the day; BAAS then went round in circles at 咖啡厅 until the hour was up
        self.assertEqual(rep.notes, [("note.baas_passed", {"task": "竞技场"}),
                                     ("note.baas_stuck_at", {"task": "咖啡厅"})])
        self.assertEqual((len(self.starts), self.taps), (4, []))
        self.assertEqual(self.game.stalled, 0)

    def test_stuck_early_leaves_the_rest_not_run(self):
        rep = self.play([BAAS] + [RUNNING] * 1000, frozen_from=5 * MIN,
                        events=schedule(every(2, NAMES[:2])))
        # 日程 is left after the second time; BAAS then stops at 查收邮箱 twice as well, and
        # with two of them on one morning the run gives up
        self.assertEqual(self.tasks(rep)[:5], [("竞技场", R.OK), ("咖啡厅", R.OK), ("日程", R.FAIL),
                                               ("查收邮箱", R.FAIL), ("悬赏通缉", R.SKIPPED)])
        self.assertEqual(rep.notes, [("note.baas_passed", {"task": "日程"}),
                                     ("note.baas_stuck_twice", {"task": "查收邮箱"})])
        self.assertEqual(len(self.starts), 4)

    def test_baas_gave_up_on_a_daily(self):
        # BAAS stops by itself when a daily fails three times
        rep = self.play([BAAS] + [RUNNING] * 100 + [[]], events=schedule(every(2, NAMES[:4])))
        self.assertEqual(self.tasks(rep)[4], ("悬赏通缉", R.FAIL))
        self.assertEqual(rep.notes, [("note.baas_stopped_at", {"task": "悬赏通缉"})])
        self.assertTrue(runner.needs_retry(rep))

    def test_second_attempt_does_the_rest(self):
        rep = self.play([BAAS] + [RUNNING] * 60 + [[]],
                        events=schedule({"收集奖励": 3 * MIN}, already=NAMES[:-1]))
        self.assertEqual(self.tasks(rep), [(n, R.ALREADY) for n in NAMES[:-1]] + [("收集奖励", R.OK)])
        self.assertEqual(R.outcome(rep), "ok")

    def test_nothing_due_and_baas_left_at_once(self):
        # e.g. BAAS was run by hand earlier: not a warning any more, the record says so
        rep = self.play([BAAS, []], events=schedule({}, already=NAMES))
        self.assertEqual(self.tasks(rep), [(n, R.ALREADY) for n in NAMES])
        self.assertEqual(rep.notes, [])
        self.assertEqual(R.outcome(rep), "ok")

    def test_baas_left_at_once_with_dailies_due(self):
        rep = self.play([BAAS, []], events=schedule({}))
        self.assertEqual(self.tasks(rep), [("baas", R.FAIL)])
        self.assertEqual(rep.notes, [("note.baas_closed_with_dailies", {"count": len(NAMES)})])
        self.assertTrue(runner.needs_retry(rep))

    def test_baas_never_starts_its_tasks(self):
        rep = self.play([BAAS], events=schedule({}))
        self.assertEqual(self.tasks(rep), [("baas", R.FAIL)])
        self.assertEqual(rep.notes[0][0], "note.baas_not_started")

    def test_stopped_by_the_player(self):
        # 27 Nov, 18:45: stopped during 竞技场; the report said only "BAAS dailies: not run"
        with self.assertRaises(bluearchive.StopRequested) as caught:
            self.play([BAAS] + [RUNNING] * 1000, events=schedule(every(2, NAMES[1:3]), already=NAMES[3:5]),
                      stop_at=7 * MIN)
        rep = caught.exception.report
        self.assertEqual(self.tasks(rep), [("竞技场", R.SKIPPED), ("咖啡厅", R.OK), ("日程", R.OK),
                                           ("查收邮箱", R.ALREADY), ("悬赏通缉", R.ALREADY),
                                           ("普通关清体力", R.SKIPPED), ("自动制造", R.SKIPPED),
                                           ("收集奖励", R.SKIPPED)])

    def test_stopped_with_no_record(self):
        with self.assertRaises(bluearchive.StopRequested) as caught:
            self.play([BAAS] + [RUNNING] * 1000, stop_at=3 * MIN)
        self.assertEqual(self.tasks(caught.exception.report), [("baas", R.SKIPPED)])

    def test_stuck_at_different_dailies(self):
        # started again twice already: the third time it ends, and runs again later
        rep = R.GameReport("bluearchive")
        results = [(n, R.OK) for n in NAMES[:5]] + [("普通关清体力", R.FAIL), ("自动制造", R.SKIPPED),
                                                    ("收集奖励", R.SKIPPED)]
        bluearchive.BlueArchive.judge_dailies(rep, results, "stalled", 50, ["日程", "悬赏通缉"], None)
        self.assertEqual([k for k, _ in rep.notes],
                         ["note.baas_restarted", "note.baas_restarted", "note.baas_stuck_at"])
        self.assertTrue(runner.needs_retry(rep))

    def test_texts_exist(self):
        from gachashift.i18n import STRINGS
        for lang in ("en", "zh"):
            for key in ("note.baas_stuck_at", "note.baas_stopped_at", "note.baas_closed_with_dailies",
                        "note.baas_passed",
                        "note.baas_restarted", "note.baas_stuck_twice", "compact.restarted"):
                self.assertIn(key, STRINGS[lang], (lang, key))


class EventFilesTest(unittest.TestCase):
    def test_config_that_runs_on_startup(self):
        with tempfile.TemporaryDirectory() as baas:
            for name, autostart in (("jp", True), ("global", False)):
                folder = os.path.join(baas, "config", name)
                os.makedirs(folder)
                with open(os.path.join(folder, "config.json"), "w", encoding="utf-8") as f:
                    json.dump({"autostart": autostart}, f)
                with open(os.path.join(folder, "event.json"), "w", encoding="utf-8") as f:
                    json.dump(dailies({}), f, ensure_ascii=False)
            paths = bluearchive.event_paths(baas)
            self.assertEqual(paths, [os.path.join(baas, "config", "jp", "event.json")])
            self.assertEqual(len(bluearchive.read_events(paths + ["missing.json"])[paths[0]]),
                             len(NAMES) + 2)

    def test_daily_turned_off_for_the_run_and_back_on(self):
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "event.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(dailies({}), f, ensure_ascii=False, indent=2)
            with mock.patch.object(bluearchive, "app_dir", lambda: root):
                found = bluearchive.read_events([path])
                self.assertTrue(bluearchive.skip_daily(found, "日程"))
                self.assertFalse(bluearchive.skip_daily(found, "no such daily"))
                events = {e["event_name"]: e for e in bluearchive.read_events([path])[path]}
                self.assertFalse(events["日程"]["enabled"])
                self.assertTrue(events["咖啡厅"]["enabled"])
                self.assertFalse(events["总力战"]["enabled"])        # the player's own choice
                self.assertTrue(os.path.exists(os.path.join(root, bluearchive.SKIPPED_FILE)))
                # BAAS moves the dailies on meanwhile; turning it back on keeps that
                data = json.load(open(path, encoding="utf-8"))
                data[-1]["next_tick"] = 123
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(data, f, ensure_ascii=False, indent=2)
                bluearchive.restore_skipped()
                events = {e["event_name"]: e for e in bluearchive.read_events([path])[path]}
                self.assertTrue(events["日程"]["enabled"])
                self.assertFalse(events["总力战"]["enabled"])
                self.assertEqual(events[NAMES[-1]]["next_tick"], 123)
                self.assertFalse(os.path.exists(os.path.join(root, bluearchive.SKIPPED_FILE)))
                with open(path, encoding="utf-8") as f:
                    self.assertIn('\n  {\n    "', f.read())    # written the way BAAS writes it
                bluearchive.restore_skipped()   # nothing left to do


class AfterStopTest(unittest.TestCase):
    def test_no_update_looked_for_after_a_stop(self):
        # 27 Nov, 18:45: right after Stop, the cleanup found the launcher open and went
        # looking for an update to click
        from gachashift.games import base
        game = bluearchive.BlueArchive({"launcher_path": "C:/BA/launcher.exe"})
        game.updater = mock.Mock()
        running = {"launcher.exe"}
        with mock.patch.object(base, "process_running", lambda name: name in running):
            with mock.patch.object(base, "stop_requested", lambda: True):
                game.check_launcher()
            game.updater.start_in_run.assert_not_called()
            with mock.patch.object(base, "stop_requested", lambda: False):
                game.check_launcher()
            game.updater.start_in_run.assert_called_once_with(game)


class RetryWordingTest(unittest.TestCase):
    def test_stuck_partway_is_retried_and_says_so(self):
        import copy
        from gachashift.config import DEFAULT_CONFIG
        attempts = []

        class Fake(Game):
            id = "bluearchive"

            def run(self):
                attempts.append(1)
                rep = self.new_report()
                rep.add("baas", R.PARTIAL)
                rep.note("note.baas_stopped_after_work", minutes=4 if len(attempts) == 1 else 11)
                return rep

        cfg = copy.deepcopy(DEFAULT_CONFIG)
        for gid in cfg["games"]:
            cfg["games"][gid] = {"enabled": gid == "bluearchive", "days": list(range(7))}
        lines = []
        with mock.patch.object(runner, "ordered", lambda cfg: [Fake]):
            reports, _ = runner.run_games(cfg, None, "en", {"mute": False}, lines.append)
        self.assertEqual(len(attempts), 2)
        self.assertIn("got stuck partway", lines[-1])
        notes = [key for key, _ in reports[0].notes]
        self.assertEqual(notes, ["note.baas_stopped_after_work", "note.retried_rest"])
        self.assertEqual(R.outcome(reports[0]), "warn")
        self.assertEqual(R.actions(reports[0], "en"), [])   # not "nothing got done"


if __name__ == "__main__":
    unittest.main()
