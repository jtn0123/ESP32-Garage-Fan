"""Raised lettering for the printed faceplate, drawn as strokes of one width.

A font's thin strokes are finer than a filament printer can lay down at this
size. Here every stroke is STROKE wide, two passes of a 0.4 mm nozzle, and no
gap inside or between letters is narrower than 0.8 mm.
"""

import math

import cadquery as cq

HIGH, WIDE, STROKE, SPACE = 4.0, 2.6, 0.9, 0.8  # one letter, and the gap to the next
_X, _Y = WIDE - STROKE, HIGH - STROKE  # the box the strokes' centre lines fill
_R = _X / 2
_ARCH = _Y - _R  # where the round top of A and O begins
_SIGN = 0.95  # half a bar of + and -

# Each letter: straight strokes (x0, y0, x1, y1), then half rings (y of the centre,
# +1 for the top half or -1 for the bottom). Origin: bottom left of the centre lines.
# R alone has a bowl on its right side, (x, y, radius), in BOWLS. I is one stroke wide.
LETTERS = {
    "A": ([(0, 0, 0, _ARCH), (_X, 0, _X, _ARCH), (0, 0.95, _X, 0.95)], [(_ARCH, 1)]),
    "U": ([(0, _R, 0, _Y), (_X, _R, _X, _Y)], [(_R, -1)]),
    "T": ([(0, _Y, _X, _Y), (_R, 0, _R, _Y)], []),
    "O": ([(0, _R, 0, _ARCH), (_X, _R, _X, _ARCH)], [(_R, -1), (_ARCH, 1)]),
    "F": ([(0, 0, 0, _Y), (0, _Y, _X, _Y), (0, 1.45, _X - 0.3, 1.45)], []),
    "N": ([(0, 0, 0, _Y), (0, _Y, _R, _Y), (_X, 0, _X, _ARCH)], [(_ARCH, 1)]),
    "L": ([(0, _Y, 0, 0), (0, 0, _X, 0)], []),
    "Y": ([(0, _Y, _R, 1.55), (_X, _Y, _R, 1.55), (_R, 1.55, _R, 0)], []),
    "S": (
        [(0, _Y, _X, _Y), (0, _Y, 0, 1.55), (0, 1.55, _X, 1.55), (_X, 1.55, _X, 0), (_X, 0, 0, 0)],
        [],
    ),
    "B": ([(0, 0, 0, _Y), (0, _Y, _R, _Y), (0, 1.55, _R, 1.55), (0, 0, _R, 0)], []),
    " ": ([], []),
    "I": ([(0, 0, 0, _Y)], []),
    "R": ([(0, 0, 0, _Y), (0, _Y, _R, _Y), (0, 1.4, _R, 1.4), (_R, 1.4, _X, 0)], []),
    "-": ([(_R - _SIGN, _Y / 2, _R + _SIGN, _Y / 2)], []),
    "+": (
        [
            (_R - _SIGN, _Y / 2, _R + _SIGN, _Y / 2),
            (_R, _Y / 2 - _SIGN, _R, _Y / 2 + _SIGN),
        ],
        [],
    ),
}
BOWLS = {"R": (_R, (1.4 + _Y) / 2, (_Y - 1.4) / 2)}
WIDTHS = {"I": STROKE}


def _stroke(x0, y0, x1, y1, up):
    """A straight stroke with round ends."""
    long = math.hypot(x1 - x0, y1 - y0) + STROKE
    flat = cq.Workplane("XY").center((x0 + x1) / 2, (y0 + y1) / 2)
    return flat.slot2D(long, STROKE, math.degrees(math.atan2(y1 - y0, x1 - x0))).extrude(up)


def _half_ring(y, side, up):
    ring = cq.Workplane("XY").center(_R, y).circle(_R + STROKE / 2).circle(_R - STROKE / 2)
    keep = cq.Workplane("XY").center(_R, y + side * WIDE / 2).rect(2 * WIDE, WIDE).extrude(up)
    return ring.extrude(up).intersect(keep)


def _bowl(x, y, r, up):
    """The right half of a ring."""
    ring = cq.Workplane("XY").center(x, y).circle(r + STROKE / 2).circle(r - STROKE / 2)
    keep = cq.Workplane("XY").center(x + WIDE / 2, y).rect(WIDE, 2 * WIDE).extrude(up)
    return ring.extrude(up).intersect(keep)


def width(text):
    return sum(WIDTHS.get(letter, WIDE) for letter in text) + (len(text) - 1) * SPACE


def word(text, x, y, z, up):
    """`text` centred at (x, y), y up the page, standing `up` high on height z."""
    out = None
    left = x - width(text) / 2 + STROKE / 2
    for letter in text:
        strokes, rings = LETTERS[letter]
        shapes = [_stroke(*s, up) for s in strokes] + [_half_ring(*r, up) for r in rings]
        if letter == "B":
            shapes.extend(_bowl(_R, h, 0.775, up) for h in (0.775, 2.325))
        if letter in BOWLS:
            shapes.append(_bowl(*BOWLS[letter], up))
        for one in shapes:
            one = one.translate((left, y - _Y / 2, z))
            out = one if out is None else out.union(one)
        left += WIDTHS.get(letter, WIDE) + SPACE
    return out
