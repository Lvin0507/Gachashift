"""Find a launcher's start button in a picture of its window, so it can be clicked without
calibrating by hand (and still be found after the window or the screen changes).

Every launcher Gachashift clicks (HoYoPlay, Kuro's launcher, the Blue Archive JP launcher)
has a big, evenly coloured, wide button in its lower right, while the rest of the window is
game art. So the search keeps strongly coloured pixels in that corner, joins neighbours of the
same colour into shapes, and takes the largest shape that is solid and button-shaped."""

import ctypes
import math
from collections import deque

# Only the lower right of the window is searched (fractions of its width and height)
AREA_X, AREA_Y = 0.45, 0.5
MIN_SATURATION, MIN_VALUE = 0.35, 120
SAME_HUE, SAME_VALUE = 10, 30      # degrees and 0-255: how close to the shape's first pixel
MIN_SHARE, MAX_SHARE = 0.002, 0.08  # of the whole picture
MAX_SPREAD = 15                    # buttons are one flat colour: hue and value barely change
MIN_FILL = 0.6                     # of its bounding box: art is ragged, buttons are solid
MIN_ASPECT, MAX_ASPECT = 1.5, 8.0  # width / height


def _hsv(rgb):
    r, g, b = rgb
    high, low = max(r, g, b), min(r, g, b)
    saturation = (high - low) / high if high else 0
    if high == low:
        hue = 0.0
    elif high == r:
        hue = (60 * (g - b) / (high - low)) % 360
    elif high == g:
        hue = 60 * (b - r) / (high - low) + 120
    else:
        hue = 60 * (r - g) / (high - low) + 240
    return hue, saturation, high


def _close(a, b):
    hue = abs(a[0] - b[0])
    return min(hue, 360 - hue) <= SAME_HUE and abs(a[2] - b[2]) <= SAME_VALUE


