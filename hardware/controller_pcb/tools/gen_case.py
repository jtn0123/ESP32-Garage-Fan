#!/usr/bin/env python3
"""Draw the printed case into ../case/: base, lid and button cap (STEP + STL).

  uv run --no-project --python 3.12 --with cadquery python tools/gen_case.py
  uv run --no-project --python 3.12 --with cadquery python tools/gen_case.py check BOARD.step
  uv run --no-project --python 3.12 --with cadquery python tools/gen_case.py inside PICTURE.png

`check` intersects every case part with a 3D export of the assembled board
and lists whatever overlaps; `inside` pictures the base with its magnets and
`kit PICTURE.png` every printed part laid out. ../case.sh runs them all and
renders the other pictures.

Numbers here are millimetres from the board's top-left corner: x to the
right, y DOWN the board, z up from the board's top face. Part positions come
from layout.py; connector outlines are the footprints' own drawings.

It hangs on steel by six disc magnets sealed into the back. No wall is
thinner than 1 mm, the print service's stated minimum for nylon.

How it goes together: six 11 mm female-female M2.5 standoffs. Screws from the
back go through the base and the board into them; screws from the front go
through the lid (and, at four of them, the display's mounting ears) into
their other end. The lid therefore rests on the standoffs, not on the base:
the two shells meet with a small gap, hidden by an overlapping lip.
"""

import os
import sys

import cadquery as cq
from gen_3d import NYLON, box
import layout as L

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "case")
SHELL = cq.Color(0.20, 0.21, 0.23)
CAP = cq.Color(0.55, 0.56, 0.58)

W, H = L.RIGHT - L.LEFT, L.BOTTOM - L.TOP  # board size
BOARD_T = 1.6
GAP = 0.5  # board edge to the inside of the wall
WALL = 2.3
FLOOR = 2.4
PLATE = 2.0  # the lid's front
BACK = -7.5  # outside of the back
FRONT = 16.2  # outside of the front
INSIDE = BACK + FLOOR  # top of the floor
SEAM = 0.3  # the lid's skirt stops this far above the base's rim
LIP, LIP_T, LIP_GAP = 1.6, 1.0, 0.3  # the base's inner lip: height, thickness, slack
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
SERVICE = [spot(r) for r in ("SW5", "SW6")]  # RESET, BOOT: the same cap
LED = spot("D3")

SCREW, HEAD = 2.9, 5.4  # M2.5 clearance hole, pan-head pocket
BACK_POCKET, FRONT_POCKET = 2.2, 1.2  # head pocket depths
BOSS, FOOT = 7.0, 10.0

# Mounting: disc magnets in pockets in the floor, sealed in by the board. They
# stay left of the antenna (x > 62), at least 10 mm from the converter's coil
# (39.5, 24.5) and clear of every through-hole solder joint.
MAGNET_D, MAGNET_T, SKIN = 10.0, 3.0, 1.0
MAGNETS = [(23.0, 4.75), (46.0, 4.75), (20.0, 21.3), (21.0, 39.5), (48.0, 39.5), (34.5, 50.5)]

# Openings in the bottom wall, sized to let each plug's moulding in:
# (x0, x1, z0, z1).
PORTS = (
    (0.55, 17.05, -1.0, 8.5),  # J1 fan cable (USB-A shape)
    (43.0, 50.0, -0.3, 4.5),  # J3 sensors
    (51.4, 64.2, -1.9, 5.1),  # J2 USB-C
)
# The display's memory card ends 1 mm inside the left wall. It goes in and out
# through a slot the width of its socket, (y0, y1, z0, z1), set in a recess
# that thins the wall to 1.0 so the card's end is level with it for a fingernail.
CARD_SLOT = (13.9, 29.0, 8.6, 11.4)
CARD_RECESS = (12.4, 30.5, 6.6, 13.4)
# Three slots in the right wall beside the barometer, below the antenna: the
# y of each, then (width, z0, z1).
VENTS, VENT = (45.0, 48.0, 51.0), (1.5, 3.0, 9.0)

