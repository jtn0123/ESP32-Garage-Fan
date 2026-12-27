"""Mutate private copies of the real BOM, CPL, mask and stencil exports."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import check_copper as order
import release

ROOT = Path(__file__).resolve().parents[1]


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
