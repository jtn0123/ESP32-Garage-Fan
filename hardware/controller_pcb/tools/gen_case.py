#!/usr/bin/env python3
"""Draw the printed case into ../case/: base, lid, faceplate, two lengths of
button cap, and the two extra parts for a battery (STEP + STL).

  uv run --no-project --python 3.12 --with cadquery python tools/gen_case.py
  uv run --no-project --python 3.12 --with cadquery python tools/gen_case.py check BOARD.step
  uv run --no-project --python 3.12 --with cadquery python tools/gen_case.py inside PICTURE.png

`check` intersects every case part with a 3D export of the assembled board and
lists whatever overlaps (add the word `battery` for the battery version);
`inside` pictures the base with its magnets, `kit PICTURE.png` every printed
part laid out, and `battery PICTURE.png` the battery version pulled apart.
../case.sh runs them all and renders the other pictures.

Numbers here are millimetres from the board's top-left corner: x to the
right, y DOWN the board, z up from the board's top face. Part positions come
from layout.py; connector outlines are the footprints' own drawings.

It hangs on steel by six disc magnets sealed into the back. No wall is
thinner than 1 mm, the print service's stated minimum for nylon.

The front is two layers: the lid, and a thin faceplate over it that also holds the
clear window pane down. The faceplate is for a filament printer: flat side on the
bed, black, then a change to white at PLATE_T for the raised letters. Nothing else
reaches that height, so the one change colours the letters and only them.

How it goes together: six 11 mm female-female M2.5 standoffs. Screws from the
back go through the base and the board into them; screws from the front go
through the faceplate and the lid (and, at four of them, the display's mounting ears) into
their other end. The lid therefore rests on the standoffs, not on the base:
the two shells meet with a small gap, hidden by an overlapping lip.

With a battery, a deeper base replaces the ordinary one; everything else is the
same. The battery lies on a flat bed over the magnets, and a separate shield
sits between it and the solder joints under the board.
"""

import math
import os
import sys

import cadquery as cq
from gen_3d import NYLON, box
import layout as L
import lettering

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "case")
SHELL = cq.Color(0.20, 0.21, 0.23)
CAP = cq.Color(0.55, 0.56, 0.58)
BLACK, WHITE = cq.Color(0.03, 0.03, 0.04), cq.Color(0.95, 0.95, 0.95)

W, H = L.RIGHT - L.LEFT, L.BOTTOM - L.TOP  # board size
BOARD_T = 1.6
GAP = 0.5  # board edge to the inside of the wall
WALL = 2.3
FLOOR = 2.4
PLATE = 2.0  # the lid's front, under the faceplate
BACK = -7.7  # outside of the back
LID_TOP = 16.5  # outside of the lid's front, where the faceplate lies
PLATE_T, RAISED = 1.2, 0.8  # the faceplate, and its letters: whole 0.2 mm layers
FRONT = LID_TOP + PLATE_T  # outside of the front
SEAM = 0.7  # the lid's skirt stops this far above the base's rim: it must never touch first
LIP, LIP_T, LIP_GAP = 1.6, 1.0, 0.3  # the base's inner lip: height, thickness, slack
LIP_ROOM = 0.8  # above the lip, more than SEAM: the lip must not hold the lid up either
STANDOFF = 2.54 + 8.5  # where the display wing's underside sits
WING_TOP = STANDOFF + 1.6
GLASS_TOP = WING_TOP + 1.05
SWITCH_TOP = 1.5


def spot(ref):
    x, y, _rot = L.PLACE[ref]
    return x - L.LEFT, y - L.TOP


WING_HOLES = [spot(r) for r in ("H1", "H2", "H3", "H4")]
STRIP_HOLES = [spot(r) for r in ("H5", "H6")]
BUTTONS = [spot(r) for r in ("SW1", "SW2", "SW3", "SW4")]  # AUTO, minus, plus, OFF
SERVICE = [spot(r) for r in ("SW5", "SW6")]  # RESET, BOOT: a shorter cap
LIGHTS = [spot("D3"), spot("D5")]  # fan, level with the four buttons; air quality, under it

SCREW = 3.2  # M2.5 clearance hole, wide enough for holes 0.3 mm out of place or undersize
SCREW_HEAD = (5.0, 2.1)  # an M2.5 pan head, used at the back: diameter, height
# Pockets for them, (diameter, depth). The heads must stay below the surface
# even on a poor print, or the case would stand on them and not on its magnets.
BACK_HEAD = (6.0, 3.0)
# At the front, flat (countersunk) heads: 4.7 to 5.0 across, with a 90 degree
# cone. The cone is cut wider than the head and starts a little below the front, so
# no head stands above it: (diameter, depth of the straight part).
FLAT_HEAD, SINK = 4.7, (5.3, 0.2)
BOSS, BOSS_H6, FOOT = 7.0, 6.0, 10.4
# A 10.0 foot would only touch the wall along a line, a flaw in the mesh.
# H6's post is thinner: a solder joint of the USB-C socket is 0.8 mm from it.
# The lid's posts on the display's corners: diameter, and how far their feet stay from the
# glass. That cuts each foot open, to a C round its screw, on the side facing the glass.
EAR_POST, GLASS_CLEAR = 5.6, 2.1

