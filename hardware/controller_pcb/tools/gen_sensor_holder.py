#!/usr/bin/env python3
"""Draw the printed holder for the two sensor boards into ../case/ (STEP + STL).

With the CAD environment in tools/requirements.txt activated, run

  python tools/gen_sensor_holder.py
  python tools/gen_sensor_holder.py picture X.png

The SHT41 and SGP41 boards hang on a cable away from the controller so they
read room air, not the board's warmth. This holds the pair on steel with two
of the case's magnets. Both boards are Adafruit's 1.0 x 0.7 inch shape with a
mounting hole 0.1 inch in from each corner and a cable socket at each short
end (their drawings for products 5776 and 6455).

Numbers are millimetres from the holder's bottom-left corner as it hangs: x
to the right, y up, z out from the steel.

The boards stand upright side by side on posts, clear of the steel, so air
rises past both faces and the gas sensor's warmth is beside the temperature
sensor instead of under it. The side walls keep knocks off the parts. No
wall is thinner than 1 mm.
"""

import argparse
import os

import cadquery as cq
from gen_3d import box

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "case")

BOARD_W, BOARD_L, BOARD_T = 17.78, 25.4, 1.6  # long side upright
HOLE_IN = 2.54  # mounting holes, from each board edge
PARTS = 3.2  # tallest part above a board: the cable socket

RAIL = 2.0  # side wall thickness
SIDE = 1.0  # side wall to board edge
BETWEEN = 5.0  # between the two boards
END = 14.0  # plate past each end of the boards: plug, magnet, cable tie
PLATE = 2.4
SEAT = 8.0  # the boards' underside
RAIL_TOP = 14.5  # 1.7 above the cable sockets
W = 2 * (RAIL + SIDE) + 2 * BOARD_W + BETWEEN
H = BOARD_L + 2 * END
BOARDS = [(RAIL + SIDE, END), (RAIL + SIDE + BOARD_W + BETWEEN, END)]  # bottom-left corners

POST = 6.0
# an M2 x 8 screw uses a tapped pilot in the nylon; the hole goes right through
# so powder left by the printer comes out and the screw cannot bottom
PILOT = 1.6
HEAD_D = 4.0
WINDOW = 5.6  # the corner pad left under each post
EDGE = 0.6  # how far the window stops short of the board's long edges

# The same discs as the case. Their pockets open to the front; the 1 mm of
# plate behind each one is what takes the pull.
MAGNET_D, MAGNET_T, SKIN = 10.0, 3.0, 1.0
POCKET_D, RIM_D = MAGNET_D + 0.5, MAGNET_D + 2.5
MAGNETS = [(W / 2, END / 2), (W / 2, H - END / 2)]

# A small cable tie holds the cable below each board: two slots, joined by a
# groove in the back so the tie does not lift the holder off the steel.
TIE_Y, TIE_SLOT, TIE_SPAN, TIE_GROOVE = 5.0, (1.6, 3.6), 9.0, 1.3


def cyl(x, y, d, z0, z1):
    return cq.Workplane("XY").center(x, y).circle(d / 2).extrude(z1 - z0).translate((0, 0, z0))


def holes(x0, y0):
    return [
        (x0 + dx, y0 + dy)
        for dx in (HOLE_IN, BOARD_W - HOLE_IN)
        for dy in (HOLE_IN, BOARD_L - HOLE_IN)
    ]


def fasteners(x0, y0):
    # Bottom left is beside the power LED on both Adafruit boards.
    # The other diagonal leaves at least 0.55 mm to the nearest land
    # before tolerances, for heads up to 4 mm across.
    return ((x0 + HOLE_IN, y0 + BOARD_L - HOLE_IN), (x0 + BOARD_W - HOLE_IN, y0 + HOLE_IN))


