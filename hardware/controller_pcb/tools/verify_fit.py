"""Geometry gates on the actual KiCad and print exports, in millimetres.

Check each purchased component as a unit (contacts can sit in moulded
plastic). Test separate parts, including the members of the Wing, against
one another. Intentional contacts may touch, but never share solid material.
These are nominal envelopes, not a substitute for measuring the actual kit.
"""

from functools import lru_cache
from itertools import combinations
import math
from pathlib import Path

import cadquery as cq
import gen_case as case
import stack as z

EPS = 1e-5


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(path):
    shape = cq.importers.importStep(str(path)).val()
    solids = shape.Solids()
    require(
        solids and shape.isValid() and all(s.isValid() and s.Volume() > 0 for s in solids),
        f"Invalid or empty STEP {path}",
    )
    return shape


@lru_cache(None)
def printed(name):
    return read(Path(case.OUT) / (name + ".step"))


def overlap(a, b):
    """Exclude a pair quickly if its boxes only touch or are disjoint."""
    p, q = a.BoundingBox(), b.BoundingBox()
    if any(
        getattr(p, d + "max") <= getattr(q, d + "min") + 1e-6
        or getattr(q, d + "max") <= getattr(p, d + "min") + 1e-6
        for d in "xyz"
    ):
        return 0
    return sum(obj.Volume() for obj in a.intersect(b).Solids())


def check_pairs(first, second=None):
    pairs = combinations(first, 2) if second is None else ((a, b) for a in first for b in second)
    for (left, a), (right, b) in pairs:
        v = overlap(a, b)
        require(v < EPS, f"{left} enters {right} by {v:.6f} mm3")


def gap(name, a, b, limit):
    d = a.distance(b)
    require(d >= limit - EPS, f"{name} has {d:.4f} mm clearance, needs {limit} mm")
    return d


def pickup(i, x, y):
    """An insulated bench lead up to 1 mm across, routed at Z 3 to 4."""

    def run(x0, y0, x1, y1):
        return case.at(
            min(x0, x1) - 0.5, min(y0, y1) - 0.5, 3, max(x0, x1) + 0.5, max(y0, y1) + 0.5, 4
        )

    tip = case.cyl(x, y, 1, 0.01, 4)
    if i <= 6:
        # Exit left. Dogleg TP6 toward the ports to avoid crossing TP5.
        outlet = y + 1.6 if i == 6 else y
        return tip.union(run(x, y, x, outlet)).union(run(x, outlet, -1, outlet)).val()
    # Exit by the exposed test row. Leave room for the H4 standoff.
    lane = x - 1.5 if i == 9 else x
    _, edge = case.spot("TP1")
    path = tip.union(run(x, y, lane, y)).union(run(lane, y, lane, edge))
    return path.union(case.cyl(lane, edge, 1, 3, 25)).val()


def service_access(board, wing):
    """Test all fourteen connections together on the unshelled bench assembly."""
    probes = []
    for i in range(1, 15):
        ref = f"TP{i}"
        x, y = case.spot(ref)
        tip = case.cyl(x, y, 1, 0.01, 25).val()
        if 4 <= i <= 9:
            require(overlap(tip, wing) > EPS, f"Update display access instructions for {ref}")
            tip = pickup(i, x, y)
            require(len(tip.Solids()) == 1, f"Broken pickup path at {ref}")
            gap(f"temporary {ref} lead to display", tip, wing, 0.30)
        probes.append((ref, tip))
    check_pairs(probes, board)
    check_pairs(probes)
    print("Open bench: 8 straight probe paths, 6 temporary leads under the Wing.")


def antenna_spacing(board, base, accessories, deep):
    """Measure from U1's modeled antenna. These distances do not predict RF range."""
    x, y = case.spot("U1")
    (module,) = [
        s
        for _, s in board
        if abs(s.BoundingBox().center.x - x) < EPS and abs(s.BoundingBox().center.y + y) < EPS
    ]
    antenna = max(module.Solids(), key=lambda s: s.BoundingBox().xmin)
    magnets = [
        s
        for _, s in accessories
        if abs(s.BoundingBox().xlen - case.MAGNET_D) < EPS
        and abs(s.BoundingBox().zlen - case.MAGNET_T) < EPS
    ]
    require(len(magnets) == 6, "Expected six mounting magnets")
    nearest = min(gap("antenna to magnet", antenna, disc, 15) for disc in magnets)
    steel = antenna.BoundingBox().zmin - base.BoundingBox().zmin
    if deep:
        require(steel >= 15, "Lost the deep back's steel clearance")
    print(
        f"Modeled antenna to steel {steel:.2f} mm, closest disc {nearest:.2f} mm. Test RF on steel."
    )


