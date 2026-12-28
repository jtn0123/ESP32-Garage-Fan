"""Reconstruct connectivity from the plotted order files, including slots.

The generated Gerbers have positive polarity, no arcs in filled regions and
no X2 attributes. Refuse unsupported primitives instead of skipping geometry.
Each logical pin is checked on every layer where its pad is present.
"""

import collections
import csv
import json
import math
from pathlib import Path
import warnings
import zipfile

import gen_fab
from gerbonara.excellon import ExcellonFile
from gerbonara.graphic_objects import Flash
from gerbonara.rs274x import GerberFile
from gerbonara.utils import MM
import kit_manifest
import layout as L
import networkx as nx
from sexpr import find, first, parse
import shapely as sh
from shapely.geometry import LineString, Point, Polygon, box

FAB = Path("fab")
PLOTS = FAB / "gerbers"
BUILD = Path("build")
LAYERS = (".gtl", ".g1", ".g2", ".gbl")


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def shape(p):
    require(p.polarity_dark, "Unexpected clear polarity")
    kind = type(p).__name__
    if kind == "Circle":
        return Point(p.x, p.y).buffer(p.r, quad_segs=32)
    if kind == "Line":
        return LineString([(p.x1, p.y1), (p.x2, p.y2)]).buffer(p.width / 2, quad_segs=32)
    if kind == "Rectangle":
        require(abs(math.sin(2 * p.rotation)) < 1e-6, "Oblique rectangle")
        w, h = p.w, p.h
        if abs(math.sin(p.rotation)) > 0.9:
            w, h = h, w
        return box(p.x - w / 2, p.y - h / 2, p.x + w / 2, p.y + h / 2)
    if kind == "ArcPoly":
        require(not any(p.arc_centers), "Unexpected arcs in polygon")
        poly = Polygon(p.outline)
        return poly if poly.is_valid else poly.buffer(0)
    raise ValueError(f"Unknown plotted primitive {p}")


def extract(suffix):
    (path,) = PLOTS.glob("*" + suffix)
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message=".*G90.*")
        g = (ExcellonFile if suffix.endswith("drl") else GerberFile).open(path)
    return [shape(p) for obj in g.objects for p in obj.to_primitives(MM)]


def layer(suffix):
    return sh.union_all(extract(suffix), grid_size=1e-6)


def netlist():
    nets = find(first(parse((BUILD / "fan_controller.net").read_text()), "nets"), "net")
    return {
        (first(n, "ref")[1], first(n, "pin")[1]): first(net, "name")[1]
        for net in nets
        for n in find(net, "node")
    }


def check_bom(fitted):
    by_code = collections.defaultdict(list)
    for part in fitted:
        by_code[part["lcsc"]].append(part)
    with (FAB / "bom_jlcpcb.csv").open(newline="") as f:
        reader = csv.DictReader(f)
        require(
            reader.fieldnames == ["Comment", "Designator", "Footprint", "LCSC Part #"],
            "Wrong BOM columns",
        )
        for row in reader:
            code = row["LCSC Part #"]
            parts = by_code.pop(code, None)
            require(parts and None not in row, f"Unexpected or duplicate BOM row {code}")
            refs = row["Designator"].split(",")
            require(
                len(refs) == len(parts) and set(refs) == {p["ref"] for p in parts},
                f"Wrong BOM references for {code}",
            )
            require(
                {row["Footprint"]} == {p["fp"].split(":")[1] for p in parts},
                f"Wrong BOM footprint for {code}",
            )
            labels = dict.fromkeys(p["value"] for p in parts)
            require(row["Comment"] == " / ".join(labels), f"Wrong BOM value for {code}")
    require(not by_code, f"Missing BOM codes {sorted(by_code)}")


def placement_mm(value):
    require(value and value.endswith("mm"), "CPL mismatch: expected millimetres")
    return float(value.removesuffix("mm"))