def holder():
    body = box(0, 0, 0, W, H, PLATE)
    for x in (0, W - RAIL):
        body = body.union(box(x, 0, 0, x + RAIL, H, RAIL_TOP))
    for x, y in MAGNETS:
        body = body.union(cyl(x, y, RIM_D, 0, SKIN + MAGNET_T))
    for x0, y0 in BOARDS:
        # an open cross under each board: air reaches the back of it, and a
        # soldered pin header (if there is one) has somewhere to go
        body = body.cut(
            box(x0 + WINDOW, y0 + EDGE, -1, x0 + BOARD_W - WINDOW, y0 + BOARD_L - EDGE, 9)
        )
        body = body.cut(
            box(x0 + EDGE, y0 + WINDOW, -1, x0 + BOARD_W - EDGE, y0 + BOARD_L - WINDOW, 9)
        )
        for x, y in holes(x0, y0):
            body = body.union(cyl(x, y, POST, PLATE, SEAT))
        tie = x0 + BOARD_W / 2
        for x in (tie - TIE_SPAN / 2, tie + TIE_SPAN / 2 - TIE_SLOT[0]):
            body = body.cut(
                box(x, TIE_Y - TIE_SLOT[1] / 2, -1, x + TIE_SLOT[0], TIE_Y + TIE_SLOT[1] / 2, 9)
            )
        body = body.cut(
            box(
                tie - TIE_SPAN / 2,
                TIE_Y - TIE_SLOT[1] / 2,
                -1,
                tie + TIE_SPAN / 2,
                TIE_Y + TIE_SLOT[1] / 2,
                TIE_GROOVE,
            )
        )
        for x, y in fasteners(x0, y0):
            body = body.cut(cyl(x, y, PILOT, -1, SEAT + 1))
    for x, y in MAGNETS:
        body = body.cut(cyl(x, y, POCKET_D, SKIN, SKIN + MAGNET_T + 1))
    outline = box(0, 0, -1, W, H, RAIL_TOP + 1).edges("|Z").fillet(1.5)
    return body.intersect(outline)


def boards():
    """The two boards, their sockets and screws: for the picture and the check."""
    pcb = sockets = screws = None
    for x0, y0 in BOARDS:
        one = box(x0, y0, SEAT, x0 + BOARD_W, y0 + BOARD_L, SEAT + BOARD_T)
        for x, y in holes(x0, y0):
            one = one.cut(cyl(x, y, 2.5, SEAT - 1, SEAT + BOARD_T + 1))
        for x, y in fasteners(x0, y0):
            head = cyl(x, y, HEAD_D, SEAT + BOARD_T, SEAT + BOARD_T + 1.8)
            screws = head if screws is None else screws.union(head)
        pcb = one if pcb is None else pcb.union(one)
        top = SEAT + BOARD_T
        mid = x0 + BOARD_W / 2
        for y in (y0, y0 + BOARD_L - 4.3):
            s = box(mid - 3.0, y, top, mid + 3.0, y + 4.3, top + PARTS)
            sockets = s if sockets is None else sockets.union(s)
        chip = box(
            mid - 1.5, y0 + BOARD_L / 2 - 1.5, top, mid + 1.5, y0 + BOARD_L / 2 + 1.5, top + 0.9
        )
        sockets = sockets.union(chip)
    return pcb, sockets, screws


def magnets():
    out = None
    for x, y in MAGNETS:
        one = cyl(x, y, MAGNET_D, SKIN, SKIN + MAGNET_T)
        out = one if out is None else out.union(one)
    return out


def tie_clearance(v, mid):
    """Both legs of the tie pass through and its back sits flush under a bridge."""
    left, right = mid - 4.5, mid + 4.5
    low, high = 3.2, 6.8
    for x in (left, right - 1.6):
        slot = box(x, low, 0, x + 1.6, high, RAIL_TOP)
        if v.intersect(slot.val()).Volume() > 1e-5:
            return False
    groove = box(left, low, 0, right, high, 1.3)
    bridge = box(left + 1.6, low, 1.3, right - 1.6, high, 2.4).val()
    return (
        v.intersect(groove.val()).Volume() < 1e-5
        and abs(v.intersect(bridge).Volume() - bridge.Volume()) < 1e-5
    )


