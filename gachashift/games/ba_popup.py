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


def find(picture):
    """("reward", where to tap) when the reward screen shows, else None."""
    if reward_shown(picture):
        return "reward", TOUCH_AT
    return None