# Mounting: disc magnets in pockets in the floor, sealed in by the board. They
# stay left of the antenna (x > 62), at least 10 mm from the converter's coil
# (39.5, 24.5). The upper two cannot go nearer the wall, or it would overhang their
# pockets, so the rims round them are lowered where the display's long pin row is above.
MAGNET_D, MAGNET_T, SKIN = 10.0, 3.0, 1.2
POCKET_D, RIM_D = MAGNET_D + 0.5, MAGNET_D + 2.5  # the pocket, and the rim around it
RIM_LOW = (9.7, 1.2)  # the upper two rims: lowered from this y on, by this much
MAGNETS = [(23.0, 4.75), (46.0, 4.75), (20.0, 21.3), (21.0, 39.5), (48.0, 39.5), (34.5, 50.5)]

# The battery version. The shield rests on the shoulders of the four corner
# posts; pegs under the board stop it lifting. Solder tails may reach 3 mm
# below the board, to -4.6.
DEEP_BACK = -18.2
SHIELD = (-6.4, -5.2)  # bottom and top of the shield
SHOULDER = FOOT  # post diameter below the shield
SCREW_SEAT = -6.8  # under the screw heads: 12 mm screws here, not 10
# The largest packs that fit, (x, y, width, height, thickness): one lying across the
# case, and a longer, narrower one standing in it, its far end under the socket J6.
BATTERIES = {
    "wide battery": (10.0, 1.0, 45.0, 38.0, 6.5),
    "long battery": (19.8, -0.2, 35.4, 52.0, 6.5),
}
BED = (8.0, -GAP - 0.1, 57.0, 52.0)  # flat, level with the magnets
SHIELD_EDGE = (WING_HOLES[0][0], 0.5, WING_HOLES[1][0], 44.2)
SHIELD_NOTCH = (26.0, 36.0, 40.0)  # x0, y0, x1: the plug, and its wires going down
PEGS = [(30.0, 5.0), (53.0, 5.0), (14.0, 26.0), (30.0, 21.3), (54.0, 21.3), (14.0, 38.0)]
PLUG = (28.5, 41.0, 37.5, 46.0)  # the battery's plug in J6, with its wires' first bend

# Openings in the bottom wall, sized to let each plug's moulding in:
# (x0, x1, z0, z1, corner radius).
PORTS = (
    (0.55, 17.05, -1.0, 8.5, 1.5),  # J1 fan cable (USB-A shape)
    (42.0, 49.0, -0.3, 4.5, 1.2),  # J3 sensors
    (51.1, 64.5, -2.2, 5.4, 1.2),  # J2 USB-C: a moulding may be 12.35 x 6.5 by the standard
)
FLARE = 0.6  # every opening widens by this much at the surface, to lead a plug in
# Two tongues below the fan and sensor openings: a neck with a wider head. A cable tie
# round the plug and the neck, held by the head, takes a tug on the cable: (x0, x1 of
# the head, length, how much narrower the neck is on each side).
TONGUES = ((0.8, 16.8, 11.0, 1.6), (41.5, 48.0, 10.0, 1.2))
TONGUE_Z, TONGUE_HEAD = (-5.0, -1.0), 2.8  # clear of the steel, so a tie fits behind
# Each tongue curves into the wall at its sides and underneath, so that a tug on
# the cable does not find a sharp corner to start a crack; its head is rounded.
TONGUE_FLARE, TONGUE_ROOT, TONGUE_CORNER, TONGUE_SOFT = 2.5, 1.8, 1.0, 0.5
# The display's memory card ends 1 mm inside the left wall. It goes in and out
# through a slot the width of its socket, (y0, y1, z0, z1, corner radius), set in a
# recess that thins the wall to 1.0 so the card's end is level with it for a
# fingernail. The slot is 1.9 mm taller than the card needs on each side.
CARD_SLOT = (13.9, 29.0, 7.6, 12.4, 1.5)
CARD_RECESS = (12.4, 30.5, 6.6, 13.4, 2.5)
# Three slots in the right wall beside the barometer, below the antenna: the
# y of each, then (width, z0, z1).
VENTS, VENT = (45.0, 48.0, 51.0), (1.5, 3.0, 9.0)