def _flat(colours):
    """True when nearly every pixel of a shape has the same hue and brightness."""
    def spread(values):
        values = sorted(values)
        return values[int(len(values) * 0.9)] - values[int(len(values) * 0.1)]
    hues = [c[0] for c in colours]
    centre = hues[len(hues) // 2]
    # hue is circular: measure each one's distance from a hue in the shape
    offsets = [((h - centre + 180) % 360) - 180 for h in hues]
    return spread(offsets) <= MAX_SPREAD and spread([c[2] for c in colours]) <= MAX_SPREAD * 2


def find_button(pixels, width, height, area=(AREA_X, AREA_Y, 1.0, 1.0)):
    """(x, y) fractions of the start button's centre in a picture given as a row-major list of
    (r, g, b), or None when nothing button-like is there. area: (left, top, right, bottom)
    fractions to search; the default is the lower right, where launchers keep it."""
    shapes = _buttons(pixels, width, height, area)
    if not shapes:
        return None
    best = max(shapes, key=lambda shape: shape[0])
    return round(best[1] / width, 3), round(best[2] / height, 3)


PANEL_LIGHT, PANEL_GREY = 225, 14   # a pop-up's panel: light, with no colour
PANEL_SHARE = 0.85                  # of the ring around a button that must be panel
PANEL_RING = 0.012                  # how far outside the button the ring is, of the width


def find_panel_button(pixels, width, height, area=(0.15, 0.2, 0.85, 0.92)):
    """The button of a pop-up drawn over a launcher: button-shaped like find_button's, and on
    a plain light panel. The art behind a pop-up has button-like scraps too (23 Dec 2026: the
    Blue Archive launcher's "Reminder" with Update, where the largest flat shape was the
    character's scarf), so the largest shape alone doesn't tell. None when there is none."""
    ring = max(2, round(width * PANEL_RING))

    def on_panel(shape):
        _, _, _, left, top, right, bottom = shape
        spots = [(x, y) for x in range(left - ring, right + ring + 1, 2)
                 for y in (top - ring, bottom + ring)]
        spots += [(x, y) for y in range(top - ring, bottom + ring + 1, 2)
                  for x in (left - ring, right + ring)]
        spots = [(x, y) for x, y in spots if 0 <= x < width and 0 <= y < height]
        light = sum(1 for x, y in spots
                    if min(pixels[y * width + x]) >= PANEL_LIGHT
                    and max(pixels[y * width + x]) - min(pixels[y * width + x]) <= PANEL_GREY)
        return bool(spots) and light / len(spots) >= PANEL_SHARE

    shapes = [s for s in _buttons(pixels, width, height, area, min_share=MIN_SHARE / 2) if on_panel(s)]
    if not shapes:
        return None
    best = max(shapes, key=lambda shape: shape[0])
    return round(best[1] / width, 3), round(best[2] / height, 3)


def _buttons(pixels, width, height, area, min_share=MIN_SHARE):
    """Every button-shaped patch in the area: (pixels, centre x, centre y, left, top, right,
    bottom), in picture pixels."""
    x0, y0 = int(width * area[0]), int(height * area[1])
    x1, y1 = min(width, round(width * area[2])), min(height, round(height * area[3]))
    colour = {}
    for y in range(y0, y1):
        for x in range(x0, x1):
            hsv = _hsv(pixels[y * width + x])
            if hsv[1] >= MIN_SATURATION and hsv[2] >= MIN_VALUE:
                colour[(x, y)] = hsv
    def interior(spot):
        """A pixel inside a flat patch: its neighbours all have its colour. Shapes start only
        from these, so a shape takes its colour from the middle of a button, not a stray
        pixel of art next to it."""
        x, y = spot
        return all(n in colour and _close(colour[spot], colour[n])
                   for n in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)))

    seen, found = set(), []
    for start in colour:
        if start in seen or not interior(start):
            continue
        seen.add(start)
        shape, queue = [start], deque([start])
        while queue:
            x, y = queue.popleft()
            for spot in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if spot in colour and spot not in seen and _close(colour[start], colour[spot]):
                    seen.add(spot)
                    shape.append(spot)
                    queue.append(spot)
        xs, ys = [p[0] for p in shape], [p[1] for p in shape]
        w, h = max(xs) - min(xs) + 1, max(ys) - min(ys) + 1
        # a shape cut off by the edge of the searched area is part of something bigger
        inside = min(xs) > x0 and min(ys) > y0 and max(xs) < x1 - 1 and max(ys) < y1 - 1
        if (inside and min_share * width * height <= len(shape) <= MAX_SHARE * width * height
                and h >= 3 and len(shape) / (w * h) >= MIN_FILL
                and MIN_ASPECT <= w / h <= MAX_ASPECT and _flat([colour[p] for p in shape])):
            found.append((len(shape), (min(xs) + max(xs) + 1) / 2, (min(ys) + max(ys) + 1) / 2,
                          min(xs), min(ys), max(xs), max(ys)))
    return found


def far_apart(a, b, distance=0.03):
    return a is not None and b is not None and math.dist(a, b) > distance


# --- taking the picture -------------------------------------------------------------------

class _BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", ctypes.c_uint32), ("biWidth", ctypes.c_int32), ("biHeight", ctypes.c_int32),
                ("biPlanes", ctypes.c_uint16), ("biBitCount", ctypes.c_uint16),
                ("biCompression", ctypes.c_uint32), ("biSizeImage", ctypes.c_uint32),
                ("biXPelsPerMeter", ctypes.c_int32), ("biYPelsPerMeter", ctypes.c_int32),
                ("biClrUsed", ctypes.c_uint32), ("biClrImportant", ctypes.c_uint32)]


_GDI = None