def check_header(name, data):
    function, polarity = kit_manifest.PLOTS[name.removeprefix("fan_controller-")]
    drill = name.endswith(".drl")
    prefix, end = ("; #@! TF.", "") if drill else ("G04 #@! TF.", "*")
    lines = [line.decode("ascii") for line in data.splitlines() if b"TF." in line]
    for key, value in (("FileFunction", function), ("FilePolarity", polarity)):
        found = [line for line in lines if f"TF.{key}," in line]
        expected = [] if value is None else [f"{prefix}{key},{value}{end}"]
        require(found == expected, f"Wrong {key} in {name}")
    if not drill:
        header = [line for line in lines if "TF.ProjectId," in line]
        require(
            len(header) == 1
            and header[0].startswith("G04 #@! TF.ProjectId,fan_controller,")
            and header[0].endswith(f",{L.REV}*"),
            f"Wrong board revision in {name}",
        )


def check_order():
    names = {"fan_controller-" + name for name in kit_manifest.PLOTS}
    require({p.name for p in PLOTS.iterdir()} == names, "Unexpected order files")
    with zipfile.ZipFile(FAB / "fan_controller_gerbers.zip") as archive:
        require(sorted(archive.namelist()) == sorted(names), "Wrong order ZIP contents")
        for name in names:
            data = archive.read(name)
            require(data == (PLOTS / name).read_bytes(), f"Stale ZIP member {name}")
            check_header(name, data)
    fitted, hand = gen_fab.fitted()
    parts = {p["ref"]: p["lcsc"] for p in fitted}
    require(
        {p["ref"] for p in hand} == {"C20", "C21", "J4", "J5", "J6", "J7"},
        "Hand assembly list changed",
    )
    check_bom(fitted)
    with (FAB / "cpl_jlcpcb.csv").open(newline="") as f:
        reader = csv.DictReader(f)
        require(
            reader.fieldnames == ["Designator", "Mid X", "Mid Y", "Layer", "Rotation"],
            "Wrong CPL columns",
        )
        pos = list(reader)
    require(len(fitted) == len(pos) == len(parts), "BOM or placement count mismatch")
    require(
        {p["Designator"] for p in pos} == set(parts)
        and all(None not in p and p["Layer"] == "Top" for p in pos),
        "CPL mismatch",
    )
    # Compare the independently placed board positions to the final CPL,
    # including centering offsets and the factory library zero angle.
    for row in pos:
        ref = row["Designator"]
        x, y, angle = L.PLACE[ref]
        turn, dx, dy = gen_fab.JLC_FIX.get(parts[ref], (0, 0, 0))
        z = complex(dx, dy) * complex(math.cos(math.radians(angle)), math.sin(math.radians(angle)))
        want = complex(L.OX + x, -L.OY - y) + z
        got = complex(placement_mm(row["Mid X"]), placement_mm(row["Mid Y"]))
        require(
            abs(got - want) < 0.0008 and float(row["Rotation"]) == (angle + turn) % 360,
            f"Wrong assembly position or angle for {ref}",
        )
    print(
        f"{len(pos)} placements, {len(set(parts.values()))} BOM codes, {len(hand)} hand locations"
    )


def check_usb_ground(reference, front_ground):
    # Keep the entire straight section used in the impedance sweep intact.
    # A via beside the pair can cut into the modeled grounds even if the
    # plane still covers the individual traces and KiCad reports no error.
    x, y = L.OX + L.LEFT + 56.925, -L.OY - L.TOP
    require(reference.covers(box(x - 1, y - 42.5, x + 1, y - 34.5)), "USB model ground gap")
    for left, right in ((-1, -0.576), (0.576, 1)):
        require(
            front_ground.covers(box(x + left, y - 42.5, x + right, y - 34.5)),
            "USB model side pour gap",
        )


