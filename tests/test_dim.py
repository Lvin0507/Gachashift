"""Darkening the screens for a whole run, including a monitor that wakes up partway."""

import copy
import unittest
from unittest import mock

from gachashift import runner, system
from gachashift.config import DEFAULT_CONFIG


class Screens:
    """Fake displays: each holds a gamma ramp, and can refuse ramps darker than a floor."""

    def __init__(self, names, floor=None):
        self.ramps = {n: system._linear_ramp(1.0) for n in names}
        self.floor = floor or {}
        self.sets = []

    def displays(self):
        return list(self.ramps)

    def get(self, name):
        return self.ramps[name]

    def set(self, name, ramp):
        level = system.ramp_level(ramp)
        if level < self.floor.get(name, 0) - 1e-9:
            return False
        self.ramps[name] = ramp
        self.sets.append((name, round(level, 2)))
        return True

    def wake(self, name):
        """A monitor coming out of standby gets its normal gamma back."""
        self.ramps[name] = system._linear_ramp(1.0)


class Brightness:
    def __init__(self, values):
        self.values = list(values)

    def get_brightness(self):
        return list(self.values)

    def set_brightness(self, value, display=None):
        if display is None:
            self.values = [value] * len(self.values)
        else:
            self.values[display] = value


class DimKeeperTest(unittest.TestCase):
    def keeper(self, screens, brightness=None):
        lines = []
        keeper = system.DimKeeper(0.05, displays=screens.displays, get_ramp=screens.get,
                                  set_ramp=screens.set, brightness=brightness, log=lines.append)
        # for the whole test: keep_once() darkens again too, which would leave the real
        # gamma.dim behind and make the app "restore" the screens when it next opens
        patcher = mock.patch.object(system, "gamma_marker")
        marker = patcher.start()
        self.addCleanup(patcher.stop)
        marker.return_value.touch = lambda: None
        with mock.patch.object(system.threading, "Thread"):
            keeper.start()
        return keeper, lines

    def test_monitor_that_wakes_up_is_darkened_again(self):
        screens = Screens([r"\\.\DISPLAY1", r"\\.\DISPLAY2"])
        keeper, lines = self.keeper(screens)
        self.assertEqual(keeper.reached, {r"\\.\DISPLAY1": 0.05, r"\\.\DISPLAY2": 0.05})
        screens.wake(r"\\.\DISPLAY2")
        keeper.keep_once()
        self.assertAlmostEqual(system.ramp_level(screens.ramps[r"\\.\DISPLAY2"]), 0.05, places=3)
        self.assertIn("darkened again", lines[-1])
        before = len(screens.sets)
        keeper.keep_once()   # nothing changed: nothing is set again
        self.assertEqual(len(screens.sets), before)

    def test_each_screen_keeps_the_level_it_accepted(self):
        screens = Screens(["A", "B"], floor={"B": 0.29})
        keeper, lines = self.keeper(screens)
        self.assertEqual(keeper.reached, {"A": 0.05, "B": 0.3})
        self.assertEqual(lines, ["screen A darkened to 5%", "screen B darkened to 30%"])
        keeper.keep_once()
        self.assertEqual(screens.sets, [("A", 0.05), ("B", 0.3)])  # B isn't pushed below 30%

    def test_a_screen_that_appears_later_is_darkened(self):
        screens = Screens(["A"])
        keeper, lines = self.keeper(screens)
        screens.ramps["B"] = system._linear_ramp(1.0)   # switched on after the start
        keeper.keep_once()
        self.assertAlmostEqual(system.ramp_level(screens.ramps["B"]), 0.05, places=3)

    def test_backlight_set_again_and_the_old_level_kept(self):
        screens = Screens(["A", "B"])
        brightness = Brightness([80, 100])
        keeper, _ = self.keeper(screens, brightness)
        self.assertEqual((brightness.values, keeper.originals), ([5, 5], [80, 100]))
        brightness.values[1] = 100   # the monitor woke up at full brightness
        keeper.keep_once()
        self.assertEqual(brightness.values, [5, 5])
        self.assertEqual(keeper.originals, [80, 100])