GLASS = (  # the display's glass, from the wing frame
    L.WING_PANEL[0] - L.LEFT,
    L.WING_PANEL[1] - L.TOP,
    L.WING_PANEL[2] - L.LEFT,
    L.WING_PANEL[3] - L.TOP,
)
WINDOW_MARGIN = 0.75  # window edge beyond the picture area, at the inside face
WINDOW_TAPER = 30  # degrees: wider at the front, for viewing at an angle
GLASS_ROOM = 1.2  # between the display's glass and the lid, cut partly into the front.
# The glass was never measured: this leaves room for tape under it and a poor print.
# The clear pane lies in a shallow bed in the lid, on a ledge round the display
# window. The faceplate covers its edge, so it needs no glue.
PANE_BED, PANE_LEDGE = 0.6, 1.3  # depth; how far the bed reaches beyond the window
PANE_T, PANE_SLACK = 0.5, 0.2
# The faceplate is a little smaller than the lid all round, so that a print slightly
# out of size still looks intended. Its holes are wider than the lid's for the same
# reason. The words over the four buttons are moved sideways by WORD_SHIFT, outer ones out
# and signs in, so that the gaps between them come out even. Centred on the buttons,
# they read as "AUTO-" and "+OFF". FAN and AIR start in line, each beside its light.
# RST and BOOT have no room for a letter this size.
EDGE, PLATE_CHAMFER, LOOSE = 0.4, 0.5, 0.2
WORD_Y, WORD_SHIFT = BUTTONS[0][1] - 6.9, (-2.0, 0.9, -0.9, 0.8)
WORDS = [  # text, centre x, centre y
    (text, x + shift, WORD_Y)
    for text, (x, _y), shift in zip(("AUTO", "-", "+", "OFF"), BUTTONS, WORD_SHIFT)
]
WORDS += [
    (text, x + 2.6 + lettering.width(text) / 2, y) for text, (x, y) in zip(("FAN", "AIR"), LIGHTS)
]
GUIDE_Z = 8.2  # underside of the blocks that guide the button caps
BORE, CAP_D, FLANGE_D, STEM_D = 6.8, 6.0, 7.8, 3.5
GUIDE_PAD = BORE / 2 + 1.2  # block edge, from the centre of an end button
# Each light comes up through a 3 mm clear acrylic rod, glued into the lid level
# with the faceplate and ending just above its LED (whose top is at 0.6).
PIPE_D, PIPE_HOLE, PIPE_END = 3.0, 3.2, 1.5
LED_TUNNEL = PIPE_HOLE / 2 + 1.2  # the guide blocks enclose the rods' holes
# Below the guide blocks a dark sleeve goes on round each rod, down to just above
# the small parts beside the LED, so that neither light shows in the other's rod.
SLEEVE_D, SLEEVE_END = PIPE_HOLE + 2.0, 1.2
# The air light's sleeve is open below this height on the side that faces the USB-C
# socket, which it would almost touch. That side faces away from the fan light.
SLEEVE_OPEN = (1.2, 4.0)  # how far from the rod's middle, and up to what height
# 0.8 below the guide: with every part at the wrong end of its tolerance the lid still
# does not press a switch, which would hold the board in reset.
FLANGE_Z = (6.4, 7.4)
PROUD, SUNK = 1.4, -1.0  # cap tops above the front: everyday buttons, RST and BOOT


def at(x0, y0, z0, x1, y1, z1):
    return box(x0, -y1, z0, x1, -y0, z1)


def cyl(x, y, d, z0, z1):
    return cq.Workplane("XY").center(x, -y).circle(d / 2).extrude(z1 - z0).translate((0, 0, z0))


def slab(grow, z0, z1):
    """The board outline, grown outward by `grow`, between two heights."""
    return at(-grow, -grow, z0, W + grow, H + grow, z1).edges("|Z").fillet(L.CORNER + grow)


def opening(wall, a0, a1, z0, z1, r, depth=None, flare=FLARE):
    """A hole with rounded corners from outside a wall, `depth` deep (default: through).

    `wall` is "cable", "left" or "right"; a0..a1 runs along it, x or y.
    """
    middle, out = (a0 + a1) / 2, GAP + WALL
    origin, along, normal = {
        "cable": ((middle, -H - out), (1, 0), (0, -1, 0)),
        "left": ((-out, -middle), (0, -1), (-1, 0, 0)),
        "right": ((W + out, -middle), (0, 1), (1, 0, 0)),
    }[wall]
    plane = cq.Plane((*origin, (z0 + z1) / 2), (*along, 0), normal)

    def outline(grow):
        s = cq.Sketch().rect(a1 - a0 + 2 * grow, z1 - z0 + 2 * grow)
        return s.vertices().fillet(r + grow)

    inward = out + 1.0 if depth is None else depth
    hole = cq.Workplane(plane).placeSketch(outline(0)).extrude(-inward)
    hole = hole.union(cq.Workplane(plane).placeSketch(outline(flare)).extrude(0.5))
    if flare:
        hole = hole.union(cq.Workplane(plane).placeSketch(outline(flare)).extrude(-flare, taper=45))
    return hole


