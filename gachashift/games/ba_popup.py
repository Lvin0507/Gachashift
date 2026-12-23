"""Blue Archive pop-ups that BAAS doesn't get past.

Two kinds, each recognised by its shape and never by what it shows, so the next event, notice
or reward is caught the same way:

- Any pop-up with a × to close it, such as an event notice BAAS has no picture for (since
  2026-11 the 同行実習 notice at login) or the notice it stopped on on 30 Nov. find_close()
  looks for a × anywhere in the upper right of the game, so the × may be in a different place
  on each pop-up (同行実習: outside the panel at 1117, 191; お知らせ: inside it at 909, 136).
  It is tapped once the screen has been still for a while, or once the same × has stayed in
  its place for a minute while other things move (8 Dec: the 通知 about an event ending soon,
  × inside the panel at 926, 120): during a normal run BAAS taps on, and a × on the screen
  is then none of Gachashift's business.
- The 報酬獲得！ reward screen BAAS sometimes stays on (closed by tapping TOUCH).
- The download the game asks about before the login (お知らせ, one line of text, a box with the
  size, キャンセル and OK): the one pop-up whose OK is tapped. Its × is キャンセル, and the game
  asks again at once (10 Dec 2026: tapped eight times, and nothing got done).

Tapping where BAAS closes pop-ups (high up in the middle) lands on the game behind these, not
on the pop-up; OK on a notice would go to the event instead of closing it."""

# --- a × anywhere in the upper right --------------------------------------------------------

CLOSE_GRAB_WIDTH = 1280          # the × is looked for at full size (it is ~27 px across)
SEARCH = (0.45, 0.12, 0.97, 0.45)  # where pop-ups have their × (fractions of the client area);
                                   # above it are the game's own buttons (home, settings)
X_SIZES = (18 / 1280, 22 / 1280, 26 / 1280, 30 / 1280)  # box sizes tried around a ×
X_GRID = 5                       # the box as 5 x 5 cells; a × lies on their two diagonals
STRIDE = 2                       # pixels between two boxes tried; a likely one is refined
PRE_SHAPE = 0.6                  # worth refining
MIN_SHAPE = 0.88                 # how closely the box must follow a × (correlation)
MIN_CONTRAST = 20                # strokes against the background, bright or dark
MAX_SPREAD = 45                  # the background around the strokes is plain, not a picture

_MASK = [1.0 if col == row or col == X_GRID - 1 - row else 0.0
         for row in range(X_GRID) for col in range(X_GRID)]
_MASK_MEAN = sum(_MASK) / len(_MASK)
_MASK_DEV = [m - _MASK_MEAN for m in _MASK]
_MASK_VAR = sum(v * v for v in _MASK_DEV)
_ON = [i for i, m in enumerate(_MASK) if m]
_OFF = [i for i, m in enumerate(_MASK) if not m]


def grey_table(picture):
    """A summed-area table of the picture's brightness, so any box's mean costs four reads."""
    pixels, width, height = picture
    row_width = width + 1
    table = [0.0] * (row_width * (height + 1))
    for y in range(height):
        row, base, above, here = 0.0, y * width, y * row_width, (y + 1) * row_width
        for x in range(width):
            r, g, b = pixels[base + x]
            row += r * 0.299 + g * 0.587 + b * 0.114
            table[here + x + 1] = table[above + x + 1] + row
    return table, width, height


def _grid(table, cx, cy, size):
    sums, width, _ = table
    row_width = width + 1
    step = size / X_GRID
    xs = [int(cx - size / 2 + i * step) for i in range(X_GRID + 1)]
    ys = [int(cy - size / 2 + i * step) for i in range(X_GRID + 1)]
    cells = []
    for r in range(X_GRID):
        top, bottom = ys[r], max(ys[r] + 1, ys[r + 1])
        for c in range(X_GRID):
            left, right = xs[c], max(xs[c] + 1, xs[c + 1])
            total = (sums[bottom * row_width + right] - sums[top * row_width + right]
                     - sums[bottom * row_width + left] + sums[top * row_width + left])
            cells.append(total / ((right - left) * (bottom - top)))
    return cells


