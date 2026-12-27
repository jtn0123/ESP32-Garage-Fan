#!/usr/bin/env python3
"""Draw the printed case into ../case/: base, lid, faceplate, two lengths of
button cap, a cable tag, two deep bases and a shield (STEP + STL).

With the CAD environment in tools/requirements.txt activated, run

  python tools/gen_case.py
  python tools/gen_case.py check BOARD.step
  python tools/gen_case.py inside PICTURE.png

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

How it goes together: six 15 mm female-female M2.5 standoffs. Screws from the
back go through the base and the board into them; screws from the front go
through the faceplate and the lid (and, at four of them, the display's mounting ears) into
their other end. The lid therefore rests on the standoffs, not on the base:
the two shells meet with a small gap, hidden by an overlapping lip.

With a battery, a deeper base replaces the ordinary one; everything else is the
same. The battery lies on a flat bed over the magnets, and a separate shield
sits between it and the solder joints under the board.
"""

import argparse
import math
import os

import cadquery as cq
from gen_3d import NYLON, box
import layout as L
import lettering
from stack import (
    GLASS_ROOM,
    GLASS_TOP,
    PANE_BED,
    PANE_SIZE,
    PANE_SLACK,
    PANE_T,
    STANDOFF,
    WING_TOP,
    roof,
)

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
LID_TOP = roof(GLASS_TOP)  # outside of the lid's front, where the faceplate lies
PLATE_T, RAISED = 1.2, 0.8  # the faceplate, and its letters: whole 0.2 mm layers
FRONT = LID_TOP + PLATE_T  # outside of the front
SEAM = 0.7  # the lid's skirt stops this far above the base's rim: it must never touch first
LIP, LIP_T, LIP_GAP = 1.6, 1.0, 0.3  # the base's inner lip: height, thickness, slack
LIP_ROOM = 0.8  # above the lip, more than SEAM: the lip must not hold the lid up either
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
# At the front, flat (countersunk) heads: up to 4.7 across, with a 90 degree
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
# (39.5, 24.5). Full-height rims. Clip solder tails to clear the magnets.
MAGNET_D, MAGNET_T, SKIN = 10.0, 3.0, 1.2
POCKET_D, RIM_D = MAGNET_D + 0.5, MAGNET_D + 3.0
MAGNETS = [(23.0, 4.75), (46.0, 4.75), (20.0, 21.3), (21.0, 39.5), (48.0, 39.5), (34.5, 50.5)]

# The battery version. The shield rests on the shoulders of the four corner
# posts; pegs under the board stop it lifting. Solder tails may reach 3 mm
# below the board, to -4.6.
DEEP_BACK = -22.2  # room for 3.5 mm insulated NTCs plus tolerance
SHIELD = (-6.4, -5.2)  # bottom and top of the shield
SHOULDER = FOOT  # post diameter below the shield
SCREW_SEAT = -6.8  # under the screw heads: 12 mm screws here, not 10
# Outer envelopes including protection PCB, seams, folds and insulation.
# Origin is the upper left of the controller, NOT the inside wall.
TAPE = 0.5
BATTERIES = {
    "wide battery": (10.23, 1.0, 44.5, 38.0, 6.5),
    "long battery": (19.5, 0.2, 35.0, 51.5, 6.0),
}
BED = (8.0, -GAP - 0.1, 57.0, 54.0)
BED_Z = DEEP_BACK + SKIN + MAGNET_T
SHIELD_EDGE = (WING_HOLES[0][0], 0.5, WING_HOLES[1][0], 44.2)
SHIELD_NOTCH = (26.0, 35.5, 44.5)  # J6 and J7 wire corridor
PEGS = [(30.0, 5.0), (53.0, 5.0), (14.0, 26.0), (30.0, 21.3), (54.0, 21.3), (14.0, 38.0)]
# Exposed part of the seated plug, forward of the shrouded header.
PLUG = (29.6, 41.0, 36.4, 45.45)
FRONT_SCREW, BACK_SCREW, DEEP_SCREW = 12, 10, 12
SHAFT = 2.45  # plain shank gauge. Check the real M2.5 threads through the Wing.


