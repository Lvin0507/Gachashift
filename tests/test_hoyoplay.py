"""Genshin's and Star Rail's updates in HoYoPlay ("Update games first")."""

import pathlib
import tempfile
import unittest
from unittest import mock

from gachashift import hoyoplay, news, updater

from gachashift.games.genshin import Genshin
from gachashift.games.starrail import StarRail
from gachashift.i18n import STRINGS

PICTURE = ([(20, 20, 20)] * (48 * 27), 48, 27)
YELLOW = (255, 217, 41)


def page(*boxes):
    """HoYoPlay's page at 480x270 with yellow boxes (left, top, right, bottom), as laid out in
    the player's pictures of Star Rail 4.8 (23 Dec 2026)."""
    return [YELLOW if any(l <= x < r and t <= y < b for l, t, r, b in boxes) else (20, 20, 20)
            for y in range(270) for x in range(480)], 480, 270


UPDATE_GAME = page((345, 226, 433, 247))      # "Update Game" and "Start Game" look the same
DOWNLOADING = page((352, 258, 372, 266))      # the button is dark; something yellow in the art


class LeftOpenTest(unittest.TestCase):
    """A HoYoPlay the player left open is closed before a full run, unless it is at work."""

    def close(self, open_=True, writes=0, reads=0, changed_ago=10 ** 6, opened_ago=10 ** 5, closes=True):
        clock, closed, lines, used = [5000.0], [], [], [0, 0]

        def sleep(seconds):
            clock[0] += seconds
            used[0] += reads * seconds
            used[1] += writes * seconds
        result = hoyoplay.close_if_idle(
            ["D:/Genshin", "", "D:/StarRail"], log=lines.append, sleep=sleep, clock=lambda: clock[0],
            usage=lambda: {1: tuple(used)}, state=lambda folder: (10, 100, clock[0] - changed_ago),
            running=lambda exe: open_ and not (closed and closes), close=closed.append,
            opened=lambda: 5000.0 - opened_ago)
        return result, closed, lines

    def test_idle_is_closed(self):
        result, closed, lines = self.close()
        self.assertEqual(result, "closed")
        self.assertEqual(closed, [["HYP.exe", "hyphelper.exe"]])
        self.assertIn("closing it", lines[-1])

    def test_not_open_is_nothing(self):
        self.assertEqual(self.close(open_=False), (None, [], []))

    def test_downloading_is_never_closed(self):
        result, closed, _ = self.close(writes=6_000_000)
        self.assertEqual((result, closed), ("busy", []))

    def test_checking_the_files_is_never_closed(self):
        result, closed, _ = self.close(reads=50_000_000)   # reads the whole game, writes nothing
        self.assertEqual((result, closed), ("busy", []))

    def test_a_file_changed_a_moment_ago_is_never_closed(self):
        # an update can do nothing for minutes between two of its steps
        result, closed, _ = self.close(changed_ago=5 * 60)
        self.assertEqual((result, closed), ("busy", []))

    def test_one_that_cannot_be_closed_is_said(self):
        result, closed, lines = self.close(closes=False)
        self.assertEqual(result, "open")
        self.assertIn("couldn't be closed", lines[-1])

    def test_what_it_writes_as_it_opens_is_not_work(self):
        # opened 5 min ago, and config.ini written 3 s later
        result, closed, _ = self.close(changed_ago=297, opened_ago=300)
        self.assertEqual(result, "closed")

    def test_only_a_full_run_closes_it(self):
        import tests
        from gachashift import runner
        calls = []
        cfg = {"games": {"genshin": {"game_path": "D:/G/GenshinImpact.exe"}, "starrail": {}}}
        with mock.patch.object(hoyoplay, "close_if_idle", lambda folders, log: calls.append(folders)):
            self.assertIsNone(tests.REAL_CLOSE_IDLE_HOYOPLAY(cfg, lambda text: None))   # not open
        self.assertEqual(calls, [["D:/G"]])
        source = pathlib.Path(runner.__file__).read_text(encoding="utf-8")
        self.assertIn("if not only:\n                    told = close_idle_hoyoplay(cfg, log)", source)

    def test_the_report_says_what_was_done_with_it(self):
        import tests
        from gachashift import report as R
        for result, key in (("closed", "note.hyp_closed"), ("busy", "note.hyp_busy"),
                            ("open", "note.hyp_not_closed")):
            with mock.patch.object(hoyoplay, "close_if_idle", lambda folders, log: result):
                rep = tests.REAL_CLOSE_IDLE_HOYOPLAY({"games": {}}, lambda text: None)
            self.assertEqual((rep.game, rep.notes), ("system", [(key, {})]))
            for lang in ("en", "zh"):
                self.assertIn(key, STRINGS[lang])
                self.assertIn("HoYoPlay", R.render_all([rep], lang))
            # closing an idle one is only told; the others are worth a look
            self.assertEqual(R.card_colour([rep]) == R.CARD_OK, result == "closed")

    def test_a_run_with_it_closed_puts_the_note_on_top(self):
        import copy
        from gachashift import report as R
        from gachashift import runner
        from gachashift.config import DEFAULT_CONFIG
        told = R.GameReport("system")
        told.note("note.hyp_closed")
        game = R.GameReport("genshin")
        game.add("commissions", R.OK)
        cfg = copy.deepcopy(DEFAULT_CONFIG)
        with mock.patch.multiple(runner, close_idle_hoyoplay=lambda cfg, log: told,
                                 run_games=lambda *a, **k: ([game], False), wait_for_unlock=lambda: True,
                                 save_last_results=lambda r: None, save_game_runs=lambda r: None,
                                 mark_new_tasks=lambda r: None, unfinished_run=lambda: None), \
                mock.patch("gachashift.busy.someone_here", lambda o, **kw: []), \
                mock.patch.object(runner, "running_file") as running, \
                mock.patch.object(runner, "prune_screenshots", lambda: None), \
                mock.patch.object(runner, "screenshot_folder", lambda: "shots"):
            running.return_value.write_text = lambda text: None
            running.return_value.unlink = lambda: None
            reports = runner.run_all(cfg, allow_shutdown=False, send=False, log=lambda m: None)
        self.assertEqual([r.game for r in reports], ["system", "genshin"])
        self.assertEqual(reports[0].notes, [("note.hyp_closed", {})])


