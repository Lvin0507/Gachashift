import unittest

from gachashift.games import ba_popup

W, H = 640, 360
DIM, WHITE = (52, 56, 70), (245, 247, 250)


def picture(panel=True, cross=True, background=DIM, cross_shift=(0, 0)):
    """A game screen at the size it is looked at: the dimmed game, a notice panel, and a
    white × outside the panel's top-right corner (as the 同行実習 notice of Nov 2026)."""
    pixels = [background] * (W * H)

    def fill(x0, y0, x1, y1, colour):
        for y in range(int(y0 * H), int(y1 * H)):
            for x in range(int(x0 * W), int(x1 * W)):
                pixels[y * W + x] = colour

    if panel:
        fill(195 / 1280, 177 / 720, 1085 / 1280, 582 / 720, WHITE)
    if cross:
        cx = int(ba_popup.CLOSE[0] * W) + cross_shift[0]
        cy = int(ba_popup.CLOSE[1] * H) + cross_shift[1]
        for d in range(-6, 7):   # a × about 13 px across, 2 px thick
            for t in (0, 1):
                pixels[(cy + d) * W + cx + d + t] = WHITE
                pixels[(cy + d) * W + cx - d + t] = WHITE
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

    def test_notice_comes_first(self):
        self.assertEqual(ba_popup.find(picture()), ("notice", ba_popup.CLOSE))


class PopupTest(unittest.TestCase):
    def test_notice_is_seen(self):
        self.assertTrue(ba_popup.popup_shown(picture()))

    def test_a_little_off_is_still_seen(self):
        self.assertTrue(ba_popup.popup_shown(picture(cross_shift=(2, -2))))

    def test_panel_without_cross_is_not_a_notice(self):
        self.assertFalse(ba_popup.popup_shown(picture(cross=False)))

    def test_cross_without_panel_is_not_a_notice(self):
        self.assertFalse(ba_popup.popup_shown(picture(panel=False)))

    def test_bright_game_screen_is_not_a_notice(self):
        # nothing dimmed: the game itself, not a notice over it
        self.assertFalse(ba_popup.popup_shown(picture(background=(200, 200, 200))))

    def test_no_picture(self):
        self.assertFalse(ba_popup.popup_shown(None))
        self.assertFalse(ba_popup.popup_shown(([], 0, 0)))


if __name__ == "__main__":
    unittest.main()
