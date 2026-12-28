"""Generate and re-read the two Rev D unpowered, 1:1 inspection sheets."""

import json
import math
from pathlib import Path

import design
import gen_case as case
import gen_sensor_holder as sensor
import layout
from pypdf import PdfReader
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas
import stack
from verify_fit import require

OUTPUT = "fab/fit_check.pdf"


def at(ref):
    return sorted(
        (round(x - layout.OX - layout.LEFT, 5), round(-y - layout.OY - layout.TOP, 5), n)
        for r, n, _, x, y, *_ in pads
        if r == ref
    )


def center(ref):
    pts = at(ref)
    return (sum(x for x, _, _ in pts) / len(pts), sum(y for _, y, _ in pts) / len(pts))


W, H = letter
navy = "#183044"
sub = "#456072"
faint = "#BCD0D5"
teal = "#006C68"
mint = "#DDF2ED"
red = "#B34723"
sand = "#FFE6D4"
ice = "#EEF4F7"
white = "#FFFFFF"


def yq(y):
    return H - y * mm


def setting(stroke, fill=None, sw=0.2, dashed=None):
    c.setLineWidth(sw * mm)
    if stroke:
        c.setStrokeColor(colors.HexColor(stroke))
    if fill:
        c.setFillColor(colors.HexColor(fill))
    c.setDash([a * mm for a in dashed] if dashed else [])


def txt(x, y, s, size=9, color=navy, bold=False, align="l", width=0):
    fn = "Helvetica-Bold" if bold else "Helvetica"
    tw = stringWidth(s, fn, size) / mm
    if width:
        require(tw <= width, f"Line too wide {s} ({tw:.1f})")
    c.setFont(fn, size)
    c.setFillColor(colors.HexColor(color))
    getattr(c, dict(l="drawString", m="drawCentredString", r="drawRightString")[align])(
        x * mm, yq(y), s
    )


def ln(x, y, u, v, col=navy, w=0.22, d=None):
    setting(col, None, w, d)
    c.line(x * mm, yq(y), u * mm, yq(v))


def box(x, y, w, h, stroke=navy, fill=None, r=0, sw=0.22, d=None):
    setting(stroke, fill, sw, d)
    c.roundRect(x * mm, yq(y + h), w * mm, h * mm, r * mm, stroke=bool(stroke), fill=bool(fill))


def circle(x, y, r=1, stroke=navy, fill=None, sw=0.2):
    setting(stroke, fill, sw)
    c.circle(x * mm, yq(y), r * mm, stroke=bool(stroke), fill=bool(fill))


def cross(x, y, r=1.75, col=sub):
    ln(x - r, y, x + r, y, col, 0.105)
    ln(x, y - r, x, y + r, col, 0.105)


def mark(x, y, r=1.35):
    circle(x, y, r, navy, white, 0.19)
    cross(x, y, r + 0.48)


def hdim(x, x2, y, label):
    ln(x, y, x2, y, sub, 0.15)
    for z in (x, x2):
        ln(z, y - 1.2, z, y + 1.2, sub, 0.16)
    w = stringWidth(label, "Helvetica", 7.3) / mm + 3
    box((x + x2 - w) / 2, y - 1.8, w, 3.5, None, white)
    txt((x + x2) / 2, y + 0.86, label, 7.3, sub, False, "m")


def heading(num, x, y, title):
    txt(x, y, num, 10, teal, True)
    txt(x + 9, y, title, 14, navy, True)


def paragraph(x, y, lines):
    for i, line in enumerate(lines):
        txt(x, y + i * 4.55, line, 9.3, navy, width=94.5)


def field(x, y, w, name):
    txt(x, y, name, 8.2, sub)
    off = stringWidth(name, "Helvetica", 8.2) / mm + 1.2
    ln(x + off, y + 0.3, x + w - 5.6, y + 0.3, sub, 0.14)
    txt(x + w, y, "mm", 7.7, sub, False, "r")


