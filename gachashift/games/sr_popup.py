"""Star Rail screens that March7th Assistant doesn't get past and Gachashift must not answer.

The updated user agreement (用户协议和隐私政策更新提示, 23 Dec 2026, after 4.8): a light panel
with three boxes to tick, the two documents as orange links, 取消 (white, orange edge) left
of 接受 (grey). March7th Assistant knows an older notice with one 同意 button, so it waits here
until it gives up. Accepting an agreement is the player's own decision: it is only recognised,
so the report can say what the game is waiting for."""

GRAB_WIDTH = 960   # half of 1920: the links are thin

# as fractions of the game's picture (measured at 1920 x 1080)
ACCEPT = (980 / 1920, 752 / 1080, 1342 / 1920, 826 / 1080)     # 接受
CANCEL = (578 / 1920, 752 / 1080, 940 / 1920, 826 / 1080)      # 取消
BETWEEN = (946 / 1920, 752 / 1080, 972 / 1920, 826 / 1080)     # panel between the two
PLAIN = (540 / 1920, 650 / 1080, 1380 / 1920, 730 / 1080)      # panel above the buttons
LINKS = ((660 / 1920, 538 / 1080, 770 / 1920, 564 / 1080),     # 《用户协议》
         (660 / 1920, 598 / 1080, 770 / 1920, 624 / 1080))     # 《隐私政策》
MIN_BUTTON = 0.9
MIN_PANEL = 0.95
LINK_INK = (0.03, 0.5)     # share of a link's box in its orange letters


def _share(picture, box, test):
    pixels, width, height = picture
    left, top, right, bottom = box
    xs = range(int(left * width), int(right * width))
    ys = range(int(top * height), int(bottom * height))
    total = len(xs) * len(ys)
    return sum(1 for y in ys for x in xs if test(pixels[y * width + x])) / total if total else 0.0


def _button_grey(c):       # 接受
    return 205 <= min(c) and max(c) <= 228 and max(c) - min(c) <= 8


def _white(c):             # 取消
    return min(c) >= 244


def _panel(c):
    return min(c) >= 225 and max(c) - min(c) <= 14


def _link(c):              # the orange the two documents are written in
    return c[0] >= 200 and 80 <= c[1] <= 160 and c[2] <= 80


def agreement_shown(picture):
    """True when the game asks to accept its updated user agreement and privacy policy."""
    if not picture or not picture[0]:
        return False
    if _share(picture, ACCEPT, _button_grey) < MIN_BUTTON or _share(picture, CANCEL, _white) < MIN_BUTTON:
        return False
    if _share(picture, BETWEEN, _panel) < MIN_PANEL or _share(picture, PLAIN, _panel) < MIN_PANEL:
        return False
    low, high = LINK_INK
    return all(low <= _share(picture, box, _link) <= high for box in LINKS)
