"""Read the Rev D logger's UART CSV. Only fit one fixed source and cable.

The logger measures upstream of D1. The fit replaces the source voltage,
source resistance and R38 in the battery-free model. It cannot determine
radio duty cycle or the load behind the reservoir and converter.
"""

import argparse
from collections import Counter, defaultdict
import csv
from dataclasses import dataclass, replace
import json
import math
from pathlib import Path
from statistics import linear_regression, median

import reservoir as r

HEADER = "rev_d_seq,t_us,status,elapsed_us,bus_mv,shunt_uv,j1_uv,r38_ua,feed_uw,tp3_mv,tp4_adc_mv"
MAX_RESIDUAL_V = 0.020
MAX_TP4_DIFFERENCE_V = 0.150
# Suppress binary subtraction noise on inclusive analysis limits. One
# picovolt or picoamp is far below the resolution of either converter.
FIT_EPS = 1e-12
MIN_SPAN_A = 0.050
# Fit a weak source too. That is where the measured line matters most.
# The design targets are reported separately for every prediction.
FIT_J1 = (4.20, 5.25)
FIT_TP4 = (4.00, 5.25)
ERRORS = ("ok", "bus", "configuration", "late", "not_ready", "overflow", "range", "fixture", "adc")


@dataclass(frozen=True)
class Reading:
    us: int
    bus: float
    j1: float
    amps: float
    tp3: float
    tp4_adc: float

    @property
    def tp4_difference(self):
        return abs(self.bus - self.tp4_adc)

    @property
    def watts(self):
        return self.j1 * self.amps


def decode(fields, t, elapsed, shunt_ohm, zero_uv):
    bus, uv, j1, ua, uw, tp3, tp4 = map(int, fields)
    if (
        not 1300 <= elapsed < 10000
        or not 0 <= bus < 16000
        or bus % 4
        or abs(uv) >= 319920
        or uv % 10
        or j1 != bus * 1000 + uv
        or ua != uv
        or uw != math.trunc(j1 * ua / 1_000_000)
        or not 0 < tp3 < 6200
        or tp3 % 2
        or not 0 <= tp4 < 6200
        or tp4 % 2
    ):
        raise ValueError(f"Inconsistent Rev D measurement at {t} us")
    drop = (uv - zero_uv) / 1e6
    j1_v = (j1 - zero_uv) / 1e6
    return Reading(t, bus / 1000, j1_v, drop / shunt_ohm, tp3 / 1000, tp4 / 1000)


def records(stream):
    """Discard UART boot messages, then require a single uninterrupted CSV format."""
    if not any(line.strip() == HEADER for line in stream):
        raise ValueError("Missing Rev D CSV header")
    columns = HEADER.split(",")
    for row in csv.reader(stream, strict=True):
        if len(row) != len(columns) or row == columns:
            raise ValueError("Partial logger row or a board restart")
        seq, t, status, elapsed = map(int, row[:4])
        if not (0 <= seq < 2**32 and 0 <= t < 2**63 and 0 <= status < len(ERRORS) and elapsed >= 0):
            raise ValueError("Bad record metadata")
        fields = row[4:]
        if status and any(fields):
            raise ValueError("Fault row contains stale values")
        yield seq, t, status, elapsed, fields


def read(stream, shunt_ohm=1.0, zero_uv=0):
    if not (0.99 <= shunt_ohm <= 1.01 and -5000 <= zero_uv <= 5000):
        raise ValueError("Check measured R38 and zero offset before use")
    points = []
    stats = Counter()
    prev_seq = prev_time = None
    for seq, t, status, elapsed, fields in records(stream):
        if prev_seq is None:
            stats["lost"] += seq
        elif seq <= prev_seq or t <= prev_time:
            raise ValueError("Duplicate or out-of-order capture")
        else:
            stats["lost"] += seq - prev_seq - 1
            # Never bridge an interruption with samples from the other side.
            stats["timing_gaps"] += int(not 20_000 <= t - prev_time <= 30_000)
        prev_seq, prev_time = seq, t
        stats[ERRORS[status]] += 1
        if status == 0:
            points.append(decode(fields, t, elapsed, shunt_ohm, zero_uv))
    if not points:
        raise ValueError(f"No valid conversions: {dict(stats)}")
    return points, stats