def board_components(path, battery):
    model = read(path)
    # align_step placed the component seating plane at z=0. Check the real tips.
    headers = [t for t in model if len(t.Solids()) in (13, 17)]
    require(len(headers) == 2, "Missing/malformed header")
    zero = headers[0].BoundingBox().zmax - z.TIP
    require(abs(zero) < EPS, "Unexpected board datum")
    pieces = list(model.translate((0, 0, -zero)))
    expected = 119 + int(battery)  # 113 fitted + 4 hand + PCB + Wing + optional J6
    require(
        len(pieces) == expected,
        f"Missing or extra parts in {path} ({len(pieces)}/{expected})",
    )
    (wing,) = [s for s in pieces if len(s.Solids()) == 12 and s.BoundingBox().xlen > 60]
    require(abs(wing.BoundingBox().zmax - z.GLASS_TOP) < EPS, "Wing height")
    sockets = [s for s in wing.Solids() if abs(s.BoundingBox().ylen - z.SOCKET_WIDTH) < EPS]
    require(
        len(sockets) == 2
        and all(abs(s.BoundingBox().zmin - z.STANDOFF + z.SOCKET_DEPTH) < EPS for s in sockets),
        "Display socket depth/width",
    )
    check_pairs([(f"Wing {i}", s) for i, s in enumerate(wing.Solids())])
    # Check pin ends against both limits of the socket housing depth.
    # This tests geometric engagement only. Contact wipe depends on the
    # real spring and taper inside the purchased double socket.
    pins = []
    for header in headers:
        pins.extend(
            s for s in header.translate((0, 0, -zero)).Solids() if s.BoundingBox().zmin < -0.5
        )
    require(len(pins) == 28, "Missing header posts")
    for pin in pins:
        tip = pin.BoundingBox().zmax
        socket = min(sockets, key=lambda s, y=pin.Center().y: abs(s.Center().y - y))
        require(
            abs(tip - z.TIP) < EPS and z.STANDOFF - tip > 0.70 and tip - (z.STANDOFF - 3.8) > 3.0,
            "Header depth or tip clearance",
        )
        require(0.20 < pin.distance(socket) < 0.23, "Missing or misaligned socket well")
    # Identify each can by its two separate leads, end seal and barrel.
    cans = [s for s in pieces if len(s.Solids()) == 4 and s.BoundingBox().zmin < -1.7]
    require(len(cans) == 2, "Expected two EDLCs with separate bent leads")
    # The cylindrical gauge includes sleeve and optional stand-off from the PCB.
    for can in cans:
        barrel = max(can.Solids(), key=lambda obj: obj.Volume())
        b = barrel.BoundingBox()
        for lift in (0.0, z.CAN_LIFT):
            gauge = (
                cq.Workplane("YZ", origin=(b.xmin, (b.ymin + b.ymax) / 2, z.CAN_D / 2 + lift))
                .circle(z.CAN_D / 2)
                .extrude(z.CAN_L)
                .val()
            )
            for part in pieces:
                if part is can or part.BoundingBox().zmax <= 0:
                    continue
                # Only test near neighbours. Include the entire display assembly.
                q = part.BoundingBox()
                if (
                    q.xmin > b.xmin + z.CAN_L + 1
                    or q.xmax < b.xmin - 1
                    or q.ymin > b.ymax + 2
                    or q.ymax < b.ymin - 2
                ):
                    continue
                gap("maximum EDLC", gauge, part, 1.2 if part is wing else 0.35)
            gap("maximum EDLC to lid", gauge, printed("case_lid"), 0.5)
    named = [(f"assembly {i}", s) for i, s in enumerate(pieces)]
    check_pairs(named)
    service_access(named, wing)
    print(
        f"{path}: {len(pieces)} groups, {len(model.Solids())} valid solids, double sockets,"
        f" {z.STANDOFF-z.SOCKET_DEPTH-z.CAN_D-z.CAN_LIFT:.2f} mm vertical can margin",
        flush=True,
    )
    return named