def _gdi():
    """user32 and gdi32 with every handle typed as a pointer. Without that, ctypes passes
    handles as 32-bit ints, and a drawing handle above 2**31 (common on 64-bit Windows)
    fails with "OverflowError: int too long to convert". Separate WinDLL objects, so these
    types don't change the functions the rest of the program calls."""
    global _GDI
    if _GDI is None:
        from ctypes import wintypes as w
        user32, gdi32 = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
        types = {
            (user32, "GetClientRect"): ([w.HWND, ctypes.POINTER(w.RECT)], w.BOOL),
            (user32, "ClientToScreen"): ([w.HWND, ctypes.POINTER(w.POINT)], w.BOOL),
            (user32, "GetDC"): ([w.HWND], w.HDC),
            (user32, "ReleaseDC"): ([w.HWND, w.HDC], ctypes.c_int),
            (gdi32, "CreateCompatibleDC"): ([w.HDC], w.HDC),
            (gdi32, "CreateCompatibleBitmap"): ([w.HDC, ctypes.c_int, ctypes.c_int], w.HBITMAP),
            (gdi32, "SelectObject"): ([w.HDC, w.HGDIOBJ], w.HGDIOBJ),
            (gdi32, "BitBlt"): ([w.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                 w.HDC, ctypes.c_int, ctypes.c_int, w.DWORD], w.BOOL),
            (gdi32, "GetDIBits"): ([w.HDC, w.HBITMAP, w.UINT, w.UINT, ctypes.c_void_p,
                                    ctypes.c_void_p, w.UINT], ctypes.c_int),
            (gdi32, "DeleteObject"): ([w.HGDIOBJ], w.BOOL),
            (gdi32, "DeleteDC"): ([w.HDC], w.BOOL),
        }
        for (dll, name), (args, result) in types.items():
            function = getattr(dll, name)
            function.argtypes, function.restype = args, result
        _GDI = user32, gdi32
    return _GDI


def grab_client(hwnd, max_width=192):
    """(pixels, width, height) of a window's client area as it is on screen, scaled down to at
    most max_width pixels across. The window must be in front (it is read off the screen)."""
    from ctypes import wintypes
    user32, gdi32 = _gdi()
    rect = wintypes.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(rect))
    w, h = rect.right, rect.bottom
    if w <= 0 or h <= 0:
        return None
    origin = wintypes.POINT(0, 0)
    user32.ClientToScreen(hwnd, ctypes.byref(origin))
    screen = user32.GetDC(None)
    memory = gdi32.CreateCompatibleDC(screen)
    bitmap = gdi32.CreateCompatibleBitmap(screen, w, h)
    old = gdi32.SelectObject(memory, bitmap)
    try:
        gdi32.BitBlt(memory, 0, 0, w, h, screen, origin.x, origin.y, 0x00CC0020 | 0x40000000)
        header = _BITMAPINFOHEADER(ctypes.sizeof(_BITMAPINFOHEADER), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
        buffer = ctypes.create_string_buffer(w * h * 4)
        if not gdi32.GetDIBits(memory, bitmap, 0, h, buffer, ctypes.byref(header), 0):
            return None
    finally:
        gdi32.SelectObject(memory, old)
        gdi32.DeleteObject(bitmap)
        gdi32.DeleteDC(memory)
        user32.ReleaseDC(None, screen)
    data = buffer.raw
    step = max(1, math.ceil(w / max_width))
    sw, sh = w // step, h // step
    pixels = []
    for y in range(sh):
        row = y * step * w
        for x in range(sw):
            i = (row + x * step) * 4
            pixels.append((data[i + 2], data[i + 1], data[i]))  # BGRA -> RGB
    return pixels, sw, sh


def save_picture(picture, path):
    """Save what the search looked at as a PNG (for working out why nothing was found)."""
    from PySide6.QtGui import QColor, QImage
    pixels, width, height = picture
    image = QImage(width, height, QImage.Format_RGB32)
    for y in range(height):
        for x in range(width):
            image.setPixelColor(x, y, QColor(*pixels[y * width + x]))
    return image.save(str(path))


def find_in_window(hwnd):
    """The start button of a launcher window that is in front, or None."""
    try:
        picture = grab_client(hwnd)
    except Exception as e:
        print(f"could not look at the launcher window: {type(e).__name__}: {e}")
        return None
    return find_button(*picture) if picture else None