def header(title, subtitle):
    txt(16, 15.2, f"GARAGE FAN    /    REV {design.REV}    /    BENCH PROTOTYPE", 8.3, teal, True)
    txt(16, 26.5, title, 23, navy, True)
    txt(16, 34.1, subtitle, 9.4, navy)
    txt(
        16,
        39.4,
        "Print at Actual Size (100%). Check both rulers before using the overlays.",
        9.4,
        navy,
    )
    ox, oy = 145, 15.8
    ln(ox, oy, ox + 50, oy, navy, 0.25)
    ln(ox, oy, ox, oy + 20, navy, 0.25)
    for i in range(51):
        tick = 3 if i % 10 == 0 else (2 if i % 5 == 0 else 1)
        ln(ox + i, oy, ox + i, oy + tick, navy, 0.15)
        if i <= 20:
            ln(ox, oy + i, ox + tick, oy + i, navy, 0.15)
    txt(171, 25.8, "50 mm across", 9.2, navy, True, "m")
    txt(171, 31, "20 mm down", 9.2, navy, True, "m")
    txt(195, 39, "1:1   /   US LETTER", 7.5, teal, True, "r")
    ln(16, 45.4, 199.9, 45.4, faint)


def footer(page):
    ln(16, 262.4, 199.9, 262.4, faint)
    txt(
        16,
        268.5,
        "DIMENSIONS IN mm    /    Use calipers to confirm tolerances and actual plug fit.",
        7.9,
        sub,
        True,
    )
    txt(199.9, 268.5, f"REV {design.REV}    /    {page} OF 2", 7.9, sub, True, "r")
    c.showPage()


def overlay():
    # Positions are read from the production board, including the positive can pads.
    a, b = 18, 58
    hdim(a + posts[0][0], a + posts[1][0], 52.65, "55.88 mm between holes")
    box(a, b, case.W, case.H, navy, white, layout.CORNER, 0.32)
    for x, y in posts:
        mark(a + x, b + y)
    for ref, sign in (("J4", -1), ("J5", 1)):
        pts = at(ref)
        yy = pts[0][1] + sign * stack.PITCH / 2
        box(
            a + pts[0][0] - stack.PITCH / 2,
            b + yy - stack.SOCKET_WIDTH / 2,
            len(pts) * stack.PITCH,
            stack.SOCKET_WIDTH,
            teal,
            mint,
            0.28,
            0.2,
        )
        for x, y, _ in pts:
            circle(a + x, b + y, 0.5, teal, teal, 0.12)
            circle(a + x, b + y + sign * stack.PITCH, 0.47, teal, white, 0.14)
        txt(a + 49.8, b + yy + 0.78, ref, 7.1, teal, True)
    for ref in ("C20", "C21"):
        x, y = center(ref)
        for xx, yy, pin in at(ref):
            if pin == "1":
                box(a + xx - 0.7, b + yy - 0.7, 1.4, 1.4, navy, white, 0, 0.15)
            else:
                circle(a + xx, b + yy, 0.73, navy, white, 0.15)
            cross(a + xx, b + yy, 0.4)
        box(
            a + x + 2,
            b + y - stack.CAN_D / 2,
            stack.CAN_L,
            stack.CAN_D,
            red,
            None,
            0.3,
            0.25,
            [1, 0.6],
        )
        txt(a + x + 2 + stack.CAN_L / 2, b + y + 0.5, ref, 7.3, red, True, "m")
    txt(a + 43.5, b + 19.9, "TOP VIEW", 8, sub, True, "m")
    txt(a + 43.5, b + 24.1, "69 × 61.5", 7.8, sub, False, "m")
    for i, name in enumerate(("A", "-", "+", "O", "R", "B"), 1):
        x, y = center(f"SW{i}")
        circle(a + x, b + y, 2.65, sub, ice, 0.18)
        txt(a + x, b + y + 0.8, name, 6.7, sub, True, "m")
    for x, y in case.LIGHTS:
        circle(a + x, b + y, 1.5, sub, ice, 0.18)
    for x, _, w, _, name in plugs:
        ln(a + x - w / 2, b + case.H, a + x + w / 2, b + case.H, teal, 0.85)
        txt(a + x, b + 59.45, name, 6.6, teal, True, "m")
    txt(a + 34.5, 124.6, "CABLE EDGE", 7.4, teal, True, "m")


