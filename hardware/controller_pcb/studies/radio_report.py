"""Compare wall depths for the same channel, direction and dipole orientation."""

import csv
import math
from pathlib import Path
import statistics
import sys

GRID = {
    (ch, tilt, az)
    for ch in (1, 6, 11)
    for tilt in (0, 30, 45, 60, 75)
    for az in range(0, 360 if tilt else 1, 15)
}


def db(ratio):
    return 10 * math.log10(ratio)


def read(path):
    groups = {}
    heights, flux = {}, {}
    with path.open(newline="") as f:
        for row in csv.DictReader(f):
            key = tuple(row[k] for k in ("cells_cm", "pml_mm", "post", "shift_mm", "model", "axis"))
            point = tuple(int(row[k]) for k in ("channel", "tilt_deg", "azimuth_deg"))
            mount = row["mount"]
            group = groups.setdefault(key, {}).setdefault(mount, {})
            height = float(row["height_mm"] or 0)
            field, power = float(row["field_sq"]), float(row["radiated"])
            if point in group or not (0 < field < math.inf and 0 < power < math.inf):
                raise ValueError(f"Duplicate or invalid result at {key}, {mount}, {point}")
            if heights.setdefault(mount, height) != height:
                raise ValueError(f"Inconsistent height for {mount}")
            if flux.setdefault((key, mount, point[0]), power) != power:
                raise ValueError(f"Inconsistent total power at {key}, {mount}")
            group[point] = field, power, height
    if not groups:
        raise ValueError(f"No radio measurements in {path}")
    return groups


def image_error(mounts):
    # Horizontal current above a perfect conductor. Its reflected image has
    # opposite sign. Compare with an isolated dipole at fixed drive current.
    errors = []
    for mount in ("standard", "deep"):
        for point, (field, _, h) in mounts[mount].items():
            ch, tilt, _ = point
            mhz = 2407 + 5 * ch
            phase = 2 * math.pi * h * mhz / 299792.458 * math.cos(math.radians(tilt))
            expected = 4 * math.sin(phase) ** 2
            errors.append(abs(db(field / mounts["off"][point][0] / expected)))
    if max(errors) > 0.1:
        raise ValueError(f"Bare dipole control misses by {max(errors):.3f} dB")
    return max(errors)


def difference(mounts):
    if not {"standard", "deep"} <= mounts.keys() or any(
        rows.keys() != GRID for rows in mounts.values()
    ):
        raise ValueError("Incomplete set of channels, angles or mounts")
    for point in sorted(GRID):
        a, pa, ha = mounts["standard"][point]
        b, pb, hb = mounts["deep"][point]
        if not (0 < ha < hb < math.inf):
            raise ValueError("Invalid wall position")
        # Return the change in angular pattern at equal radiated power
        # and, separately, the change at fixed point-source current.
        yield point, db((b / pb) / (a / pa)), db(b / a)


def summarize(path):
    for key, mounts in read(path).items():
        data = list(difference(mounts))
        if key[-2] == "bare" and "off" not in mounts:
            raise ValueError("Bare dipoles require an off-wall reference")
        error = image_error(mounts) if key[-2] == "bare" else None
        for i, basis in enumerate(("equal_power", "fixed_current"), 1):
            values = [r[i] for r in data]
            front = next(r[i] for r in data if r[0] == (6, 0, 0))
            yield (
                *key,
                basis,
                len(values),
                min(values),
                statistics.median(values),
                max(values),
                front,
                sum(v > 0 for v in values),
                error,
            )


if __name__ == "__main__":
    if not sys.argv[1:]:
        raise SystemExit("Usage: python radio_report.py results.csv [more.csv ...]")
    rows = [row for arg in sys.argv[1:] for row in summarize(Path(arg))]
    writer = csv.writer(sys.stdout)
    writer.writerow(
        (
            "cells_cm",
            "pml_mm",
            "post",
            "shift_mm",
            "model",
            "axis",
            "basis",
            "directions_x_channels",
            "low_db",
            "median_db",
            "high_db",
            "front_ch6_db",
            "positive",
            "control_max_error_db",
        )
    )
    writer.writerows(rows)