def usb_lengths(pads, tracks, reference, leg, resistor, contact):
    """Measure one data line from U1 through its resistor to each J2 contact."""
    nets = ("/USB_" + leg, "/MCU_" + leg)
    nodes = {
        ref + "." + pin: (round(x - L.OX - L.LEFT, 5), round(-y - L.OY - L.TOP, 5))
        for ref, pin, net, x, y, *_ in pads
        if net in nets
    }
    ends = {side: f"J2.{side}{contact}" for side in ("A", "B")}
    require(
        {k for k in nodes if k.startswith("J2.")} == set(ends.values()),
        f"Wrong J2 contacts on {leg}",
    )
    lines = []
    for net, a, b, w, side in tracks:
        if net not in nets:
            continue
        require(side == "F.Cu" and abs(w - 0.2) < 1e-6, "Service USB trace changed layer or width")
        lines.append(LineString([a, b]))
        plane = LineString([(L.OX + L.LEFT + x, -L.OY - L.TOP - y) for x, y in (a, b)]).buffer(
            w / 2
        )
        require(reference.covers(plane), f"In1 return gap on {net} at {a} -> {b}")
    # Include the centre span of the series part in both orientations.
    lines.append(LineString([nodes[resistor + ".1"], nodes[resistor + ".2"]]))
    graph = nx.Graph()
    for line in sh.get_parts(sh.union_all(lines, grid_size=1e-5)):
        for a, b in zip(line.coords, list(line.coords)[1:]):
            graph.add_edge(a, b, weight=math.dist(a, b))
    (start,) = [xy for k, xy in nodes.items() if k.startswith("U1.")]
    distances = nx.single_source_dijkstra_path_length(graph, start)
    for key, point in nodes.items():
        require(point in distances, f"Unreachable USB pad {key}")
    return {side: distances[nodes[key]] for side, key in ends.items()}


def usb(pads, reference, front_ground):
    check_usb_ground(reference, front_ground)
    tracks = json.loads((BUILD / "tracks.json").read_text())
    dm = usb_lengths(pads, tracks, reference, "DM", "R36", "7")
    dp = usb_lengths(pads, tracks, reference, "DP", "R37", "6")
    for end in ("A", "B"):
        require(abs(dp[end] - dm[end]) < 0.20, f"USB {end} skew {dm[end]}, {dp[end]}")
        print(f"J2 {end}: D- {dm[end]:.3f} mm, D+ {dp[end]:.3f} mm, continuous In1 return")


def check_drills(pth, npth):
    """A deleted via can leave a connected net. Compare every individual drill."""
    # Excellon gives three decimals. KiCad and Python can break exact
    # half-micron ties in opposite directions, so compare before rounding.
    left = json.loads((BUILD / "drills.json").read_text())
    for plated, holes in ((True, pth), (False, npth)):
        for hole in holes:
            x, y, u, v = hole.bounds
            cx, cy = (x + u) / 2, (y + v) / 2
            hits = [
                row
                for row in left
                if row[0] == plated
                and max(abs(row[1] - cx), abs(row[2] - cy)) <= 0.000501
                and max(abs(row[3] - u + x), abs(row[4] - v + y)) < 1e-5
            ]
            require(len(hits) == 1, f"Wrong or extra drill at {cx:.4f}, {cy:.4f}")
            left.remove(hits[0])
    require(not left, f"Missing drills: {left}")


def check_outline(expected):
    from gerbonara.graphic_objects import Arc, Line

    (profile,) = PLOTS.glob("*.gm1")
    segments = []
    for obj in GerberFile.open(profile).objects:
        require(isinstance(obj, (Arc, Line)) and obj.unit == MM, "Unexpected profile object")
        for ln in (obj.approximate(0.0001) if isinstance(obj, Arc) else [obj]):
            segments.append(LineString([(ln.x1, ln.y1), (ln.x2, ln.y2)]))
    curve = sh.line_merge(sh.MultiLineString(segments))
    require(
        sh.is_ring(curve) and curve.hausdorff_distance(expected.boundary) < 0.0003,
        "Order profile must match the closed, corner-rounded case outline",
    )


