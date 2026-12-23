"""Finding a launcher's start button in a picture, and clicking it when the saved spot fails."""

import random
import unittest
from unittest import mock

from gachashift import buttonfind, system

W, H = 192, 108


def picture(button=None, colour=(255, 204, 51), decoys=True, seed=1):
    """A launcher-like picture: noisy, colourful art everywhere, a button in the lower right."""
    rnd = random.Random(seed)
    pixels = []
    for y in range(H):
        for x in range(W):
            # art: smooth colour bands with noise, like a game illustration
            base = ((x * 3 + y * 5) % 256, (x * 7) % 256, (y * 11 + 60) % 256)
            pixels.append(tuple(max(0, min(255, c + rnd.randint(-40, 40))) for c in base))

    def fill(x0, y0, x1, y1, rgb):
        for y in range(int(y0 * H), int(y1 * H)):
            for x in range(int(x0 * W), int(x1 * W)):
                pixels[y * W + x] = rgb

    if decoys:
        fill(0.05, 0.05, 0.6, 0.4, (40, 120, 230))   # a big blue sky, but not in the corner
        fill(0.55, 0.62, 0.58, 0.67, (230, 30, 30))   # a small red icon in the corner
        fill(0.6, 0.55, 0.64, 0.95, (30, 200, 90))    # a tall green strip: wrong shape
    if button:
        x0, y0, x1, y1 = button
        fill(x0, y0, x1, y1, colour)
        # white letters in the middle of the button: short strokes with gaps between them
        middle = (y0 + y1) / 2
        x = x0 + 0.03
        while x < x1 - 0.04:
            fill(x, middle - 0.015, x + 0.008, middle + 0.015, (255, 255, 255))
            x += 0.02
    return pixels


def popup(panel=True, button=True, scarf=True):
    """A launcher with a pop-up over it (the Blue Archive launcher's "Reminder", 23 Dec 2026):
    a white panel with a small yellow button, and beside it a bigger flat scrap of the art."""
    pixels = picture(None, decoys=False)

    def fill(x0, y0, x1, y1, rgb):
        for y in range(int(y0 * H), int(y1 * H)):
            for x in range(int(x0 * W), int(x1 * W)):
                pixels[y * W + x] = rgb

    if panel:
        fill(0.35, 0.38, 0.66, 0.63, (255, 255, 255))
    if button:
        fill(0.56, 0.53, 0.64, 0.60, (255, 221, 51))
    if scarf:
        fill(0.66, 0.70, 0.84, 0.80, (40, 140, 255))
    return pixels


class PanelButtonTest(unittest.TestCase):
    def test_the_button_on_the_panel_not_the_bigger_scrap_of_art(self):
        largest = buttonfind.find_button(popup(), W, H, area=(0.15, 0.2, 0.85, 0.92))
        self.assertGreater(largest[1], 0.7)   # the scrap, as before
        found = buttonfind.find_panel_button(popup(), W, H)
        self.assertAlmostEqual(found[0], 0.60, delta=0.02)
        self.assertAlmostEqual(found[1], 0.565, delta=0.02)

    def test_no_panel_no_button(self):
        self.assertIsNone(buttonfind.find_panel_button(popup(panel=False), W, H))
        self.assertIsNone(buttonfind.find_panel_button(popup(button=False), W, H))


class FindTest(unittest.TestCase):
    def test_hoyoplay_like(self):
        found = buttonfind.find_button(picture((0.78, 0.82, 0.92, 0.9)), W, H)
        self.assertAlmostEqual(found[0], 0.85, delta=0.02)
        self.assertAlmostEqual(found[1], 0.86, delta=0.02)

    def test_blue_button(self):
        found = buttonfind.find_button(picture((0.76, 0.83, 0.94, 0.91), colour=(40, 140, 255)), W, H)
        self.assertAlmostEqual(found[0], 0.85, delta=0.02)
        self.assertAlmostEqual(found[1], 0.87, delta=0.02)

    def test_no_button(self):
        self.assertIsNone(buttonfind.find_button(picture(None), W, H))

    def test_dark_button_is_not_a_button(self):
        found = buttonfind.find_button(picture((0.78, 0.82, 0.92, 0.9), colour=(60, 50, 20), decoys=False), W, H)
        self.assertIsNone(found)

    def test_far_apart(self):
        self.assertTrue(buttonfind.far_apart((0.85, 0.86), (0.5, 0.9)))
        self.assertFalse(buttonfind.far_apart((0.85, 0.86), (0.852, 0.859)))
        self.assertFalse(buttonfind.far_apart(None, (0.85, 0.86)))


class ClickTest(unittest.TestCase):
    """launch_and_click with the Windows parts faked."""

    def run_launcher(self, button, found, starts_after_clicks_at=None):
        clicks = []

        def click(hwnd, fx, fy):
            clicks.append((fx, fy))
            return True

        def running(name):
            return starts_after_clicks_at is not None and starts_after_clicks_at in clicks

        with mock.patch.multiple(system, make_dpi_aware=lambda: None, pause=lambda s: None,
                                 process_running=running, main_window_of=lambda exe: 1,
                                 bring_to_front=lambda hwnd: True, click_in_window=click), \
                mock.patch.object(system.time, "time", side_effect=list(range(0, 600, 10)) * 2):
            ok = system.launch_and_click(lambda: None, "HYP.exe", button, "Game.exe",
                                         wait_after=0, timeout=100, find=lambda hwnd: found)
        return ok, clicks

    def test_calibrated_spot_works(self):
        ok, clicks = self.run_launcher((0.85, 0.86), (0.5, 0.5), starts_after_clicks_at=(0.85, 0.86))
        self.assertTrue(ok)
        self.assertEqual(clicks, [(0.85, 0.86)])

    def test_switches_to_the_found_button(self):
        ok, clicks = self.run_launcher((0.85, 0.86), (0.7, 0.9), starts_after_clicks_at=(0.7, 0.9))
        self.assertTrue(ok)
        self.assertEqual(clicks, [(0.85, 0.86)] * 3 + [(0.7, 0.9)])

    def test_nothing_calibrated(self):
        ok, clicks = self.run_launcher(None, (0.84, 0.88), starts_after_clicks_at=(0.84, 0.88))
        self.assertTrue(ok)
        self.assertEqual(clicks, [(0.84, 0.88)])

    def test_nothing_found_and_nothing_calibrated(self):
        ok, clicks = self.run_launcher(None, None)
        self.assertFalse(ok)
        self.assertEqual(clicks, [])


