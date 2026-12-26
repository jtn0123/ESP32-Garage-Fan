#!/usr/bin/env python3
"""Draw the 3D shapes KiCad's library does not ship, into ../3d/*.step.

KiCad has footprints for the module, the push buttons and the USB-C socket but
no 3D shape for any of them, and none for the battery charger, the lights, the flat
supercapacitors or the display wing. Without these files the board picture and the 3D model for the
case show bare pads where those parts go.

The shapes are plain blocks at the parts' datasheet sizes: right for checking
fit and height, not for looks. Needs CadQuery, which KiCad's Python does not
have:

  uv run --no-project --python 3.12 --with cadquery python tools/gen_3d.py

Axes are KiCad's for a 3D shape: x to the right, y UP the page (the opposite
of a footprint's y), z up from the board's top face, origin at the footprint's
origin.
"""

import os

import cadquery as cq
import layout as L

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "3d")

BLACK = cq.Color(0.10, 0.10, 0.11)
PCB_DARK = cq.Color(0.07, 0.09, 0.12)
SILVER = cq.Color(0.52, 0.52, 0.51)
GOLD = cq.Color(0.86, 0.68, 0.25)
SLEEVE = cq.Color(0.10, 0.20, 0.42)
NYLON = cq.Color(0.62, 0.62, 0.58)
GLASS = cq.Color(0.50, 0.51, 0.50)
PAPER = cq.Color(0.80, 0.80, 0.77)


def box(x0, y0, z0, x1, y1, z1):
    """A block between two opposite corners, given in either order."""
    (x0, x1), (y0, y1), (z0, z1) = sorted((x0, x1)), sorted((y0, y1)), sorted((z0, z1))
    return cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))


def save(name, parts):
    assy = cq.Assembly(name=name)
    for i, (shape, colour) in enumerate(parts):
        assy.add(shape, name=f"{name}_{i}", color=colour)
    path = os.path.join(OUT, name + ".step")
    assy.export(path)
    print(f"  {name}.step  {os.path.getsize(path) // 1024} kB")


def esp32_s3_mini_1():
    """15.4 x 20.5 x 2.4 mm. Antenna end is +y; the shield can covers the rest."""
    board = box(-7.7, -10.25, 0, 7.7, 10.25, 0.8)
    can = box(-7.1, -9.85, 0.8, 7.1, 4.9, 2.4).edges("|Z").fillet(0.4)
    # the printed antenna, following the footprint's own drawing of it
    w, z0, z1 = 0.5, 0.8, 0.84
    meander = [
        box(-7.1 - w / 2, 6.0, z0, -7.1 + w / 2, 9.15, z1),
        box(-5.6 - w / 2, 6.0, z0, -5.6 + w / 2, 9.15, z1),
        box(-7.1, 9.15 - w / 2, z0, -4.1, 9.15 + w / 2, z1),
        box(-4.1 - w / 2, 6.95, z0, -4.1 + w / 2, 9.15, z1),
        box(-4.1, 6.95 - w / 2, z0, -1.3, 6.95 + w / 2, z1),
        box(-1.3 - w / 2, 6.95, z0, -1.3 + w / 2, 9.15, z1),
        box(-1.3, 9.15 - w / 2, z0, 1.5, 9.15 + w / 2, z1),
        box(1.5 - w / 2, 6.95, z0, 1.5 + w / 2, 9.15, z1),
        box(1.5, 6.95 - w / 2, z0, 4.3, 6.95 + w / 2, z1),
        box(4.3 - w / 2, 6.95, z0, 4.3 + w / 2, 9.15, z1),
        box(4.3, 9.15 - w / 2, z0, 7.1, 9.15 + w / 2, z1),
        box(7.1 - w / 2, 6.0, z0, 7.1 + w / 2, 9.15, z1),
    ]
    antenna = meander[0]
    for m in meander[1:]:
        antenna = antenna.union(m)
    save("esp32_s3_mini_1", [(board, PCB_DARK), (can, SILVER), (antenna, GOLD)])


def tact_switch():
    """XKB TS-1187A: 5.1 mm square, 1.5 mm to the top of the button."""
    base = box(-2.55, -2.55, 0, 2.55, 2.55, 0.9).edges("|Z").chamfer(0.6)
    cover = cq.Workplane("XY").polygon(8, 4.0).extrude(0.2).translate((0, 0, 0.9))
    cover = cover.rotate((0, 0, 0), (0, 0, 1), 22.5)
    button = cq.Workplane("XY").circle(1.0).extrude(0.4).translate((0, 0, 1.1))
    legs = None
    for sx in (-1, 1):
        for sy in (-1, 1):
            leg = box(sx * 2.4, sy * 1.6, 0, sx * 3.25, sy * 2.1, 0.15)
            legs = leg if legs is None else legs.union(leg)
    save("tact_switch_5mm", [(base, BLACK), (cover, SILVER), (button, BLACK), (legs, SILVER)])


def usb_c_socket():
    """HRO TYPE-C-31-M-12: 8.94 wide, 7.3 deep, 3.26 tall. The mouth faces -y."""
    w, h, depth, wall = 8.94, 3.26, 7.3, 0.3
    outer = (
        cq.Workplane("XZ")
        .center(0, h / 2)
        .rect(w, h)
        .extrude(depth)
        .translate((0, depth / 2, 0))
        .edges("|Y")
        .fillet(h / 2 - 0.05)
    )
    inner = (
        cq.Workplane("XZ")
        .center(0, h / 2)
        .rect(w - 2 * wall, h - 2 * wall)
        .extrude(depth - 1.0)
        .translate((0, depth / 2 - 1.0, 0))
        .edges("|Y")
        .fillet(h / 2 - wall - 0.05)
    )
    shell = outer.cut(inner)
    tongue = box(-3.35, -depth / 2 + 0.9, h / 2 - 0.35, 3.35, depth / 2 - 1.0, h / 2 + 0.35)
    save("usb_c_socket", [(shell, SILVER), (tongue, BLACK)])