def guides_for_pack(which):
    """Rounded end stops, split to clear the magnet pockets and cable path."""
    x, y, w, h, _ = BATTERIES[which]
    right = x + w + 0.65
    stops = [(right, 10.5, right + 1.2, 32.5)]
    if which == "wide battery":
        stops += [
            (x - 1.85, 10.5, x - 0.65, 32.5),
            (30, -0.9, 39, y - 0.65),
            (11.3, y + h + 0.65, 14.4, y + h + 1.85),
            (53.6, y + h + 0.65, 56.65, y + h + 1.85),
        ]
    else:
        # The inside top wall is the fourth stop.
        stops += [
            (x - 1.85, 10.9, x - 0.65, 14.4),
            (x - 1.85, 28.7, x - 0.65, 32.7),
            (23, y + h + 0.7, 26.5, y + h + 1.9),
            (45, y + h + 0.7, 51, y + h + 1.9),
        ]
    # A beveled crown preserves the rounded footprint. A second fillet
    # here produced invalid toroidal faces on KiCad's assembled STEP export.
    for x0, y0, x1, y1 in stops:
        yield (
            at(x0, y0, BED_Z - 0.1, x1, y1, BED_Z + 3.0)
            .edges("|Z")
            .fillet(0.5)
            .faces(">Z")
            .edges()
            .chamfer(0.35)
        )


# Openings in the bottom wall, sized to let each plug's moulding in:
# (x0, x1, z0, z1, corner radius).
# Plug gauges are independent of port dimensions. x and z locate the axis
# relative to the controller. The full shoulder, including ears, must clear.
PLUG_GAUGES = (
    (8.8, 3.75, 16.5, 9.5, "J1"),
    (45.5, 2.05, 7.0, 5.0, "J3"),
    (57.8, 1.63, 13.4, 7.6, "J2"),
)
PORTS = (
    (-0.05, 17.65, -1.6, 9.1, 1.25),  # fan, 16.5 x 9.5 gauge
    (41.55, 49.45, -1.05, 5.15, 0.8),  # JST-SH including ears
    (50.65, 64.95, -2.65, 5.85, 0.9),  # USB-C, 13.4 x 7.6 gauge
)
FLARE = 0.5  # fan opening and SD recess only, preserve the 1.2 mm web
# Two tongues below the fan and sensor openings: a neck with a wider head. A cable tie
# round the plug and the neck, held by the head, takes a tug on the cable: (x0, x1 of
# the head, length, how much narrower the neck is on each side).
TONGUES = ((0.8, 16.8, 11.0, 1.6), (41.5, 48.0, 10.0, 1.2))
TONGUE_Z, TONGUE_HEAD = (-5.1, -1.95), 2.8  # clear of the steel, so a tie fits behind
# Each tongue curves into the wall at its sides and underneath, so that a tug on
# the cable does not find a sharp corner to start a crack; its head is rounded.
TONGUE_FLARE, TONGUE_ROOT, TONGUE_CORNER, TONGUE_SOFT = 2.5, 1.8, 1.0, 0.5
# The display's memory card ends inside the left wall. It goes in and out
# through a slot the width of its socket, (y0, y1, z0, z1, corner radius), set in a
# recess that thins the wall to 1.0 so the card's end is level with it for a
# fingernail. The slot is 1.9 mm taller than the card needs on each side.
CARD_SLOT = (13.9, 29.0, STANDOFF - 3.44, STANDOFF + 1.36, 1.5)
CARD_RECESS = (12.4, 30.5, STANDOFF - 4.44, STANDOFF + 2.36, 2.5)
# Equalisation and air circulation. Keep 1.3 mm above the seam recess.
VENTS, VENT = (45.0, 48.0, 51.0), (1.5, 3.7, 9.0)

