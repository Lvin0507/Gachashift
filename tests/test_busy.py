import unittest
from unittest import mock

from gachashift import busy
from gachashift.system import StopRequested

MIN = 60


class FakeTeller:
    def __init__(self):
        self.choice = None
        self.waits, self.skips, self.closed = [], [], False

    def waiting(self, reasons, next_look, latest):
        self.waits.append((tuple(reasons), next_look, latest))

    def skipped(self, reasons, by_hand=False):
        self.skips.append((tuple(reasons), by_hand))

    def close(self):
        self.closed = True


class Morning:
    """A scheduled run at time 0 with someone at the PC as `present` says (seconds -> reasons)."""

    def __init__(self, present, answers=(), **options):
        self.cfg = {"options": dict(busy.DEFAULTS, **options)}
        self.now = 0.0
        self.present = present
        self.answers = list(answers)
        self.asked = []
        self.teller = FakeTeller()

    def look(self, o):
        return self.present(self.now)

    def ask(self, lang, o, latest, at_latest):
        self.asked.append((self.now, at_latest))
        self.now += o["busy_countdown"]
        return self.answers.pop(0) if self.answers else None

    def wait(self, seconds):
        self.now += seconds

    def run(self):
        return busy.wait_for_free_pc(self.cfg, "en", log=lambda m: None, clock=lambda: self.now,
                                     wait=self.wait, look=self.look, ask=self.ask, teller=self.teller)


class DecideTest(unittest.TestCase):
    def test_nobody_there_starts_at_once(self):
        m = Morning(lambda now: [])
        self.assertEqual(m.run(), (busy.START, 0))
        self.assertEqual(m.asked, [])

    def test_switched_off_never_looks(self):
        m = Morning(lambda now: ["input"], busy_check=False)
        self.assertEqual(m.run(), (busy.START, 0))

    def test_answers_are_followed(self):
        for answer in (busy.START, busy.SKIP):
            m = Morning(lambda now: ["input"], answers=[answer])
            self.assertEqual(m.run()[0], answer)
        self.assertEqual(m.teller.skips, [(("input",), False)])

    def test_no_answer_waits_then_starts_once_nobody_is_there(self):
        # typing at 4 am, then off to bed around 4:30
        m = Morning(lambda now: ["input"] if now < 30 * MIN else [])
        choice, waited = m.run()
        self.assertEqual(choice, busy.START)
        self.assertGreaterEqual(waited, 30 * MIN)
        self.assertEqual(len(m.teller.waits), 2)       # 0:01 and 0:16 looks, then 0:31 free
        self.assertTrue(m.teller.closed)

    def test_full_screen_is_never_asked(self):
        # playing a full-screen game: no window that could pull them out of it
        m = Morning(lambda now: ["input", "fullscreen"] if now < 20 * MIN else [])
        self.assertEqual(m.run()[0], busy.START)
        self.assertEqual(m.asked, [])
        self.assertEqual(len(m.teller.waits), 2)

    def test_leaving_full_screen_gets_the_question(self):
        # the game is closed but they're still at the PC: now they can be asked
        m = Morning(lambda now: ["input", "fullscreen"] if now < 10 * MIN else ["input"],
                    answers=[busy.START])
        self.assertEqual(m.run()[0], busy.START)
        self.assertEqual(len(m.asked), 1)
        self.assertGreaterEqual(m.asked[0][0], 10 * MIN)

    def test_someone_who_never_stops_gets_asked_at_the_latest_time(self):
        # working through the night: never more than three hours late, asked once more then
        m = Morning(lambda now: ["input"])
        choice, waited = m.run()
        self.assertEqual(choice, busy.START)
        self.assertTrue(m.asked[-1][1])                  # the last question was at the latest time
        self.assertLess(waited, 3 * 60 * MIN + 5 * MIN)

    def test_at_the_latest_time_full_screen_still_starts(self):
        m = Morning(lambda now: ["fullscreen"], busy_latest_hours=1)
        choice, waited = m.run()
        self.assertEqual(choice, busy.START)
        self.assertGreaterEqual(waited, 60 * MIN)

    def test_at_the_latest_time_can_skip(self):
        m = Morning(lambda now: ["sound"], busy_latest_hours=1, busy_at_latest="skip")
        self.assertEqual(m.run()[0], busy.SKIP)

    def test_no_answer_can_start_or_skip(self):
        m = Morning(lambda now: ["input"], busy_no_answer="start")
        self.assertEqual(m.run()[0], busy.START)
        m = Morning(lambda now: ["input"], busy_no_answer="skip")
        self.assertEqual(m.run()[0], busy.SKIP)

    def test_latest_zero_means_ask_once(self):
        m = Morning(lambda now: ["input"], busy_latest_hours=0)
        self.assertEqual(m.run()[0], busy.START)
        self.assertEqual(len(m.asked), 1)

    def test_tray_menu_choice_while_waiting(self):
        m = Morning(lambda now: ["fullscreen"])
        real_wait = m.wait

        def wait(seconds):
            real_wait(seconds)
            if m.now >= 3 * MIN:
                m.teller.choice = busy.SKIP
        m.wait = wait
        self.assertEqual(m.run()[0], busy.SKIP)
        self.assertEqual(m.teller.skips, [(("fullscreen",), True)])

    def test_stop_keys_while_waiting_skip_today(self):
        m = Morning(lambda now: ["sound"])

        def wait(seconds):
            raise StopRequested()
        m.wait = wait
        with mock.patch.object(busy, "clear_stop") as cleared:
            self.assertEqual(m.run()[0], busy.SKIP)
        cleared.assert_called_once()
        self.assertTrue(m.teller.closed)


