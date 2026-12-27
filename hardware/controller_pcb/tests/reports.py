"""Exercise the KiCad report parser without installing KiCad on CI."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from release import clean_report

ROOT = Path(__file__).resolve().parents[1]


class Reports(unittest.TestCase):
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