GLASS = (  # the display's glass, from the wing frame
    L.WING_PANEL[0] - L.LEFT,
    L.WING_PANEL[1] - L.TOP,
    L.WING_PANEL[2] - L.LEFT,
    L.WING_PANEL[3] - L.TOP,
)
WINDOW_MARGIN = 0.75  # window edge beyond the picture area, at the inside face
WINDOW_TAPER = 30  # degrees: wider at the front, for viewing at an angle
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
# The cable end is visible with the two shells closed.
WORDS += [(word, 7.3, 44.95 + i * 5.05) for i, word in enumerate(("FAN", "ONLY", "NOT", "USB"))]
GUIDE_Z = 8.2  # underside of the blocks that guide the button caps
BORE, CAP_D, FLANGE_D, STEM_D = 6.7, 6.0, 7.3, 3.5
GUIDE_PAD = BORE / 2 + 1.2  # block edge, from the centre of an end button
# Each light comes up through a 3 mm clear acrylic rod, glued into the lid level
# with the faceplate and ending just above its LED (whose top is at 0.6).
PIPE_D, PIPE_HOLE, PIPE_END = 3.0, 3.4, 1.5
LED_TUNNEL = PIPE_HOLE / 2 + 1.2  # the guide blocks enclose the rods' holes
# Below the guide blocks a dark sleeve goes on round each rod, down to just above
# the small parts beside the LED, so that neither light shows in the other's rod.
SLEEVE_D, SLEEVE_END = PIPE_HOLE + 2.1, 1.2
# The air light's sleeve is open below this height on the side that faces the USB-C
# socket, which it would almost touch. That side faces away from the fan light.
SLEEVE_OPEN = (1.2, 4.0)  # how far from the rod's middle, and up to what height
# Allow 0.8 mm under the guide to avoid holding RESET during assembly.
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
        p = opening("cable", *port, flare=FLARE if port == PORTS[0] else 0.0)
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


def base(battery=False, which="wide battery"):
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
            shoulder = cyl(x, y, SHOULDER, floor, SHIELD[0])
            # Flats on the pack side keep the maximum rectangular gauge
            # clear even at the corners. Retain full-height bearing lands.
            if (x, y) in WING_HOLES:
                d = 1 if x < W / 2 else -1
                shoulder = shoulder.cut(at(x + 4.75 * d, y - 6, floor - 0.1, x + 6 * d, y + 6, 0))
            elif (x, y) == STRIP_HOLES[0]:
                shoulder = shoulder.cut(at(x - 6, y - 6, floor - 0.1, x + 6, y - 4.55, 0))
            body = body.union(shoulder)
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
    if battery:
        for stop in guides_for_pack(which):
            body = body.union(stop)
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
        a, b = sorted((x - side, x + side * 3.4))
        c, d = (y0 - 1, y - 1.5) if upper else (y + 1.5, y1 + 1)
        plate = plate.cut(at(a, c, SHIELD[0] - 0.1, b, d, 0))
    x0, y0, x1 = SHIELD_NOTCH
    return plate.cut(at(x0, y0, SHIELD[0] - 0.1, x1, y1 + 0.1, SHIELD[1] + 0.1))


def pack(which):
    """One of the largest batteries that fit, lying on 0.5 mm of tape."""
    x, y, w, h, t = BATTERIES[which]
    z = BED_Z + TAPE
    return at(x, y, z, x + w, y + h, z + t)


# Two independent, electrically insulated probe bodies including adhesive.
# Positive clearance above both probes is mandatory. Their leads head down
# into the right half of the notch, beside the J6 plug.
PROBE_X = (35.5, 41.2)
PROBE_Y = 30.25
PROBE_SIZE = (4.2, 6.5, 3.5)


def probe_gauges(which):
    top = BED_Z + TAPE + BATTERIES[which][-1]
    w, h, t = PROBE_SIZE
    return [
        at(x - w / 2, PROBE_Y - h / 2, top, x + w / 2, PROBE_Y + h / 2, top + t) for x in PROBE_X
    ]


def pack_room(which):
    return SHIELD[0] - BED_Z - TAPE - BATTERIES[which][-1]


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
    # Stock pane dimensions are independent of the bevel and glass thickness.
    x0, y0, x1, y1 = window_edges(LID_TOP - PANE_BED)
    x, y = (x0 + x1) / 2, (y0 + y1) / 2
    u, v = (d / 2 + PANE_SLACK for d in PANE_SIZE)
    if LID_TOP - PANE_BED - (GLASS_TOP + GLASS_ROOM) < 1.2:
        raise ValueError("Glass pocket removes the window ledge. Adjust roof height.")
    # Check retention even when the pane slides all the way to one side.
    if min(u - (x1 - x0) / 2, v - (y1 - y0) / 2) - 2 * PANE_SLACK < 0.8:
        raise ValueError("Insufficient overlap below the pane or faceplate")
    return x - u, y - v, x + u, y + v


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
    body = body.cut(opening("left", *CARD_RECESS, depth=WALL - 1.2))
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
        one = one.union(cyl(x, y, SHAFT, top - FRONT_SCREW, top - (FLAT_HEAD - 2.5) / 2 + 0.05))
        out = one if out is None else out.union(one)
    return out