class ManualDimTest(unittest.TestCase):
    def dim_used(self, **kwargs):
        seen = {}

        def fake_run_games(cfg, only, lang, opts, log, dim=False, **rest):
            seen["dim"] = dim
            return [], False

        cfg = copy.deepcopy(DEFAULT_CONFIG)
        cfg["options"]["dim_screen"] = kwargs.pop("dim_screen", False)
        with mock.patch.multiple(runner, run_games=fake_run_games, wait_for_unlock=lambda: True,
                                 save_last_results=lambda r: None, mark_new_tasks=lambda r: None, unfinished_run=lambda: None), \
                mock.patch("gachashift.busy.someone_here", lambda o, **kw: []), \
                mock.patch.object(runner, "running_file") as running, \
                mock.patch.object(runner, "prune_screenshots", lambda: None), \
                mock.patch.object(runner, "screenshot_folder", lambda: "shots"):
            running.return_value.write_text = lambda text: None
            running.return_value.unlink = lambda: None
            runner.run_all(cfg, allow_shutdown=False, send=False, log=lambda m: None, **kwargs)
        return seen["dim"]

    def test_run_page_switch_darkens_a_run_started_by_hand(self):
        self.assertTrue(self.dim_used(dim=True))

    def test_hand_started_run_stays_bright_by_default(self):
        self.assertFalse(self.dim_used(dim_screen=True))

    def test_scheduled_run_follows_general(self):
        self.assertTrue(self.dim_used(ask_first=True, dim_screen=True))


if __name__ == "__main__":
    unittest.main()


class ScreenAtStartAndEndTest(unittest.TestCase):
    """2 Dec: the screen lit up for a few seconds as the run began and again as it ended."""

    def test_end_turns_the_screens_off_before_the_brightness_comes_back(self):
        steps = []
        keeper = mock.Mock(brightness=None, originals=[])
        keeper.stop.side_effect = lambda: steps.append("stop dimming")
        quiet = system.QuietMode(mute=False, dim=True)
        quiet._keeper = keeper
        for stopped, expected in ((False, ["screen may turn off", "screens off", "stop dimming", "gamma back"]),
                                  (True, ["stop dimming", "gamma back"])):   # someone is there
            steps.clear()
            with mock.patch.object(system, "stop_requested", lambda: stopped), \
                    mock.patch.object(system, "keep_display_on", lambda on=True: steps.append(
                        "screen kept on" if on else "screen may turn off")), \
                    mock.patch.object(system, "display_off", lambda: steps.append("screens off")), \
                    mock.patch.object(system, "restore_gamma", lambda: steps.append("gamma back")), \
                    mock.patch.object(system.time, "sleep", lambda s: None):
                quiet.__exit__(None, None, None)
            self.assertEqual(steps, expected)

    def test_without_dimming_the_screen_is_left_alone(self):
        quiet = system.QuietMode(mute=False, dim=False)
        with mock.patch.object(system, "display_off") as off:
            quiet.__exit__(None, None, None)
        off.assert_not_called()

    def test_start_keeps_the_screen_on_only_once_dimmed(self):
        steps = []

        class Quiet:
            def __init__(self, **kw):
                pass

            def __enter__(self):
                steps.append("dimmed")
                return self

            def screen_on(self):
                steps.append("screen kept on")

            def __exit__(self, *exc):
                return False
        cfg = copy.deepcopy(DEFAULT_CONFIG)
        with mock.patch.object(runner, "QuietMode", Quiet), \
                mock.patch.object(runner, "games_to_run", lambda *a: []):
            runner.run_games(cfg, None, "en", {"mute": False}, lambda m: None, dim=True)
        self.assertEqual(steps, ["dimmed", "screen kept on"])

    def test_a_woken_screen_is_darkened_again_at_once(self):
        # 2 Dec, 4 am: keeping the screen on woke it, at full brightness, for 2-3 seconds
        steps = []
        keeper = mock.Mock()
        keeper.keep_once.side_effect = lambda hardware: steps.append(("dark again", hardware))
        quiet = system.QuietMode(mute=False, dim=True)
        quiet._keeper = keeper
        with mock.patch.object(system, "keep_display_on", lambda on=True: steps.append("screen kept on")), \
                mock.patch.object(system.time, "sleep", lambda s: None):
            quiet.screen_on(settle=0.5, step=0.1)
        self.assertEqual(steps[0], "screen kept on")
        self.assertEqual(steps[1:], [("dark again", False)] * 5)
        self.assertEqual(system.DimKeeper(0.3).every, 1)   # and once a second after that

    def test_keep_awake_no_longer_wakes_the_screen(self):
        flags = []
        with mock.patch.object(system, "_execution_state", flags.append):
            with system.KeepAwake():
                pass
        self.assertEqual(flags, [system.ES_CONTINUOUS | system.ES_SYSTEM_REQUIRED, system.ES_CONTINUOUS])