class Launcher:
    """HoYoPlay as the update sees it: a clock, a window, and a download that starts with the
    click that `starts_on` names and takes `seconds`."""

    def __init__(self, starts_on=1, seconds=1800, pause_at=None, window=True, starts_game=False,
                 already=False, unpacks=0):
        self.now, self.version = 0.0, "7.2.0"
        self.starts_on, self.left, self.pause_at = starts_on, seconds, pause_at
        self.has_window, self.starts_game = window, starts_game
        self.downloading, self.clicks, self.opened, self.closed = already, 0, [], 0
        self.unpacks, self.finished_at = unpacks, None
        self.pictures = [PICTURE]   # by the number of clicks so far
        self.written, self.game_exes = 0, ("GenshinImpact.exe",)

    def update(self, **more):
        return hoyoplay.HoyoUpdate("genshin", "7.3.0", lambda: self.version, "D:/HoYoPlay/launcher.exe",
                                   screen=self, clock=lambda: self.now, sleep=self.sleep,
                                   usage=lambda: {1: (0, self.written)}, close=self.close,
                                   run=lambda command, cwd: self.opened.append(command), **more)

    def sleep(self, seconds):
        self.now += seconds
        if self.downloading and self.left > 0:
            self.left -= seconds
            self.written += 6_000_000 * seconds
            if self.pause_at and self.left <= self.pause_at:
                self.downloading, self.pause_at = False, None
            if self.left <= 0:
                self.version, self.downloading = "7.3.0", False
        elif self.version == "7.3.0" and self.unpacks > 0:   # more, after the version is written
            self.unpacks -= seconds
            self.written += 6_000_000 * seconds
            self.finished_at = self.now

    def close(self):
        self.closed += 1

    # --- the screen ---
    def window(self, restore=False):
        return 7 if self.has_window else None

    def pids(self):
        return {1} if self.has_window else set()

    def front(self, hwnd):
        return True

    def mouse_away(self, hwnd):
        pass

    def picture(self, hwnd):
        return self.pictures[min(self.clicks, len(self.pictures) - 1)]

    def dialogs(self, hwnd):
        return []

    def enter(self, hwnd):
        pass

    def minimize(self, hwnd):
        pass

    def click(self, hwnd, x, y):
        self.clicks += 1
        if self.clicks >= self.starts_on:
            self.downloading = not self.downloading   # clicked while downloading: paused

    def game_running(self):
        return self.starts_game and self.clicks > 0