def back_heads(battery=False):
    d, h = SCREW_HEAD
    seat = SCREW_SEAT if battery else BACK + BACK_HEAD[1]
    out = None
    for x, y in WING_HOLES + STRIP_HOLES:
        one = cyl(x, y, d, seat - h, seat).cut(cyl(x, y, 1.5, seat - h - 0.1, seat - h + 0.9))
        one = one.union(
            cyl(x, y, SHAFT, seat - 0.05, seat + (DEEP_SCREW if battery else BACK_SCREW))
        )
        out = one if out is None else out.union(one)
    return out


def cable_tag():
    """Loop a narrow tie through the slot beside the fan plug."""
    return tag_blank().union(tag_letters(sink=0.1))


def tag_blank():
    tag = at(0, 0, 0, 34, 13, PLATE_T).edges("|Z").fillet(1.5)
    slot = at(1.8, 3.5, -1, 4.2, 9.5, 2).edges("|Z").fillet(0.8)
    return tag.cut(slot)


def tag_letters(sink=0):
    return lettering.word("FAN ONLY", 19.1, -3.9, PLATE_T - sink, RAISED + sink).union(
        lettering.word("NOT USB", 19.1, -9.1, PLATE_T - sink, RAISED + sink)
    )


def parts():
    return {
        "case_base": (base(), SHELL),
        "case_lid": (lid(), SHELL),
        "case_faceplate": (faceplate(), BLACK),
        "case_button": (button(), CAP),
        "case_button_short": (button(SUNK), CAP),
        "case_base_battery": (base(battery=True), SHELL),
        "case_base_battery_long": (base(True, "long battery"), SHELL),
        "fan_cable_tag": (cable_tag(), BLACK),
        "case_battery_shield": (shield(), SHELL),
    }


