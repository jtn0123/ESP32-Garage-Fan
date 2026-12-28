#!/usr/bin/env python3
"""Build the board from the schematic's netlist. Run with KiCad's own Python.

  gen_pcb.py place   netlist -> placed, unrouted board
  gen_pcb.py dsn     export the Specctra .dsn the autorouter reads
  gen_pcb.py ses     import the autorouter's .ses result
  gen_pcb.py finish  relay the hand-laid copper, pour ground, save
  gen_pcb.py widen   widen the supply tracks of the routed board, pour again
  gen_pcb.py dress   refresh the 3D shapes and the documentation drawing only
  gen_pcb.py fitted  write build/fitted.kicad_pcb: the board with the display on

Placement comes from layout.py; nets come only from the exported netlist.
"""

import math
import os
import sys
import zlib

import layout as L
import pcbnew
from sexpr import find, first, parse
import silk

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.dirname(HERE)
BUILD = os.path.join(OUT, "build")
BOARD = os.path.join(OUT, "fan_controller.kicad_pcb")
FPDIR = os.path.join(
    os.environ.get("KICAD_APP", "/opt/homebrew/Caskroom/kicad/10.0.7/KiCad/KiCad.app/Contents"),
    "SharedSupport",
    "footprints",
)
mm = pcbnew.FromMM

# Keep the raw input and the filtered side of R38 distinct during routing.
FAN_IN = "/FAN_IN"
FAN_VBUS = "/FAN_VBUS"
FAN_DM = "/FAN_DM"


def pt(x, y):
    return pcbnew.VECTOR2I(mm(L.OX + x), mm(L.OY + y))


def netlist():
    with open(os.path.join(BUILD, "fan_controller.net")) as f:
        tree = parse(f.read())
    comps = {}
    for c in find(first(tree, "components"), "comp"):
        fields = {
            str(first(fl, "name")[1]): str(fl[2]) if len(fl) > 2 else ""
            for fl in find(first(c, "fields") or [], "field")
        }
        comps[str(first(c, "ref")[1])] = dict(
            value=str(first(c, "value")[1]),
            fp=str(first(c, "footprint")[1]),
            uuid=str(first(c, "tstamps")[1]),
            fields=fields,
        )
    nets = {}
    for n in find(first(tree, "nets"), "net"):
        name = str(first(n, "name")[1])
        for node in find(n, "node"):
            fn, ty = first(node, "pinfunction"), first(node, "pintype")
            nets[(str(first(node, "ref")[1]), str(first(node, "pin")[1]))] = (
                name,
                str(fn[1]) if fn else "",
                str(ty[1]) if ty else "",
            )
    return comps, nets


def line(board, x1, y1, x2, y2, layer, width=0.1):
    s = pcbnew.PCB_SHAPE(board)
    s.SetShape(pcbnew.SHAPE_T_SEGMENT)
    s.SetStart(pt(x1, y1))
    s.SetEnd(pt(x2, y2))
    s.SetLayer(layer)
    s.SetWidth(mm(width))
    board.Add(s)


def rect(board, box, layer, width=0.1):
    x0, y0, x1, y1 = box
    for a, b, c, d in (
        (x0, y0, x1, y0),
        (x1, y0, x1, y1),
        (x1, y1, x0, y1),
        (x0, y1, x0, y0),
    ):
        line(board, a, b, c, d, layer, width)


def outline(board):
    lf, t, r, b, k = L.LEFT, L.TOP, L.RIGHT, L.BOTTOM, L.CORNER
    e = pcbnew.Edge_Cuts
    line(board, lf + k, t, r - k, t, e)
    line(board, r, t + k, r, b - k, e)
    line(board, r - k, b, lf + k, b, e)
    line(board, lf, b - k, lf, t + k, e)
    d = k * (1 - 0.7071068)
    for (sx, sy), (mx, my), (ex, ey) in (
        ((lf, t + k), (lf + d, t + d), (lf + k, t)),
        ((r - k, t), (r - d, t + d), (r, t + k)),
        ((r, b - k), (r - d, b - d), (r - k, b)),
        ((lf + k, b), (lf + d, b - d), (lf, b - k)),
    ):
        a = pcbnew.PCB_SHAPE(board)
        a.SetShape(pcbnew.SHAPE_T_ARC)
        a.SetArcGeometry(pt(sx, sy), pt(mx, my), pt(ex, ey))
        a.SetLayer(e)
        a.SetWidth(mm(0.1))
        board.Add(a)


def zone(board, box, layer, net=None, keepout=False, name="", block_pour=True):
    """A copper pour or a keep-out. `box` is a rectangle, or a list of corner points."""
    z = pcbnew.ZONE(board)
    if len(box) == 4 and not isinstance(box[0], tuple):
        x0, y0, x1, y1 = box
        box = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    o = z.Outline()
    o.NewOutline()
    for x, y in box:
        o.Append(mm(L.OX + x), mm(L.OY + y))
    if keepout:
        z.SetIsRuleArea(True)
        if layer is None:
            z.SetLayerSet(pcbnew.LSET.AllCuMask(4))
        else:
            z.SetLayer(layer)
        z.SetDoNotAllowZoneFills(block_pour)
        z.SetDoNotAllowTracks(True)
        z.SetDoNotAllowVias(True)
        z.SetDoNotAllowPads(False)
        z.SetDoNotAllowFootprints(False)
    else:
        z.SetLayer(layer)
        z.SetNet(net)
        z.SetLocalClearance(mm(0.25))
        z.SetMinThickness(mm(0.2))
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        if layer in (pcbnew.F_Cu, pcbnew.B_Cu):
            # solid to surface-mount pads, spokes only on the pins soldered by hand
            z.SetPadConnection(pcbnew.ZONE_CONNECTION_THT_THERMAL)
    z.SetZoneName(name)
    board.Add(z)
    return z