def x_score(table, cx, cy, size):
    """(shape, contrast, spread) of the box of this size centred on cx, cy: how closely its
    cells follow a × (correlation; negative for a dark × on a light background), how much
    brighter the diagonals are than the rest, and how plain the rest is."""
    cells = _grid(table, cx, cy, size)
    mean = sum(cells) / len(cells)
    dev = [v - mean for v in cells]
    var = sum(v * v for v in dev)
    shape = sum(a * b for a, b in zip(dev, _MASK_DEV)) / (var * _MASK_VAR) ** 0.5 if var else 0.0
    off = [cells[i] for i in _OFF]
    around = sum(off) / len(off)
    spread = (sum((v - around) ** 2 for v in off) / len(off)) ** 0.5
    return shape, sum(cells[i] for i in _ON) / len(_ON) - around, spread


def _is_x(score):
    shape, contrast, spread = score
    return (abs(shape) >= MIN_SHAPE and abs(contrast) >= MIN_CONTRAST and spread <= MAX_SPREAD
            and (shape > 0) == (contrast > 0))


def find_close(picture):
    """Where the clearest × in the upper right of the game is (x, y fractions), or None."""
    if not picture or not picture[0]:
        return None
    _, width, height = picture
    table = grey_table(picture)
    best = None
    for fraction in X_SIZES:
        size = max(X_GRID, round(fraction * width))
        margin = size // 2 + 2
        for cy in range(max(margin, int(SEARCH[1] * height)), min(height - margin, int(SEARCH[3] * height)), STRIDE):
            for cx in range(max(margin, int(SEARCH[0] * width)), min(width - margin, int(SEARCH[2] * width)), STRIDE):
                if abs(x_score(table, cx, cy, size)[0]) < PRE_SHAPE:
                    continue
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        score = x_score(table, cx + dx, cy + dy, size)
                        if _is_x(score) and (best is None or abs(score[0]) > best[0]):
                            best = (abs(score[0]), (cx + dx) / width, (cy + dy) / height)
    return best[1:] if best else None


# --- the 報酬獲得！ reward screen -------------------------------------------------------------
#
# Its layout (2026-11-30, the café's earnings): 報酬獲得！ in big yellow letters at the top and
# TOUCH in white letters on the dark background below the rewards. BAAS taps it away itself;
# Gachashift only taps when it is still there a look later.

GRAB_WIDTH = 640                 # enough for the big letters; looked at on every round

# The reward screen, as fractions of the game's client area (measured at 1280 x 720)
TOUCH_AT = (642 / 1280, 631 / 720)
HEADER = (0.38, 0.17, 0.62, 0.275)   # 報酬獲得！
TOUCH = (0.44, 0.845, 0.565, 0.91)   # the word TOUCH
ABOVE = (0.44, 0.79, 0.565, 0.84)    # just above and below it: dark background, not a panel
BELOW = (0.44, 0.915, 0.565, 0.97)
MIN_YELLOW = 0.12            # share of the header box in the header's yellow
TOUCH_WHITE = (0.05, 0.40)   # share of the TOUCH box in white letters
MAX_WHITE_AROUND = 0.03
TOUCH_LETTERS = (4, 6)       # separate white strokes across the box (T O U C H)


def _yellow(c):
    return c[0] > 200 and c[1] > 170 and c[2] < 130


def _white(c):
    return min(c) > 200


def _box(picture, box):
    """The (x range, y range) of pixels a box of fractions covers."""
    _, width, height = picture
    left, top, right, bottom = box
    return range(int(left * width), int(right * width)), range(int(top * height), int(bottom * height))


def _share(picture, box, test):
    pixels, width, _ = picture
    xs, ys = _box(picture, box)
    total = len(xs) * len(ys)
    return sum(1 for y in ys for x in xs if test(pixels[y * width + x])) / total if total else 0.0