def assembly():
    header(
        "Display and case fit",
        "Use loose, unpowered parts. Leave the fan, USB cable and battery disconnected.",
    )
    overlay()
    heading("01", 103, 55.6, "Mount the display")
    paragraph(
        103,
        63,
        [
            "Align all four #4814 ears, screen up and card slot left.",
            "Use 15 mm standoffs. Seat the two inner rows only.",
        ],
    )
    circle(104.7, 74, 0.72, teal, teal, 0.16)
    txt(108, 75.1, "Controller header", 8.9, teal, True)
    circle(104.7, 79.6, 0.72, teal, white, 0.19)
    txt(108, 80.7, "Unused outer socket row", 8.9, teal, True)
    box(103.7, 84.3, 2, 1.5, red, None, 0, 0.2)
    txt(108, 86, "9 × 22 can limit, square pad positive", 8.9, red, True)
    paragraph(
        103,
        94,
        [
            "Check all 28 contacts and insertion depth. Reject PCB",
            "bow or pin bottoming. Check the card slides out.",
            "Leave room over both cans, including their sleeves.",
        ],
    )
    field(103, 113, 44, "Socket depth")
    field(151, 113, 47.5, "Pin height")
    field(103, 121.5, 44, "Board gap")
    field(151, 121.5, 47.5, "Glass + tape")
    ln(16, 131, 199.9, 131, faint)
    w, h = stack.PANE_SIZE
    box(24, 144, w, h, teal, mint, 0, 0.22)
    txt(51, 156.5, "CLEAR PANE", 8.8, teal, True, "m")
    txt(51, 162, "54 × 29.2 × 0.5", 9.4, navy, True, "m")
    for (_, _, w, h, name), x, y in zip(plugs, (20, 45.4, 66), (187, 189.25, 187.95)):
        box(x, y, w, h, navy, ice, 0.4, 0.21)
        txt(x + w / 2, y + h / 2 + 0.79, name, 7.4, sub, True, "m")
    txt(52, 183, "PLUG SHOULDER GAUGES", 7.3, sub, True, "m")
    heading("02", 103, 142.8, "Try the cover and plugs")
    paragraph(
        103,
        150.5,
        [
            "Glass plus adhesive may rise up to 2.1 above the",
            "display PCB. The pane must lie flat on every ledge.",
            "Use six 12 mm flat-head screws at the front.",
            "At the back use 10 mm pan heads, or 12 mm with",
            "a deep base. Never pull a tight stack together.",
        ],
    )
    paragraph(
        103,
        179,
        [
            "Check the plug body, latch and strain relief. Tie the",
            "two leads. Press RESET and BOOT together, then",
            "check that all six buttons spring back freely.",
        ],
    )
    txt(103, 199, "Tag J1 and the fan plug. Never connect J1 to a PC.", 9.2, red, True)
    ln(16, 207, 199.9, 207, faint)
    a, b = 18, 216
    for j, (x0, y0) in enumerate(sensor.BOARDS):
        sx = a + j * (sensor.BOARD_W + sensor.BETWEEN)
        box(sx, b, sensor.BOARD_W, sensor.BOARD_L, navy, None, 1.35, 0.22)
        for x, y in sensor.holes(x0, y0):
            xx, yy = sx + x - x0, b + sensor.BOARD_L - (y - y0)
            if (x, y) in sensor.fasteners(x0, y0):
                circle(xx, yy, sensor.HEAD_D / 2, teal, mint)
            mark(xx, yy, 1.25)
        txt(sx + sensor.BOARD_W / 2, b + 13.6, ("SHT41", "SGP41")[j], 7, navy, True, "m")
        # The long axis of each breakout runs vertically. LED next to the lower-left hole.
        box(sx + 4.81, b + sensor.BOARD_L - 3.2, 0.8, 0.8, red, red, 0, 0.1)
    txt(38.3, 247, "TIES BELOW", 7.4, sub, True, "m")
    circle(70, 222, 2, teal, mint)
    txt(74, 222.9, "4 mm head", 7.8, teal, True)
    box(69, 229, 2, 2, red, red, 0, 0.1)
    txt(74, 231, "LED side", 7.8, red, True)
    heading("03", 103, 218, "Attach both sensors")
    paragraph(
        103,
        225.5,
        [
            "Face the components out. Orient each power LED",
            "at bottom left, beside the cable ties. Tap the two",
            "pilots per board for M2 × 8 nylon screws. Use the",
            "top-left and bottom-right holes. No screw at D1.",
        ],
    )
    field(103, 252.6, 46, "Head diameter")
    field(154, 252.6, 44.5, "Land gap")
    footer(1)