def front_checks(board, lid, plate):
    """Measure the exported front, not just the inputs to the generator."""
    pane = case.pane().val()
    require(
        abs(pane.BoundingBox().xlen - z.PANE_SIZE[0]) < EPS
        and abs(pane.BoundingBox().ylen - z.PANE_SIZE[1]) < EPS,
        "Pane size",
    )
    gap("pane to cover", pane, plate, 0.09)
    x0, y0, x1, y1 = case.pane_edges()
    xc, yc = (x0 + x1) / 2, (y0 + y1) / 2
    bottom = case.LID_TOP - z.PANE_BED
    # A retained pane needs a ledge even when shifted to the opposite
    # stop. Test 0.75 mm of continuous bearing at each side midpoint.
    for sx, sy in ((0, 1), (0, -1), (1, 0), (-1, 0)):
        x = xc + sx * (z.PANE_SIZE[0] / 2 - z.PANE_SLACK - 0.38)
        y = yc + sy * (z.PANE_SIZE[1] / 2 - z.PANE_SLACK - 0.38)
        for solid, low, high in (
            (lid, bottom - 1.19, bottom - 0.01),
            (plate, case.LID_TOP + 0.01, case.LID_TOP + 0.06),
        ):
            dx, dy = (0.37, 0.5) if sx else (0.5, 0.37)
            sample = case.at(x - dx, y - dy, low, x + dx, y + dy, high).val()
            require(
                abs(sample.Volume() - overlap(sample, solid)) < EPS,
                "Unsupported window pane",
            )
    for y in case.VENTS:
        web = case.at(
            case.W + 1.95,
            y - 0.10,
            case.LIP + case.LIP_ROOM + 0.01,
            case.W + 2.15,
            y + 0.10,
            case.LIP + case.LIP_ROOM + 1.21,
        ).val()
        require(abs(web.Volume() - overlap(web, lid)) < EPS, "Thin wall below vent")
        gap("vent opening", case.at(68, y - 0.45, 4.7, 74, y + 0.45, 8).val(), lid, 0.2)
    # Straight swept gauges. The face of the card socket is at x=2.
    gap("microSD path", case.at(-18, 15.9, 13.45, 2, 26.9, 14.60).val(), lid, 1.0)
    reach = (case.BORE - case.CAP_D) / 2
    require(
        reach >= 0.3 and (case.FLANGE_D - case.BORE) / 2 >= 0.29,
        "Button guide or retention",
    )
    buttons = case.BUTTONS + case.SERVICE
    clearance = (
        min(math.dist(a, b) for a, b in combinations(buttons, 2)) - 2 * reach - case.FLANGE_D
    )
    require(clearance >= 0.45, "Adjacent flanges can bind at full lateral travel")
    for i, (x, y) in enumerate(buttons):
        name = "case_button" if i < 4 else "case_button_short"
        cap = printed(name).translate((x, -y, 0))
        # The switch actuator itself is designed to move down. Check full
        # travel through the guides and static clearance above the switch.
        for dz in (0, -0.4):
            moved = cap.translate((0, 0, dz))
            gap("cap travel", moved, lid, 0.3)
            gap("cap travel", moved, plate, 0.3)
        # An absent switch must fail even if every other solid is far away.
        switches = []
        for _, part in board:
            b = part.BoundingBox()
            if (
                abs(b.zmax - case.SWITCH_TOP) < EPS
                and abs(b.xlen - 6.5) < EPS
                and abs(b.ylen - 5.1) < EPS
                and abs((b.xmin + b.xmax) / 2 - x) < EPS
                and abs((b.ymin + b.ymax) / 2 + y) < EPS
            ):
                switches.append(part)
        require(len(switches) == 1, f"Missing or shifted SW{i+1}")
        require(
            gap(f"SW{i+1} to stem", cap, switches[0], 0.09) < 0.11,
            "Excess button travel",
        )
        # Remove only the actuator, then check the whole stroke against
        # adjacent components and the stationary switch body.
        swept = cap.translate((0, 0, -0.4))
        for j, part in enumerate(switches[0].Solids()):
            if part.BoundingBox().zmax < case.SWITCH_TOP - EPS:
                gap(f"stem to switch body {j}", swept, part, 0.09)
        check_pairs([("pressed cap", swept)], [(n, s) for n, s in board if s is not switches[0]])
    for rod in case.light_rods():
        gap("light pipe", rod.val(), lid, 0.19)
        gap("light pipe", rod.val(), plate, 0.2)
    print(
        f"Ledge >=1.19 mm, vents >=1.20 mm, button margin at full offset {clearance:.2f} mm",
        flush=True,
    )