def _strokes(picture, box, test):
    """How many separate runs of columns in the box hold a pixel that passes test."""
    pixels, width, _ = picture
    xs, ys = _box(picture, box)
    count, inside = 0, False
    for x in xs:
        on = any(test(pixels[y * width + x]) for y in ys)
        count += on and not inside
        inside = on
    return count


def reward_shown(picture):
    """True when the game shows the 報酬獲得！ screen with TOUCH under it."""
    if not picture or not picture[0]:
        return False
    if _share(picture, HEADER, _yellow) < MIN_YELLOW:
        return False
    low, high = TOUCH_WHITE
    return (low <= _share(picture, TOUCH, _white) <= high
            and _share(picture, ABOVE, _white) <= MAX_WHITE_AROUND
            and _share(picture, BELOW, _white) <= MAX_WHITE_AROUND
            and TOUCH_LETTERS[0] <= _strokes(picture, TOUCH, _white) <= TOUCH_LETTERS[1])


# --- the download before the login -----------------------------------------------------------
#
# Its layout (2026-12-10, 必要なコンポーネントをダウンロードします。 274.54 MB): a light panel
# with one line of text, under it a bordered box (容量 over the size, the size on a slightly
# greyer row), and at the bottom キャンセル (pale blue) left of OK (bright blue). It is told by
# all of these together, never by OK alone: OK on a notice goes to its event, and a pop-up
# that asks about buying something has the same two buttons.

OK_AT = (768 / 1280, 526 / 720)
OK_BUTTON = (0.52, 0.705, 0.68, 0.76)       # inside OK
CANCEL_BUTTON = (0.32, 0.705, 0.48, 0.76)   # inside キャンセル
TEXT_LINE = (0.30, 0.325, 0.70, 0.385)      # the one line of text
ABOVE_TEXT = (0.30, 0.285, 0.70, 0.32)      # plain panel above and below it
BELOW_TEXT = (0.30, 0.39, 0.70, 0.45)
SIZE_ROW = (0.405, 0.525, 0.595, 0.565)     # the greyer row with the size
LEFT_OF_SIZE = (0.345, 0.525, 0.385, 0.565)  # plain panel on both sides of the box
RIGHT_OF_SIZE = (0.615, 0.525, 0.655, 0.565)
MIN_BUTTON = 0.55           # share of a button's box in its colour (the rest is its letters)
MAX_INK_AROUND = 0.01       # dark pixels where the panel should be plain
TEXT_INK = (0.02, 0.35)     # share of dark pixels in the line of text, and in the size
MIN_PANEL = 0.95            # share of the panel's boxes that is its light, colourless grey
SIZE_DARKER = (3, 30)       # how much darker the size's row is than the panel beside it


def _bright_blue(c):        # OK
    return c[0] < 170 and c[1] > 170 and c[2] > 215


def _pale_blue(c):          # キャンセル
    return c[0] > 175 and c[2] > 210 and 10 <= c[2] - c[0] <= 70


def _ink(c):
    return max(c) < 140


def _panel(c):
    return min(c) > 212 and max(c) - min(c) < 12


def _light_mean(picture, box):
    """Mean brightness of the box's light pixels (its background, without the letters)."""
    pixels, width, _ = picture
    xs, ys = _box(picture, box)
    light = [sum(c) / 3 for c in (pixels[y * width + x] for y in ys for x in xs) if min(c) > 200]
    return sum(light) / len(light) if light else 0.0


def download_shown(picture):
    """True when the game asks whether to download what it needs (キャンセル / OK)."""
    if not picture or not picture[0]:
        return False
    if _share(picture, OK_BUTTON, _bright_blue) < MIN_BUTTON:
        return False
    if _share(picture, CANCEL_BUTTON, _pale_blue) < MIN_BUTTON:
        return False
    if any(_share(picture, box, _panel) < MIN_PANEL
           for box in (ABOVE_TEXT, BELOW_TEXT, LEFT_OF_SIZE, RIGHT_OF_SIZE)):
        return False
    if any(_share(picture, box, _ink) > MAX_INK_AROUND for box in (ABOVE_TEXT, BELOW_TEXT)):
        return False
    low, high = TEXT_INK
    if not (low <= _share(picture, TEXT_LINE, _ink) <= high
            and low <= _share(picture, SIZE_ROW, _ink) <= high):
        return False
    beside = (_light_mean(picture, LEFT_OF_SIZE) + _light_mean(picture, RIGHT_OF_SIZE)) / 2
    return SIZE_DARKER[0] <= beside - _light_mean(picture, SIZE_ROW) <= SIZE_DARKER[1]


