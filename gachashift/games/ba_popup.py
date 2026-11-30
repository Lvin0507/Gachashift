"""Blue Archive pop-ups that BAAS doesn't know.

At login the game can show an event notice that BAAS has no picture for (since 2026-11 the
同行実習 notice). BAAS then waits on it, and neither tapping where BAAS closes pop-ups nor
starting BAAS again gets past it. The notice is a white panel in the middle of the dimmed
game, with a white × outside the panel's top-right corner. Tapping the × closes it; OK would
go to the event instead.

The check looks at the layout, not at the event's art, so the next notice of the same kind is
caught too: the × as two bright diagonals on a dark background, a bright panel to its lower
left and the dimmed game to its right."""

from ..updater import _cells

# Where the × is, as fractions of the game's client area (measured at 1280 x 720)
CLOSE = (1117.5 / 1280, 190.5 / 720)
X_SIZE = (27 / 1280, 27 / 720)   # a box just around the ×
X_GRID = 5                       # the box as 5 x 5 cells; the × lies on their two diagonals
SHIFTS = (-6, -4, -2, 0, 2, 4, 6)  # pixels (at 1280 x 720) the × may be off in each direction
PANEL = (0.56, 0.30, 0.84, 0.70)   # the panel's text and button, left of and below the ×
BESIDE = (0.89, 0.35, 0.99, 0.80)  # the dimmed game right of the panel
GRAB_WIDTH = 640                 # the picture is taken at this width (the × is ~14 px across)

MIN_SHAPE = 0.75     # how closely the box must look like a × (correlation with one)
MIN_CONTRAST = 50    # how much brighter the × is than the background around it
MAX_AROUND = 120     # the background around the × is dimmed
MIN_PANEL = 170      # the panel is mostly white
MAX_BESIDE = 120     # beside the panel the game is dimmed

_MASK = [1.0 if col == row or col == X_GRID - 1 - row else 0.0
         for row in range(X_GRID) for col in range(X_GRID)]


def _correlation(a, b):
    mean_a, mean_b = sum(a) / len(a), sum(b) / len(b)
    da = [v - mean_a for v in a]
    db = [v - mean_b for v in b]
    var_a, var_b = sum(v * v for v in da), sum(v * v for v in db)
    if not var_a or not var_b:
        return 0.0
    return sum(x * y for x, y in zip(da, db)) / (var_a * var_b) ** 0.5


def _mean(picture, box):
    return _cells(picture, *box, (1, 1))[0]


def x_at(picture, position=CLOSE):
    """(shape, contrast, around) of the best-looking × near position: how closely the cells
    follow a × (correlation), how much brighter its strokes are than the rest of the box, and
    how bright the rest of the box is."""
    best = (0.0, 0.0, 255.0)
    w, h = X_SIZE
    for dx in SHIFTS:
        for dy in SHIFTS:
            x, y = position[0] + dx / 1280, position[1] + dy / 720
            cells = _cells(picture, x - w / 2, y - h / 2, x + w / 2, y + h / 2, (X_GRID, X_GRID))
            on = [c for c, m in zip(cells, _MASK) if m]
            off = [c for c, m in zip(cells, _MASK) if not m]
            around = sum(off) / len(off)
            found = (_correlation(cells, _MASK), sum(on) / len(on) - around, around)
            if found[0] > best[0]:
                best = found
    return best


def popup_shown(picture):
    """True when the game shows a notice with a × outside its top-right corner."""
    if not picture or not picture[0]:
        return False
    if _mean(picture, PANEL) < MIN_PANEL or _mean(picture, BESIDE) > MAX_BESIDE:
        return False  # cheap checks first: no white panel next to a dimmed game
    shape, contrast, around = x_at(picture)
    return shape >= MIN_SHAPE and contrast >= MIN_CONTRAST and around <= MAX_AROUND
