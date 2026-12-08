import unittest

from gachashift.games import ba_popup

W, H = 640, 360
DIM, WHITE = (52, 56, 70), (245, 247, 250)


def picture(cross=True, at=(0.71, 0.19), stroke=WHITE, background=DIM, panel=None,
            single_stroke=False):
    """A game screen at half size with a × of about 26 px (at full size) at `at`; panel is
    a colour to fill the area around the × with (a light notice panel, say)."""
    pixels = [background] * (W * H)
    if panel:
        for y in range(int(0.10 * H), int(0.40 * H)):
            for x in range(int(0.55 * W), int(0.80 * W)):
                pixels[y * W + x] = panel
    if cross:
        cx, cy = int(at[0] * W), int(at[1] * H)
        for d in range(-6, 7):   # 13 px across, 2 px thick
            for t in (0, 1):
                pixels[(cy + d) * W + cx + d + t] = stroke
                if not single_stroke:
                    pixels[(cy + d) * W + cx - d + t] = stroke
    return pixels, W, H


def reward(header=True, touch=True, panel_under_touch=False):
    """The 報酬獲得！ screen (Nov 2026): yellow header letters at the top, TOUCH in white
    letters on the dark background at the bottom. The rewards in between don't matter."""
    pixels = [(20, 36, 56)] * (W * H)

    def fill(x0, y0, x1, y1, colour):
        for y in range(int(y0 * H), int(y1 * H)):
            for x in range(int(x0 * W), int(x1 * W)):
                pixels[y * W + x] = colour

    if header:
        for i in range(6):   # six big letters
            left = 0.39 + i * 0.037
            fill(left, 0.185, left + 0.025, 0.26, (255, 225, 60))
    if panel_under_touch:
        fill(0.40, 0.70, 0.60, 0.99, WHITE)
    if touch:
        for i in range(5):   # T O U C H
            left = 0.452 + i * 0.022
            fill(left, 0.865, left + 0.012, 0.89, WHITE)
    return pixels, W, H


class RewardTest(unittest.TestCase):
    def test_reward_screen_is_seen(self):
        self.assertEqual(ba_popup.find(reward()), ("reward", ba_popup.TOUCH_AT))

    def test_needs_both_the_header_and_touch(self):
        self.assertIsNone(ba_popup.find(reward(header=False)))
        self.assertIsNone(ba_popup.find(reward(touch=False)))

    def test_white_panel_is_not_touch(self):
        self.assertIsNone(ba_popup.find(reward(panel_under_touch=True)))


class CloseTest(unittest.TestCase):
    def found(self, pic):
        at = ba_popup.find_close(pic)
        return at and (round(at[0] * W), round(at[1] * H))

    def near(self, found, at):
        self.assertIsNotNone(found)
        self.assertLessEqual(abs(found[0] - at[0] * W), 2)
        self.assertLessEqual(abs(found[1] - at[1] * H), 2)

    def test_white_cross_on_the_dimmed_game(self):
        # the 同行実習 kind: outside the panel, on the dimmed game
        self.near(self.found(picture(at=(0.873, 0.265))), (0.873, 0.265))

    def test_dark_cross_on_a_light_panel(self):
        # the お知らせ kind: inside the panel's title bar
        self.near(self.found(picture(at=(0.71, 0.19), stroke=(70, 70, 75), panel=(236, 238, 240))),
                  (0.71, 0.19))

    def test_8_dec_notice(self):
        # 通知 "an event is ending soon": dark × inside the light panel at 926, 120
        at = (926 / 1280, 120 / 720)
        self.near(self.found(picture(at=at, stroke=(60, 70, 90), panel=(240, 241, 243))), at)

    def test_no_cross(self):
        self.assertIsNone(self.found(picture(cross=False)))
        self.assertIsNone(self.found(picture(cross=False, panel=(236, 238, 240))))

    def test_one_diagonal_is_not_a_cross(self):
        # like the game's own expand button
        self.assertIsNone(self.found(picture(single_stroke=True)))

    def test_only_the_upper_right_is_searched(self):
        # the game's own buttons along the top, and anything in the lower half, are left alone
        self.assertIsNone(self.found(picture(at=(0.95, 0.06))))
        self.assertIsNone(self.found(picture(at=(0.30, 0.70))))

    def test_no_picture(self):
        self.assertIsNone(ba_popup.find_close(None))
        self.assertIsNone(ba_popup.find_close(([], 0, 0)))


if __name__ == "__main__":
    unittest.main()