class HoyoUpdateTest(unittest.TestCase):
    def test_updated(self):
        hyp = Launcher()
        update = hyp.update()
        self.assertEqual(update.begin(), "downloading")
        self.assertEqual(hyp.opened, [["D:/HoYoPlay/launcher.exe", "--game=hk4e_global"]])
        self.assertEqual(update.wait(), "done")
        self.assertEqual((hyp.clicks, hyp.closed), (1, 1))
        self.assertEqual(update.wait(), "done")   # asked again: nothing more happens
        self.assertEqual(hyp.closed, 1)

    def test_already_downloading_is_not_clicked(self):
        hyp = Launcher(already=True)
        update = hyp.update()
        self.assertEqual(update.begin(), "downloading")
        self.assertEqual((update.wait(), hyp.clicks), ("done", 0))

    def test_first_click_did_nothing(self):
        hyp = Launcher(starts_on=2)
        self.assertEqual(hyp.update().begin(), "downloading")
        self.assertEqual(hyp.clicks, 2)

    def test_never_starts(self):
        hyp = Launcher(starts_on=99)
        self.assertEqual(hyp.update().begin(), "hint.update_no_progress")
        self.assertEqual((hyp.clicks, hyp.closed), (2, 1))
        self.assertEqual(Launcher(window=False).update().begin(), "hint.update_no_window")

    def test_the_button_in_the_players_pictures(self):
        update = Launcher().update()
        self.assertEqual(update._button(UPDATE_GAME)[1], "seen")
        self.assertEqual(update._button(DOWNLOADING), (hoyoplay.BUTTON, "gone"))

    def test_a_button_that_turned_dark_is_not_clicked_again(self):
        hyp = Launcher(starts_on=99)      # nothing read or written yet: slow to get going
        hyp.pictures = [UPDATE_GAME, DOWNLOADING]
        self.assertEqual(hyp.update().begin(), "downloading")
        self.assertEqual(hyp.clicks, 1)
        hyp = Launcher(starts_on=2)       # still there: the click didn't take
        hyp.pictures = [UPDATE_GAME]
        self.assertEqual(hyp.update().begin(), "downloading")
        self.assertEqual(hyp.clicks, 2)

    def test_the_check_before_the_version_is_written(self):
        # Star Rail 4.8: 7 minutes of reading, no file changed, config.ini last
        hyp, read = Launcher(), [0]
        update = hyp.update()
        update.usage = lambda: {1: (read[0], 0)}
        end = 420

        def sleep(seconds):
            hyp.now += seconds
            if hyp.now <= end:
                read[0] += 300_000_000 * seconds
            else:
                hyp.version = "7.3.0"
        update.sleep = sleep
        update.begun = True
        self.assertEqual((update.wait(), hyp.clicks), ("done", 0))
        self.assertGreater(hyp.now, end)

    def test_the_click_started_the_game(self):
        hyp = Launcher(starts_on=99, starts_game=True)
        with mock.patch("gachashift.system.kill") as kill:
            self.assertEqual(hyp.update().begin(), "hint.update_no_progress")
        kill.assert_called_once()

    def test_paused_halfway_is_clicked_again(self):
        hyp = Launcher(seconds=1800, pause_at=900)
        update = hyp.update()
        update.begin()
        self.assertEqual((update.wait(), hyp.clicks), ("done", 2))

    def test_still_at_work_after_the_version_is_written(self):
        hyp = Launcher(unpacks=600)
        update = hyp.update()
        update.begin()
        self.assertEqual(update.wait(), "done")
        self.assertLessEqual(hyp.unpacks, 0)
        self.assertGreaterEqual(hyp.now - hyp.finished_at, hoyoplay.QUIET)

    def test_files_changing_in_the_folder_count_as_work(self):
        hyp, files = Launcher(starts_on=99), [0]
        update = hyp.update(folder=lambda: files[0])
        update.busy()
        hyp.sleep(10)
        self.assertFalse(update.busy())
        hyp.sleep(10)
        files[0] = 1
        self.assertTrue(update.busy())

    def test_the_helpers_that_draw_the_window_do_not_count(self):
        def process(pid, name, written, children=()):
            p = mock.Mock(pid=pid, info={"name": name})
            p.name.return_value = name
            p.io_counters.return_value = mock.Mock(read_bytes=0, write_bytes=written)
            p.children.return_value = list(children)
            return p
        hyp = process(1, "HYP.exe", 5, [process(2, "HYPHelper.exe", 9), process(3, "HYPWorker.exe", 7)])
        with mock.patch.object(hoyoplay.psutil, "process_iter", lambda attrs: [hyp]):
            self.assertEqual(hoyoplay.transferred(), {1: (0, 5), 3: (0, 7)})

    def test_the_run_has_to_end(self):
        hyp = Launcher(seconds=10 ** 5)
        update = hyp.update()
        update.begin()
        self.assertEqual(update.wait(until=3600), updater.RUN_ENDING)
        self.assertEqual(hyp.closed, 0)   # left to go on

    def test_queued_starts_at_its_turn(self):
        hyp = Launcher()
        update = hyp.update()
        update.queue()
        self.assertEqual((update.group, hyp.opened), ("", []))
        self.assertEqual(update.wait(), "done")
        self.assertEqual(len(hyp.opened), 1)

    def test_queued_with_no_time_left(self):
        hyp = Launcher()
        update = hyp.update()
        update.queue()
        self.assertEqual(update.wait(until=0), updater.RUN_ENDING)
        self.assertEqual((hyp.opened, hyp.closed), ([], 0))

    def test_a_question_is_looked_for_only_after_a_click_did_nothing(self):
        for starts_on, answered in ((1, 0), (2, 1)):
            update = Launcher(starts_on=starts_on).update()
            with mock.patch.object(update, "_confirm") as confirm:
                self.assertEqual(update.begin(), "downloading")
            self.assertEqual(confirm.call_count, answered)

    def test_the_players_download_is_only_watched(self):
        hyp = Launcher(already=True, seconds=1800, pause_at=900)
        self.assertEqual(hyp.update(watch_only=True).wait(), "hint.update_stuck")
        self.assertEqual((hyp.clicks, hyp.closed), (0, 0))