def ports():
    out = None
    for port in PORTS:
        p = opening("cable", *port)
        out = p if out is None else out.union(p)
    return out


def tongue(x0, x1, length, notch):
    wall = H + GAP + WALL  # the case's outside face
    inner = wall - 2.2  # deep enough to meet the case where its corner curves away
    end, r = wall + length, TONGUE_FLARE
    z0, z1 = TONGUE_Z
    head = at(x0, end - TONGUE_HEAD, z0, x1, end, z1).edges("|Z").fillet(TONGUE_CORNER)
    head = head.faces("<Z or >Z").edges().chamfer(TONGUE_SOFT)
    x0, x1 = x0 + notch, x1 - notch
    neck = at(x0, inner, z0, x1, end - TONGUE_HEAD / 2, z1).edges("|Y").chamfer(TONGUE_SOFT)
    one = head.union(neck)
    for x, side in ((x0, -1), (x1, 1)):
        a, b = sorted((x - side, x + side * r))
        flare = at(a, inner, z0, b, wall + r, z1)
        one = one.union(flare.cut(cyl(x + side * r, wall + r, 2 * r, z0 - 1, z1 + 1)))
    r = TONGUE_ROOT
    under = at(x0, inner, z0 - r, x1, wall + r, z0 + TONGUE_SOFT)
    rod = cq.Workplane("YZ", origin=(x0 - 1, 0, 0)).center(-(wall + r), z0 - r).circle(r)
    return one.union(under.cut(rod.extrude(x1 - x0 + 2)))


def tongues():
    out = None
    for one in TONGUES:
        out = tongue(*one) if out is None else out.union(tongue(*one))
    return out


def base(battery=False):
    back = DEEP_BACK if battery else BACK
    seat = SCREW_SEAT if battery else BACK + BACK_HEAD[1]
    floor = back + FLOOR
    shell = slab(GAP + WALL, back, 0).faces("<Z").edges().chamfer(0.8)
    body = shell.union(slab(GAP + LIP_T, 0, LIP)).cut(slab(GAP, floor, LIP))

    for x, y in WING_HOLES + STRIP_HOLES:
        body = body.union(cyl(x, y, FOOT, floor, floor + 1.2))
        post = BOSS_H6 if (x, y) == STRIP_HOLES[1] else BOSS
        body = body.union(cyl(x, y, post, floor, -BOARD_T))
        if battery:
            body = body.union(cyl(x, y, SHOULDER, floor, SHIELD[0]))
    magnet_top = back + SKIN + MAGNET_T
    if battery:
        body = body.union(at(BED[0], BED[1], floor - 0.1, BED[2], BED[3], magnet_top))
    for x, y in MAGNETS:
        body = body.union(cyl(x, y, RIM_D, floor, magnet_top))

    for x, y in WING_HOLES + STRIP_HOLES:
        body = body.cut(cyl(x, y, SCREW, back, 0))
        body = body.cut(cyl(x, y, BACK_HEAD[0], back, seat))
    for x, y in MAGNETS:
        body = body.cut(cyl(x, y, POCKET_D, back + SKIN, magnet_top + 0.1))
    if not battery:
        y, less = RIM_LOW
        for x, _y in MAGNETS[:2]:
            low = at(x - RIM_D / 2, y, magnet_top - less, x + RIM_D / 2, y + 2, magnet_top + 0.1)
            body = body.cut(low)
    # beside the fan opening the inner lip would end in a sliver 0.2 mm thin
    end = H + GAP + LIP_T + 0.1
    body = body.cut(at(-GAP - LIP_T, H - 1.5, 0, PORTS[0][0] + 0.1, end, LIP + 0.1))
    return body.cut(ports()).union(tongues())


def shield():
    """The plate between the battery and the board's solder joints."""
    x0, y0, x1, y1 = SHIELD_EDGE
    plate = at(x0, y0, SHIELD[0], x1, y1, SHIELD[1]).edges("|Z").fillet(1.5)
    for x, y in PEGS:
        plate = plate.union(cyl(x, y, 4.0, SHIELD[1] - 0.1, -BOARD_T - 0.5))
    for x, y in WING_HOLES:
        plate = plate.cut(cyl(x, y, BOSS + 0.8, SHIELD[0] - 0.1, 0))
    # Those cuts leave thin horns at the plate's corners: trim them off, further in at
    # the two upper corners, where the plate's edge runs closer to the hole.
    for (x, y), side in zip(WING_HOLES, (1, -1, 1, -1)):
        upper = y < H / 2
        a, b = sorted((x - side, x + side * (3.4 if upper else 1.3)))
        c, d = (y0 - 1, y - 2.0) if upper else (y + 3.7, y1 + 1)
        plate = plate.cut(at(a, c, SHIELD[0] - 0.1, b, d, 0))
    x0, y0, x1 = SHIELD_NOTCH
    return plate.cut(at(x0, y0, SHIELD[0] - 0.1, x1, y1 + 0.1, SHIELD[1] + 0.1))


