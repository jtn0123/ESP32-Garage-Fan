"""Small deterministic regressions. No field solver or board hardware required."""

from dataclasses import replace
import math
from pathlib import Path
from subprocess import CompletedProcess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "studies"))
from board_contract import trip_window
import header_fit as h
import load_spice
import radio_report as radio
import reservoir as r
import spice


class PowerTest(unittest.TestCase):
    def test_reject_swapped_sense_inputs(self):
        monitor = next(p for p in r.PARTS if p["ref"] == "U15")
        # The I2C pins stay connected, so neither map is a subset of the other.
        with patch.dict(monitor["nets"], {"1": "J1_MINUS", "2": "J1_PLUS"}):
            with self.assertRaisesRegex(ValueError, "U15"):
                r.check_board()

    def test_board_and_energy(self):
        r.check_board()
        plants = set(r.corners())
        self.assertEqual(len(plants), 324)
        for plant in plants:
            # Reverse bias, linear conduction and source limiting.
            for capacitor, load in ((5.1, 60), (4.2, 110), (3.8, 370)):
                src, tp3, sys_v, demand = plant.operating_point(capacitor, load)
                self.assertAlmostEqual(src, plant.available(tp3))
                self.assertAlmostEqual((tp3 - capacitor) / plant.esr + demand + r.BIAS, src)
                self.assertAlmostEqual(demand * sys_v * plant.efficiency, r.VOUT * load / 1000)
                self.assertLessEqual(sys_v, plant.regulation)
            self.assertAlmostEqual(
                plant.operating_point(4.2, plant.ceiling_ma(4.2)).demand, plant.u9_limit
            )

    def test_startup(self):
        p = r.Plant()
        seconds, cold = p.cold_start()
        self.assertAlmostEqual(p.enable, cold + p.esr * (p.available(p.enable) - r.BIAS))
        self.assertAlmostEqual(seconds, 13.2673, places=3)
        self.assertIsNone(r.qualify(p, cold, 10, 85))
        self.assertIsNone(r.qualify(replace(p, diode=0.5), cold, 10))
        with self.assertRaises(ValueError):
            replace(p, j1=4.0).cold_start()

    def test_fan_gate_outlasts_power_path(self):
        mean = sum(ms * ma for ms, ma in r.PACED) / 100
        plants = list(dict.fromkeys(r.corners((5.0,))))
        self.assertEqual(len(plants), 108)
        steady = {plant: plant.lowest_j1(mean) for plant in plants}
        self.assertAlmostEqual(min(steady.values()), 4.0919, places=4)
        self.assertAlmostEqual(max(steady.values()), 4.3828, places=4)
        for plant, j1 in steady.items():
            tp3 = max(
                r.MIN_TP3, replace(plant, j1=j1).supply - plant.series * plant.limit_ma / 1000
            )
            self.assertAlmostEqual(replace(plant, j1=j1).sustainable_ma(tp3), mean, places=6)
            # The limit is real. A little less J1 carries less at every TP3.
            weak = replace(plant, j1=j1 - 0.01)
            best = max(weak.sustainable_ma(r.MIN_TP3 + n / 1000) for n in range(1000))
            self.assertLess(best, mean)
        with self.assertRaises(ValueError):
            r.Plant().lowest_j1(200)

        def runs(plant, j1, seconds=60):
            source = replace(plant, j1=j1)
            full = source.supply - source.series * r.BIAS
            return r.replay(source, full, r.PACED, seconds)["status"] == "complete"

        # The highest J1 at which U13 can trip never carries the radio bursts,
        # so the fan gate is still available wherever the board can run.
        trip = trip_window(220 / 100, 0.01)[1]
        for plant in plants:
            self.assertFalse(runs(plant, trip), plant)
        best = r.Plant(5.0, 0.25, r.LIMITS[2], 0.45, 0.44, 0.90, 0.10, 0.33, 0.475, 4.50)
        worst = r.Plant(5.0, 0.45, r.LIMITS[0], 0.65, 0.80)
        self.assertTrue({best, worst} <= set(plants))
        for plant, low, high in ((best, 4.17, 4.19), (worst, 4.60, 4.61)):
            self.assertEqual((runs(plant, low), runs(plant, high)), (False, True))

        # Without a battery a cold start needs more, to reach the 4.20 V dwell.
        for plant, low, high in (
            (replace(best, limit_ma=r.LIMITS[0]), 4.51, 4.52),
            (replace(worst, limit_ma=r.LIMITS[2]), 4.72, 4.73),
        ):
            for j1, ready in ((low, False), (high, True)):
                source = replace(plant, j1=j1)
                _, cap = source.cold_start()
                self.assertEqual(r.qualify(source, cap, 10) is not None, ready)

    def test_source_too_weak_to_start(self):
        rows = list(r.screen(r.Plant(j1=4.2)))
        self.assertEqual(
            {row["plan"]: row["status"] for row in rows}, dict.fromkeys(r.PLANS, "no_start")
        )

    def test_burst_loads(self):
        cases = {row["plan"]: row for row in r.screen(r.Plant())}
        self.assertEqual(cases["paced"]["mean_load_ma"], cases["quiet_overlap"]["mean_load_ma"])
        self.assertEqual(cases["quiet_overlap"]["status"], "input_limit")
        self.assertEqual(cases["immediate"]["completed_ms"], 0)
        self.assertEqual(cases["split"]["completed_ms"], 3800)
        self.assertEqual(cases["idle80"]["status"], "input_management")
        self.assertIsNone(cases["idle80"]["min_tp3_v"])
        self.assertEqual(cases["long_tx"]["completed_ms"], 3010)
        self.assertEqual(cases["combined"]["completed_ms"], 2400)
        self.assertEqual(cases["spaced"]["period_ms"], 200)
        self.assertEqual(cases["spaced"]["mean_load_ma"], 118.5)
        self.assertEqual(cases["spaced"]["completed_ms"], 120000)
        paced = cases["paced"]
        self.assertEqual(paced["completed_ms"], 120000)
        self.assertAlmostEqual(paced["min_tp3_v"], 3.88551, places=4)
        self.assertAlmostEqual(paced["peak_u9_ma"], 411.720, places=2)
        self.assertLess(abs(paced["last_second_mv"]), 0.001)

    def test_boundary_at_end_of_burst(self):
        # At 10 ms the predictor is 6 µV above the limit. The corrected
        # voltage is below it, then the current falls and the rail recovers.
        plant = r.Plant()
        cap = 3.960489
        profile = ((10, 371), (90, 61))
        corrected, _, end = plant.step(cap, 371, 0.01)
        self.assertEqual(end, plant.operating_point(corrected, 371))
        self.assertLess(end.reservoir, r.MIN_TP3)
        for step in (10, 1):
            result = r.replay(plant, cap, profile, duration=1, step_ms=step)
            self.assertEqual(result["status"], "input_management")
            self.assertEqual(result["completed_ms"], 10 - step)

    def test_step_and_boundary(self):
        p = r.Plant()
        _, cold = p.cold_start()
        delay, cap = r.qualify(p, cold, 10)
        refined, other = r.qualify(p, cold, 1)
        self.assertLess(abs(refined - delay), 0.01)
        coarse = r.replay(p, cap, r.PACED, 8, 10)
        fine = r.replay(p, other, r.PACED, 8, 1)
        self.assertLess(abs(coarse["min_tp3_v"] - fine["min_tp3_v"]), 0.0001)
        for step in (0, -1, 3):
            with self.assertRaises(ValueError):
                r.qualify(p, cold, step)
            with self.assertRaises(ValueError):
                r.replay(p, cap, r.PACED, 1, step)
        for invalid in (((99, 100),), ((100, -1),), ((100, math.nan),), ((0, 10), (100, 10))):
            with self.assertRaises(ValueError):
                r.replay(p, cap, invalid)