class ReopenTest(unittest.TestCase):
    """6 Dec: after ZZZ's update HoYoPlay was still closing when the game was started, so
    Steam wasn't asked and launch_and_click waited 10 min for a window that never came."""

    def run_launcher(self, launcher_comes_back):
        state = {"t": 0.0, "opened": 0}

        def pause(seconds):
            state["t"] += seconds

        def window(exe):
            return 1 if launcher_comes_back and state["opened"] >= 2 else None

        def running(name):
            if name == "Game.exe":
                return state.get("clicked", False)
            return state["opened"] >= 2 and launcher_comes_back

        def opened():
            state["opened"] += 1

        def click(*a):
            state["clicked"] = True
            return True

        with mock.patch.multiple(system, make_dpi_aware=lambda: None, pause=pause,
                                 process_running=running, main_window_of=window,
                                 bring_to_front=lambda hwnd: True, click_in_window=click), \
                mock.patch.object(system.time, "time", lambda: state["t"]):
            ok = system.launch_and_click(opened, "HYP.exe", (0.85, 0.86), "Game.exe",
                                         wait_after=0, timeout=600)
        return ok, state

    def test_opens_the_launcher_again(self):
        ok, state = self.run_launcher(launcher_comes_back=True)
        self.assertTrue(ok)
        self.assertEqual(state["opened"], 2)

    def test_gives_up_after_a_few_tries(self):
        ok, state = self.run_launcher(launcher_comes_back=False)
        self.assertFalse(ok)
        self.assertEqual(state["opened"], 1 + system.REOPENS)


class KillAndWaitTest(unittest.TestCase):
    def test_waits_until_gone(self):
        alive = {"n": 3}

        def running(name):
            alive["n"] -= 1
            return alive["n"] > 0

        with mock.patch.object(system, "kill") as kill:
            self.assertTrue(system.kill_and_wait(["HYP.exe"], sleep=lambda s: None, running=running))
        kill.assert_called_once()

    def test_asks_again_then_gives_up(self):
        with mock.patch.object(system, "kill") as kill:
            self.assertFalse(system.kill_and_wait(["HYP.exe"], timeout=4, sleep=lambda s: None,
                                                  running=lambda n: True))
        self.assertEqual(kill.call_count, 2)


class WindowWaitTest(unittest.TestCase):
    """window_timeout: the wait after the game starts counts from its window (ok-ww, 5 Dec:
    started 60s after the game's process, it found no window and started the game again)."""

    def run_launcher(self, window_after, gone_after=None, window_timeout=180):
        state = {"t": 0.0, "paused": [], "window_seen_at": None}

        def now():
            return state["t"]

        def pause(seconds):
            state["paused"].append((state["t"], seconds))
            state["t"] += seconds

        def window(exe):
            if exe == "Game.exe":
                return 2 if window_after is not None and state["t"] >= window_after else None
            return 1

        def running(name):
            return gone_after is None or state["t"] < gone_after

        with mock.patch.multiple(system, make_dpi_aware=lambda: None, pause=pause,
                                 process_running=running, main_window_of=window,
                                 bring_to_front=lambda hwnd: True, click_in_window=lambda *a: True), \
                mock.patch.object(system.time, "time", now):
            ok = system.launch_and_click(lambda: None, "HYP.exe", (0.85, 0.86), "Game.exe",
                                         wait_after=60, window_timeout=window_timeout)
        return ok, state

    def test_the_wait_starts_once_the_window_is_up(self):
        ok, state = self.run_launcher(window_after=100)
        self.assertTrue(ok)
        last_start, last = state["paused"][-1]
        self.assertEqual(last, 60)
        self.assertGreaterEqual(last_start, 100)

    def test_goes_on_when_no_window_ever_comes(self):
        ok, state = self.run_launcher(window_after=None, window_timeout=30)
        self.assertTrue(ok)
        self.assertEqual(state["paused"][-1][1], 60)
        self.assertLess(state["paused"][-1][0], 60)

    def test_stops_waiting_when_the_game_closes(self):
        ok, state = self.run_launcher(window_after=None, gone_after=40)
        self.assertTrue(ok)
        self.assertLess(state["paused"][-1][0], 60)

    def test_off_by_default(self):
        with mock.patch.object(system, "wait_for_window") as wait, \
                mock.patch.multiple(system, make_dpi_aware=lambda: None, pause=lambda s: None,
                                    process_running=lambda n: True, main_window_of=lambda e: 1):
            self.assertTrue(system.launch_and_click(lambda: None, "HYP.exe", (0.85, 0.86),
                                                    "Game.exe", wait_after=0))
        wait.assert_not_called()


if __name__ == "__main__":
    unittest.main()