def pack(which):
    """One of the largest batteries that fit, lying on 0.5 mm of tape."""
    x, y, w, h, t = BATTERIES[which]
    z = DEEP_BACK + SKIN + MAGNET_T + 0.5
    return at(x, y, z, x + w, y + h, z + t).edges("|Z").fillet(2.0)


def guides():
    """Two blocks under the front that keep the six caps upright, and one for the light rods."""
    p, t = GUIDE_PAD, LED_TUNNEL
    fan, air = LIGHTS
    x0, y0 = BUTTONS[0]
    top = LID_TOP - PLATE + 0.1
    out = at(x0 - p, y0 - p, GUIDE_Z, fan[0], y0 + p, top)
    out = out.union(at(fan[0] - t, y0 - p, GUIDE_Z, fan[0] + t, air[1] + t, top))
    for x, y in LIGHTS:
        out = out.union(cyl(x, y, SLEEVE_D, SLEEVE_END, GUIDE_Z + 0.1))
    x0, y0 = SERVICE[0]
    out = out.union(at(x0 - p, y0 - p, GUIDE_Z, SERVICE[1][0] + p, y0 + p, top))
    # joined to the screw post beside it, above that post's standoff
    hx, hy = STRIP_HOLES[0]
    return out.union(at(hx + 1.0, hy - 2.5, STANDOFF + 0.5, x0 - p + 0.5, hy + 2.5, top))


def cone(x, y, wide, narrow, top):
    """A 90 degree countersink, widest at `top`."""
    deep = (wide - narrow) / 2
    c = cq.Solid.makeCone(narrow / 2, wide / 2, deep, cq.Vector(x, -y, top - deep))
    return cq.Workplane("XY").add(c)


def window_edges(z):
    """The window's outline at height z: x0, y0, x1, y1."""
    x0, y0, x1, y1 = (v - o for v, o in zip(L.WING_GLASS, (L.LEFT, L.TOP, L.LEFT, L.TOP)))
    m = WINDOW_MARGIN + (z - GLASS_TOP - GLASS_ROOM) * math.tan(math.radians(WINDOW_TAPER))
    return x0 - m, y0 - m, x1 + m, y1 + m


def window(edges, z0, z1):
    """The window's hole from z0 to z1, with outline `edges` at z0, wider toward the front."""
    x0, y0, x1, y1 = edges
    outline = cq.Sketch().rect(x1 - x0, y1 - y0).vertices().fillet(0.8)
    flat = cq.Workplane("XY", origin=((x0 + x1) / 2, -(y0 + y1) / 2, z0))
    return flat.placeSketch(outline).extrude(z1 - z0, taper=-WINDOW_TAPER)


def pane_edges():
    x0, y0, x1, y1 = window_edges(LID_TOP - PANE_BED)
    return x0 - PANE_LEDGE, y0 - PANE_LEDGE, x1 + PANE_LEDGE, y1 + PANE_LEDGE


def pane_bed():
    x0, y0, x1, y1 = pane_edges()
    return at(x0, y0, LID_TOP - PANE_BED, x1, y1, FRONT)


def pane():
    """The clear window, lying on its ledge."""
    x0, y0, x1, y1 = pane_edges()
    z, s = LID_TOP - PANE_BED, PANE_SLACK
    return at(x0 + s, y0 + s, z, x1 - s, y1 - s, z + PANE_T)