def write():
    os.makedirs(OUT, exist_ok=True)
    made = parts()
    for name in ("case_base", "case_base_battery", "case_base_battery_long"):
        b = made[name][0].union(made["case_lid"][0]).val().BoundingBox()
        print(f"size of {name}: {b.xlen:.1f} x {b.ylen:.1f} x {FRONT - b.zmin:.2f} mm to flat face")
    x0, y0, x1, y1 = pane_edges()
    print(f"cut the pane to {x1 - x0 - 2 * PANE_SLACK:.1f} x {y1 - y0 - 2 * PANE_SLACK:.1f} mm")
    print(f"cut the two light rods to {FRONT - PIPE_END:.2f} mm max")
    for name, (shape, colour) in made.items():
        if not shape.val().isValid() or len(shape.val().Solids()) != 1:
            raise ValueError(f"Invalid or separated print {name}")
        assy = cq.Assembly(name=name)
        if name == "case_faceplate":  # two colours, for the pictures
            assy.add(lettering_raised(), name="letters", color=WHITE)
            assy.add(blank_plate(), name=name + "_body", color=colour)
        elif name == "fan_cable_tag":
            assy.add(tag_blank(), name=name + "_body", color=BLACK)
            assy.add(tag_letters(), name="letters", color=WHITE)
        else:
            assy.add(shape, name=name + "_body", color=colour)
        assy.export(os.path.join(OUT, name + ".step"))
        # STLs stand on the bed. STEP files stay in assembly coordinates.
        shape = shape.translate((0, 0, -shape.val().BoundingBox().zmin))
        cq.exporters.export(
            shape, os.path.join(OUT, name + ".stl"), tolerance=0.02, angularTolerance=0.1
        )
        v = shape.val()
        print(f"  {name}: {v.Volume() / 1000:.1f} cm3, {len(v.Solids())} solid(s)")
    # Include the following items in interference checks and assembly renders.
    # and the two standoffs by the buttons (the other four come with the
    # display's shape)
    caps = posts = None
    for one in caps_fitted():
        caps = one if caps is None else caps.union(one)
    for x, y in STRIP_HOLES:
        one = (
            cq.Workplane("XY").center(x, -y).polygon(6, 5.0 / 0.866).circle(1.26).extrude(STANDOFF)
        )
        posts = one if posts is None else posts.union(one)
    # With the lid off, the loose buttons, rods, pane and front screws
    # would be on the bench. Show what is actually held by the rear screws.
    opened = cq.Assembly(name="case_extras_open")
    opened.add(posts, name="standoffs", color=NYLON)
    opened.add(back_heads(), name="rear_screws", color=BLACK)
    for i, (x, y) in enumerate(MAGNETS):
        opened.add(
            cyl(x, y, MAGNET_D, BACK + SKIN, BACK + SKIN + MAGNET_T), name=f"magnet_{i}", color=CAP
        )
    opened.export(os.path.join(OUT, "case_extras_open.step"))
    for which, name in (
        (None, "case_extras_fitted"),
        ("wide battery", "case_extras_battery"),
        ("long battery", "case_extras_battery_long"),
    ):
        battery = which is not None
        assy = cq.Assembly(name=name)
        assy.add(caps, name="caps", color=CAP)
        assy.add(posts, name="standoffs", color=NYLON)
        for i, rod in enumerate(light_rods()):
            assy.add(rod, name=f"light_rod_{i}", color=cq.Color(0.55, 0.95, 0.60))
        assy.add(front_heads().union(back_heads(battery)), name="screws", color=BLACK)
        assy.add(pane(), name="pane", color=cq.Color(0.7, 0.85, 0.98, 0.12))
        for i, (x, y) in enumerate(MAGNETS):
            z = (DEEP_BACK if battery else BACK) + SKIN
            assy.add(cyl(x, y, MAGNET_D, z, z + MAGNET_T), name=f"magnet_{i}", color=CAP)
        if battery:
            assy.add(shield(), name="shield", color=CAP)
            assy.add(pack(which), name="inert_gauge", color=cq.Color(0.81, 0.67, 0.30))
            for i, probe in enumerate(probe_gauges(which)):
                assy.add(probe, name=f"pack_probe_{i}", color=cq.Color(0.11, 0.44, 0.50))
        assy.export(os.path.join(OUT, name + ".step"))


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


def battery_view(path, which="wide battery"):
    """A picture of the battery version pulled apart: base, magnets, battery, shield."""
    from cadquery import vis

    assy = cq.Assembly()
    assy.add(base(True, which), color=cq.Color(0.32, 0.34, 0.37))
    for x, y in MAGNETS:
        one = cyl(x, y, MAGNET_D, DEEP_BACK + SKIN, DEEP_BACK + SKIN + MAGNET_T)
        assy.add(one, color=cq.Color(0.82, 0.82, 0.84))
    assy.add(pack(which).translate((0, 0, 24)), color=cq.Color(0.80, 0.66, 0.30))
    for probe in probe_gauges(which):
        assy.add(probe.translate((0, 0, 24)), color=cq.Color(0.11, 0.44, 0.50))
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
    """Standard kit with fan tag. Deep case parts have separate views."""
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
    tag_move = (W + 18, -(H + 29), BACK)
    assy.add(tag_blank().translate(tag_move), color=BLACK)
    assy.add(tag_letters().translate(tag_move), color=WHITE)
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


def main():
    pictures = {
        "inside": inside,
        "kit": kit,
        "battery": battery_view,
        "long": lambda path: battery_view(path, "long battery"),
    }
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command")
    check = commands.add_parser("check")
    check.add_argument("step")
    check.add_argument("variant", nargs="?", choices=("battery",))
    for name in pictures:
        commands.add_parser(name).add_argument("path")
    args = parser.parse_args()
    if args.command is None:
        write()
    elif args.command == "check":
        from verify_fit import check_assembly

        # Failed checks raise. Never regenerate files on a malformed check command.
        check_assembly(args.step, args.variant == "battery")
    else:
        pictures[args.command](args.path)


if __name__ == "__main__":
    main()
