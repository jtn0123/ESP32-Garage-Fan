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
    for a, b, c, d in ((x0, y0, x1, y0), (x1, y0, x1, y1), (x1, y1, x0, y1), (x0, y1, x0, y0)):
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


def track(board, net, pts, width):
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        a, b = pt(x1, y1), pt(x2, y2)
        if has_track(board, a, b, pcbnew.F_Cu):
            continue
        t = pcbnew.PCB_TRACK(board)
        t.SetStart(a)
        t.SetEnd(b)
        t.SetWidth(mm(width))
        t.SetLayer(pcbnew.F_Cu)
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
    track(board, gnd, [(ux, uy), (ux, uy + 3.3)], 0.9)
    for dy in (-4.2, -2.7, -0.9, 0.0, 0.9, 2.35, 3.3):
        via(board, gnd, ux, uy + dy)
    # right, to the input capacitors
    cx, cy = pad_xy(board, "C5", "2")
    track(board, gnd, [(ux, top), (cx, top), (cx, cy)], wide)
    # left, around the voltage-sensing pair, to the output capacitors
    cx, cy = pad_xy(board, "C10", "2")
    _, cy2 = pad_xy(board, "C12", "2")
    track(board, gnd, [(ux, top), (left, top), (left, cy), (cx, cy), (cx, cy2)], wide)
    track(board, gnd, [pad_xy(board, "R10", "2"), (rx, top)], 0.4)
    for ref, out in (("C5", 0.95), ("C6", 0.95), ("C10", -0.95), ("C11", -0.95), ("C12", -0.95)):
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
    track(board, "/FB", [(bx, ay), (ax, ay), (fx - 0.6, ay), (fx - 0.4, fy), (fx, fy)], 0.2)
    x, y = pad_xy(board, "R9", "1")
    track(board, "/+3V3", [(x, y), (x, y - 0.95)], 0.3)
    via(board, "/+3V3", x, y - 0.95)
    # VINA's capacitor sits on the pin
    (x, y), (cx, cy) = pad_xy(board, "U3", "1"), pad_xy(board, "C9", "1")
    track(board, "/VINA", [(x, y), (cx, cy)], 0.25)


def preroute(board):
    """The few connections laid by hand. Safe to call again after the autorouter."""
    # USB-C carries each data line on two pins that interleave with the other
    # line's. Join D- behind the pad row (under the shell) and D+ in front of it.
    bx, by = pad_xy(board, "J2", "B7")
    ax, ay = pad_xy(board, "J2", "A7")
    track(board, "/USB_DM", [(bx, by), (bx, by + 1.145), (ax, by + 1.145), (ax, ay)], 0.2)
    ax, ay = pad_xy(board, "J2", "A6")
    bx, by = pad_xy(board, "J2", "B6")
    track(board, "/USB_DP", [(ax, ay), (ax, ay - 1.205), (bx, ay - 1.205), (bx, by)], 0.2)
    # Converter power loop in wide copper: switch nodes straight down to the
    # inductor, input and output capacitors straight out to the sides.
    for net, pin_a, pin_b, lpad, side in (("/SW1", "8", "9", "1", 1), ("/SW2", "6", "7", "2", -1)):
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
    track(board, "/CHG_OFF", [(x, y), (x - 0.3, y), (x - 0.7, y + 0.4), (x - 0.7, y + 1.1)], 0.2)
    via(board, "/CHG_OFF", x - 0.7, y + 1.1)
    # PS/SYNC is tied low: join it to the thermal pad so it does not fence in EN.
    x, y = pad_xy(board, "U3", "13")
    track(board, "/GND", [(x, y), (x - 0.8, y)], 0.2)
    # The fan driver's own capacitor, straight onto its supply pin.
    (x, y), (cx, cy) = pad_xy(board, "U5", "5"), pad_xy(board, "C4", "1")
    track(board, "/FAN_VBUS", [(cx, cy), (x, cy + cx - x), (x, y)], 0.5)
    x, y = pad_xy(board, "C4", "2")
    track(board, "/GND", [(x, y), (x, y - 0.925)], 0.4)
    via(board, "/GND", x, y - 0.925)
    # Two vias, not one, where the converter's supply changes layers.
    x, y = pad_xy(board, "C5", "1")
    track(board, "/V_SYS", [(x - 0.86, y + 0.15), (x - 0.86, y + 1.75)], 0.6)
    via(board, "/V_SYS", x - 0.86, y + 0.9)
    via(board, "/V_SYS", x - 0.86, y + 1.75)
    # Thermal pads straight down into the ground plane.
    via(board, "/GND", *pad_xy(board, "U2", "7"))
    via(board, "/GND", *pad_xy(board, "U9", "11"))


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
        board, "e-ink wing outline / display area (above the board)", 30.5, 38.9, 0.8, layer=doc
    )


def place():
    comps, nets = netlist()
    missing = sorted(set(comps) - set(L.PLACE))
    if missing:
        raise SystemExit(f"no position in layout.py for: {missing}")
    board = pcbnew.CreateEmptyBoard()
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
    docs(board)
    models(board)
    no_room = silk.labels(board)
    preroute(board)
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
    print("dsn export:", ok)


def ses():
    """Separate run: after the import, footprint lookups stop working in the same process."""
    board = pcbnew.LoadBoard(BOARD)
    ok = pcbnew.ImportSpecctraSES(board, os.path.join(BUILD, "fan_controller.ses"))
    pcbnew.SaveBoard(BOARD, board)
    print("ses import:", ok)


def finish():
    board = pcbnew.LoadBoard(BOARD)
    # The switch nodes are laid by hand in wide copper. Whatever the router
    # added beside them joins nothing new, so the two nets are relaid clean.
    # (The removed items are kept referenced to the end: pcbnew's footprint
    # lookups stop working once Python frees a removed track.)
    removed = [t for t in board.GetTracks() if t.GetNetname() in ("/SW1", "/SW2")]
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
    print("no room to label:", no_room or "none")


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
    views = {"fitted": (), "fitted_battery": ()}
    if os.path.exists(os.path.join(OUT, "case", "case_base_battery.step")):
        views["cased_open"] = ("case_base", "case_extras_fitted")
        views["cased"] = ("case_base", "case_lid", "case_extras_fitted", "case_faceplate")
        views["cased_battery"] = (*views["cased"][1:], "case_base_battery")
    for name, case in views.items():
        board = pcbnew.LoadBoard(BOARD)
        models(board, root=OUT)
        if not name.endswith("battery"):
            for ref in L.UNDERSIDE:
                board.FindFootprintByReference(ref).Models().clear()
        extra(board, "WING", "e-ink FeatherWing", f"3d/{L.WING_MODEL}", 0, 0)
        for i, part in enumerate(case):  # drawn from the board's top-left corner
            extra(board, f"CASE{i}", part, f"case/{part}.step", L.LEFT, L.TOP)
        path = os.path.join(BUILD, name + ".kicad_pcb")
        pcbnew.SaveBoard(path, board)
        print("wrote", os.path.relpath(path, OUT))


if __name__ == "__main__":
    {
        "place": place,
        "dsn": dsn,
        "ses": ses,
        "finish": finish,
        "widen": widen_routed,
        "dress": dress,
        "fitted": fitted,
    }[sys.argv[1]]()