GLASS = (  # the display's glass, from the wing frame
    L.WING_PANEL[0] - L.LEFT,
    L.WING_PANEL[1] - L.TOP,
    L.WING_PANEL[2] - L.LEFT,
    L.WING_PANEL[3] - L.TOP,
)
WINDOW_MARGIN = 0.75  # window edge beyond the picture area
GUIDE_Z = 8.2  # underside of the blocks that guide the button caps
BORE, CAP_D, FLANGE_D, STEM_D = 6.8, 6.0, 7.8, 3.5
GUIDE_PAD = BORE / 2 + 1.2  # block edge, from the centre of an end button
LED_TUNNEL = 2.0  # the service block runs this far past the LED, to enclose its hole
FLANGE_Z = (6.6, 7.6)  # 0.6 below the guide: slack so the lid never presses a switch
PROUD = 1.0


def at(x0, y0, z0, x1, y1, z1):
    return box(x0, -y1, z0, x1, -y0, z1)


def cyl(x, y, d, z0, z1):
    return cq.Workplane("XY").center(x, -y).circle(d / 2).extrude(z1 - z0).translate((0, 0, z0))


def slab(grow, z0, z1):
    """The board outline, grown outward by `grow`, between two heights."""
    return at(-grow, -grow, z0, W + grow, H + grow, z1).edges("|Z").fillet(L.CORNER + grow)


def ports(z_from, z_to):
    out = None
    for x0, x1, z0, z1 in PORTS:
        z0, z1 = max(z0, z_from), min(z1, z_to)
        if z1 > z0:
            p = at(x0, H - 1.0, z0, x1, H + GAP + WALL + 0.5, z1)
            out = p if out is None else out.union(p)
    return out


def base():
    shell = slab(GAP + WALL, BACK, 0).faces("<Z").edges().chamfer(0.8)
    body = shell.union(slab(GAP + LIP_T, 0, LIP)).cut(slab(GAP, INSIDE, LIP))

    for x, y in WING_HOLES + STRIP_HOLES:
        body = body.union(cyl(x, y, FOOT, INSIDE, INSIDE + 1.2))
        body = body.union(cyl(x, y, BOSS, INSIDE, -BOARD_T))
    magnet_top = BACK + SKIN + MAGNET_T
    for x, y in MAGNETS:
        body = body.union(cyl(x, y, MAGNET_D + 2.3, INSIDE, magnet_top))

    for x, y in WING_HOLES + STRIP_HOLES:
        body = body.cut(cyl(x, y, SCREW, BACK, 0))
        body = body.cut(cyl(x, y, HEAD, BACK, BACK + BACK_POCKET))
    for x, y in MAGNETS:
        body = body.cut(cyl(x, y, MAGNET_D + 0.3, BACK + SKIN, magnet_top + 0.1))
    return body.cut(ports(-BOARD_T - 0.3, LIP))


def engraving():
    """What each button does, cut 0.5 mm into the front: above the top row, below the lower."""
    z, y = FRONT - 0.5, BUTTONS[0][1] - 6.5

    def word(s, x, y, size):
        w = cq.Workplane("XY").text(s, size, 0.6, kind="bold", halign="center", valign="center")
        return w.translate((x, -y, z))

    minus = at(BUTTONS[1][0] - 1.6, y - 0.45, z, BUTTONS[1][0] + 1.6, y + 0.45, FRONT + 0.1)
    px = BUTTONS[2][0]
    plus = at(px - 1.6, y - 0.45, z, px + 1.6, y + 0.45, FRONT + 0.1)
    plus = plus.union(at(px - 0.45, y - 1.6, z, px + 0.45, y + 1.6, FRONT + 0.1))
    out = word("AUTO", BUTTONS[0][0], y, 3.2).union(minus).union(plus)
    out = out.union(word("OFF", BUTTONS[3][0], y, 3.2))
    for s, (x, by) in zip(("RST", "BOOT"), SERVICE):
        out = out.union(word(s, x, by + 5.2, 2.6))
    return out