def pour_box():
    m = L.POUR_MARGIN
    return (L.LEFT + m, L.TOP + m, L.RIGHT - m, L.BOTTOM - m)


def pad_xy(board, ref, number):
    for pad in board.FindFootprintByReference(ref).Pads():
        if pad.GetNumber() == number:
            p = pad.GetPosition()
            return pcbnew.ToMM(p.x) - L.OX, pcbnew.ToMM(p.y) - L.OY
    raise SystemExit(f"{ref} has no pad {number}")


def same(p, q):
    """The same spot. The autorouter's file rounds positions, so allow 5 microns."""
    return max(abs(p.x - q.x), abs(p.y - q.y)) < 5000


def has_track(board, a, b, layer):
    for t in board.GetTracks():
        s, e = t.GetStart(), t.GetEnd()
        if t.GetLayer() == layer and (same(s, a) and same(e, b) or same(s, b) and same(e, a)):
            return True
    return False


def track(board, net, pts, width, layer=pcbnew.F_Cu):
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        a, b = pt(x1, y1), pt(x2, y2)
        if same(a, b) or has_track(board, a, b, layer):
            continue
        t = pcbnew.PCB_TRACK(board)
        t.SetStart(a)
        t.SetEnd(b)
        t.SetWidth(mm(width))
        t.SetLayer(layer)
        t.SetNet(board.FindNet(net))
        t.SetLocked(True)
        board.Add(t)


def via(board, net, x, y):
    p = pt(x, y)
    if any(same(t.GetStart(), p) for t in board.GetTracks() if t.GetClass() == "PCB_VIA"):
        return
    v = pcbnew.PCB_VIA(board)
    v.SetPosition(p)
    v.SetWidth(pcbnew.F_Cu, mm(0.6))
    v.SetDrill(mm(0.3))
    v.SetNet(board.FindNet(net))
    v.SetLocked(True)
    board.Add(v)


def converter_ground(board):
    """One piece of wide ground copper around the converter, stitched to the plane.

    The converter's current jumps between its input and output capacitors a
    couple of million times a second. The shorter and wider the ground between
    them, the less of that ends up as noise beside the radio.
    """
    gnd, wide = "/GND", 0.8
    ux, uy = pad_xy(board, "U3", "15")
    ix, iy = pad_xy(board, "C9", "2")
    rx, _ry = pad_xy(board, "R10", "2")
    top = iy + 0.25  # the strip above the converter, through C9's ground end
    left = 31.3  # the strip down the outside of R9
    # up from the thermal pad, and down between the two switch nodes
    track(board, gnd, [(ux, uy), (ux, top)], 0.9)
    track(board, gnd, [(ux, uy), (ux, uy + 3.4)], 0.9)
    for dy in (-4.375, -2.7, -2.02, 2.04, 2.72, 3.4):
        via(board, gnd, ux, uy + dy)
    # right, to the input capacitors
    cx, cy = pad_xy(board, "C5", "2")
    track(board, gnd, [(ux, top), (cx, top), (cx, cy)], wide)
    # left, around the voltage-sensing pair, to the output capacitors
    cx, cy = pad_xy(board, "C10", "2")
    _, cy2 = pad_xy(board, "C12", "2")
    track(board, gnd, [(ux, top), (left, top), (left, cy), (cx, cy), (cx, cy2)], wide)
    track(board, gnd, [pad_xy(board, "R10", "2"), (rx, top)], 0.4)
    for ref, out in (
        ("C5", 0.95),
        ("C6", 0.95),
        ("C10", -0.95),
        ("C11", -0.95),
        ("C12", -0.95),
    ):
        x, y = pad_xy(board, ref, "2")
        for dy in (-0.4, 0.4):
            track(board, gnd, [(x, y + dy), (x + out, y + dy)], 0.4)
            via(board, gnd, x + out, y + dy)
    # the three output capacitors joined on top, then down to the 3.3 V plane
    x, y = pad_xy(board, "C10", "1")
    _, y2 = pad_xy(board, "C12", "1")
    track(board, "/+3V3", [(x, y), (x, y2 + 1.35)], wide)
    track(board, "/+3V3", [(x, y2 + 1.35), (x - 0.7, y2 + 1.35)], 0.5)
    via(board, "/+3V3", x, y2 + 1.35)
    via(board, "/+3V3", x - 0.7, y2 + 1.35)
    # sensing: straight across the two resistors into the FB pin
    fx, fy = pad_xy(board, "U3", "3")
    (ax, ay), (bx, _by) = pad_xy(board, "R10", "1"), pad_xy(board, "R9", "2")
    track(
        board,
        "/FB",
        [(bx, ay), (ax, ay), (fx - 0.6, ay), (fx - 0.4, fy), (fx, fy)],
        0.2,
    )
    x, y = pad_xy(board, "R9", "1")
    track(board, "/+3V3", [(x, y), (x, y - 0.95)], 0.3)
    via(board, "/+3V3", x, y - 0.95)
    # VINA's capacitor sits on the pin
    (x, y), (cx, cy) = pad_xy(board, "U3", "1"), pad_xy(board, "C9", "1")
    track(board, "/VINA", [(x, y), (cx, cy)], 0.25)


