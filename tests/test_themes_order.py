"""The colour themes all carry the same keys, and a game dragged onto another on Home takes
its place in the running order."""

import copy
import unittest

from gachashift import games
from gachashift.config import DEFAULT_CONFIG
from gachashift.i18n import STRINGS


class OrderTest(unittest.TestCase):
    def test_dragged_onto_another(self):
        cfg = copy.deepcopy(DEFAULT_CONFIG)
        ids = [g.id for g in games.ordered(cfg)]
        games.move_to(cfg, ids[4], ids[1])    # dragged up: lands where the target was
        after = [g.id for g in games.ordered(cfg)]
        self.assertEqual(after[1], ids[4])
        self.assertEqual(after[2], ids[1])
        self.assertEqual(sorted(after), sorted(ids))
        games.move_to(cfg, after[0], after[-1])   # dragged down to the end
        self.assertEqual([g.id for g in games.ordered(cfg)][-1], after[0])
        before = [g.id for g in games.ordered(cfg)]
        games.move_to(cfg, before[0], before[0])
        games.move_to(cfg, "nope", before[0])
        self.assertEqual([g.id for g in games.ordered(cfg)], before)


class ThemeTest(unittest.TestCase):
    def test_six_complete_palettes_with_names(self):
        try:
            from gachashift.ui import theme
        except ImportError:
            self.skipTest("PySide6 is not installed")
        self.assertEqual(len(theme.THEMES), 6)
        keys = set(theme.PALETTES["navy"])
        for name, palette in theme.PALETTES.items():
            self.assertEqual(set(palette), keys, name)
            for lang in ("en", "zh"):
                self.assertIn(f"appearance.theme_{name}", STRINGS[lang])
        self.assertTrue(theme.PALETTES["paper"]["LIGHT"] and not theme.PALETTES["mocha"]["LIGHT"])
        theme.use_palette("sky")
        self.assertEqual(theme.BG, theme.PALETTES["sky"]["BG"])
        theme.use_palette("navy")


if __name__ == "__main__":
    unittest.main()
