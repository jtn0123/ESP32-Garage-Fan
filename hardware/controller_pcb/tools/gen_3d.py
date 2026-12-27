#!/usr/bin/env python3
"""Draw the 3D shapes KiCad's library does not ship, into ../3d/*.step.

KiCad has footprints for the module, the push buttons and the USB-C socket but
no 3D shape for any of them, and none for the battery charger, the lights, the flat
supercapacitors or the display wing. Without these files the board picture and the 3D model for the
case show bare pads where those parts go.

The shapes are plain blocks at the parts' datasheet sizes: right for checking
fit and height, not for looks. Needs CadQuery, which KiCad's Python does not
have:

With the CAD environment in tools/requirements.txt activated, run

  python tools/gen_3d.py

Axes are KiCad's for a 3D shape: x to the right, y UP the page (the opposite
of a footprint's y), z up from the board's top face, origin at the footprint's
origin.
"""

import os

import cadquery as cq
import layout as L
import stack as Z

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
        if not shape.val().isValid():
            raise ValueError(f"Invalid {name} component {i}")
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
    save(
        "tact_switch_5mm",
        [(base.cut(legs), BLACK), (cover, SILVER), (button, BLACK), (legs, SILVER)],
    )


def fan_socket():
    """Jing C46407 drawing 903-131A101D10100, pin 1 at the origin.

    Use the actual shell, tab and contact positions. Tabs are insertion
    gauges through the two circular drills. Omit folded retention springs.
    """
    front = -(10.15 + 2.71)
    back = front + 13.6
    shell = box(-3.7, front, 0, 10.7, back, 6.95).edges("|Y").fillet(0.45)
    shell = shell.cut(box(-3.1, front - 0.1, 0.48, 10.1, back - 1.0, 6.47).edges("|Y").fillet(0.20))
    tongue = box(-2.65, front + 0.8, 3.95, 9.65, back - 1.0, 5.70)
    items = [(shell, SILVER), (tongue, BLACK)]
    for x in (0, 2.5, 4.5, 7):
        items.append((box(x - 0.29, -0.125, -3.0, x + 0.29, 0.125, 0), SILVER))
        items.append((box(x - 0.35, front + 2.0, 3.80, x + 0.35, back - 1.0, 3.95), GOLD))
    for x in (-3.5, 10.5):
        items.append((box(x - 0.12, -3.58, -3.75, x + 0.12, -1.84, 0), SILVER))
    save("fan_socket", items)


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
    parts = [(shell, SILVER), (tongue, BLACK)]
    for x in (-4.32, 4.32):
        for y, half in ((3.13, 0.41), (-1.05, 0.48)):
            parts.append((box(x - 0.11, y - half, -1.12, x + 0.11, y + half, 0), SILVER))
    for x in (-2.89, 2.89):
        parts.append((cq.Workplane("XY").center(x, 2.6).circle(0.25).extrude(-0.6), BLACK))
    save("usb_c_socket", parts)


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
    # Tangent quarter-circle bends make one sweep per lead. Crossing two
    # cylinders left self-intersecting STEP wires after KiCad re-export.
    bend = 1.0
    parts = [(can, SLEEVE), (cap, BLACK)]
    for y in (-1.75, 1.75):
        path = (
            cq.Workplane("XZ", origin=(0, y, 0))
            .moveTo(0, -Z.TAIL)
            .lineTo(0, r - bend)
            .radiusArc((bend, r), bend)
            .lineTo(start - 0.2, r)
        )
        wire = cq.Workplane("XY", origin=(0, y, -Z.TAIL)).circle(lead).sweep(path)
        parts.append((wire, SILVER))
    save("supercap_8x20_flat", parts)