def bed(a, b, which):
    # A flat projection into an open base, registered to the inside walls.
    g = case.GAP
    x, y, w, h, t = case.BATTERIES[which]
    box(a - g, b - g, case.W + 2 * g, case.H + 2 * g, navy, None, layout.CORNER + g, 0.31)
    p = c.beginPath()
    p.roundRect(
        (a - g) * mm,
        yq(b + case.H + g),
        (case.W + 2 * g) * mm,
        (case.H + 2 * g) * mm,
        (layout.CORNER + g) * mm,
    )
    c.saveState()
    c.clipPath(p, stroke=0, fill=0)
    for xx, yy in posts[:4]:
        circle(a + xx, b + yy, case.SHOULDER / 2, sub, ice, 0.16)
        mark(a + xx, b + yy, 1.6)
    for xx, yy in posts[4:]:
        circle(a + xx, b + yy, case.BOSS / 2, sub, ice, 0.16)
        mark(a + xx, b + yy, 1.6)
    for stop in case.guides_for_pack(which):
        bb = stop.val().BoundingBox()
        box(a + bb.xmin, b - bb.ymax, bb.xlen, bb.ylen, sub, sub, 0.42, 0.1)
    c.restoreState()
    box(a + x, b + y, w, h, teal, mint, 0, 0.22)
    xx = a + x + w / 2
    txt(xx, b + 16, "INERT GAUGE", 8.9, teal, True, "m")
    txt(xx, b + 21, f"{w:g} × {h:g} × {t:g}", 9.3, navy, True, "m")
    txt(xx, b + 26, "plus 0.5 tape", 7.8, sub, False, "m")
    w, h, _ = case.PROBE_SIZE
    for xx in case.PROBE_X:
        box(a + xx - w / 2, b + case.PROBE_Y - h / 2, w, h, teal, teal, 0.4)
    x0, y0, x1 = case.SHIELD_NOTCH
    box(a + x0, b + y0, x1 - x0, 17.8, red, None, 0.45, 0.19, [1, 0.5])
    txt(a + (x1 + x0) / 2, b + 45, "LOOM", 7.4, red, True, "m")
    for ref in ("J6", "J7"):
        for xx, yy, n in at(ref):
            circle(a + xx, b + yy, 0.53, red, red if n == "1" else white, 0.15)
    txt(a + 34.5, b + 66.4, "CABLE EDGE", 7.4, teal, True, "m")


