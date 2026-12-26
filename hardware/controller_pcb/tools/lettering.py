"""Raised lettering for the printed faceplate, drawn as strokes of one width.

A font's thin strokes are finer than a filament printer can lay down at this
size. Here every stroke is STROKE wide, two passes of a 0.4 mm nozzle, and no
gap inside or between letters is narrower than 0.8 mm.
"""

import cadquery as cq

HIGH, WIDE, STROKE, SPACE = 4.0, 2.8, 0.9, 0.8  # one letter, and the gap to the next
_X, _Y = WIDE - STROKE, HIGH - STROKE  # the box the strokes' centre lines fill
_R = _X / 2
_ARCH = _Y - _R  # where the round top of A and O begins

# Each letter: straight strokes (x0, y0, x1, y1), then half rings (y of the centre,
# +1 for the top half or -1 for the bottom). Origin: bottom left of the centre lines.
LETTERS = {
    "A": ([(0, 0, 0, _ARCH), (_X, 0, _X, _ARCH), (0, 0.95, _X, 0.95)], [(_ARCH, 1)]),
    "U": ([(0, _R, 0, _Y), (_X, _R, _X, _Y)], [(_R, -1)]),
    "T": ([(0, _Y, _X, _Y), (_R, 0, _R, _Y)], []),
    "O": ([(0, _R, 0, _ARCH), (_X, _R, _X, _ARCH)], [(_R, -1), (_ARCH, 1)]),
    "F": ([(0, 0, 0, _Y), (0, _Y, _X, _Y), (0, 1.45, _X - 0.3, 1.45)], []),
    "-": ([(-0.2, _Y / 2, _X + 0.2, _Y / 2)], []),
    "+": ([(-0.2, _Y / 2, _X + 0.2, _Y / 2), (_R, _Y / 2 - _R - 0.2, _R, _Y / 2 + _R + 0.2)], []),
}


def _stroke(x0, y0, x1, y1, up):
    """A straight stroke, along x or along y, with round ends."""
    long = abs(x1 - x0) + abs(y1 - y0) + STROKE
    flat = cq.Workplane("XY").center((x0 + x1) / 2, (y0 + y1) / 2)
    return flat.slot2D(long, STROKE, 0 if y0 == y1 else 90).extrude(up)


def _half_ring(y, side, up):
    ring = cq.Workplane("XY").center(_R, y).circle(_R + STROKE / 2).circle(_R - STROKE / 2)
    keep = cq.Workplane("XY").center(_R, y + side * WIDE / 2).rect(2 * WIDE, WIDE).extrude(up)
    return ring.extrude(up).intersect(keep)


def width(text):
    return len(text) * WIDE + (len(text) - 1) * SPACE


def word(text, x, y, z, up):
    """`text` centred at (x, y), y up the page, standing `up` high on height z."""
    out = None
    for i, letter in enumerate(text):
        strokes, rings = LETTERS[letter]
        shapes = [_stroke(*s, up) for s in strokes] + [_half_ring(*r, up) for r in rings]
        left = x - width(text) / 2 + STROKE / 2 + i * (WIDE + SPACE)
        for one in shapes:
            one = one.translate((left, y - _Y / 2, z))
            out = one if out is None else out.union(one)
    return out