class SignalsTest(unittest.TestCase):
    def options(self, **more):
        return dict(busy.DEFAULTS, **more)

    def test_each_signal(self):
        look = lambda **kw: busy.someone_here(self.options(**kw.pop("o", {})), **kw)  # noqa: E731
        self.assertEqual(look(idle=lambda: 30, full=lambda: False, sound=lambda: False), ["input"])
        self.assertEqual(look(idle=lambda: 600, full=lambda: True, sound=lambda: False), ["fullscreen"])
        self.assertEqual(look(idle=lambda: 600, full=lambda: False, sound=lambda: True), ["sound"])
        self.assertEqual(look(idle=lambda: 600, full=lambda: False, sound=lambda: False), [])

    def test_signals_can_be_turned_off(self):
        o = self.options(busy_input_minutes=0, busy_fullscreen=False, busy_sound=False)
        self.assertEqual(busy.someone_here(o, idle=lambda: 0, full=lambda: True, sound=lambda: True), [])

    def test_unreadable_signals_mean_nobody(self):
        def broken():
            raise OSError("no session")
        self.assertEqual(busy.someone_here(self.options(), idle=broken, full=lambda: False,
                                           sound=lambda: False), [])
        with mock.patch("ctypes.windll", None, create=True):
            self.assertFalse(busy.fullscreen_running())
        self.assertFalse(busy.sound_playing(sleep=lambda s: None))

    def windows_says(self, state, window):
        shell32 = mock.Mock()

        def query(ref):
            ref._obj.value = state
            return 0
        shell32.SHQueryUserNotificationState.side_effect = query
        with mock.patch("ctypes.windll", mock.Mock(shell32=shell32), create=True):
            return busy.fullscreen_running(foreground=lambda: window)

    def test_full_screen_states(self):
        game = ("UnityWndClass", "Endfield.exe", True)
        for state, expected in ((1, False), (2, "Endfield.exe"), (3, "Endfield.exe"), (4, True), (5, False)):
            self.assertEqual(self.windows_says(state, game), expected, state)

    def test_busy_but_nothing_full_screen(self):
        # 4 Dec 2026, 04:00: Windows said busy with an empty desktop
        for window in (None, ("WorkerW", "explorer.exe", True), ("Progman", "explorer.exe", True),
                       ("Windows.UI.Core.CoreWindow", "LockApp.exe", True),
                       ("UnityWndClass", "wallpaper64.exe", True),
                       ("Chrome_WidgetWin_1", "chrome.exe", False)):
            self.assertFalse(self.windows_says(2, window), window)
        self.assertEqual(self.windows_says(2, ("Chrome_WidgetWin_1", "chrome.exe", True)), "chrome.exe")
        self.assertTrue(self.windows_says(2, ("SDL_app", "", True)))

    def test_sound_named(self):
        self.assertEqual(busy.loudest([("", 0.5), ("chrome.exe", 0.02), ("Spotify.exe", 0.3),
                                       ("Discord.exe", 0.0)]), "Spotify.exe")
        self.assertEqual(busy.loudest([("", 0.5)]), "")   # only Windows' own sounds
        reasons = busy.someone_here(self.options(), idle=lambda: 600, full=lambda: False,
                                    sound=lambda: "Spotify.exe")
        self.assertEqual(reasons, ["sound:Spotify.exe"])
        self.assertEqual(busy.why_text("zh", reasons), "Spotify.exe 在发出声音")
        self.assertEqual(busy.why_text("en", ["input", "sound"]), "keyboard or mouse in use, sound is playing")

    def test_program_named_in_the_message(self):
        o = self.options()
        reasons = busy.someone_here(o, idle=lambda: 600, full=lambda: "StarRail.exe", sound=lambda: False)
        self.assertEqual(reasons, ["fullscreen:StarRail.exe"])
        self.assertEqual(busy.why_text("en", reasons), "StarRail.exe is full screen")
        self.assertEqual(busy.why_text("zh", reasons + ["sound"]), "StarRail.exe 全屏中、在播放声音")
        self.assertTrue(busy.is_fullscreen("fullscreen") and busy.is_fullscreen(reasons[0]))