def service():
    header(
        "Deep bases and service",
        "Use inert blocks for all fit trials. The outlines do not qualify a battery for use.",
    )
    for i, which in enumerate(case.BATTERIES):
        yy = 60 + 82 * i
        x, y, _, _, _ = case.BATTERIES[which]
        bed(18.5, yy, which)
        heading(f"0{i+1}", 103, yy, ("Wide base", "Long base")[i])
        paragraph(
            103,
            yy + 7.5,
            [
                "From the inside walls to the block's upper left",
                f"measure {x+case.GAP:.2f} from the left and {y+case.GAP:.2f} from the top.",
                "Dark bars mark the stops. Use the matching base.",
            ],
        )
        txt(
            103,
            yy + 26,
            f"{case.pack_room(which)-case.PROBE_SIZE[-1]:.2f} nominal gap over 3.5 mm probes",
            9.9,
            teal,
            True,
        )
        paragraph(
            103,
            yy + 33,
            [
                "Include folds, protection and tape. Teal marks show",
                "two insulated probes. Route wires via the notch.",
                "The shield must seat without pressing on the block",
                "or leads. Stop if a sharp joint can touch a wire.",
            ],
        )
        field(103, yy + 59, 43.5, "Side gap")
        field(151, yy + 59, 47.5, "Shield gap")
        ln(16, yy + 74, 199.9, yy + 74, faint)
    heading("03", 16, 227, "Discharge both capacitors together")
    txt(
        16,
        234.5,
        "Disconnect J1, J2 and the pack. Use an insulated three-point fixture with "
        "two separate 100 ohm, 0.25 W resistors.",
        9.1,
    )
    for i, (name, hi, lo) in enumerate(
        (("C20", "TP3   V_RES", "TP12   V_MID"), ("C21", "TP12   V_MID", "TP1   GND"))
    ):
        x = 16 + 93 * i
        box(x, 239.4, 90, 10, None, ice, 1.2)
        txt(x + 3, 245.6, name, 9.1, teal, True)
        txt(x + 15, 245.6, "+  " + hi, 8.5, navy, True)
        txt(x + 40, 245.6, "100 ohm", 8.3, red, True)
        txt(x + 60, 245.6, "-  " + lo, 8.5, navy, True)
    txt(
        16,
        256,
        "Verify each is 0 to 0.10 V. Remove the fixture and recheck for rebound. "
        "Never drain through one resistor across the pair.",
        8.9,
        red,
        True,
    )
    footer(2)


def verify():
    """Check scale and mechanical datums on the written PDF, independent of layout code."""
    doc = PdfReader(OUTPUT)
    require(len(doc.pages) == 2, "Incomplete fit guide")
    for i, page in enumerate(doc.pages):
        require(
            list(page.mediabox) == [0, 0, 612, 792] and "Actual Size" in page.extract_text(),
            "Fit guide page format",
        )
        strokes = []
        outlines = []
        for args, op in page.get_contents().operations:
            if op == b"cm":
                require(list(map(float, args)) == [1, 0, 0, 1, 0, 0], "Unexpected scale")
            if op == b"n":
                path = []
            if op in (b"m", b"l", b"c"):
                x, y = map(float, args[-2:])
                path.append((x / mm, (792 - y) / mm))
            if op in (b"S", b"B", b"B*", b"f", b"f*"):
                if len(path) == 2:
                    strokes.append(math.dist(*path))
                if len(path) > 2:
                    x, y = zip(*path)
                    outlines.append(
                        (
                            (min(x) + max(x)) / 2,
                            (min(y) + max(y)) / 2,
                            max(x) - min(x),
                            max(y) - min(y),
                        )
                    )
        require(math.dist(strokes[:2], [50, 20]) < 0.001, "Ruler scale")

        def find(*want):
            require(
                any(math.dist(item, want) < 0.001 for item in outlines), f"Fit guide outline {want}"
            )

        if i == 0:
            find(18 + 69 / 2, 58 + 61.5 / 2, 69, 61.5)
            for ref, n, _, x, y, *_ in pads:
                xx, yy = x - 98 + 18, -y - 58.5 + 58
                if ref in ("J4", "J5"):
                    find(xx, yy, 1, 1)
                    find(xx, yy + (-2.54 if ref == "J4" else 2.54), 0.94, 0.94)
                if ref.startswith("H"):
                    find(xx, yy, 2.7, 2.7)
                if ref in ("C20", "C21"):
                    side = 1.4 if n == "1" else 1.46
                    find(xx, yy, side, side)
            find(51, 158.6, 54, 29.2)
        else:
            for j, (x, y, w, h, _) in enumerate(case.BATTERIES.values()):
                find(18.5 + x + w / 2, 60 + 82 * j + y + h / 2, w, h)
    print("Page scale, display contacts, EDLC pads, six holes, pane and pack guides verified.")


if __name__ == "__main__":
    pads = json.loads(Path("build/pads.json").read_text())
    posts = [center("H" + str(i)) for i in range(1, 7)]
    plugs = case.PLUG_GAUGES
    c = Canvas(OUTPUT, pagesize=letter, pageCompression=1, invariant=1)
    c.setTitle(f"Garage fan | Rev {design.REV} fit and service")
    c.setAuthor("Garage fan hardware")
    assembly()
    service()
    c.save()
    verify()