def pin_header(count):
    """2.54 mm single strip. Pin one is at (0,0), then down local -Y."""
    d, pitch = Z.POST, Z.PITCH
    body = box(-1.27, -(count - 0.5) * pitch, 0, 1.27, 1.27, Z.INSULATOR)
    pins = []
    for i in range(count):
        y = -i * pitch
        pin = box(-d / 2, y - d / 2, -Z.TAIL, d / 2, y + d / 2, Z.TIP)
        body = body.cut(pin)
        pins.append((pin.faces(">Z").edges().chamfer(0.13), GOLD))
    save(f"wing_header_{count}", [(body, BLACK), *pins])


def sink_controller():
    # onsemi CASE 722AG, X2QFN12. Body envelope, dot at pin 1.
    body = box(-0.8, -0.8, 0, 0.8, 0.8, 0.4)
    dot = cq.Workplane("XY").center(-0.5, 0.23).circle(0.09).extrude(0.01).translate((0, 0, 0.4))
    save("fusb303b", [(body, BLACK), (dot, PAPER)])


def socket(row, count, side):
    """Both rows of each 4814 housing. The inner row receives the header."""
    x, y = row
    centre = y + side * Z.PITCH / 2
    w = Z.SOCKET_WIDTH / 2
    bottom = Z.STANDOFF - Z.SOCKET_DEPTH
    shell = box(x - 1.27, -centre - w, bottom, x + (count - 0.5) * Z.PITCH, -centre + w, Z.STANDOFF)
    holes = [(x + i * Z.PITCH, -y - offset) for offset in (0, side * Z.PITCH) for i in range(count)]
    return (
        shell.faces("<Z")
        .workplane(centerOption="ProjectedOrigin")
        .pushPoints([(px, -py) for px, py in holes])
        .rect(Z.SLOT, Z.SLOT)
        .cutThruAll()
    )


def battery_socket():
    """S2B-PH-K, side entry. See JST PH catalogue, pages 1 and 3.

    The library bend flares into the PCB inside the drill. Use the outer
    envelope (including stand-offs) with straight 0.5 square post gauges.
    The actual shrouded opening and contacts are inside this keepout.
    """
    housing = box(-1.95, -6.25, 0, 3.95, 1.35, 4.85)
    posts = [(box(x - 0.25, -0.25, -3.4, x + 0.25, 0.25, 0), SILVER) for x in (0, 2)]
    save("ph_side_entry", [(housing, PAPER), *posts])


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
    seat, t = Z.STANDOFF, Z.WING_T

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
        s = cq.Workplane("XY").center(x, -y).polygon(6, 5.0 / 0.866).circle(1.26).extrude(seat)
        standoffs = s if standoffs is None else standoffs.union(s)

    long_socket = socket(L.LONG_ROW, 16, -1)
    short_socket = socket(L.SHORT_ROW, 12, 1)

    # underside parts that hang down toward this board
    sd = at(0.0, 12.87, seat - 1.85, 16.93, 26.96, seat)  # microSD socket
    under = at(1.4, 27.99, seat - 3.1, 8.0, 33.99, seat)  # reset button
    under = under.union(at(17.0, 19.3, seat - 1.75, 22.9, 25.2, seat))  # SRAM

    px0, py0, px1, py1 = L.WING_PANEL
    glass = at(px0, py0, seat + t, px1, py1, Z.GLASS_TOP - 0.02)
    gx0, gy0, gx1, gy1 = L.WING_GLASS
    paper = at(gx0, gy0, Z.GLASS_TOP - 0.02, gx1, gy1, Z.GLASS_TOP)
    save(
        "display_wing",
        [
            (pcb, BLACK),
            (standoffs, NYLON),
            (long_socket, BLACK),
            (short_socket, BLACK),
            (sd, SILVER),
            (under, BLACK),
            (glass, GLASS),
            (paper, PAPER),
        ],
    )


def write(dest=OUT):
    global OUT
    OUT = dest
    os.makedirs(OUT, exist_ok=True)
    print("3D shapes:")
    esp32_s3_mini_1()
    tact_switch()
    usb_c_socket()
    fan_socket()
    supercap()
    pin_header(16)
    pin_header(12)
    sink_controller()
    battery_socket()
    charger()
    led_rgb()
    display_wing()


if __name__ == "__main__":
    write()