class TextsTest(unittest.TestCase):
    def test_texts_exist(self):
        from gachashift.i18n import STRINGS
        for lang in ("en", "zh"):
            for key in ("busy.waiting", "busy.tray", "busy.start_now", "busy.skip_today",
                        "busy.message_waiting", "busy.message_skipped", "busy.message_skipped_by_hand",
                        "busy.why.input", "busy.why.fullscreen", "busy.why.sound",
                        "prompt.then_start", "prompt.then_later", "prompt.then_skip", "prompt.later",
                        "prompt.latest", "note.waited_for_pc", "general.busy"):
                self.assertIn(key, STRINGS[lang], (lang, key))
        self.assertEqual(busy.why_text("en", ["input", "sound"]), "keyboard or mouse in use, sound is playing")


if __name__ == "__main__":
    unittest.main()


class RunAllTest(unittest.TestCase):
    """The scheduled run with the busy check in front of it."""

    def run_all(self, decision):
        import copy
        from gachashift import runner
        from gachashift.config import DEFAULT_CONFIG
        seen = {"ran": False}

        def run_games(*args, **kw):
            seen["ran"] = True
            return [], False
        with mock.patch.multiple(runner, run_games=run_games, wait_for_unlock=lambda: True,
                                 save_last_results=lambda r: None, mark_new_tasks=lambda r: None, unfinished_run=lambda: None,
                                 shutdown=lambda: None), \
                mock.patch("gachashift.busy.wait_for_free_pc", lambda cfg, lang, log: decision), \
                mock.patch.object(runner, "running_file") as running, \
                mock.patch.object(runner, "prune_screenshots", lambda: None), \
                mock.patch.object(runner, "screenshot_folder", lambda: "shots"):
            running.return_value.write_text = lambda text: None
            running.return_value.unlink = lambda: None
            result = runner.run_all(copy.deepcopy(DEFAULT_CONFIG), ask_first=True, send=False,
                                    allow_shutdown=False, log=lambda m: None)
        notes = [key for rep in result for key, _ in rep.notes]
        return result, seen["ran"], notes

    def test_skipped_runs_nothing(self):
        result, ran, _ = self.run_all((busy.SKIP, 120))
        self.assertEqual(result, [])
        self.assertFalse(ran)

    def test_waiting_is_in_the_report(self):
        _, ran, notes = self.run_all((busy.START, 47 * MIN))
        self.assertTrue(ran)
        self.assertIn("note.waited_for_pc", notes)

    def test_no_wait_no_note(self):
        _, ran, notes = self.run_all((busy.START, 0))
        self.assertTrue(ran)
        self.assertNotIn("note.waited_for_pc", notes)
