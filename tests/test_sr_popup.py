"""Star Rail's updated user agreement: recognised, never answered."""

import unittest

from gachashift.games import sr_popup

W, H = 960, 540


def agreement(links=2, accept=True, cancel=True):
    """用户协议和隐私政策更新提示 (23 Dec 2026) at half size: a light panel, three boxes to tick
    with the two documents as orange links, 取消 (white) left of 接受 (grey)."""
    pixels = [(4, 8, 16)] * (W * H)

    def fill(x0, y0, x1, y1, colour):
        for y in range(y0 // 2, y1 // 2):
            for x in range(x0 // 2, x1 // 2):
                pixels[y * W + x] = colour

    fill(520, 191, 1405, 883, (238, 238, 238))
    for i in range(20):                                  # the two lines of text
        fill(566 + i * 38, 344, 590 + i * 38, 362, (32, 32, 32))
    for row in range(links):
        y = 540 + row * 60
        for i in range(5):                               # 《用户协议》, 《隐私政策》
            fill(664 + i * 20, y, 676 + i * 20, y + 22, (233, 115, 20))
    if cancel:
        fill(574, 749, 944, 829, (248, 208, 128))
        fill(576, 751, 942, 827, (255, 255, 255))
    if accept:
        fill(976, 749, 1346, 829, (217, 217, 217))
        for i in range(2):
            fill(1140 + i * 24, 778, 1158 + i * 24, 800, (16, 16, 16))
    return pixels, W, H


class AgreementTest(unittest.TestCase):
    def test_agreement_is_seen(self):
        self.assertTrue(sr_popup.agreement_shown(agreement()))

    def test_needs_every_part(self):
        self.assertFalse(sr_popup.agreement_shown(agreement(links=0)))
        self.assertFalse(sr_popup.agreement_shown(agreement(links=1)))
        self.assertFalse(sr_popup.agreement_shown(agreement(accept=False)))
        self.assertFalse(sr_popup.agreement_shown(agreement(cancel=False)))

    def test_no_picture(self):
        self.assertFalse(sr_popup.agreement_shown(None))
        self.assertFalse(sr_popup.agreement_shown(([], 0, 0)))

    def test_a_dark_screen_is_not_it(self):
        self.assertFalse(sr_popup.agreement_shown(([(4, 8, 16)] * (W * H), W, H)))


if __name__ == "__main__":
    unittest.main()