def lid():
    under = LID_TOP - PLATE  # inside face of the front
    shell = slab(GAP + WALL, SEAM, LID_TOP).faces(">Z").edges().chamfer(0.4)
    body = shell.cut(slab(GAP, SEAM, under)).cut(slab(GAP + LIP_T + LIP_GAP, SEAM, LIP + LIP_ROOM))

    for x, y in WING_HOLES:  # down onto the display's mounting ears
        body = body.union(cyl(x, y, EAR_POST, WING_TOP, under + 0.1))
    for x, y in STRIP_HOLES:  # down onto the two standoffs by the buttons
        body = body.union(cyl(x, y, 6.0, STANDOFF, under + 0.1))
    # the right one stands 0.2 mm from the wall, a gap that traps powder: join them
    x, y = STRIP_HOLES[1]
    body = body.union(at(x, y - 2.0, STANDOFF, W + GAP + 0.5, y + 2.0, under + 0.1))
    body = body.union(guides())

    # nothing of the lid within 0.6 mm of the glass's edge or GLASS_ROOM of its
    # face
    x0, y0, x1, y1 = GLASS
    body = body.cut(at(x0 - 0.6, y0 - 0.6, STANDOFF, x1 + 0.6, y1 + 0.6, under))
    top = GLASS_TOP + GLASS_ROOM
    body = body.cut(at(x0 - 0.2, y0 - 0.2, STANDOFF, x1 + 0.2, y1 + 0.2, top))
    clear = GLASS_CLEAR
    body = body.cut(at(x0 - clear, y0 - clear, STANDOFF, x1 + clear, y1 + clear, top))

    body = body.cut(window(window_edges(under - 0.1), under - 0.1, LID_TOP + 0.1)).cut(pane_bed())

    for x, y in BUTTONS + SERVICE:
        body = body.cut(cyl(x, y, BORE, GUIDE_Z - 0.1, FRONT + 0.1))
    for x, y in WING_HOLES + STRIP_HOLES:
        body = body.cut(cyl(x, y, SCREW, STANDOFF - 0.1, FRONT + 0.1))
        body = body.cut(cone(x, y, SINK[0], SCREW, FRONT - SINK[1]))  # the cone's tip
    for x, y in LIGHTS:
        body = body.cut(cyl(x, y, PIPE_HOLE, SLEEVE_END - 0.1, FRONT + 0.1))
    x, y = LIGHTS[1]
    beside, up = SLEEVE_OPEN
    body = body.cut(at(x - SLEEVE_D, y + beside, SLEEVE_END - 0.1, x + SLEEVE_D, y + SLEEVE_D, up))

    body = body.cut(opening("left", *CARD_SLOT, flare=0))
    body = body.cut(opening("left", *CARD_RECESS, depth=WALL - 1.0))
    w, z0, z1 = VENT
    for y in VENTS:
        body = body.cut(opening("right", y - w / 2, y + w / 2, z0, z1, w / 2 - 0.01, flare=0))
    return body.cut(ports())


def lettering_raised(sink=0.0):
    """The faceplate's words, starting `sink` below its surface."""
    out = None
    for text, x, y in WORDS:
        one = lettering.word(text, x, -y, FRONT - sink, RAISED + sink)
        out = one if out is None else out.union(one)
    return out


def blank_plate():
    """The faceplate without its letters."""
    plate = slab(GAP + WALL - EDGE, LID_TOP, FRONT).faces(">Z").edges().chamfer(PLATE_CHAMFER)
    # as wide at the back as the hole in the ledge below, so it overlaps the pane
    edges = window_edges(LID_TOP - PANE_BED)
    plate = plate.cut(window(edges, LID_TOP, FRONT + 0.01))
    for x, y in BUTTONS + SERVICE:
        plate = plate.cut(cyl(x, y, BORE + LOOSE, LID_TOP - 0.1, FRONT + 0.1))
    for x, y in WING_HOLES + STRIP_HOLES:
        plate = plate.cut(cyl(x, y, SCREW + LOOSE, LID_TOP - 0.1, FRONT + 0.1))
        plate = plate.cut(cyl(x, y, SINK[0], FRONT - SINK[1], FRONT + 0.1))
        plate = plate.cut(cone(x, y, SINK[0], SCREW, FRONT - SINK[1]))
    for x, y in LIGHTS:
        plate = plate.cut(cyl(x, y, PIPE_HOLE + LOOSE, LID_TOP - 0.1, FRONT + 0.1))
    return plate


def faceplate():
    return blank_plate().union(lettering_raised(sink=0.1))


def button(top=PROUD):
    """One button cap, standing at the origin: four needed, and two with top=SUNK."""
    cap = cyl(0, 0, CAP_D, FLANGE_Z[1], FRONT + top).faces(">Z").edges().chamfer(0.5)
    flange = cyl(0, 0, FLANGE_D, *FLANGE_Z)
    stem = cyl(0, 0, STEM_D, SWITCH_TOP + 0.1, FLANGE_Z[0])
    return cap.union(flange).union(stem)


def caps_fitted():
    return [button().translate((x, -y, 0)) for x, y in BUTTONS] + [
        button(SUNK).translate((x, -y, 0)) for x, y in SERVICE
    ]


def light_rods():
    return [cyl(x, y, PIPE_D, PIPE_END, FRONT) for x, y in LIGHTS]


def front_heads():
    """The six flat heads as deep as they go in their countersinks."""
    top = FRONT - SINK[1] - (SINK[0] - FLAT_HEAD) / 2
    out = None
    for x, y in WING_HOLES + STRIP_HOLES:
        one = cone(x, y, FLAT_HEAD, 2.5, top).cut(cyl(x, y, 1.5, top - 0.7, top + 0.1))
        out = one if out is None else out.union(one)
    return out


def back_heads():
    d, h = SCREW_HEAD
    seat = BACK + BACK_HEAD[1]
    out = None
    for x, y in WING_HOLES + STRIP_HOLES:
        one = cyl(x, y, d, seat - h, seat).cut(cyl(x, y, 1.5, seat - h - 0.1, seat - h + 0.9))
        out = one if out is None else out.union(one)
    return out