def guides():
    """Two blocks under the front that keep the six caps upright."""
    p = GUIDE_PAD
    (x0, y0), (x1, _y) = BUTTONS[0], BUTTONS[-1]
    top = FRONT - PLATE + 0.1
    out = at(x0 - p, y0 - p, GUIDE_Z, x1 + p, y0 + p, top)
    (x0, y0), (x1, _y) = SERVICE
    out = out.union(at(x0 - p, y0 - p, GUIDE_Z, LED[0] + LED_TUNNEL, y0 + p, top))
    # joined to the screw post beside it, above that post's standoff
    hx, hy = STRIP_HOLES[0]
    return out.union(at(hx + 1.0, hy - 2.5, STANDOFF + 0.5, x0 - p + 0.5, hy + 2.5, top))


def lid():
    under = FRONT - PLATE  # inside face of the front
    shell = slab(GAP + WALL, SEAM, FRONT).faces(">Z").edges().fillet(1.5)
    body = shell.cut(slab(GAP, SEAM, under)).cut(slab(GAP + LIP_T + LIP_GAP, SEAM, LIP + 0.3))

    for x, y in WING_HOLES:  # down onto the display's mounting ears
        body = body.union(cyl(x, y, 5.6, WING_TOP, under + 0.1))
    for x, y in STRIP_HOLES:  # down onto the two standoffs by the buttons
        body = body.union(cyl(x, y, 6.0, STANDOFF, under + 0.1))
    body = body.union(guides())

    # nothing of the lid within 0.6 mm of the glass edge, 0.3 mm of its face
    x0, y0, x1, y1 = GLASS
    body = body.cut(at(x0 - 0.6, y0 - 0.6, STANDOFF, x1 + 0.6, y1 + 0.6, GLASS_TOP + 0.3))

    ax0, ay0, ax1, ay1 = (v - o for v, o in zip(L.WING_GLASS, (L.LEFT, L.TOP, L.LEFT, L.TOP)))
    m = WINDOW_MARGIN
    window = (
        cq.Workplane("XY")
        .center((ax0 + ax1) / 2, -(ay0 + ay1) / 2)
        .rect(ax1 - ax0 + 2 * m, ay1 - ay0 + 2 * m)
        .extrude(PLATE + 0.2, taper=-35)  # wider at the front, for viewing at an angle
        .translate((0, 0, under - 0.1))
    )
    body = body.cut(window)

    for x, y in BUTTONS + SERVICE:
        body = body.cut(cyl(x, y, BORE, GUIDE_Z - 0.1, FRONT + 0.1))
    for x, y in WING_HOLES + STRIP_HOLES:
        body = body.cut(cyl(x, y, SCREW, STANDOFF - 0.1, FRONT + 0.1))
        body = body.cut(cyl(x, y, HEAD, FRONT - FRONT_POCKET, FRONT + 0.1))
    body = body.cut(cyl(LED[0], LED[1], 2.5, GUIDE_Z - 0.1, FRONT + 0.1))

    y0, y1, z0, z1 = CARD_SLOT
    body = body.cut(at(-GAP - WALL - 0.5, y0, z0, 0, y1, z1))
    y0, y1, z0, z1 = CARD_RECESS
    body = body.cut(at(-GAP - WALL - 0.5, y0, z0, -GAP - 1.0, y1, z1))
    w, z0, z1 = VENT
    for y in VENTS:
        body = body.cut(at(W, y - w / 2, z0, W + GAP + WALL + 0.5, y + w / 2, z1))
    return body.cut(ports(SEAM, under)).cut(engraving())