def shell_checks(base, lid, board):
    for dz in (1.2, 0.6, 0.1, 0):
        gap("lid installation", lid.translate((0, 0, dz)), base, 0.29)
    # Sweep the overhanging connector bodies past the lip. Use individual
    # solids so a through-hole tab behind the front wall doesn't enlarge
    # the nose of J1 all the way down to the tab's tip.
    overhangs = 0
    for _, part in board:
        if -part.BoundingBox().ymin <= case.H + case.GAP:
            continue
        overhangs += 1
        for solid in part.Solids():
            b = solid.BoundingBox()
            if -b.ymin > case.H + case.GAP:
                sweep = case.at(b.xmin, -b.ymax, b.zmin, b.xmax, -b.ymin, b.zmax + case.LIP)
                gap("port installation", sweep.val(), base, 0.35)
    require(overhangs == 2, "Expected the J1 and J2 noses through the rear lip")
    # Centre on the actual connector axes, independent of aperture size.
    for x, z0, w, h, name in case.PLUG_GAUGES:
        swept = (
            case.at(x - w / 2, 61.7, z0 - h / 2, x + w / 2, 81, z0 + h / 2)
            .edges("|Y")
            .fillet(0.4)
            .val()
        )
        for s in (base, lid):
            gap(name + " plug insertion", swept, s, 0.35)


def power_route(cell, end):
    """Reserve a continuous wire corridor from the block's cable end to J6."""
    b = cell.BoundingBox()
    top = b.zmax
    mid = (b.zmax + b.zmin) / 2
    x0, y0, x1, y1 = case.PLUG
    plug = case.at(x0, y0, -6.50, x1, y1, -1.80)
    route = plug.union(case.at(30, 37, -5.5, 36, 41.2, -3.5))
    route = route.union(case.at(30, 37, top + 0.6, 36, 39, -4.5))
    # Return above the block through the notch. Reserve 4.5 mm beyond
    # the cable end for the fold. A real wire still needs a bend trial.
    route = route.union(case.at(30, 37, top + 0.6, 36, end + 4.5, top + 2.6))
    route = route.union(case.at(30, end + 0.6, mid - 1, 36, end + 4.5, top + 2.6))
    gap("return to pack", route.val(), cell, 0.59)
    route = route.union(case.at(30, end, mid - 1, 36, end + 2, mid + 1)).val()
    require(len(route.Solids()) == 1 and route.distance(cell) < EPS, "Detached pack leads")
    return route