def parts():
    return {
        "case_base": (base(), SHELL),
        "case_lid": (lid(), SHELL),
        "case_faceplate": (faceplate(), BLACK),
        "case_button": (button(), CAP),
        "case_button_short": (button(SUNK), CAP),
        "case_base_battery": (base(battery=True), SHELL),
        "case_battery_shield": (shield(), SHELL),
    }


def write():
    os.makedirs(OUT, exist_ok=True)
    made = parts()
    for name in ("case_base", "case_base_battery"):
        b = made[name][0].union(made["case_lid"][0]).val().BoundingBox()
        print(f"outside with {name}: {b.xlen:.1f} x {b.ylen:.1f} x {FRONT - b.zmin:.1f} mm")
    x0, y0, x1, y1 = pane_edges()
    print(f"cut the pane to {x1 - x0 - 2 * PANE_SLACK:.1f} x {y1 - y0 - 2 * PANE_SLACK:.1f} mm")
    print(f"cut the two light rods to {FRONT - PIPE_END:.1f} mm")
    for name, (shape, colour) in made.items():
        assy = cq.Assembly(name=name)
        if name == "case_faceplate":  # two colours, for the pictures
            assy.add(lettering_raised(), name="letters", color=WHITE)
            assy.add(blank_plate(), name=name + "_body", color=colour)
        else:
            assy.add(shape, name=name + "_body", color=colour)
        assy.export(os.path.join(OUT, name + ".step"))
        if name == "case_faceplate":  # from z = 0, so its colour change is at PLATE_T
            shape = shape.translate((0, 0, -LID_TOP))
        cq.exporters.export(
            shape, os.path.join(OUT, name + ".stl"), tolerance=0.02, angularTolerance=0.1
        )
        v = shape.val()
        print(f"  {name}: {v.Volume() / 1000:.1f} cm3, {len(v.Solids())} solid(s)")
    # for the pictures only: the six caps, the light rods and the screws in place,
    # and the two standoffs by the buttons (the other four come with the
    # display's shape)
    caps = posts = None
    for one in caps_fitted():
        caps = one if caps is None else caps.union(one)
    for x, y in STRIP_HOLES:
        one = cq.Workplane("XY").center(x, -y).polygon(6, 5.0 / 0.866).circle(1.1).extrude(STANDOFF)
        posts = one if posts is None else posts.union(one)
    assy = cq.Assembly(name="case_extras_fitted")
    assy.add(caps, name="caps", color=CAP)
    assy.add(posts, name="standoffs", color=NYLON)
    for i, rod in enumerate(light_rods()):
        assy.add(rod, name=f"light_rod_{i}", color=cq.Color(0.55, 0.95, 0.60))
    assy.add(front_heads().union(back_heads()), name="screws", color=cq.Color(0.10, 0.10, 0.11))
    assy.export(os.path.join(OUT, "case_extras_fitted.step"))


def inside(path):
    """A picture of the base from the front, with the magnets in their pockets."""
    from cadquery import vis

    magnets = None
    for x, y in MAGNETS:
        one = cyl(x, y, MAGNET_D, BACK + SKIN, BACK + SKIN + MAGNET_T)
        magnets = one if magnets is None else magnets.union(one)
    assy = cq.Assembly()
    assy.add(base(), color=cq.Color(0.32, 0.34, 0.37))
    assy.add(magnets, color=cq.Color(0.82, 0.82, 0.84))
    vis.show(
        assy,
        screenshot=path,
        interact=False,
        width=1600,
        height=1100,
        trihedron=False,
        roll=0,
        elevation=-38,
        zoom=1.35,
        gradient=False,
        bgcolor=(0.93, 0.93, 0.95),
        fxaa=True,
    )


def battery_view(path):
    """A picture of the battery version pulled apart: base, magnets, battery, shield."""
    from cadquery import vis

    assy = cq.Assembly()
    assy.add(base(battery=True), color=cq.Color(0.32, 0.34, 0.37))
    for x, y in MAGNETS:
        one = cyl(x, y, MAGNET_D, DEEP_BACK + SKIN, DEEP_BACK + SKIN + MAGNET_T)
        assy.add(one, color=cq.Color(0.82, 0.82, 0.84))
    assy.add(pack("long battery").translate((0, 0, 24)), color=cq.Color(0.80, 0.66, 0.30))
    assy.add(shield().translate((0, 0, 42)), color=cq.Color(0.45, 0.47, 0.50))
    vis.show(
        assy,
        screenshot=path,
        interact=False,
        width=1600,
        height=1300,
        trihedron=False,
        roll=0,
        elevation=-60,
        zoom=1.15,
        gradient=False,
        bgcolor=(0.93, 0.93, 0.95),
        fxaa=True,
    )


