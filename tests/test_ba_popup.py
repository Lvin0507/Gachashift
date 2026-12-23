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


PANEL, INK = (241, 241, 239), (45, 70, 85)


def download(ok=True, cancel=True, size_box=True, lines=1, text=True):
    """The download asked about before the login (10 Dec 2026): a light panel on the title
    picture, a line of text, a box with 容量 over the size on a greyer row, キャンセル and OK."""
    pixels = [(150, 143, 139)] * (W * H)

    def fill(x0, y0, x1, y1, colour):
        for y in range(round(y0 * H / 720), round(y1 * H / 720)):
            for x in range(round(x0 * W / 1280), round(x1 * W / 1280)):
                pixels[y * W + x] = colour

    def letters(x0, y0, x1, y1, count):
        step = (x1 - x0) / count
        for i in range(count):
            fill(x0 + i * step, y0, x0 + i * step + step * 0.45, y1, INK)

    fill(338, 108, 942, 610, PANEL)
    for i in range(lines if text else 0):
        letters(424, 243 + i * 40, 850, 267 + i * 40, 20)
    if size_box:
        fill(504, 332, 776, 412, (214, 215, 217))
        fill(506, 334, 774, 370, PANEL)
        fill(506, 370, 774, 410, (230, 234, 235))
        letters(620, 342, 660, 362, 2)
        letters(584, 380, 696, 402, 8)
    if cancel:
        fill(396, 494, 630, 562, (214, 234, 243))
        letters(442, 514, 584, 540, 5)
    if ok:
        fill(652, 494, 886, 562, (120, 223, 255))
        letters(746, 514, 792, 540, 2)
    return pixels, W, H


FW, FH = 1280, 720


def notice(word="maintenance", ok=True, news=True, shift=0):
    """The 通知 the game shows while it is closed (23 Dec 2026), at full size: a light panel,
    定期メンテナンス中 over two lines with the times, お知らせ and OK in the same bright blue.
    word: "maintenance" writes メンテナンス中 as it was, "other" some other line of text."""
    pixels = [(88, 96, 96)] * (FW * FH)

    def fill(x0, y0, x1, y1, colour):
        for y in range(round(y0), round(y1)):
            for x in range(round(x0), round(x1)):
                pixels[y * FW + x] = colour

    fill(360, 168, 920, 610, (240, 240, 235))
    left, top, right, bottom = ba_popup.MAINT_WORD
    cols, rows = ba_popup.WORD_GRID
    cell_w, cell_h = (right - left) * FW / cols, (bottom - top) * FH / rows
    for row in range(rows):
        for col in range(cols):
            share = (ba_popup.MAINT_LETTERS[row * cols + col] if word == "maintenance"
                     else 0.5 * (col % 2))
            x0, y0 = left * FW + col * cell_w + shift, top * FH + row * cell_h + shift
            fill(x0, y0, x0 + cell_w * share, y0 + cell_h, (48, 56, 56))
    for y in (340, 372):                       # the two times
        for i in range(12):
            fill(530 + i * 18, y, 540 + i * 18, y + 22, (48, 56, 56))
    if news:
        fill(394, 470, 636, 540, (112, 216, 248))
    if ok:
        fill(648, 470, 888, 540, (112, 216, 248))
    return pixels, FW, FH


def terms(agree=True, text_box=True):
    """利用規約 (23 Dec 2026): a white panel on the title screen, the terms in a grey box,
    同意しない (white, with a border) left of 同意する (black)."""
    pixels = [(194, 200, 200)] * (FW * FH)

    def fill(x0, y0, x1, y1, colour):
        for y in range(y0, y1):
            for x in range(x0, x1):
                pixels[y * FW + x] = colour

    fill(416, 200, 864, 520, (255, 255, 255))
    if text_box:
        fill(440, 245, 840, 456, (245, 245, 245))
        for i in range(6):
            fill(452, 262 + i * 30, 700, 272 + i * 30, (0, 0, 0))
    fill(564, 472, 636, 499, (120, 120, 120))
    fill(565, 473, 635, 498, (255, 255, 255))
    if agree:
        fill(652, 472, 716, 499, (0, 0, 0))
        fill(668, 482, 700, 490, (230, 200, 60))
    return pixels, FW, FH


class BlockedTest(unittest.TestCase):
    def test_maintenance_is_seen(self):
        self.assertEqual(ba_popup.blocked(notice()), "maintenance")
        self.assertEqual(ba_popup.blocked(notice(shift=1)), "maintenance")   # a pixel off

    def test_another_notice_with_the_same_buttons_is_not_maintenance(self):
        self.assertIsNone(ba_popup.blocked(notice(word="other")))

    def test_maintenance_needs_both_buttons(self):
        self.assertIsNone(ba_popup.blocked(notice(ok=False)))
        self.assertIsNone(ba_popup.blocked(notice(news=False)))

    def test_terms_are_seen(self):
        self.assertEqual(ba_popup.blocked(terms()), "terms")

    def test_terms_need_every_part(self):
        self.assertIsNone(ba_popup.blocked(terms(agree=False)))
        self.assertIsNone(ba_popup.blocked(terms(text_box=False)))

    def test_neither_is_ever_something_to_tap(self):
        for pic in (notice(), terms()):
            self.assertIsNone(ba_popup.find(pic))

    def test_other_screens_are_neither(self):
        for pic in (download(), reward(), picture(), None):
            self.assertIsNone(ba_popup.blocked(pic))


class DownloadTest(unittest.TestCase):
    def test_download_is_seen(self):
        self.assertEqual(ba_popup.find(download()), ("download", ba_popup.OK_AT))

    def test_ok_is_inside_the_ok_button(self):
        x, y = ba_popup.OK_AT
        self.assertEqual(download()[0][int(y * H) * W + int(x * W) + 12], (120, 223, 255))

    def test_a_notice_with_only_ok_is_not_it(self):
        # 8 Dec: OK on the 通知 about an event would go to the event
        self.assertIsNone(ba_popup.find(download(cancel=False, size_box=False, lines=3)))

    def test_two_buttons_without_the_size_are_not_it(self):
        # the same buttons ask about buying something
        self.assertIsNone(ba_popup.find(download(size_box=False)))
        self.assertIsNone(ba_popup.find(download(size_box=False, lines=2)))

    def test_needs_every_part(self):
        self.assertIsNone(ba_popup.find(download(ok=False)))
        self.assertIsNone(ba_popup.find(download(cancel=False)))
        self.assertIsNone(ba_popup.find(download(text=False)))
        self.assertIsNone(ba_popup.find(download(lines=2)))

    def test_no_picture(self):
        self.assertFalse(ba_popup.download_shown(None))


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