def read_capture(path, shunt_ohm, zero_uv):
    # The boot preamble may contain non-text UART bytes. Preserve them
    # after the header so corrupt numbers still fail decoding.
    with path.open(encoding="ascii", errors="surrogateescape", newline="") as stream:
        return read(stream, shunt_ohm, zero_uv)


def describe(points, stats):
    return {
        "counts": dict(stats),
        "sample_extrema": {
            name: [min(values), max(values)]
            for name, values in (
                ("j1_estimate_v", [p.j1 for p in points]),
                ("tp4_v", [p.bus for p in points]),
                ("tp4_adc_v", [p.tp4_adc for p in points]),
                ("r38_ma", [p.amps * 1000 for p in points]),
                ("feed_mw", [p.watts * 1000 for p in points]),
                ("tp3_adc_v", [p.tp3 for p in points]),
            )
        },
        "outside_j1_target": sum(not 4.75 <= p.j1 <= 5.25 for p in points),
        "outside_tp4_target": sum(not 4.50 <= p.bus <= 5.25 for p in points),
        "tp3_at_or_below_model_floor": sum(p.tp3 <= r.MIN_TP3 for p in points),
        "max_tp4_difference_mv": round(1000 * max(p.tp4_difference for p in points)),
        "reverse_samples": sum(p.amps < 0 for p in points),
    }


def stable_bands(points, stats):
    """Keep steady windows from an uninterrupted run on the same source."""
    if any(count for key, count in stats.items() if key != "ok"):
        raise ValueError("Investigate gaps and faults before fitting a continuous trace")
    if any(
        p.amps <= 0
        or not FIT_J1[0] <= p.j1 <= FIT_J1[1]
        or not FIT_TP4[0] <= p.bus <= FIT_TP4[1]
        or not r.MIN_TP3 < p.tp3 <= 5.25
        for p in points
    ):
        raise ValueError("Source, current direction or reservoir outside the screening window")
    bands = defaultdict(list)
    # A step or a disagreement may start on any sample, including in
    # the final four rows. Keep the equal weighting by current band.
    for i in range(len(points) - 4):
        window = points[i : i + 5]
        current = [p.amps for p in window]
        volts = [p.j1 for p in window]
        if (
            max(current) - min(current) > 0.002 + FIT_EPS
            or max(volts) - min(volts) > 0.010 + FIT_EPS
        ):
            continue
        # C16 filters the second reading. Only compare slow, stable loads.
        if median(p.tp4_difference for p in window) > MAX_TP4_DIFFERENCE_V + FIT_EPS:
            raise ValueError("TP4 ADC and U15 disagree on a stable window")
        center = median(current)
        key = math.floor((center + 0.005 + FIT_EPS) * 100)
        bands[key].append((center, median(volts)))
    return bands


def support(bands):
    # Weight each 10 mA band equally so a long idle plateau cannot dominate.
    pairs = [tuple(map(median, zip(*values))) for values in bands.values()]
    if len(pairs) < 4:
        raise ValueError("Need four stable 10 mA bands from one source")
    amps, volts = zip(*pairs)
    if max(amps) - min(amps) < MIN_SPAN_A - FIT_EPS:
        raise ValueError("Need at least 50 mA of observed current variation")
    return amps, volts


def max_error(bands, intercept, slope):
    return max(abs(v - intercept - slope * a) for band in bands.values() for a, v in band)


def fit(points, stats):
    """Estimate V(J1) = intercept - effective_ohms * I(R38)."""
    bands = stable_bands(points, stats)
    amps, volts = support(bands)
    slope, intercept = linear_regression(amps, volts)
    residual = max_error(bands, intercept, slope)
    if (
        slope > 0
        or not FIT_J1[0] - FIT_EPS <= intercept <= FIT_J1[1] + FIT_EPS
        or residual > MAX_RESIDUAL_V + FIT_EPS
    ):
        raise ValueError("Inconsistent load line, check source changes or non-linear droop")
    return {
        "bands": len(bands),
        "current_a": [min(amps), max(amps)],
        "intercept_v": intercept,
        "effective_ohm": -slope,
        "max_residual_v": residual,
    }