def kit(path):
    """A picture of every printed part laid out: base, lid, faceplate, caps, sensor holder."""
    from cadquery import vis
    from gen_sensor_holder import holder

    made = parts()
    grey = cq.Color(0.32, 0.34, 0.37)

    def rest(shape, x, y):
        """Move a part sideways and stand it on the same table as the base."""
        return shape.translate((x, y, BACK - shape.val().BoundingBox().zmin))

    assy = cq.Assembly()
    assy.add(made["case_base"][0], color=grey)
    assy.add(rest(made["case_lid"][0], W + 16, 0), color=grey)
    # the letters go on as their own shape, for their colour
    drop = (2 * W + 32, 0, BACK - LID_TOP)
    assy.add(blank_plate().translate(drop), color=BLACK)
    assy.add(lettering_raised().translate(drop), color=WHITE)
    for i in range(6):
        cap = made["case_button" if i < 4 else "case_button_short"][0]
        assy.add(rest(cap, 6 + i * 12, -(H + 36)), color=CAP)
    assy.add(rest(holder(), 2 * W + 44, -(H + 68)), color=grey)
    vis.show(
        assy,
        screenshot=path,
        interact=False,
        width=1600,
        height=1100,
        trihedron=False,
        roll=0,
        elevation=-38,
        zoom=1.3,
        gradient=False,
        bgcolor=(0.93, 0.93, 0.95),
        fxaa=True,
    )


def overlaps(name, shape, others):
    """Print and count the solids in `others` that `shape` cuts into."""
    s, bad = shape.val(), 0
    sb = s.BoundingBox()
    for label, other in others:
        ob = other.BoundingBox()
        if (
            ob.xmin > sb.xmax
            or ob.xmax < sb.xmin
            or ob.ymin > sb.ymax
            or ob.ymax < sb.ymin
            or ob.zmin > sb.zmax
            or ob.zmax < sb.zmin
        ):
            continue
        common = s.intersect(other)
        if common.Volume() > 0.01:
            cb = common.BoundingBox()
            bad += 1
            print(
                f"  {name} overlaps {label} by {common.Volume():.2f} mm3 at"
                f" x {cb.xmin:.1f}..{cb.xmax:.1f}"
                f" y {-cb.ymax:.1f}..{-cb.ymin:.1f}"
                f" z {cb.zmin:.1f}..{cb.zmax:.1f}"
            )
    return bad


def check(step, battery=False):
    """List every overlap between the case and the assembled board.

    With `battery`, the deep base, the shield, the largest packs and the plug
    are checked against the board and against each other.
    """
    # KiCad's export puts the parts' seating plane 1.6 above its z = 0
    board = cq.importers.importStep(step).translate((0, 0, -BOARD_T))
    solids = [("a part", s) for s in board.solids().vals()]
    if battery:
        x0, y0, x1, y1 = PLUG
        shapes = {
            "deep base": base(battery=True),
            "shield": shield(),
            **{which: pack(which) for which in BATTERIES},
            "plug": at(x0, y0, -6.5, x1, y1 - 0.6, -BOARD_T - 0.1),
        }
    else:
        shapes = {"base": base(), "lid": lid(), "faceplate": faceplate()}
        for i, cap in enumerate(caps_fitted(), 1):
            shapes[f"button {i}"] = cap
        shapes["fan light rod"], shapes["air light rod"] = light_rods()
        shapes["window pane"] = pane()
        shapes["screw heads"] = front_heads().union(back_heads())
    print(f"checking {', '.join(shapes)} against {len(solids)} board solids")
    bad = 0
    for i, (name, shape) in enumerate(shapes.items()):
        rest = [(n, s.val()) for n, s in list(shapes.items())[i + 1 :]]
        if name in BATTERIES:  # one or the other is fitted, never both
            rest = [(n, s) for n, s in rest if n not in BATTERIES]
        bad += overlaps(name, shape, solids + rest)
    if battery:
        below = [s for _n, s in solids if s.BoundingBox().zmin < -BOARD_T - 0.5]
        gap = min(shapes["shield"].val().distance(s) for s in below)
        packs = [shapes[which].val() for which in BATTERIES]
        room = SHIELD[0] - packs[0].BoundingBox().zmax
        under = min(p.distance(s) for p in packs for s in below)
        print(
            f"shield to the nearest solder tail or socket {gap:.1f} mm,"
            f" to the battery {room:.1f} mm; battery to the nearest solder tail"
            f" or socket {under:.1f} mm"
        )
    print("no overlaps" if not bad else f"{bad} overlap(s)")
    return bad


if __name__ == "__main__":
    pictures = {"inside": inside, "kit": kit, "battery": battery_view}
    if len(sys.argv) > 2 and sys.argv[1] == "check":
        sys.exit(1 if check(sys.argv[2], "battery" in sys.argv[3:]) else 0)
    if len(sys.argv) > 2 and sys.argv[1] in pictures:
        pictures[sys.argv[1]](sys.argv[2])
        sys.exit(0)
    write()