class CheckTest(unittest.TestCase):
    def check(self, open_before=False, started="downloading", busy=False, outdated=("7.2.0", "7.3.0")):
        updates = updater.Updates(log=lambda text: None)
        games = [Genshin({"game_path": "D:/g/GenshinImpact.exe"}), StarRail({"game_path": "D:/s/StarRail.exe"})]
        with mock.patch.object(hoyoplay, "launcher_path", lambda: "D:/HoYoPlay/launcher.exe"), \
                mock.patch.object(news, "client_outdated", lambda gid, path: outdated), \
                mock.patch("gachashift.system.opened_before", lambda name: open_before), \
                mock.patch.object(hoyoplay.HoyoUpdate, "_under_way", lambda self, looks: busy), \
                mock.patch.object(hoyoplay.HoyoUpdate, "begin", lambda self: started):
            for game in games:
                updates.hoyoplay_check(game)
        return updates

    def test_the_version_before_is_kept_for_the_report(self):
        updates = self.check()
        self.assertEqual({(u.was, u.target) for u in updates.pending.values()}, {("7.2.0", "7.3.0")})

    def test_one_at_a_time(self):
        updates = self.check()
        self.assertEqual({g: u.group for g, u in updates.pending.items()}, {"genshin": "hyp.exe", "starrail": ""})

    def test_not_started(self):
        updates = self.check(started="hint.update_no_progress")
        self.assertEqual(updates.pending, {})
        self.assertEqual(updates.failed["genshin"], "hint.update_no_progress")

    def test_not_asked_again_at_its_turn(self):
        updates = self.check(started="hint.update_no_progress")
        game = Genshin({"game_path": "D:/g/GenshinImpact.exe"})
        with mock.patch.object(news, "client_outdated", side_effect=AssertionError):
            self.assertIsNone(updates.hoyoplay_check(game))              # failed before the run
            self.assertIsNone(self.check().hoyoplay_check(game))         # already updating

    def test_the_players_launcher(self):
        self.assertEqual(self.check(open_before=True).failed["genshin"], "hint.update_hyp_open")
        self.assertTrue(self.check(open_before=True, busy=True).pending["genshin"].watch_only)
        for lang in ("en", "zh"):
            self.assertIn("hint.update_hyp_open", STRINGS[lang])

    def test_nothing_new(self):
        updates = self.check(outdated=None)
        self.assertEqual((updates.pending, updates.failed), ({}, {}))

    def test_zzz_waits_for_a_shared_launcher(self):
        from gachashift.games.zzz import ZenlessZoneZero
        updates = self.check()
        zzz = ZenlessZoneZero({"client": "steam", "launcher_exe": "HYP.exe"})
        self.assertIs(updates.blocking(zzz), updates.pending["genshin"])


class PathTest(unittest.TestCase):
    def test_folder_state(self):
        with tempfile.TemporaryDirectory() as folder:
            before = hoyoplay.folder_state(folder)
            (pathlib.Path(folder) / "data").mkdir()
            (pathlib.Path(folder) / "data" / "a.pak").write_bytes(b"12345")
            after = hoyoplay.folder_state(folder)
        self.assertEqual((before, after[:2]), ((0, 0, 0), (1, 5)))
        self.assertEqual(hoyoplay.folder_state("D:/nowhere"), (0, 0, 0))

    def test_installed_version(self):
        with tempfile.TemporaryDirectory() as folder:
            (pathlib.Path(folder) / "config.ini").write_text("[General]\ngame_version=7.3.0\nwpf_version=7.3.0.9\n")
            self.assertEqual(news.installed_version(pathlib.Path(folder) / "GenshinImpact.exe"), "7.3.0")
        self.assertIsNone(news.installed_version("D:/nowhere/GenshinImpact.exe"))

    def test_no_path_no_check(self):
        for game in (Genshin({}), StarRail({}), Genshin({"game_path": "D:/g/YuanShen.exe"})):
            self.assertIsNone(game.client_outdated())


if __name__ == "__main__":
    unittest.main()
