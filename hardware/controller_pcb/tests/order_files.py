"""Mutate private copies of the real BOM, CPL, mask and stencil exports."""

import csv
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from gerbonara.graphic_objects import Flash
from gerbonara.rs274x import GerberFile
from gerbonara.utils import MM

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import check_copper as order
import release

ROOT = Path(__file__).resolve().parents[1]


def flash_sizes(plot):
    """Index Gerber flash dimensions by centre, in micrometres."""
    sizes = {}
    for obj in GerberFile.open(plot).objects:
        if isinstance(obj, Flash):
            (x0, y0), (x1, y1) = obj.bounding_box(unit=MM)
            centre = round((x0 + x1) * 500), round((y0 + y1) * 500)
            size = round((x1 - x0) * 1000), round((y1 - y0) * 1000)
            sizes.setdefault(centre, []).append(size)
    return sizes


class OrderFiles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory(prefix="fan-order-")
        cls.addClassCleanup(tmp.cleanup)
        cls.addClassCleanup(os.chdir, Path.cwd())
        os.chdir(tmp.name)
        order.BUILD.mkdir()
        shutil.copy2(ROOT / release.BOARD, release.BOARD)
        subprocess.run([release.PY, ROOT / "tools/board_data.py"], check=True, timeout=60)
        shutil.copytree(ROOT / "fab/gerbers", order.PLOTS)
        for name in ("bom_jlcpcb.csv", "cpl_jlcpcb.csv", "fan_controller_gerbers.zip"):
            shutil.copy2(ROOT / "fab" / name, order.FAB / name)
        order.check_order()
        order.check_apertures()
        cls.artwork = json.loads((order.BUILD / "apertures.json").read_text())

    def reject_edit(self, path, orig, replacement, check, message):
        saved = path.read_bytes()
        self.assertIn(orig, saved)
        try:
            path.write_bytes(saved.replace(orig, replacement, 1))
            with self.assertRaisesRegex(ValueError, message):
                check()
        finally:
            path.write_bytes(saved)

    def test_order_identity(self):
        bom = order.FAB / "bom_jlcpcb.csv"
        cpl = order.FAB / "cpl_jlcpcb.csv"
        for before, after, error in (
            (b"22u,", b"2.2n,", "Wrong BOM value"),
            (b"C_0805_2012Metric", b"C_0402_1005Metric", "Wrong BOM footprint"),
            (b"C45783", b"C15850", "Wrong BOM references"),
            (b"C1,C5,", b"C5,C5,", "Wrong BOM references"),
        ):
            with self.subTest(edit=after):
                self.reject_edit(bom, before, after, order.check_order, error)
        for before, after in ((b"mm,", b"in,"), (b"mm,Top", b"in,Top")):
            with self.subTest(edit=after):
                self.reject_edit(cpl, before, after, order.check_order, "CPL mismatch")

    def test_plot_identity(self):
        # A fresh ZIP agrees byte for byte even with misleading export headers.
        archive = order.FAB / "fan_controller_gerbers.zip"
        self.addCleanup(archive.write_bytes, archive.read_bytes())

        def repack():
            with ZipFile(archive, "w") as output:
                for path in order.PLOTS.iterdir():
                    output.write(path, path.name)
            order.check_order()

        for ext, before, after in (
            (".gtl", b"Copper,L1,Top", b"Copper,L4,Bot"),
            ("-PTH.drl", b"Plated,1,4,PTH", b"NonPlated,1,4,NPTH"),
            (".gts", b"FilePolarity,Negative", b"FilePolarity,Positive"),
            (".g1", b"TF.FileFunction", b"TF.Missing"),
            (".gbl", b"Copper,L4,Bot*", b"Copper,L4,Bot*\nG04 #@! TF.FileFunction,Copper,L1,Top*"),
        ):
            with self.subTest(layer=ext):
                (plot,) = order.PLOTS.glob("*" + ext)
                self.reject_edit(plot, before, after, repack, "Wrong File(Function|Polarity)")

    def test_thin_via_copper(self):
        holes = order.extract("-PTH.drl")

        def rings():
            islands = list(order.sh.get_parts(order.layer(".gtl")))
            index = order.sh.STRtree(islands)
            return list(order.plated_connections(islands, index, holes, ".gtl"))

        self.assertEqual(len(rings()), len(holes))
        (plot,) = order.PLOTS.glob("*.gtl")
        marker = b"TA.AperFunction,ViaPad*"
        start = plot.read_bytes().split(marker, 1)[1].splitlines()[1]
        self.assertIn(b"C,0.600000", start)
        self.reject_edit(
            plot, start, start.replace(b"0.600000", b"0.320000"), rings, "Thin annulus"
        )

    def test_slot_end_annulus(self):
        slot = order.LineString([(0, 0), (1, 0)]).buffer(0.3)
        copper = slot.buffer(0.2)
        # Still covers the full slot, but there is a void close to the right end.
        ring = copper.difference(order.Point(1.4, 0).buffer(0.04))
        self.assertTrue(ring.covers(slot))
        with self.assertRaisesRegex(ValueError, "Thin annulus"):
            list(order.plated_connections([ring], order.sh.STRtree([ring]), [slot], ".g2"))

    def test_manufacturer_land_patterns(self):
        # Independent of KiCad's footprint. Both Cenker drawings have the
        # same pitch. Only A6 specifies 1.70 mm lands. U6 uses Bosch fig. 21.
        # U15 uses TI DCN land and stencil drawing 4211034/C (rotated).
        with (order.FAB / "cpl_jlcpcb.csv").open(newline="") as f:
            centres = {
                row["Designator"]: tuple(
                    round(order.placement_mm(row[k]) * 1000) for k in ("Mid X", "Mid Y")
                )
                for row in csv.DictReader(f)
            }
        patterns = {
            "L1": [(x, 0, 1700, 3700) for x in (-1350, 1350)],
            "U15": [(x, y, 450, 1100) for x in (-975, -325, 325, 975) for y in (-1300, 1300)],
            "U6": [(x, y, 350, 500) for x in (-975, -325, 325, 975) for y in (-1025, 1025)],
        }
        for ext in (".gtl", ".gts", ".gtp"):
            (plot,) = order.PLOTS.glob("*" + ext)
            flashes = flash_sizes(plot)
            for ref, pads in patterns.items():
                cx, cy = centres[ref]
                for dx, dy, w, h in pads:
                    with self.subTest(layer=ext, part=ref, offset=(dx, dy)):
                        self.assertEqual(flashes.get((cx + dx, cy + dy)), [(w, h)])

    def test_monitor_direction_and_pickups(self):
        pads = json.loads((order.BUILD / "pads.json").read_text())
        locations = {(ref, pin): (net, x, y) for ref, pin, net, x, y, *_ in pads}
        with (order.FAB / "cpl_jlcpcb.csv").open(newline="") as f:
            (chip,) = [row for row in csv.DictReader(f) if row["Designator"] == "U15"]
        # C962069 pin 1 is at lower right in the supplier drawing. After
        # placement it must land on the lower left, at the positive input.
        self.assertEqual(float(chip["Rotation"]), 270)
        cx, cy = (order.placement_mm(chip[k]) for k in ("Mid X", "Mid Y"))
        net, x, y = locations["U15", "1"]
        self.assertEqual(net, "/J1_PLUS")
        self.assertAlmostEqual(x - cx, -0.975)
        self.assertAlmostEqual(y - cy, -1.3)
        copper = order.layer(".gtl")
        front = list(order.sh.get_parts(copper))
        holes = order.extract("-PTH.drl")
        order.check_pickups(pads, front, holes)
        for tap in ("R53", "R54"):
            _, x, y = locations[tap, "1"]
            # A via taking current from the sense pad is electrically
            # connected but ruins the separate pickup.
            extra = order.Point(x, y).buffer(0.15)
            with self.assertRaisesRegex(ValueError, "Load connected through"):
                order.check_pickups(pads, front, holes + [extra])

    def test_usb_checks_intermediate_pads(self):
        # The path still reaches J2 if the ESD protection pad misses the trace.
        pads = json.loads((order.BUILD / "pads.json").read_text())
        tracks = json.loads((order.BUILD / "tracks.json").read_text())
        (esd,) = [p for p in pads if p[:2] == ["U7", "2"]]
        esd[3] += 0.1
        with self.assertRaisesRegex(ValueError, r"Unreachable USB pad U7\.2"):
            order.usb_lengths(pads, tracks, order.layer(".g1"), "DM", "R36", "7")

    def test_usb_contacts_and_return(self):
        pads = json.loads((order.BUILD / "pads.json").read_text())
        reference, front = order.layer(".g1"), order.layer(".gtl")
        order.usb(pads, reference, front)
        # Preserve both path lengths while swapping the terminal assignments.
        # Counting two paths per side would miss the reversed polarity.
        swapped = {"A6": "A7", "A7": "A6"}
        for pad in pads:
            if pad[0] == "J2" and pad[1] in swapped:
                pad[1] = swapped[pad[1]]
        with self.assertRaisesRegex(ValueError, "Wrong J2 contacts"):
            order.usb(pads, reference, front)

        x = order.L.OX + order.L.LEFT + 56.925
        y = -order.L.OY - order.L.TOP - 40
        gap = order.Point(x + 0.8, y).buffer(0.05)
        with self.assertRaisesRegex(ValueError, "USB model ground gap"):
            order.check_usb_ground(reference.difference(gap), front)
        with self.assertRaisesRegex(ValueError, "USB model side pour gap"):
            order.check_usb_ground(reference, front.difference(gap))

    def test_missing_or_shifted_windows(self):
        for ext, ref, pin in (".gtp", "U3", ""), (".gbs", "J6", "1"), (".gts", "J2", "B1"):
            with self.subTest(layer=ext):
                poly = next(p for r, n, p in self.artwork[ext] if (r, n) == (ref, pin))
                x0, y0, x1, y1 = order.Polygon(poly).bounds
                x, y = round((x0 + x1) * 5e5), round((y0 + y1) * 5e5)
                flash = f"X{x}Y{y}D03*".encode()
                shifted = f"X{x+50000}Y{y}D03*".encode()
                (plot,) = order.PLOTS.glob("*" + ext)
                self.reject_edit(plot, flash, b"", order.check_apertures, "Wrong aperture count")
                self.reject_edit(plot, flash, shifted, order.check_apertures, "Wrong aperture on")

    def test_extra_rear_paste(self):
        (plot,) = order.PLOTS.glob("*.gbp")
        extra = b"%ADD20C,0.500000*%\nD20*\nX130000000Y-110200000D03*\nM02*"
        self.reject_edit(plot, b"M02*", extra, order.check_apertures, "Wrong aperture count")


if __name__ == "__main__":
    unittest.main()