def match_apertures(suffix, pads, plotted):
    """J2 has four pairs of coincident pins. Consume each flash exactly once."""
    require(len(plotted) == len(pads), f"Wrong aperture count on {suffix}")
    index = sh.STRtree(plotted)
    used = set()
    for ref, pin, outline in pads:
        pad = Polygon(outline)
        for i in index.query(pad.centroid):
            # Both polygonizers approximate curves. Allow 1 µm along
            # the contour and 0.1% area, including any internal voids.
            if (
                i not in used
                and pad.hausdorff_distance(plotted[i]) < 0.001
                and pad.symmetric_difference(plotted[i]).area < pad.area * 0.001
            ):
                used.add(i)
                break
        else:
            raise ValueError(f"Wrong aperture on {suffix} at {ref}.{pin}")


def check_apertures():
    artwork = json.loads((BUILD / "apertures.json").read_text())
    require(set(artwork) == {".gts", ".gbs", ".gtp", ".gbp"}, "Missing artwork layer")
    layers = {}
    for suffix, pads in artwork.items():
        (path,) = PLOTS.glob("*" + suffix)
        flashes = GerberFile.open(path).objects
        plotted = []
        for obj in flashes:
            require(isinstance(obj, Flash), f"Unexpected drawing on {suffix}")
            plotted.append(sh.union_all([shape(p) for p in obj.to_primitives(MM)]))
        match_apertures(suffix, pads, plotted)
        layers[suffix] = sh.union_all(plotted, grid_size=1e-6)
    print("Verified front/back mask and paste:", {s: len(p) for s, p in artwork.items()})
    return layers[".gts"], layers[".gtp"]


def check_pickups(pads, front, plated):
    """Virtually cut each 0.2 mm tap in the front artwork beside its 0402.

    The sense land must then be alone, without any load pad or plated hole.
    Ordinary net continuity would still pass if D1 or J1 used the pickup.
    """
    locations = {(r, p): Point(x, y) for r, p, _, x, y, _, _, layers, *_ in pads if 0 in layers}
    for pin, tap in (("1", "R53"), ("2", "R54")):
        a, b = locations["R38", pin], locations[tap, "1"]
        require(a.y == b.y and b.x > a.x, f"Recheck R38 pickup geometry at {tap}")
        # Cut 60 um before the edge of the 0.64 mm wide sense land.
        x = b.x - 0.38
        slot = box(x - 0.02, b.y - 0.35, x + 0.02, b.y + 0.35)
        island = next(c for c in front if c.covers(b))
        require(
            island.covers(a) and abs(island.intersection(slot).area - 0.04 * 0.2) < 1e-5,
            f"Missing direct sense connection to {tap}",
        )
        stub = next(c for c in sh.get_parts(island.difference(slot)) if c.covers(b))
        require(
            stub.area < 0.4
            and not any(stub.intersects(hole) for hole in plated)
            and {k for k, pt in locations.items() if stub.covers(pt)} == {(tap, "1")},
            f"Load connected through {tap} pickup",
        )
    print("Verified separate R38 sense pickups on the front copper.")


def plated_connections(islands, index, holes, suffix):
    """Check the entire drilled contour, including slot ends and internal cutouts."""
    boundaries = {}
    for k, hole in enumerate(holes):
        hits = index.query(hole, predicate="intersects")
        require(len(hits) == 1, f"Plated hole {k} disconnected or split on {suffix}")
        j = int(hits[0])
        require(islands[j].covers(hole), f"Plated hole {k} lacks annulus on {suffix}")
        if j not in boundaries:
            boundaries[j] = islands[j].boundary
        width = boundaries[j].distance(hole)
        # Apply the project's 0.10 mm via rule to every plated opening on Rev D.
        require(width >= 0.10, f"Thin annulus on {suffix} at hole {k}: {width:.4f} mm")
        yield k, j, width