def button():
    """One button cap, standing at the origin. Six are needed."""
    cap = cyl(0, 0, CAP_D, FLANGE_Z[1], FRONT + PROUD).faces(">Z").edges().chamfer(0.5)
    flange = cyl(0, 0, FLANGE_D, *FLANGE_Z)
    stem = cyl(0, 0, STEM_D, SWITCH_TOP + 0.1, FLANGE_Z[0])
    return cap.union(flange).union(stem)


def parts():
    return {
        "case_base": (base(), SHELL),
        "case_lid": (lid(), SHELL),
        "case_button": (button(), CAP),
    }


def write():
    os.makedirs(OUT, exist_ok=True)
    made = parts()
    b = made["case_base"][0].union(made["case_lid"][0]).val().BoundingBox()
    print(f"case outside: {b.xlen:.1f} x {b.ylen:.1f} x {b.zlen:.1f} mm")
    for name, (shape, colour) in made.items():
        assy = cq.Assembly(name=name)
        assy.add(shape, name=name + "_body", color=colour)
        assy.export(os.path.join(OUT, name + ".step"))
        cq.exporters.export(
            shape, os.path.join(OUT, name + ".stl"), tolerance=0.02, angularTolerance=0.1
        )
        v = shape.val()
        print(f"  {name}: {v.Volume() / 1000:.1f} cm3, {len(v.Solids())} solid(s)")
    # for the pictures only: the six caps in place, and the two standoffs
    # by the buttons (the other four come with the display's shape)
    caps = posts = None
    for x, y in BUTTONS + SERVICE:
        one = made["case_button"][0].translate((x, -y, 0))
        caps = one if caps is None else caps.union(one)
    for x, y in STRIP_HOLES:
        one = cq.Workplane("XY").center(x, -y).polygon(6, 5.0 / 0.866).circle(1.1).extrude(STANDOFF)
        posts = one if posts is None else posts.union(one)
    assy = cq.Assembly(name="case_extras_fitted")
    assy.add(caps, name="caps", color=CAP)
    assy.add(posts, name="standoffs", color=NYLON)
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


def kit(path):
    """A picture of every printed part laid out: base, lid, six caps, sensor holder."""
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
    for i in range(6):
        assy.add(rest(made["case_button"][0], 6 + i * 12, -(H + 24)), color=CAP)
    assy.add(rest(holder(), 2 * W + 34, -(H - 4)), color=grey)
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


def check(step):
    """List every overlap between the case and the assembled board."""
    # KiCad's export puts the parts' seating plane 1.6 above its z = 0
    board = cq.importers.importStep(step).translate((0, 0, -BOARD_T))
    solids = board.solids().vals()
    made = parts()
    shapes = {"base": made["case_base"][0], "lid": made["case_lid"][0]}
    for i, (x, y) in enumerate(BUTTONS + SERVICE, 1):
        shapes[f"button {i}"] = made["case_button"][0].translate((x, -y, 0))
    print(f"checking {len(shapes)} case parts against {len(solids)} board solids")
    bad = 0
    for name, shape in shapes.items():
        s = shape.val()
        sb = s.BoundingBox()
        for other in solids:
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
                    f"  {name} overlaps a part by {common.Volume():.2f} mm3 at"
                    f" x {cb.xmin:.1f}..{cb.xmax:.1f}"
                    f" y {-cb.ymax:.1f}..{-cb.ymin:.1f}"
                    f" z {cb.zmin:.1f}..{cb.zmax:.1f}"
                )
    print("no overlaps" if not bad else f"{bad} overlap(s)")
    return bad


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "check":
        sys.exit(1 if check(sys.argv[2]) else 0)
    if len(sys.argv) > 2 and sys.argv[1] == "inside":
        inside(sys.argv[2])
        sys.exit(0)
    if len(sys.argv) > 2 and sys.argv[1] == "kit":
        kit(sys.argv[2])
        sys.exit(0)
    write()