def find(picture):
    """("reward", where to tap) when the reward screen shows, ("download", where OK is) when
    the game asks about a download, else None."""
    if reward_shown(picture):
        return "reward", TOUCH_AT
    if download_shown(picture):
        return "download", OK_AT
    return None


# --- screens nothing should tap: maintenance, and the terms of use ---------------------------
#
# Both stop BAAS for good, and neither is Gachashift's to answer: the game is closed during
# maintenance, and whether to accept new terms is the player's own decision. They are only
# recognised, so the report can say what it was instead of "stuck" (23 Dec 2026).
#
# Maintenance (通知, 定期メンテナンス中 over the two times, お知らせ and OK in the same bright
# blue): told by the two buttons, the plain panel above the text and the letters メンテナンス中
# themselves, so another notice with the same two buttons isn't taken for it.

NEWS_BUTTON = (400 / 1280, 480 / 720, 620 / 1280, 530 / 720)    # お知らせ
MAINT_OK = (660 / 1280, 480 / 720, 880 / 1280, 530 / 720)       # OK, beside it
MAINT_PLAIN = (380 / 1280, 200 / 720, 900 / 1280, 262 / 720)    # panel between title and text
MAINT_WORD = (576 / 1280, 274 / 720, 751 / 1280, 301 / 720)     # メンテナンス中
WORD_GRID = (28, 5)          # the word as cells of how much ink each holds
WORD_MATCH = 0.75            # correlation with the letters as they were on 23 Dec 2026
WORD_SHIFTS = (0, -1, 1, -2, 2)   # pixels (at 1280 x 720) the word is also looked for at
# the share of ink in each cell of メンテナンス中, row by row (23 Dec 2026, at 1280 x 720)
MAINT_LETTERS = (
    0.0, 0.0, 0.0, 0.17, 0.07, 0.0, 0.0, 0.0, 0.07, 0.2, 0.2, 0.11, 0.0, 0.0,
    0.2, 0.0, 0.1, 0.0, 0.0, 0.0, 0.1, 0.2, 0.2, 0.06, 0.0, 0.0, 0.2, 0.0,
    0.1, 0.43, 0.23, 0.23, 0.27, 0.6, 0.03, 0.29, 0.07, 0.2, 0.2, 0.11, 0.27, 0.4,
    0.7, 0.34, 0.23, 0.57, 0.03, 0.31, 0.1, 0.2, 0.4, 0.23, 0.4, 0.4, 0.6, 0.46,
    0.0, 0.19, 0.83, 0.02, 0.0, 0.06, 0.03, 0.43, 0.22, 0.33, 0.58, 0.29, 0.11, 0.17,
    0.58, 0.14, 0.0, 0.06, 0.06, 0.43, 0.0, 0.0, 0.58, 0.0, 0.36, 0.0, 0.33, 0.29,
    0.0, 0.47, 0.2, 0.51, 0.0, 0.07, 0.6, 0.09, 0.0, 0.13, 0.33, 0.0, 0.0, 0.33,
    0.23, 0.0, 0.0, 0.07, 0.6, 0.09, 0.0, 0.47, 0.43, 0.29, 0.33, 0.6, 0.73, 0.49,
    0.36, 0.14, 0.0, 0.0, 0.22, 0.42, 0.06, 0.0, 0.14, 0.42, 0.0, 0.0, 0.17, 0.33,
    0.0, 0.0, 0.19, 0.42, 0.06, 0.0, 0.31, 0.14, 0.0, 0.29, 0.0, 0.0, 0.28, 0.0,
)