def pack_checks(which, base, board):
    shield = printed("case_battery_shield")
    cell = case.pack(which).val()
    gap(which + " to stops", cell, base, 0.44)
    # Sliding the rectangular gauge into the bed also checks all four
    # shoulders above the gauge, and the hard stops at the cable end.
    x, y, w, h, _ = case.BATTERIES[which]
    sweep = case.at(x, y, case.BED_Z + case.TAPE, x + w, y + h, 2).val()
    gap("pack insertion", sweep, base, 0.44)
    room = gap("pack to shield", cell, shield, 4.5)
    probes = [(f"NTC {i}", s.val()) for i, s in enumerate(case.probe_gauges(which))]
    for name, probe in probes:
        require(
            probe.distance(cell) < EPS and overlap(probe, cell) < EPS,
            "Probe must contact pack face",
        )
        gap(name + " to shield", probe, shield, 1.0)
    check_pairs(probes)
    # A continuous gauge from each bead to the notch. The added shunt at
    # J7.1 fits inside the insulated 3 mm high section at the cable end.
    z = cell.BoundingBox().zmax
    leads = case.at(34.5, 33.5, z + 1.0, 42.8, 35.1, z + 2.8)
    leads = leads.union(case.at(38, 34, z + 1, 43, 38.5, z + 2.8))
    leads = leads.union(case.at(38, 37, z + 1, 43, 38.5, -5.0)).val()
    gap("probe wires to shield", leads, shield, 0.65)
    gap("probe wires to cell", leads, cell, 0.99)
    for name, probe in probes:
        require(probe.distance(leads) < EPS, f"{name} lead detached")
    check_pairs(probes + [("NTC leads", leads)], board + [("base", base)])
    # J6 shroud projects to y=45.45. The seated plug and twin insulated
    # lead bundles route through the open notch, clear of the solder side.
    power = power_route(cell, y + h)
    (socket,) = [s for _, s in board if s.BoundingBox().zmin < -6]
    require(power.distance(socket) < EPS, "J6 plug does not seat")
    loom = case.at(37.75, 37, -4.7, 43.55, 52.3, -3.20)
    loom = loom.union(case.at(38, 37, -6.0, 43, 38.8, -3.90))
    loom = loom.union(case.at(38, 50.9, -4.7, 43.4, 52.3, -case.BOARD_T)).val()
    require(len(loom.Solids()) == 1 and overlap(loom, leads) > 0, "Disconnected J7 loom")
    x7, y7 = case.spot("J7")
    for pin in range(3):
        require(loom.isInside((x7 + 2 * pin, -y7, -case.BOARD_T - 0.01)), "Missed J7 pad")
    gap("J7 cable to pack", loom, cell, 0.50)
    gap("J6 to J7", power, loom, 0.5)
    gap("J6 to probe leads", power, leads, 0.5)
    harness = [("J6 leads", power), ("J7 leads", loom)]
    for name, cable in harness:
        gap(name + " to shield", cable, shield, 0.35)
    check_pairs(harness, board + probes + [("base", base), ("block", cell)])
    for name, s in board:
        if s.BoundingBox().zmin < -1.7:
            gap("shield to solder side", shield, s, 0.4)
            gap("cell to solder side", cell, s, 2.5)
    print(
        f"{which}: gauge clears insertion, {room:.2f} mm to shield, "
        f"{room-case.PROBE_SIZE[2]:.2f} above insulated probes",
        flush=True,
    )


def check_assembly(step, battery=False):
    z.validate_stack()
    board = board_components(step, battery)
    lid = printed("case_lid")
    plate = printed("case_faceplate")
    front_checks(board, lid, plate)
    common = [("lid", lid), ("faceplate", plate)]
    check_pairs(common)
    check_pairs(common, board)
    variants = (
        (("wide battery", "_battery"), ("long battery", "_battery_long"))
        if battery
        else ((None, ""),)
    )
    for which, suffix in variants:
        base = printed("case_base" + suffix)
        shell_checks(base, lid, board)
        if battery:
            pack_checks(which, base, board)
        extras = printed("case_extras" + (suffix or "_fitted"))
        named = [("extra " + str(i), s) for i, s in enumerate(extras.Solids())]
        require(len(named) == (33 if battery else 29), "Missing assembly parts")
        antenna_spacing(board, base, named, battery)
        # Six screws each side, inserted from opposite ends. Gauge the
        # screw tips in the actual reimported STEP rather than only the formula.
        screws = [
            s
            for _, s in named
            if abs(s.BoundingBox().xlen - case.FLAT_HEAD) < EPS
            or abs(s.BoundingBox().xlen - case.SCREW_HEAD[0]) < EPS
            and s.BoundingBox().zmin < 0
        ]
        require(len(screws) == 12, "Screw sets incomplete")
        top = [s.BoundingBox().zmin for s in screws if s.BoundingBox().zmin > 0]
        back = [s.BoundingBox().zmax for s in screws if s.BoundingBox().zmin < 0]
        require(
            len(top) == len(back) == 6
            and min(top) - max(back) > 4
            and min(back) > 4
            and max(top) < z.STANDOFF - 4,
            "Screw engagement",
        )
        check_pairs(named)
        check_pairs([("base", base)], board + common + named)
        check_pairs(named, board + common)
        # Confirm protruding metal and J6 also clear while seating the board.
        for dz in (2.0, 0.5):
            lower = [(n, s.translate((0, 0, dz))) for n, s in board if s.BoundingBox().zmin < -1.7]
            check_pairs([("base", base)], lower)
        print(
            f"case_base{suffix}: screws have {min(top)-max(back):.2f} mm between tips. "
            "Assembly and plug gauges pass.",
            flush=True,
        )