def usb_pair(board):
    """Full-speed USB, J2 to U1. No stubs off to a TVS and no signal vias.

    Keep both through routes on F.Cu over In1 ground. Join the duplicate
    connector contacts either side of the row. The back bridge ends before
    the shell keepout. U7 straddles the traces with a short local ground.
    """
    dm, dp = "/USB_DM", "/USB_DP"
    bx, by = pad_xy(board, "J2", "B7")
    ax, ay = pad_xy(board, "J2", "A7")
    track(board, dm, [(bx, by), (bx, by + 1.145), (ax, by + 1.145), (ax, ay)], 0.2)
    ax, ay = pad_xy(board, "J2", "A6")
    bx, by = pad_xy(board, "J2", "B6")
    track(
        board,
        dp,
        [
            (ax, ay),
            (ax, 51.2),
            (55.85, 50.9),
            (55.94, 50.9),
            (56.24, 51.2),
            (56.24, 52.1),
            (bx, 52.41),
            (bx, by),
        ],
        0.2,
    )
    for net, pin, resistor in (("/MCU_DM", "23", "R36"), ("/MCU_DP", "24", "R37")):
        x, y = pad_xy(board, "U1", pin)
        rx, ry = pad_xy(board, resistor, "1")
        track(board, net, [(x, y), (rx + abs(ry - y), y), (rx, ry)], 0.2)
    track(
        board,
        dm,
        [
            pad_xy(board, "R36", "2"),
            (43.53, 19.35),
            (42.8, 20.08),
            (42.8, 24.75),
            (49.10, 31.05),
            (53.1, 31.05),
            (54.7, 32.65),
            (54.7, 47.35),
            (55.0, 47.65),
            pad_xy(board, "U7", "2"),
            (54.675, 48.4),
            (54.675, 51.625),
            (55.05, 52),
            pad_xy(board, "J2", "B7"),
        ],
        0.2,
    )
    track(
        board,
        dp,
        [
            pad_xy(board, "R37", "2"),
            (43.57, 20.95),
            (43.30, 21.22),
            (43.3, 21.9),
            (43.83, 22.43),
            (44.10, 22.43),
            (44.54, 22.87),
            (44.54, 23.47),
            (44.10, 23.91),
            (43.83, 23.91),
            (43.3, 24.44),
            (43.30, 24.614),
            (49.286, 30.60),
            (53.286, 30.60),
            (55.15, 32.464),
            (55.15, 47.164),
            (55.7, 47.714),
            pad_xy(board, "U7", "1"),
            (56.13, 48.505),
            (56.13, 49.60),
            (56.98, 50.45),
            (56.98, 51.98),
            (56.55, 52.41),
        ],
        0.2,
    )
    track(board, "/GND", [pad_xy(board, "U7", "3"), (55.35, 49.535)], 0.25)
    via(board, "/GND", 55.35, 49.535)


def usb_power(board):
    """Escape the 0.4 mm pins without forcing 0.3 mm power tracks between them."""
    for pin, net, end in (
        ("2", "/CC1", (59.81, 51.94)),
        ("3", "/SINK_SEL", (60.53, 51.67)),
        ("4", "/USBC_VBUS", (60.64, 50.57)),
        ("10", "/GND", (57.85, 50.14)),
        ("12", "/USB_5V", (57.85, 51.03)),
    ):
        x, y = pad_xy(board, "U10", pin)
        dx, dy = end[0] - x, end[1] - y
        corner = (
            (x, end[1] - abs(dx)) if abs(dy) > abs(dx) else (end[0] - math.copysign(abs(dy), dx), y)
        )
        track(board, net, [(x, y), corner, end] if corner != end else [(x, y), end], 0.2)
        via(board, net, *end)
    track(board, "/GND", [pad_xy(board, "U10", "10"), pad_xy(board, "U10", "11")], 0.2)
    track(
        board,
        "/CC2",
        [
            pad_xy(board, "U10", "1"),
            (59.08, 51.61),
            (58.75, 51.94),
            (57.94, 51.94),
            (57.55, 52.33),
            pad_xy(board, "J2", "B5"),
        ],
        0.2,
    )
    track(board, "/CC1", [pad_xy(board, "J2", "A5"), (54.55, 52.47), (53.65, 51.57)], 0.2)
    via(board, "/CC1", 53.65, 51.57)
    track(
        board,
        "/CC1",
        [
            (53.65, 51.57),
            (54.05, 51.97),
            (57.1, 51.97),
            (57.41, 51.66),
            (59.53, 51.66),
            (59.81, 51.94),
        ],
        0.2,
        pcbnew.B_Cu,
    )
    # Both sets of VBUS contacts feed the same damped input. Keep these
    # vias outside the high-speed pair and the shell contact area.
    for pin, xv in (("A4", 53.85), ("A9", 57.77)):
        x, y = pad_xy(board, "J2", pin)
        track(board, "/USBC_VBUS", [(x, y), (x, 54.42 - abs(xv - x)), (xv, 54.42)], 0.3)
        via(board, "/USBC_VBUS", xv, 54.42)
    track(board, "/USBC_VBUS", [(53.85, 54.42), (57.77, 54.42)], 0.4, pcbnew.B_Cu)
    # OUT1 to /ON. The timing capacitor sits across CT and VIN.
    track(
        board,
        "/USB_PWR_N",
        [
            pad_xy(board, "U10", "7"),
            (59.48, 48.90),
            (59.31, 48.73),
            (57.65, 48.73),
            (57.1825, 48.2625),
            pad_xy(board, "U11", "3"),
        ],
        0.2,
    )
    track(board, "/USB_5V", [pad_xy(board, "C30", "1"), pad_xy(board, "R39", "2")], 0.4)
    track(
        board,
        "/USB_5V",
        [pad_xy(board, "C26", "1"), (56.325, 45.1825), pad_xy(board, "U11", "1")],
        0.4,
    )