def validate(line, points, stats):
    """Check a second capture without refitting or expanding the fitted range."""
    bands = stable_bands(points, stats)
    amps, _ = support(bands)
    residual = max_error(bands, line["intercept_v"], -line["effective_ohm"])
    if residual > MAX_RESIDUAL_V + FIT_EPS:
        raise ValueError("Source fit missed the second run by more than 20 mV")
    low, high = line["current_a"]
    overlap = [max(low, min(amps)), min(high, max(amps))]
    if overlap[1] - overlap[0] < MIN_SPAN_A - FIT_EPS:
        raise ValueError("Need at least 50 mA of common support on both runs")
    return {"bands": len(bands), "common_current_a": overlap, "max_residual_v": residual}


def project(plant, current_range):
    """Report input targets separately from the U9 limits used by the load model."""
    low, high = current_range
    for row in r.screen(plant):
        result = {"plan": row["plan"], "model_boundary": row["status"]}
        if "completed_ms" in row:
            result["modeled_ms"] = row["completed_ms"]
        if row.get("min_tp3_v") is not None:
            # Only the requested workload after the dwell, never startup or inrush.
            peak = row["max_feed_a"]
            j1 = plant.j1 - plant.source_ohm * peak
            tp4 = j1 - plant.shunt_ohm * peak
            result.update(
                predicted_min_tp3_v=row["min_tp3_v"],
                predicted_feed_a=[row["min_feed_a"], peak],
                load_in_fit_range=low <= row["min_feed_a"] and peak <= high,
                predicted_min_j1_v=j1,
                predicted_min_tp4_v=tp4,
                within_input_targets=(j1 >= 4.75 and tp4 >= 4.50),
            )
        yield result


def predict(line, shunt_ohm, validation=None):
    """Detail for the stressed parts with the measured source."""
    plant = r.Plant(j1=line["intercept_v"], source_ohm=line["effective_ohm"], shunt_ohm=shunt_ohm)
    bounds = validation["common_current_a"] if validation else line["current_a"]
    return project(plant, bounds)


def outcome(row):
    """Each case gets one result. Never count extrapolated predictions as supported."""
    if row["model_boundary"] != "complete":
        return row["model_boundary"]
    if not row["load_in_fit_range"]:
        return "extrapolated"
    if not row["within_input_targets"]:
        return "input_outside_target"
    return "inside_screen"


def sweep(line, shunt_ohm, validation=None):
    """Keep all 108 combinations of non-source uncertainties per schedule."""
    bounds = validation["common_current_a"] if validation else line["current_a"]
    result = defaultdict(Counter)
    for plant in r.corners(voltages=(line["intercept_v"],)):
        cable = replace(plant, source_ohm=line["effective_ohm"], shunt_ohm=shunt_ohm)
        for row in project(cable, bounds):
            result[row["plan"]][outcome(row)] += 1
    return result


def fit_report(args, points, stats):
    line = fit(points, stats)
    report = {"source_fit": line}
    check = None
    if args.validate_on:
        other, counts = read_capture(args.validate_on, args.shunt_ohm, args.zero_uv)
        # Each usable run starts at sequence zero. Retiming or trimming
        # the end of the same log gives no new evidence.
        if all(replace(a, us=b.us) == b for a, b in zip(points, other)):
            raise ValueError("Use a different run to validate the source fit")
        check = validate(line, other, counts)
        report["second_run"] = check
    report["stressed_case"] = list(predict(line, args.shunt_ohm, check))
    report["conditional_sweep"] = sweep(line, args.shunt_ohm, check)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("--shunt-ohm", type=float, default=1.0)
    parser.add_argument("--zero-uv", type=float, default=0.0, help="measured zero-current offset")
    parser.add_argument("--fit-source", action="store_true", help="use one steady fixture source")
    parser.add_argument(
        "--validate-on", type=Path, help="cross-check fitted voltage against a separate capture"
    )
    args = parser.parse_args()
    if args.validate_on and not args.fit_source:
        parser.error("--validate-on requires --fit-source")
    r.check_board()
    try:
        points, stats = read_capture(args.capture, args.shunt_ohm, args.zero_uv)
        report = describe(points, stats)
        report.update(shunt_ohm=args.shunt_ohm, zero_uv=args.zero_uv)
        if args.fit_source:
            report.update(fit_report(args, points, stats))
        print(json.dumps(report, indent=2, allow_nan=False))
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