class ComparisonTest(unittest.TestCase):
    def test_measure_errors(self):
        with patch("spice.subprocess.run") as batch:
            for text in ("", "peak = 1e400", "peak = 1.02bad", "peak = 1\npeak = 0"):
                batch.return_value = CompletedProcess([], 0, text, "")
                with self.assertRaises(ValueError):
                    spice.measure("test", {"peak"})
            batch.return_value = CompletedProcess([], 0, "peak = 4.1e-1", "Error: failed")
            with self.assertRaises(RuntimeError):
                spice.measure("test", {"peak"})
            batch.return_value = CompletedProcess([], 0, "peak = 4.1e-1 at= 1.2", "")
            self.assertEqual(spice.measure("test", {"peak"}), {"peak": 0.41})

    def test_extrema_must_be_finite_and_close(self):
        result = {"status": "complete", "min_tp3_v": 4, "peak_u9_ma": 410}
        valid = {"lowest": 4.0009, "peak": 0.4095}
        self.assertEqual(len(list(load_spice.check(result, valid, False))), 2)
        for name in valid:
            for bad in (math.nan, math.inf, -math.inf, valid[name] + 0.003):
                with self.subTest(name=name, bad=bad), self.assertRaisesRegex(ValueError, name):
                    list(load_spice.check(result, valid | {name: bad}, False))

    def test_crossing_phase(self):
        result = {"completed_ms": 13309, "status": "input_management"}
        basic = {"reached": 13.3094}
        bypass = {"reached": 13.4081, "atstep": 3.709}
        self.assertEqual(list(load_spice.check(result, basic, False))[0][-1], 0)
        self.assertEqual(list(load_spice.check(result, bypass, True))[0][-1], 1)
        for changed in ({"atstep": 3.69}, {"atstep": 3.8}, {"reached": 13.5}):
            with self.assertRaises(ValueError):
                list(load_spice.check(result, bypass | changed, True))
        with self.assertRaises(ValueError):
            list(load_spice.check(result, bypass, False))
        with self.assertRaises(ValueError):
            list(
                load_spice.check(
                    {"status": "complete", "min_tp3_v": 4, "peak_u9_ma": 410}, {}, False
                )
            )

    def test_equal_radiated_power(self):
        data = {
            "standard": dict.fromkeys(radio.GRID, (1, 1, 8.52)),
            "deep": dict.fromkeys(radio.GRID, (2, 2, 23.02)),
        }
        rows = list(radio.difference(data))
        self.assertEqual(len(rows), 291)
        for _, scaled, raw in rows:
            self.assertEqual(scaled, 0)
            self.assertAlmostEqual(raw, 3.01029996)
        data["deep"].pop((6, 0, 0))
        with self.assertRaises(ValueError):
            list(radio.difference(data))

    def test_image_method(self):
        mounts = {"off": dict.fromkeys(radio.GRID, (1, 1, 0))}
        for mount, height in (("standard", 8.52), ("deep", 23.02)):
            rows = {}
            for channel, tilt, az in radio.GRID:
                freq = {1: 2.412e9, 6: 2.437e9, 11: 2.462e9}[channel]
                path = 2 * height * 1e-3 * math.cos(math.radians(tilt))
                ratio = 2 - 2 * math.cos(2 * math.pi * freq * path / 299792458)
                rows[channel, tilt, az] = ratio, 1, height
            mounts[mount] = rows
        self.assertLess(radio.image_error(mounts), 1e-9)
        mounts["deep"][1, 0, 0] = (1, 1, 23.02)
        with self.assertRaises(ValueError):
            radio.image_error(mounts)


class FitTest(unittest.TestCase):
    def test_display(self):
        for tips in (h.CATALOG, (14.099, 14.3), (14.1, 14.301)):
            self.assertFalse(h.screen(tips, h.GAP, h.DEPTH))
        self.assertTrue(h.screen((14.1, 14.3), h.GAP, h.DEPTH))
        self.assertTrue(h.screen((14.01, 14.39), (15, 15), h.DEPTH))
        self.assertFalse(h.screen((14.2, 14.2), h.GAP, (3.8, 4.55)))
        for tips in ((14.23, 14.1), (1, math.nan), (0, 1), (14.2, math.inf)):
            with self.assertRaises(ValueError):
                h.screen(tips, h.GAP, h.DEPTH)


if __name__ == "__main__":
    unittest.main()