def fan_monitor(board):
    """Separate low-current pickups on the quiet edge of each R38 land."""
    for pad, ref, net in (("1", "R53", FAN_IN), ("2", "R54", FAN_VBUS)):
        track(board, net, [pad_xy(board, "R38", pad), pad_xy(board, ref, "1")], 0.2)

    # Short, paired sense traces on the back. Do not route any load current
    # through the 0402 parts or share copper with the raw J1 comparator.
    for ref, net, pin, start, bend, end in (
        ("R53", "/J1_PLUS", "1", (13.26, 43.2425), 40.25, (11.61, 35.08)),
        ("R54", "/J1_MINUS", "2", (14.83, 42.3575), 39.95, (12.63, 35.08)),
    ):
        track(board, net, [pad_xy(board, ref, "2"), start], 0.2)
        via(board, net, *start)
        x, y = end
        track(
            board,
            net,
            [start, (start[0], bend), (x, bend - (start[0] - x)), end],
            0.2,
            pcbnew.B_Cu,
        )
        via(board, net, *end)
        px, py = pad_xy(board, "U15", pin)
        track(board, net, [end, (px, y - abs(px - x)), (px, py)], 0.2)

    # Local ground and supply. Pin 4 to the bypass first, with a separate
    # via at the capacitor for the 3V3 plane.
    x, y = pad_xy(board, "U15", "3")
    track(board, "/GND", [(x, y), (x, 34.61), (13.62, 35.055)], 0.25)
    via(board, "/GND", 13.62, 35.055)
    x, y = pad_xy(board, "U15", "4")
    cx, cy = pad_xy(board, "C33", "1")
    track(board, "/+3V3", [(x, y), (cx - y + cy, y), (cx, cy), (cx, cy - 0.97)], 0.3)
    via(board, "/+3V3", cx, cy - 0.97)
    x, y = pad_xy(board, "C33", "2")
    track(board, "/GND", [(x, y), (x, y + 0.96)], 0.3)
    via(board, "/GND", x, y + 0.96)