def check_copper():
    pads = json.loads((BUILD / "pads.json").read_text())
    expected = netlist()
    pth, npth = extract("-PTH.drl"), extract("-NPTH.drl")
    check_drills(pth, npth)
    mask, paste = check_apertures()
    require(paste.difference(mask).area < 1e-5, "Paste outside mask")
    require(all(not h.intersects(paste) for h in pth), "Open drill in paste area")
    graph = nx.Graph()
    claims = collections.defaultdict(set)
    zones = []
    left, right, top, bottom = L.OX + L.LEFT, L.OX + L.RIGHT, -L.OY - L.TOP, -L.OY - L.BOTTOM
    edge = box(left + L.CORNER, bottom + L.CORNER, right - L.CORNER, top - L.CORNER).buffer(
        L.CORNER, quad_segs=128
    )
    check_outline(edge)
    edge_min = ring_min = math.inf
    x0, y0, x1, y1 = L.ANTENNA_KEEPOUT
    antenna = box(L.OX + x0, -L.OY - y1, L.OX + x1, -L.OY - y0)
    for i, suffix in enumerate(LAYERS):
        copper = layer(suffix)
        require(edge.buffer(-0.2999, quad_segs=128).covers(copper), f"Copper at edge {suffix}")
        edge_min = min(edge_min, edge.boundary.distance(copper))
        require(copper.intersection(antenna).area < 1e-7, f"Antenna copper {suffix}")
        require(
            copper.distance(sh.union_all(npth)) >= 0.2499, f"Non-plated drill clearance {suffix}"
        )
        if i == 0:
            require(paste.difference(copper).area < 1e-5, "Paste outside copper")
        islands = list(sh.get_parts(copper))
        zones.append(islands)
        index = sh.STRtree(islands)
        for k, j, width in plated_connections(islands, index, pth, suffix):
            ring_min = min(ring_min, width)
            graph.add_edge((i, j), ("barrel", k))
        for ref, pin, net, x, y, w, h, layers, stencil, expose in pads:
            if not pin or i not in layers:
                continue
            point = Point(x, y)
            require(expected.get((ref, pin)) == net, f"Pad net mismatch {ref}.{pin}")
            probe = point.buffer(0.32 * min(w, h))
            if i == 0:
                require(not stencil or paste.intersects(probe), f"Missing paste {ref}.{pin}")
                require(not expose or mask.intersects(probe), f"Closed mask {ref}.{pin}")
            (j,) = index.query(point, predicate="intersects")
            graph.add_node((i, int(j)))
            claims[i, int(j)].add((ref, pin))
    seen = {}
    for connected in nx.connected_components(graph):
        contacts = set().union(*(claims[s] for s in connected))
        if not contacts:
            continue
        names = {expected[k] for k in contacts}
        require(len(names) == 1, f"Copper short between {names}")
        name = names.pop()
        require(name not in seen, f"Open circuit on {name} at {contacts}")
        seen[name] = connected
    require(set(expected) == set().union(*claims.values()), "Missing schematic terminals")
    require(set(expected.values()) == set(seen), "Missing nets")
    print(f"Minimum plated-hole annulus {ring_min:.3f} mm")
    print(f"Verified order outline and drill sizes. Closest copper to edge {edge_min:.3f} mm.")
    print(
        f"{len(seen)} nets, {len(expected)} logical pins, {len(pth)} plated and "
        f"{len(npth)} non-plated holes. No opens, shorts or paste over drills."
    )
    for name, poly, minimum in (("paste", paste, 0.15), ("mask", mask, 0.15)):
        openings = list(sh.get_parts(poly))
        d = min(a.distance(b) for k, a in enumerate(openings) for b in openings[:k])
        require(d >= minimum - 1e-5, f"{name} separation {d}")
        print(f"Minimum {name} spacing {d:.3f} mm")
    check_pickups(pads, zones[0], pth)
    usb(
        pads,
        sh.union_all([zones[i][j] for i, j in seen["/GND"] if i == 1]),
        sh.union_all([zones[i][j] for i, j in seen["/GND"] if i == 0]),
    )


if __name__ == "__main__":
    check_order()
    check_copper()
