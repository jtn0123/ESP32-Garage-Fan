"""Exercise the KiCad report parser without installing KiCad on CI."""

from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import kit_manifest
from release import clean_report, release_inputs

ROOT = Path(__file__).resolve().parents[1]


class Reports(unittest.TestCase):
    def test_kit_coverage(self):
        inputs = release_inputs()
        for mode in ("fab", "case"):
            with self.subTest(mode=mode):
                kit_manifest.verify(ROOT, mode, inputs)
                print(f"Verified the complete {mode} package against its release inputs.")

    def test_partial_manifest(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            folder = root / "case"
            folder.mkdir()
            for name in kit_manifest.OUTPUTS["case"]:
                (folder / name).write_text("original")
            inputs = {Path("board"): "a" * 64}
            data = kit_manifest.contents(root, "case", inputs)
            sums = folder / "SHA256SUMS"
            sums.write_text(data)
            (folder / "notes.md").write_text("operator measurements")
            kit_manifest.verify(root, "case", inputs)
            for line in data.splitlines(keepends=True):
                with self.subTest(line=line):
                    sums.write_text(data.replace(line, ""))
                    with self.assertRaisesRegex(RuntimeError, "Invalid case manifest"):
                        kit_manifest.verify(root, "case", inputs)
            sums.write_text(data + data)
            with self.assertRaisesRegex(RuntimeError, "duplicate"):
                kit_manifest.verify(root, "case", inputs)
            sums.write_text(data)
            extra = folder / "stale.STL"
            extra.write_text("old")
            with self.assertRaisesRegex(RuntimeError, "Unexpected export"):
                kit_manifest.verify(root, "case", inputs)
            self.assertEqual(extra.read_text(), "old")
            extra.unlink()
            lid = folder / "case_lid.stl"
            lid.write_text("different")
            with self.assertRaisesRegex(RuntimeError, "case_lid.stl"):
                kit_manifest.verify(root, "case", inputs)
            lid.unlink()
            sums.write_text(
                "".join(row for row in data.splitlines(True) if "case_lid.stl" not in row)
            )
            with self.assertRaisesRegex(RuntimeError, "Missing or empty export"):
                kit_manifest.verify(root, "case", inputs)

    def test_release_reports(self):
        for kind in ("erc", "drc"):
            report = (ROOT / "fab" / f"{kind}_report.txt").read_text()
            with self.subTest(kind=kind):
                self.assertTrue(clean_report(kind, report))
                self.assertTrue(clean_report(kind, report.replace("\n", "\r\n")))
                self.assertFalse(clean_report(kind, ""))
                self.assertFalse(clean_report(kind, report.replace("- None", "- Excluded")))
                self.assertFalse(clean_report(kind, report.replace("- None", " " * 100_000)))
                self.assertFalse(clean_report(kind, report + report))
                self.assertFalse(clean_report(kind, "Found 1 violation\n" + report))
                for i, line in enumerate(report.splitlines()):
                    if line.strip():
                        lines = report.splitlines()
                        del lines[i]
                        self.assertFalse(clean_report(kind, "\n".join(lines)), line)


if __name__ == "__main__":
    unittest.main()