def preroute(board):
    """The few connections laid by hand. Safe to call again after the autorouter."""
    usb_pair(board)
    usb_power(board)
    fan_monitor(board)
    # Preserve the narrow channels either side of the fan and USB routes.
    # D- reaches R18 on the back, from the centre of the U8 feed-through.
    track(board, FAN_DM, [pad_xy(board, "R18", "2"), (8.005, 33.62)], 0.2)
    via(board, FAN_DM, 8.005, 33.62)
    track(
        board,
        FAN_DM,
        [(8.005, 33.62), (9.46, 35.075), (9.46, 41.63), (8.88, 42.21)],
        0.2,
        pcbnew.B_Cu,
    )
    via(board, FAN_DM, 8.88, 42.21)
    track(board, FAN_DM, [pad_xy(board, "U8", "1"), pad_xy(board, "U8", "6")], 0.2)
    track(board, "/+3V3", [pad_xy(board, "R45", "1"), (53.95, 3.425)], 0.3)
    via(board, "/+3V3", 53.95, 3.425)
    # U11's pad is ringed by power and data. Tie it directly to In1 so a
    # closed copper island can never masquerade as ground at the load switch.
    track(board, "/GND", [pad_xy(board, "U11", "2"), (56.31, 46.99), (56.14, 46.82)], 0.3)
    via(board, "/GND", 56.14, 46.82)
    # Stay inside the narrow channel between the two divider lands and U12.
    track(
        board,
        "/USB_SENSE",
        [
            pad_xy(board, "R44", "1"),
            (44.875, 0.95),
            pad_xy(board, "R43", "2"),
            (45.15, 1.175),
            (45.475, 1.50),
            (45.475, 2.85),
            (45.775, 3.15),
            pad_xy(board, "U12", "3"),
        ],
        0.2,
    )
    # Around the outside of H3, well clear of the standoff and fan probe pads.
    track(
        board,
        "/FAN_ARM",
        [
            pad_xy(board, "R40", "1"),
            (2.05, 27.925),
            (2.05, 32.50),
            (-0.85, 35.40),
            (-0.85, 39.90),
            (1.30, 42.05),
            pad_xy(board, "U5", "1"),
        ],
        0.2,
    )
    # Converter power loop in wide copper: switch nodes straight down to the
    # inductor, input and output capacitors straight out to the sides.
    for net, pin_a, pin_b, lpad, side in (
        ("/SW1", "8", "9", "1", 1),
        ("/SW2", "6", "7", "2", -1),
    ):
        x, y1 = pad_xy(board, "U3", pin_a)
        _, y2 = pad_xy(board, "U3", pin_b)
        _lx, ly = pad_xy(board, "L1", lpad)
        x += side * 0.2
        track(board, net, [(x, min(y1, y2) + 0.1), (x, max(y1, y2)), (x, ly - 0.9)], 0.5)
    for net, pin_a, pin_b, cap, side in (
        ("/V_SYS", "10", "11", "C5", 1),
        ("/+3V3", "4", "5", "C10", -1),
    ):
        x, y1 = pad_xy(board, "U3", pin_a)
        _, y2 = pad_xy(board, "U3", pin_b)
        cx, cy = pad_xy(board, cap, "1")
        y = (y1 + y2) / 2
        dy = cy - y if abs(cy - y) > 0.3 else 0  # step across to the pad's middle
        track(
            board,
            net,
            [(x + side * 0.25, y), (cx - side * abs(dy), y), (cx, y + dy)],
            0.5,
        )
    converter_ground(board)
    # Charger: each supply pin straight to its own capacitor, narrow where it
    # leaves the 0.4 mm pitch pin and wide from there. The necks end at
    # different distances so the wide parts of neighbours keep their spacing.
    for net, pin, cap, neck_len in (
        ("/V_SYS", "1", "C23", -0.45),
        ("/VBAT", "2", "C24", -0.75),
        ("/V_RES", "10", "C22", 0.6),
    ):
        (x, y), (cx, cy) = pad_xy(board, "U9", pin), pad_xy(board, cap, "1")
        neck, side = x + neck_len, math.copysign(1, neck_len)
        track(board, net, [(x, y), (neck, y)], 0.2)
        track(board, net, [(neck, y), (neck + side * abs(cy - y), cy), (cx, cy)], 0.3)
    # Its ground pin goes sideways into the thermal pad, which leaves the way
    # out clear for the charge on/off line beside it.
    (x, y), (cx, cy) = pad_xy(board, "U9", "5"), pad_xy(board, "U9", "11")
    track(board, "/GND", [(x, y), (cx - 0.55, y), (cx - 0.25, cy + 0.5)], 0.2)
    x, y = pad_xy(board, "U9", "4")
    track(
        board,
        "/CHG_OFF",
        [(x, y), (x - 0.3, y), (x - 0.7, y + 0.4), (x - 0.7, y + 1.1)],
        0.2,
    )
    # PS/SYNC is tied low: join it to the thermal pad so it does not fence in EN.
    x, y = pad_xy(board, "U3", "13")
    track(board, "/GND", [(x, y), (x - 0.8, y)], 0.2)
    # The fan driver's own capacitor, straight onto its supply pin.
    (x, y), (cx, cy) = pad_xy(board, "U5", "5"), pad_xy(board, "C4", "1")
    track(board, FAN_VBUS, [(cx, cy), (x, cy + cx - x), (x, y)], 0.5)
    x, y = pad_xy(board, "C4", "2")
    track(board, "/GND", [(x, y), (x, y - 0.925)], 0.4)
    via(board, "/GND", x, y - 0.925)
    # Two vias, not one, where the converter's supply changes layers.
    x, y = pad_xy(board, "C5", "1")
    track(board, "/V_SYS", [(x - 0.86, y + 0.15), (x - 0.86, y + 1.75)], 0.6)
    via(board, "/V_SYS", x - 0.86, y + 0.9)
    via(board, "/V_SYS", x - 0.86, y + 1.75)
    # Direct SYS feed under the board, on the far side of the GND plane.
    # Doubled vias at both ends, no narrow meander around the display row.
    for xv in (46.55, 45.82):
        via(board, "/V_SYS", xv, 34.0)
    track(
        board,
        "/V_SYS",
        [(45.82, 34.0), (46.55, 34.0), (46.75, 34.2), pad_xy(board, "C23", "1")],
        0.5,
    )
    track(
        board,
        "/V_SYS",
        [(40.39, 18.50), (40.39, 19.35), (46.55, 25.51), (46.55, 34.0), (45.82, 34.0)],
        1.0,
        pcbnew.B_Cu,
    )
    # Fan out the exposed pads past the stencil openings before drilling.
    # Reach In1 from both ends without open barrels stealing solder.
    for ref, num in (("U2", "7"), ("U9", "11")):
        x, y = pad_xy(board, ref, num)
        for dy in (-1.34, 1.34):
            track(board, "/GND", [(x, y), (x, y + dy)], 0.52)
            via(board, "/GND", x, y + dy)


def split(board, t, longest):
    """Cut a track into equal pieces no longer than `longest` mm. Returns them all."""
    # copies: the track's own points change as it is cut
    a, b = pcbnew.VECTOR2I(t.GetStart()), pcbnew.VECTOR2I(t.GetEnd())
    n = math.ceil(pcbnew.ToMM(t.GetLength()) / longest)
    ends = [
        pcbnew.VECTOR2I(a.x + round((b.x - a.x) * i / n), a.y + round((b.y - a.y) * i / n))
        for i in range(n)
    ] + [b]
    t.SetEnd(ends[1])
    pieces = [t]
    for start, end in zip(ends[1:], ends[2:]):
        one = pcbnew.PCB_TRACK(board)
        one.SetStart(start)
        one.SetEnd(end)
        one.SetWidth(t.GetWidth())
        one.SetLayer(t.GetLayer())
        one.SetNet(t.GetNet())
        board.Add(one)
        pieces.append(one)
    return pieces


