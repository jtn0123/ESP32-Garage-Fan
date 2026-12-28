"""Trace validation and the boundary between S2 history and S3 measurements."""

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from io import StringIO
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "studies"))

import field_history as field
import monitor_trace as trace
import reservoir as r


def stream(*rows):
    return StringIO(trace.HEADER + "\n" + "\n".join(rows) + "\n")


VALID = "0,4294967300,0,3400,4800,200000,5000000,200000,1000000,4112,4808"


class TraceTest(unittest.TestCase):
    def test_decode(self):
        reverse = "1,4294987300,0,3400,4920,-80,4919920,-80,-393,4110,4912"
        zero = "2,4295007300,0,3400,0,0,0,0,0,4096,0"
        points, stats = trace.read(stream(VALID, reverse, zero))
        self.assertEqual(stats["ok"], 3)
        self.assertEqual(points[0].watts, 1)
        self.assertAlmostEqual(points[1].amps, -80e-6)
        report = trace.describe(points, stats)
        self.assertEqual(report["reverse_samples"], 1)
        self.assertEqual(report["max_tp4_difference_mv"], 8)
        self.assertEqual(report["outside_j1_target"], 1)
        self.assertEqual(report["sample_extrema"]["tp4_v"], [0, 4.92])
        with self.assertRaises(ValueError):
            trace.fit(points, stats)

    def test_gaps(self):
        rows = [VALID] + [f"{n},{4294967300+20000*n},{n},3500,,,,,,," for n in range(1, 8)]
        rows.append("9,4295147300,0,3400,4800,200000,5000000,200000,1000000,4112,4808")
        points, stats = trace.read(stream(*rows))
        self.assertEqual(len(points), 2)
        self.assertEqual(stats["lost"], 1)
        self.assertEqual(stats["timing_gaps"], 1)
        self.assertTrue(all(stats[name] == 1 for name in trace.ERRORS[1:]))
        with self.assertRaises(ValueError):
            trace.fit(points, stats)
        with self.assertRaises(ValueError):
            trace.read(stream(*rows[1:-1]))

    def test_reject_corruption(self):
        for bad in (
            VALID.replace("3400", "10000"),
            VALID.replace("3400", "300"),
            VALID.replace("4800", "4801"),
            VALID.replace("200000", "320000"),
            VALID.replace("5000000", "4999999"),
            VALID.replace("1000000", "1000001"),
            VALID.replace("4112", "9999"),
            VALID.replace("4112", "0"),
            VALID.replace("4112", "6200"),
            VALID.replace("4808", "6200"),
            VALID.replace("4808", "4011"),
            VALID.replace(",0,3400", ",7,3400"),
            VALID.replace(",0,3400", ",8,3400"),
            VALID.replace("4112", "NaN"),
            VALID[:-6],
            VALID + "\n" + VALID,
            VALID + "\n# reboot",
            VALID + "\n" + trace.HEADER,
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                trace.read(stream(bad))
        for shunt, uv in (
            (0, 0),
            (1.1, 0),
            (float("nan"), 0),
            (1, float("inf")),
            (1, float("nan")),
            (1, -5001),
            (1, 5001),
        ):
            with self.assertRaises(ValueError):
                trace.read(stream(VALID), shunt, uv)

    def test_capture_boundaries(self):
        for elapsed, gaps in ((19999, 1), (20000, 0), (30000, 0), (30001, 1)):
            second = f"1,{4294967300 + elapsed}," + VALID.split(",", 2)[2]
            with self.subTest(elapsed=elapsed):
                _, stats = trace.read(stream(VALID, second))
                self.assertEqual(stats["timing_gaps"], gaps)
        for shunt, zero in ((0.99, -5000), (1.01, 5000)):
            points, _ = trace.read(stream(VALID), shunt, zero)
            self.assertAlmostEqual(points[0].amps, (200000 - zero) / 1e6 / shunt)

    def test_missing_first_samples(self):
        points, stats = trace.read(stream("3" + VALID[1:]))
        self.assertEqual(stats["lost"], 3)
        with self.assertRaisesRegex(ValueError, "gaps"):
            trace.fit(points, stats)

    def test_calibrated_units(self):
        points, _ = trace.read(stream(VALID), 1.01, 120)
        self.assertAlmostEqual(points[0].amps, 0.19988 / 1.01)
        self.assertAlmostEqual(points[0].j1, 4.99988)
        self.assertAlmostEqual(points[0].watts, 4.99988 * 0.19988 / 1.01)

    def test_independent_tp4_check(self):
        points = [trace.Reading(i * 20000, 4.8, 4.92, 0.12, 4.2, 4.46) for i in range(5)]
        with self.assertRaisesRegex(ValueError, "TP4 ADC"):
            trace.stable_bands(points, {})
        # C16 can lag on the first sample after a step.
        for i in range(1, 5):
            points[i] = replace(points[i], tp4_adc=4.78)
        self.assertEqual(len(trace.stable_bands(points, {})), 1)

    def test_noisy_or_narrow_range(self):
        for series in (
            [(0.05, 5)] * 5,
            [(0.04 + n * 0.01, 5) for n in range(4)],
            [(0.04 * n, 4.8 + 0.05 * n) for n in range(1, 5)],
            [(0.04, 5), (0.08, 4.8), (0.12, 5), (0.16, 4.95)],
        ):
            points = [
                trace.Reading(0, v - a, v, a, 4.2, v - a) for a, v in series for _ in range(5)
            ]
            with self.assertRaises(ValueError):
                trace.fit(points, {})

    def test_second_run(self):
        def run(milliamps, offset=0):
            rows = []
            for ma in milliamps:
                current = ma / 1000
                j1 = 5 - 0.5 * current + offset
                for _ in range(5):
                    rows.append(
                        trace.Reading(
                            len(rows) * 20000, j1 - current, j1, current, 4.2, j1 - current
                        )
                    )
            return rows

        first = trace.fit(run([40, 80, 120, 160]), {})
        other = run([32, 56, 96, 128], 0.008)
        check = trace.validate(first, other, {})
        self.assertEqual(check["common_current_a"], [0.04, 0.128])
        self.assertAlmostEqual(check["max_residual_v"], 0.008)
        predictions = {row["plan"]: row for row in trace.predict(first, 1, check)}
        self.assertFalse(predictions["paced"]["load_in_fit_range"])
        self.assertTrue(predictions["paced"]["within_input_targets"])
        self.assertAlmostEqual(
            predictions["paced"]["predicted_min_tp4_v"], 5 - 1.5 * (r.LIMITS[0] / 1000 + r.AUX)
        )
        with self.assertRaisesRegex(ValueError, "20 mV"):
            trace.validate(first, run([40, 80, 120, 160], -0.04), {})
        with self.assertRaisesRegex(ValueError, "common support"):
            trace.validate(first, run([120, 144, 160, 180]), {})
        with self.assertRaisesRegex(ValueError, "faults"):
            trace.validate(first, other, {"overflow": 1})

    def test_conditional_target(self):
        # This source clears the load model but only by extrapolating past
        # the measured range, where the J1 voltage would already be too low.
        line = {"intercept_v": 5, "effective_ohm": 1.95, "current_a": [0.04, 0.12]}
        rows = [row for row in trace.predict(line, 1) if "predicted_min_j1_v" in row]
        self.assertTrue(rows)
        self.assertTrue(all(not row["within_input_targets"] for row in rows))
        self.assertTrue(all(not row["load_in_fit_range"] for row in rows))

    def test_sweep_accounting(self):
        from unittest.mock import patch

        line = {"intercept_v": 5, "effective_ohm": 0.5, "current_a": [0.04, 0.16]}
        plants = set(r.corners(voltages=(5,)))
        self.assertEqual(len(plants), 108)
        self.assertEqual({p.j1 for p in plants}, {5})
        with patch.object(r, "corners", return_value=[r.Plant(j1=5)]):
            counts = trace.sweep(line, 1)
        self.assertEqual(set(counts), set(r.PLANS))
        self.assertTrue(all(sum(v.values()) == 1 for v in counts.values()))
        self.assertEqual(counts["immediate"]["inside_screen"], 0)
        self.assertEqual(counts["paced"]["inside_screen"], 1)
        self.assertEqual(
            trace.outcome(
                {
                    "model_boundary": "complete",
                    "load_in_fit_range": True,
                    "within_input_targets": False,
                }
            ),
            "input_outside_target",
        )

    def test_closed_loop(self):
        # Independent C++ host conversions, known 0.5 ohm simulated cable.
        if TRACE_PATH is None:
            self.skipTest("run tests/run.sh to include C++ trace")
        with TRACE_PATH.open() as f:
            readings, stats = trace.read(f)
        line = trace.fit(readings, stats)
        self.assertAlmostEqual(line["intercept_v"], 5)
        self.assertAlmostEqual(line["effective_ohm"], 0.5)
        self.assertEqual(line["current_a"], [0.04, 0.16])
        predictions = {row["plan"]: row for row in trace.predict(line, 1)}
        self.assertEqual(set(predictions), set(r.PLANS))
        self.assertLess(predictions["paced"]["predicted_min_j1_v"], 5)
        self.assertAlmostEqual(
            predictions["paced"]["predicted_min_j1_v"], 5 - 0.5 * (r.LIMITS[0] / 1000 + r.AUX)
        )
        # R38 is accounted for once, after the fitted source.
        p = r.Plant(j1=5, source_ohm=0.5, shunt_ohm=1)
        self.assertAlmostEqual(p.series, 1.65)
        self.assertAlmostEqual(p.supply, 5 - p.diode - 1.5 * r.AUX)


class HistoryTest(unittest.TestCase):
    def history(self, values):
        start = datetime(2026, 1, 1, tzinfo=timezone.utc)
        text = ",".join(field.FIELDS) + "\n"
        for seconds, watts in values:
            text += f"{(start+timedelta(seconds=seconds)).isoformat()},6,4.1,{watts},0\n"
        return StringIO(text)

    def test_gaps_and_zero(self):
        data = self.history(
            [(0, 2), (300, 0), (600, 0), (900, 2), (1200, ""), (1500, ""), (1800, 0), (2400, 0)]
        )
        report = field.summarize(data)
        self.assertEqual(report["missing"], 2)
        self.assertEqual(report["longest_missing_span_s"], 300)
        self.assertEqual(report["gaps"], 1)
        self.assertEqual(report["single_zeros"], 2)
        self.assertEqual(
            report["repeated_zero_runs"], [dict(samples=2, span_s=300, requested_both_sides=True)]
        )
        for values in ([], [(0, 1), (0, 0)], [(0, -1)], [(0, "nan")]):
            with self.assertRaises(ValueError):
                field.summarize(self.history(values))
        with self.assertRaises(ValueError):
            trace.read(self.history([(0, 1)]))
        truncated = self.history([(0, 1)]).getvalue().rsplit(",", 2)[0]
        with self.assertRaisesRegex(ValueError, "Partial"):
            field.summarize(StringIO(truncated))
        with self.assertRaises(ValueError):
            field.summarize(stream(VALID))

    def test_request_needs_valid_neighbors(self):
        for before, after, requested in ((270, 330, True), (269, 330, False), (300, 331, False)):
            rows = [(0, 2), (before, 0), (before + 300, 0), (before + 300 + after, 2)]
            with self.subTest(before=before, after=after):
                report = field.summarize(self.history(rows))
                (event,) = report["repeated_zero_runs"]
                self.assertEqual(event["requested_both_sides"], requested)
                self.assertEqual(report["gaps"], 0 if requested else 1)
        zeros = [(300, 0), (600, 0)]
        for rows in (zeros, [(0, 2), *zeros], [*zeros, (900, 2)], [(0, ""), *zeros, (900, 2)]):
            with self.subTest(rows=rows):
                (event,) = field.summarize(self.history(rows))["repeated_zero_runs"]
                self.assertFalse(event["requested_both_sides"])
        idle = self.history([(0, 2), *zeros, (900, 2)]).getvalue().replace(",6,", ",0,", 1)
        (event,) = field.summarize(StringIO(idle))["repeated_zero_runs"]
        self.assertFalse(event["requested_both_sides"])

    def test_observations(self):
        summary = json.loads(field.FIXTURE.read_text())
        spans = summary["repeated_zero_runs"]
        self.assertEqual([ev["span_s"] for ev in spans], [52801, 7801])
        self.assertEqual(sum(ev["samples"] for ev in spans) + summary["single_zeros"], 207)
        self.assertEqual(summary["positive"] + summary["missing"] + 207, summary["rows"])
        plant = r.Plant()
        for event in spans:
            rows = list(field.loss_screen(plant, event["span_s"]))
            self.assertEqual([row["modeled_ms"] for row in rows], [2933, 600])
            self.assertTrue(all(row["status"] == "input_management" for row in rows))
        off = replace(plant, j1=0, limit_ma=0)
        point = off.operating_point(4.2, 371)
        self.assertEqual(point.source, 0)
        coast = r.replay(off, 4.2, ((100, 61),), duration=1)
        self.assertEqual((coast["min_feed_a"], coast["max_feed_a"]), (0, 0))
        self.assertAlmostEqual(4.2 - point.reservoir, (point.demand + r.BIAS) * off.esr)


TRACE_PATH = None
if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1].endswith(".csv"):
        TRACE_PATH = Path(sys.argv.pop(1))
    unittest.main()