def _word_cells(picture, box=MAINT_WORD):
    pixels, width, height = picture
    left, top, right, bottom = box
    cols, rows = WORD_GRID
    cells = []
    for row in range(rows):
        y0 = int(height * (top + (bottom - top) * row / rows))
        y1 = max(y0 + 1, int(height * (top + (bottom - top) * (row + 1) / rows)))
        for col in range(cols):
            x0 = int(width * (left + (right - left) * col / cols))
            x1 = max(x0 + 1, int(width * (left + (right - left) * (col + 1) / cols)))
            spots = [pixels[y * width + x] for y in range(y0, min(y1, height))
                     for x in range(x0, min(x1, width))]
            cells.append(sum(1 for c in spots if _ink(c)) / len(spots) if spots else 0.0)
    return cells


def _correlation(a, b):
    mean_a, mean_b = sum(a) / len(a), sum(b) / len(b)
    da, db = [v - mean_a for v in a], [v - mean_b for v in b]
    spread = (sum(v * v for v in da) * sum(v * v for v in db)) ** 0.5
    return sum(x * y for x, y in zip(da, db)) / spread if spread else 0.0


def maintenance_shown(picture):
    """True when the game says it is closed for maintenance (定期メンテナンス中)."""
    if not picture or not picture[0]:
        return False
    if (_share(picture, MAINT_OK, _bright_blue) < MIN_BUTTON
            or _share(picture, NEWS_BUTTON, _bright_blue) < MIN_BUTTON):
        return False
    if _share(picture, MAINT_PLAIN, _panel) < MIN_PANEL:
        return False
    # the window's edge can be a pixel or two off, and the letters are thin
    _, width, height = picture
    left, top, right, bottom = MAINT_WORD
    for dy in WORD_SHIFTS:
        for dx in WORD_SHIFTS:
            box = (left + dx / 1280, top + dy / 720, right + dx / 1280, bottom + dy / 720)
            if _correlation(_word_cells(picture, box), MAINT_LETTERS) >= WORD_MATCH:
                return True
    return False


# The terms of use (利用規約, 23 Dec 2026, after a big update): a white panel in the middle of
# the screen, a grey box with the text, 同意しない (white) left of 同意する (black).

TERMS_AGREE = (655 / 1280, 475 / 720, 713 / 1280, 497 / 720)      # 同意する
TERMS_REFUSE = (567 / 1280, 475 / 720, 633 / 1280, 497 / 720)     # 同意しない
TERMS_TEXT = (445 / 1280, 250 / 720, 830 / 1280, 450 / 720)       # the grey box
TERMS_EDGES = ((418 / 1280, 205 / 720, 438 / 1280, 515 / 720),    # white panel left, right
               (845 / 1280, 205 / 720, 862 / 1280, 515 / 720),    # and under the buttons
               (420 / 1280, 500 / 720, 560 / 1280, 518 / 720))
TERMS_BESIDE = (100 / 1280, 300 / 720, 300 / 1280, 400 / 720)     # the game, beside the panel


def _pure_white(c):
    return min(c) >= 251


def _black(c):
    return max(c) <= 40


def _text_grey(c):          # the box the terms are written in
    return 236 <= min(c) and max(c) <= 249 and max(c) - min(c) <= 8


def terms_shown(picture):
    """True when the game asks to accept its terms of use (同意しない / 同意する)."""
    if not picture or not picture[0]:
        return False
    if any(_share(picture, box, _pure_white) < MIN_PANEL for box in TERMS_EDGES):
        return False
    return (_share(picture, TERMS_AGREE, _black) >= MIN_BUTTON
            and _share(picture, TERMS_REFUSE, _pure_white) >= MIN_BUTTON
            and _share(picture, TERMS_TEXT, _text_grey) >= 0.8
            and _share(picture, TERMS_BESIDE, _pure_white) < 0.5)


def blocked(picture):
    """"maintenance" or "terms" when the game shows a screen nobody should tap, else None."""
    if maintenance_shown(picture):
        return "maintenance"
    if terms_shown(picture):
        return "terms"
    return None