def supercap():
    """8 mm x 20 mm can lying flat, leads bent down into the board at the origin.

    Drawn at 20 mm, the longest the usual 8 mm parts come; the outline on the
    board allows 22. A 1 F part is shorter.
    """
    r, start, length, lead = 4.0, 2.0, 20.0, 0.3
    can = cq.Workplane("YZ").center(0, r).circle(r).extrude(length).translate((start, 0, 0))
    cap = (
        cq.Workplane("YZ").center(0, r).circle(r - 0.5).extrude(0.2).translate((start - 0.2, 0, 0))
    )
    leads = None
    for y in (-1.75, 1.75):
        flat = cq.Workplane("YZ").center(y, r).circle(lead).extrude(start).translate((0, 0, 0))
        down = cq.Workplane("XY").center(0, y).circle(lead).extrude(r + lead + 2.6)
        down = down.translate((0, 0, -2.6))
        both = flat.union(down)
        leads = both if leads is None else leads.union(both)
    save("supercap_8x20_flat", [(can, SLEEVE), (cap, BLACK), (leads, SILVER)])


def charger():
    """BQ25186 in TI's DLH package: 2.2 x 2.0 x 0.8 mm, pin 1 top left."""
    body = box(-1.1, -1.0, 0, 1.1, 1.0, 0.8)
    dot = cq.Workplane("XY").center(-0.75, 0.65).circle(0.15).extrude(0.02).translate((0, 0, 0.8))
    save("charger_wson10", [(body, BLACK), (dot, PAPER)])


def led_rgb():
    """XL-1615RGBC-RF: 1.6 x 1.5 x 0.6 mm, pins 1 (red) and 2 (+) on the left."""
    base = box(-0.8, -0.75, 0, 0.8, 0.75, 0.28)
    lens = box(-0.5, -0.75, 0.28, 0.5, 0.75, 0.6)
    save("led_rgb", [(base, PAPER), (lens, GLASS)])


def display_wing():
    """The e-ink FeatherWing as it sits over the board, with its four standoffs.

    Origin is the wing frame's (0, 0) from layout.py. Sizes are from Adafruit's
    board file for product 4814: outline, holes, panel and the three tall parts
    on the side that faces this board. z is height above this board's top.
    """
    seat = 2.54 + 8.5  # header plastic on this board + the wing's sockets
    t = 1.6

    def at(x0, y0, z0, x1, y1, z1):  # wing frame (y down) -> model (y up)
        return box(x0, -y1, z0, x1, -y0, z1)

    holes = [
        (x, y) for ref, (x, y, _r) in sorted(L.PLACE.items()) if ref in ("H1", "H2", "H3", "H4")
    ]
    top_edge, bottom_edge = 4.191, 35.56
    pcb = at(0, top_edge, seat, 60.96, bottom_edge, seat + t)
    for x, y in holes:
        ear = cq.Workplane("XY").center(x, -y).circle(2.54).extrude(t).translate((0, 0, seat))
        pcb = pcb.union(ear)
        y0, y1 = (y, top_edge) if y < top_edge else (bottom_edge, y)
        pcb = pcb.union(at(x - 2.54, y0, seat, x + 2.54, y1, seat + t))
    for x, y in holes:
        pcb = pcb.cut(
            cq.Workplane("XY").center(x, -y).circle(1.25).extrude(t).translate((0, 0, seat))
        )

    standoffs = None
    for x, y in holes:
        s = cq.Workplane("XY").center(x, -y).polygon(6, 5.0 / 0.866).circle(1.1).extrude(seat)
        standoffs = s if standoffs is None else standoffs.union(s)

    lx, ly = L.LONG_ROW
    sx, sy = L.SHORT_ROW
    sockets = at(lx - 1.27, ly - 1.27, 2.54, lx + 15 * 2.54 + 1.27, ly + 1.27, seat)
    sockets = sockets.union(at(sx - 1.27, sy - 1.27, 2.54, sx + 11 * 2.54 + 1.27, sy + 1.27, seat))

    # underside parts that hang down toward this board
    sd = at(0.0, 12.87, seat - 1.85, 16.93, 26.96, seat)  # microSD socket
    under = at(1.4, 27.99, seat - 3.1, 8.0, 33.99, seat)  # reset button
    under = under.union(at(17.0, 19.3, seat - 1.75, 22.9, 25.2, seat))  # SRAM

    px0, py0, px1, py1 = L.WING_PANEL
    glass = at(px0, py0, seat + t, px1, py1, seat + t + 1.05)
    gx0, gy0, gx1, gy1 = L.WING_GLASS
    paper = at(gx0, gy0, seat + t + 1.05, gx1, gy1, seat + t + 1.07)
    save(
        "display_wing",
        [
            (pcb, BLACK),
            (standoffs, NYLON),
            (sockets, BLACK),
            (sd, SILVER),
            (under, BLACK),
            (glass, GLASS),
            (paper, PAPER),
        ],
    )


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    print("3D shapes:")
    esp32_s3_mini_1()
    tact_switch()
    usb_c_socket()
    supercap()
    charger()
    led_rgb()
    display_wing()