def check_mounts(v):
    """Gauge the fastening features against nominal kit dimensions in mm.

    Keep the gauges independent of the cutter dimensions so an incorrectly
    sized or misplaced cut cannot change its own acceptance test.
    """

    def solid(probe):
        part = probe.val()
        return abs(v.intersect(part).Volume() - part.Volume()) < 1e-5

    def empty(probe):
        return v.intersect(probe.val()).Volume() < 1e-5

    for x, y in MAGNETS:
        if not solid(cyl(x, y, 10, 0, 1)) or not empty(cyl(x, y, 10.5, 1, RAIL_TOP)):
            return False
    for x0, y0 in BOARDS:
        for x, y in holes(x0, y0):
            # Gauge both the bore and the surrounding material for tapping.
            core = cyl(x, y, 1.6, 0, 8)
            post = cyl(x, y, 4, 0, 8)
            if (x, y) in fasteners(x0, y0):
                if not empty(core):
                    return False
                post = post.cut(core)
            if not solid(post):
                return False

        if not tie_clearance(v, x0 + BOARD_W / 2):
            return False
    return True


def check(shape):
    """The drawing must be one sound solid that the boards and magnets clear."""
    v = shape.val()
    pcb, sockets, screws = boards()
    fitted = pcb.union(sockets).union(screws).union(magnets()).val()
    overlap = v.intersect(fitted).Volume()
    gap = v.distance(sockets.val())
    print(f"  {len(v.Solids())} solid(s), valid: {v.isValid()}")
    print(f"  overlap with the boards, screw heads and magnets: {overlap:.3f} mm3")
    print(f"  closest the print comes to a cable socket: {gap:.2f} mm")
    return (
        len(v.Solids()) == 1
        and v.isValid()
        and overlap < 1e-5
        and gap >= 0.5
        and check_mounts(v)
        and HEAD_D / 2 + (2.5 - 2) / 2 + 0.25 < 2.551
        and SEAT + BOARD_T - 8 >= 1.5
    )


def write():
    os.makedirs(OUT, exist_ok=True)
    shape = holder()
    v = shape.val()
    b = v.BoundingBox()
    print(
        f"sensor holder: {b.xlen:.1f} x {b.ylen:.1f} x {b.zlen:.1f} mm, {v.Volume() / 1000:.1f} cm3"
    )
    if not check(shape):
        raise ValueError("Sensor holder failed the fit check")
    assy = cq.Assembly(name="sensor_holder")
    assy.add(shape, name="sensor_holder_body", color=cq.Color(0.20, 0.21, 0.23))
    assy.export(os.path.join(OUT, "sensor_holder.step"))
    cq.exporters.export(
        shape, os.path.join(OUT, "sensor_holder.stl"), tolerance=0.02, angularTolerance=0.1
    )


def picture(path):
    from cadquery import vis

    pcb, sockets, screws = boards()
    assy = cq.Assembly()
    assy.add(holder(), color=cq.Color(0.32, 0.34, 0.37))
    assy.add(pcb, color=cq.Color(0.10, 0.12, 0.14))
    assy.add(sockets, color=cq.Color(0.85, 0.83, 0.76))
    assy.add(screws, color=cq.Color(0.75, 0.75, 0.78))
    assy.add(magnets(), color=cq.Color(0.82, 0.82, 0.84))
    vis.show(
        assy,
        screenshot=path,
        interact=False,
        width=1600,
        height=1100,
        trihedron=False,
        roll=0,
        elevation=-38,
        zoom=1.2,
        gradient=False,
        bgcolor=(0.93, 0.93, 0.95),
        fxaa=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("picture").add_argument("path")
    args = parser.parse_args()
    if args.command is None:
        write()
    else:
        picture(args.path)
