import unittest
from unittest import mock

from gachashift import system, tray


class TrayClicksTest(unittest.TestCase):
    def test_taskbar_clicks_are_let_through(self):
        # 30 Nov: a run has admin rights, the taskbar doesn't, and right-click did nothing
        calls = []
        user32 = mock.Mock()
        user32.ChangeWindowMessageFilter.side_effect = lambda msg, flag: calls.append((msg, flag)) or 1
        with mock.patch("ctypes.windll", mock.Mock(user32=user32), create=True):
            tray.allow_taskbar_clicks()
        self.assertEqual(calls, [(0x8000 + 101, 1)])

    def test_never_raises(self):
        with mock.patch("ctypes.windll", None, create=True):
            tray.allow_taskbar_clicks()


class PauseTest(unittest.TestCase):
    def wait(self, pump):
        clock, sleeps = [0.0], []

        def sleep(s):
            sleeps.append(s)
            clock[0] += s
        with mock.patch.object(system.time, "time", lambda: clock[0]), \
                mock.patch.object(system.time, "sleep", sleep), \
                mock.patch.object(system, "stop_requested", lambda: False):
            system.set_pump(pump)
            try:
                system.pause(2)
            finally:
                system.set_pump(None)
        return sleeps

    def test_icon_clicks_are_handled_often(self):
        pumped = []
        sleeps = self.wait(lambda: pumped.append(1))
        self.assertTrue(all(s <= system.PUMP_STEP + 1e-9 for s in sleeps))
        self.assertGreaterEqual(len(pumped), 15)

    def test_without_icon_it_sleeps_in_seconds(self):
        self.assertEqual(self.wait(None), [1.0, 1.0])


if __name__ == "__main__":
    unittest.main()


class StopKeysTest(unittest.TestCase):
    """Ctrl+Alt+Shift+S stops the run from anywhere (1 Dec: hard to find the tray icon in the dark)."""

    def setUp(self):
        import tempfile
        self.dir = tempfile.TemporaryDirectory()
        self.stop = mock.patch.object(system, "stop_file",
                                      lambda: __import__("pathlib").Path(self.dir.name) / "stop.request")
        self.stop.start()

    def tearDown(self):
        self.stop.stop()
        self.dir.cleanup()

    def held(self, keys):
        user32 = mock.Mock()
        user32.GetAsyncKeyState.side_effect = lambda key: 0x8000 if key in keys else 0
        return mock.patch("ctypes.windll", mock.Mock(user32=user32), create=True)

    def test_all_four_keys(self):
        with self.held({0x11, 0x12, 0x10, ord("S")}):
            self.assertTrue(system.stop_keys_held())
        with self.held({0x11, 0x12, ord("S")}):   # no Shift
            self.assertFalse(system.stop_keys_held())

    def test_pause_stops_and_leaves_the_stop_file(self):
        with self.held({0x11, 0x12, 0x10, ord("S")}), \
                mock.patch.object(system.time, "sleep", lambda s: None):
            with self.assertRaises(system.StopRequested):
                system.pause(5)
        self.assertTrue(system.stop_requested())   # later checks (no update after a stop) see it

    def test_not_on_windows_never_stops(self):
        with mock.patch("ctypes.windll", None, create=True):
            self.assertFalse(system.stop_keys_held())