def widen(board):
    """Make each supply track as wide as its neighbours allow.

    The router lays them all 0.3 mm wide. Between the reservoir and the converter
    that adds up to about as much resistance as the reservoir itself has. Tracks
    are cut into short pieces, so one tight spot does not hold back the rest.
    """
    tracks = [
        t
        for t in board.GetTracks()
        if t.GetClass() == "PCB_TRACK" and t.GetNetname() in L.WIDE_NETS and not t.IsLocked()
    ]
    # The first trace granted space can constrain another supply. Use the
    # priority in layout.py, then geometry, instead of KiCad's object IDs.
    tracks.sort(
        key=lambda t: (
            L.WIDE_NETS.index(t.GetNetname()),
            t.GetLayer(),
            t.GetStart().x,
            t.GetStart().y,
            t.GetEnd().x,
            t.GetEnd().y,
        )
    )
    pieces = [piece for t in tracks for piece in split(board, t, 1.5)]
    copper = [(c, c.GetNetname(), c.GetBoundingBox()) for c in board.GetTracks()]
    copper += [(p, p.GetNetname(), p.GetBoundingBox()) for p in board.GetPads()]
    fences = [z for z in board.Zones() if z.GetIsRuleArea()]
    holes = [
        (p.GetEffectiveHoleShape(), p.GetBoundingBox()) for p in board.GetPads() if p.HasHole()
    ]
    gap, hole_gap = mm(0.16), mm(0.26)  # a hair over the board's rules
    before = after = 0.0
    for t in pieces:
        layer, net = t.GetLayer(), t.GetNetname()
        near = t.GetBoundingBox()
        near.Inflate(mm(1.2))
        others = [
            c.GetEffectiveShape(layer)
            for c, name, bounds in copper
            if name != net and c.IsOnLayer(layer) and bounds.Intersects(near)
        ]
        own = (t.GetStart(), t.GetEnd())
        drilled = [h for h, bounds in holes if bounds.Intersects(near)]
        drilled = [h for h in drilled if not any(h.Collide(e, 0) for e in own)]
        length = pcbnew.ToMM(t.GetLength())
        before += length / pcbnew.ToMM(t.GetWidth())
        for width in (w for w in L.WIDE_STEPS if mm(w) > t.GetWidth()):
            shape = pcbnew.SHAPE_SEGMENT(t.GetStart(), t.GetEnd(), mm(width))
            line_ = pcbnew.SEG(t.GetStart(), t.GetEnd())
            if any(o.Collide(shape, gap) for o in others):
                continue
            if any(h.Collide(shape, hole_gap) for h in drilled):
                continue
            if any(z.Outline().Collide(line_, mm(width) // 2) for z in fences):
                continue
            t.SetWidth(mm(width))
            break
        after += length / pcbnew.ToMM(t.GetWidth())
    print(f"supply tracks: {len(pieces)} pieces, resistance down to {100 * after / before:.0f} %")


def models(board, root="${KIPRJMOD}"):
    """Point the footprints KiCad has no 3D shape for at the ones in 3d/."""
    n = 0
    for fp in board.GetFootprints():
        name = L.MODELS.get(str(fp.GetFPID().GetLibItemName()))
        if name:
            fp.Models().clear()
            m = pcbnew.FP_3DMODEL()
            m.m_Filename = f"{root}/3d/{name}"
            fp.Add3DModel(m)
            n += 1
    return n


def docs(board):
    """Documentation layer: where the wing and its display sit above the board."""
    doc = pcbnew.Dwgs_User
    rect(board, L.WING, doc)
    rect(board, L.WING_GLASS, doc)
    silk.text(
        board,
        "e-ink wing outline / display area (above the board)",
        30.5,
        38.9,
        0.8,
        layer=doc,
    )


def place():
    comps, nets = netlist()
    missing = sorted(set(comps) - set(L.PLACE))
    if missing:
        raise SystemExit(f"no position in layout.py for: {missing}")
    board = pcbnew.CreateEmptyBoard()
    title = pcbnew.TITLE_BLOCK()
    title.SetTitle("Garage fan controller")
    title.SetRevision(L.REV)
    board.SetTitleBlock(title)
    board.SetCopperLayerCount(4)
    pcbnew.SaveBoard(BOARD, board)
    board = pcbnew.LoadBoard(BOARD)  # reload so the project's rules and net classes apply
    board.SetCopperLayerCount(4)
    netinfo = {}
    for name in sorted({n[0] for n in nets.values()}):
        netinfo[name] = pcbnew.NETINFO_ITEM(board, name)
        board.Add(netinfo[name])
    for ref in sorted(comps):
        c = comps[ref]
        lib, name = c["fp"].split(":")
        libdir = os.path.join(OUT if lib == "fanctl" else FPDIR, lib + ".pretty")
        fp = pcbnew.FootprintLoad(libdir, name)
        if fp is None:
            raise SystemExit(f"{ref}: footprint {c['fp']} not found")
        fp.SetFPID(pcbnew.LIB_ID(lib, name))
        fp.SetReference(ref)
        fp.SetValue(c["value"])
        fp.SetPath(pcbnew.KIID_PATH("/" + c["uuid"]))
        fp.SetSheetname("/")
        fp.SetSheetfile("fan_controller.kicad_sch")
        for k, v in c["fields"].items():
            if k != "Footprint" and v:
                fp.SetField(k, v)
                fp.GetField(k).SetVisible(False)
        x, y, rot = L.PLACE[ref]
        board.Add(fp)
        fp.SetPosition(pt(x, y))
        fp.SetOrientationDegrees(rot)
        if ref in L.UNDERSIDE:  # turned over about its own x axis
            fp.Flip(pt(x, y), pcbnew.FLIP_DIRECTION_TOP_BOTTOM)
        fp.Value().SetVisible(False)
        fp.Reference().SetVisible(False)
        for pad in fp.Pads():
            if ref in L.SOLID_GROUND_PADS:
                pad.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
            key = (ref, pad.GetNumber())
            if key in nets:
                net, fn, ty = nets[key]
                pad.SetNet(netinfo[net])
                pad.SetPinFunction(fn)
                pad.SetPinType(ty)
            elif pad.GetNumber():
                raise SystemExit(f"{ref}: pad {pad.GetNumber()} is not in the netlist")
    outline(board)
    full = pour_box()
    zone(board, L.ANTENNA_KEEPOUT, None, keepout=True, name="antenna")
    shell = "under the USB-C shell"
    zone(board, L.USBC_SHELL, pcbnew.F_Cu, keepout=True, name=shell, block_pour=False)
    # The autorouter only keeps its normal spacing from the board edge, so fence
    # a strip along each edge off from tracks and vias.
    m = L.EDGE_MARGIN
    for i, box in enumerate(
        (
            (L.LEFT, L.TOP, L.LEFT + m, L.BOTTOM),
            (L.RIGHT - m, L.TOP, L.RIGHT, L.BOTTOM),
            (L.LEFT, L.TOP, L.RIGHT, L.TOP + m),
            (L.LEFT, L.BOTTOM - m, L.RIGHT, L.BOTTOM),
        )
    ):
        zone(board, box, None, keepout=True, name=f"edge {i + 1}", block_pour=False)
    # Same around each mounting hole, so a metal standoff or screw head only
    # ever sits on ground pour.
    h = L.HOLE_MARGIN
    for ref, (x, y, _rot) in sorted(L.PLACE.items()):
        if ref.startswith("H"):
            ring = [
                (x + h * math.cos(math.radians(a)), y + h * math.sin(math.radians(a)))
                for a in range(0, 360, 45)
            ]
            zone(board, ring, None, keepout=True, name=f"hole {ref}", block_pour=False)
    zone(board, full, pcbnew.In1_Cu, netinfo["/GND"], name="GND plane")
    zone(board, full, pcbnew.In2_Cu, netinfo["/+3V3"], name="3V3 plane")
    # Reserve a ground return on In1. No router vias/plane tracks can
    # carve a slot under either leg. Zone fill remains enabled here.
    usb = [
        (42.25, 18.95),
        (46.25, 18.95),
        (46.25, 21.7),
        (45.1, 21.7),
        (45.1, 24.3),
        (43.95, 24.32),
        (49.68, 30.05),
        (53.55, 30.05),
        (55.67, 32.17),
        (55.67, 46.90),
        (57.6, 48.83),
        (57.6, 49.1),
        (54.12, 49.1),
        (54.12, 32.94),
        (52.81, 31.63),
        (48.84, 31.63),
        (42.25, 25.04),
    ]
    zone(board, usb, pcbnew.In1_Cu, keepout=True, name="USB return", block_pour=False)
    zone(
        board,
        (54.24, 49.97, 57.44, 54.76),
        pcbnew.In1_Cu,
        keepout=True,
        name="USB connector return",
        block_pour=False,
    )
    docs(board)
    models(board)
    no_room = silk.labels(board)
    preroute(board)
    if no_room:
        raise ValueError(f"Missing labels {no_room}")
    pcbnew.SaveBoard(BOARD, board)
    print("placed", len(comps), "footprints; no room to label:", no_room or "none")
    for ref, num in (("U1", "3"), ("J4", "16"), ("J5", "12")):
        for pad in board.FindFootprintByReference(ref).Pads():
            if pad.GetNumber() == num:
                p = pad.GetPosition()
                print(
                    f"  {ref}.{num} at {pcbnew.ToMM(p.x) - L.OX:.2f}, {pcbnew.ToMM(p.y) - L.OY:.2f}"
                )
                break


def dsn():
    """Separate run so the board loads with the project's net classes bound to its nets."""
    board = pcbnew.LoadBoard(BOARD)
    path = os.path.join(BUILD, "fan_controller.dsn")
    ok = pcbnew.ExportSpecctraDSN(board, path)
    # Router settings: inner-layer traces cost far more than top or bottom
    # ones, so the planes stay as whole as possible. (Switching the inner
    # layers off outright also stops the router dropping vias into the planes.)
    # The polishing step after routing is off: on this board it never ends.
    rule = """    (layer_rule {name}
      (active {on})
      (preferred_direction {way})
      (preferred_direction_trace_costs {cost})
      (against_preferred_direction_trace_costs {against})
    )
"""
    with open(os.path.join(BUILD, "fan_controller.rules"), "w") as f:
        f.write(
            "(rules PCB fan_controller\n  (snap_angle\n    fortyfive_degree\n  )\n"
            "  (autoroute_settings\n    (fanout off)\n    (autoroute on)\n    (postroute off)\n"
            "    (vias on)\n    (via_costs 35)\n    (plane_via_costs 5)\n"
            "    (start_ripup_costs 100)\n    (start_pass_no 1)\n"
            + rule.format(name="F.Cu", on="on", way="horizontal", cost="1.0", against="2.5")
            + rule.format(name="In1.Cu", on="on", way="vertical", cost="30.0", against="30.0")
            + rule.format(name="In2.Cu", on="on", way="horizontal", cost="30.0", against="30.0")
            + rule.format(name="B.Cu", on="on", way="vertical", cost="1.0", against="2.5")
            + "  )\n)\n"
        )
    if not ok:
        raise RuntimeError("DSN export failed")


def ses():
    """Separate run: after the import, footprint lookups stop working in the same process."""
    board = pcbnew.LoadBoard(BOARD)
    ok = pcbnew.ImportSpecctraSES(board, os.path.join(BUILD, "fan_controller.ses"))
    if not ok:
        raise RuntimeError("SES import failed")
    pcbnew.SaveBoard(BOARD, board)


def finish():
    board = pcbnew.LoadBoard(BOARD)
    # The switch nodes are laid by hand in wide copper. Whatever the router
    # added beside them joins nothing new, so the two nets are relaid clean.
    # (The removed items are kept referenced to the end: pcbnew's footprint
    # lookups stop working once Python frees a removed track.)
    removed = [
        t
        for t in board.GetTracks()
        if t.GetNetname()
        in ("/SW1", "/SW2", "/USB_DP", "/USB_DM", "/MCU_DP", "/MCU_DM", "/J1_PLUS", "/J1_MINUS")
        # FreeRouting can add sub-micron links at half-micron pad centres.
        # Discard these stubs inside the R38 tap lands before widening.
        or (
            t.GetNetname() in (FAN_IN, FAN_VBUS)
            and t.GetClass() == "PCB_TRACK"
            and same(t.GetStart(), t.GetEnd())
        )
    ]
    for t in removed:
        board.Remove(t)
    preroute(board)
    widen(board)
    gnd = board.FindNet("/GND")
    full = pour_box()
    have = {z.GetZoneName() for z in board.Zones()}
    for layer, name in ((pcbnew.F_Cu, "GND top"), (pcbnew.B_Cu, "GND bottom")):
        if name not in have:
            zone(board, full, layer, gnd, name=name)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    pcbnew.SaveBoard(BOARD, board)
    print("tracks+vias:", len(board.GetTracks()), "relaid:", len(removed))


def widen_routed():
    """The same on a board that was routed before, which needs no reroute."""
    board = pcbnew.LoadBoard(BOARD)
    widen(board)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    pcbnew.SaveBoard(BOARD, board)


def dress():
    """Refresh what is not copper on the routed board, so no reroute is needed."""
    board = pcbnew.LoadBoard(BOARD)
    old = [
        d
        for d in board.GetDrawings()
        if d.GetLayer() == pcbnew.Dwgs_User
        or (d.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS) and d.GetClass() == "PCB_TEXT")
    ]
    for d in old:
        board.Remove(d)
    for fp in board.GetFootprints():
        fp.Reference().SetVisible(False)
    docs(board)
    no_room = silk.labels(board)
    n = models(board)
    pcbnew.SaveBoard(BOARD, board)
    print("3D shapes set on", n, "parts; tracks+vias:", len(board.GetTracks()))
    if no_room:
        raise ValueError(f"Missing labels {no_room}")


def extra(board, ref, value, model, x, y):
    """Add something that is not a part of this board, as a 3D shape only."""
    fp = pcbnew.FOOTPRINT(board)
    fp.SetReference(ref)
    fp.SetValue(value)
    fp.SetAttributes(
        pcbnew.FP_BOARD_ONLY | pcbnew.FP_EXCLUDE_FROM_POS_FILES | pcbnew.FP_EXCLUDE_FROM_BOM
    )
    fp.Reference().SetVisible(False)
    fp.Value().SetVisible(False)
    m = pcbnew.FP_3DMODEL()
    m.m_Filename = os.path.join(OUT, model)
    fp.Add3DModel(m)
    board.Add(fp)
    fp.SetPosition(pt(x, y))


def fitted():
    """Copies of the board with the display wing fitted, and inside the case.

    Only for the pictures and the case model: neither is a part of this
    board, so they stay out of the real board file and every order file.
    The case copies are skipped until tools/gen_case.py has drawn the case.
    The battery socket is only there in the copies whose name says battery.
    """
    views = {"bare": (), "fitted": (), "fitted_battery": ()}
    if os.path.exists(os.path.join(OUT, "case", "case_base_battery.step")):
        views["cased_open"] = ("case_base", "case_extras_open")
        views["cased"] = (
            "case_base",
            "case_lid",
            "case_extras_fitted",
            "case_faceplate",
        )
        views["cased_battery"] = (
            "case_base_battery",
            "case_lid",
            "case_extras_battery",
            "case_faceplate",
        )
        views["cased_battery_long"] = (
            "case_base_battery_long",
            "case_lid",
            "case_extras_battery_long",
            "case_faceplate",
        )
    for name, case in views.items():
        board = pcbnew.LoadBoard(BOARD)
        models(board, root=OUT)
        if "battery" not in name:
            for ref in L.UNDERSIDE:
                board.FindFootprintByReference(ref).Models().clear()
        if name != "bare":
            extra(board, "WING", "e-ink FeatherWing", f"3d/{L.WING_MODEL}", 0, 0)
        for i, part in enumerate(case):  # drawn from the board's top-left corner
            extra(board, f"CASE{i}", part, f"case/{part}.step", L.LEFT, L.TOP)
        path = os.path.join(BUILD, name + ".kicad_pcb")
        pcbnew.SaveBoard(path, board)
        print("wrote", os.path.relpath(path, OUT))


if __name__ == "__main__":
    # Stable IDs keep regenerated footprints and copper in the same order.
    # Each stage adds objects to a saved board, so give each a distinct seed.
    if sys.argv[1] in ("place", "ses", "finish", "fitted"):
        pcbnew.KIID.SeedGenerator(zlib.crc32(("fan-controller/" + sys.argv[1]).encode()))
    {
        "place": place,
        "dsn": dsn,
        "ses": ses,
        "finish": finish,
        "widen": widen_routed,
        "dress": dress,
        "fitted": fitted,
    }[sys.argv[1]]()
