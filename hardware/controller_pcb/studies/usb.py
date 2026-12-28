"""Odd mode of two opposite straight copper traces above the return plane.

Distances in mm. Solve electrostatic energy twice, with actual dielectric
constants and in vacuum. An isolated, infinitely thin pair tests the solver.
"""

import csv
import math
from pathlib import Path
import sys

import numpy as np
from scipy.constants import c, epsilon_0
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve
from scipy.special import ellipk
import shapely as sh

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import check_copper as copper
import layout

# Outer dielectric height from JLCPCB JLC04161H tables, then relative permittivity.
STACKS = {
    "1080A": (0.084 + 0.0764, 3.91),
    "7628": (0.2104, 4.4),
    "3313": (0.0994, 4.1),
    "1080": (0.0764, 3.91),
}


def mesh(stops, step, extent):
    """Include all interfaces exactly. Grade towards corners and out to the box."""
    nodes = [stops[0]]
    for a, b in zip(stops, stops[1:]):
        # cosine grid, refined at both copper edges
        n = math.ceil(math.pi * (b - a) / (2 * step))
        nodes.extend(a + 0.5 * (b - a) * (1 - np.cos(np.pi * np.arange(1, n + 1) / n)))
        nodes[-1] = b
    d = step * 0.1
    while nodes[-1] < extent:
        nodes.append(nodes[-1] + d)
        d *= 1.08
    return np.array(nodes)


def capacitance(x, y, er, ground, metal):
    """Linear triangle energy with each cell split along a diagonal."""
    dx, dy = np.diff(x)[None, :], np.diff(y)[:, None]
    nx, ny = len(x), len(y)
    # Dielectric-weighted conductances on horizontal and vertical edges.
    ex = er * dy / (2 * dx)
    ey = er * dx / (2 * dy)
    gx = np.pad(ex, ((0, 1), (0, 0))) + np.pad(ex, ((1, 0), (0, 0)))
    gy = np.pad(ey, ((0, 0), (0, 1))) + np.pad(ey, ((0, 0), (1, 0)))
    ids = np.arange(nx * ny).reshape(ny, nx)
    i = np.r_[ids[:, :-1].ravel(), ids[:-1, :].ravel()]
    j = i + np.repeat([1, nx], [gx.size, gy.size])
    w = np.r_[gx.ravel(), gy.ravel()]
    a = coo_matrix(
        (np.r_[w, w, -w, -w], (np.r_[i, j, i, j], np.r_[i, j, j, i])), shape=(ids.size, ids.size)
    ).tocsr()
    v = metal.ravel().astype(float)
    free = ~(ground | metal).ravel()
    v[free] = spsolve(a[free, :][:, free], -(a @ v)[free])
    charge = epsilon_0 * np.sum(w * (v[i] - v[j]) ** 2)
    if not (0 < charge < math.inf):
        raise ValueError("Invalid electrostatic solution")
    return charge


def solve(stack, width=0.2, gap=0.25, step=0.005, extent=3, mask=True):
    """Fixed 0.45 mm centre pitch. gap is lateral clearance to a ground pour."""
    if not (0 < width < 0.45 and 0 < step <= extent) or (gap is not None and gap <= 0):
        raise ValueError("Invalid cross-section or mesh dimensions")
    isolated = stack == "air"
    h, k = (0, 1) if isolated else STACKS[stack]
    a, b = (0.45 - width) / 2, (0.45 + width) / 2
    side = b + gap if gap is not None and not isolated else math.inf
    t = 0 if isolated else 0.035
    x = mesh([0, a, b] + ([] if math.isinf(side) else [side]), step, extent)
    y = mesh([0] if isolated else [-h, 0, 0.03048, t, t + 0.01524], step, extent)
    X, Y = np.meshgrid(x, y)
    metal = (X >= a) & (X <= b) & (Y >= 0) & (Y <= t)
    grounded = (X == 0) | ((X >= side) & (Y >= 0) & (Y <= t))
    if not isolated:
        grounded |= Y == -h
    xx, yy = np.meshgrid((x[1:] + x[:-1]) / 2, (y[1:] + y[:-1]) / 2)
    air = capacitance(x, y, 1, grounded, metal)
    if isolated:
        # Symmetry above and below the zero-thickness strips.
        return 1 / (c * air)
    cover = (((xx > a) & (xx < b)) | (xx > side)) & (yy < t + 0.01524)
    er = np.where(yy < 0, k, np.where(mask & ((yy < 0.03048) | cover), 3.8, 1))
    actual = capacitance(x, y, er, grounded, metal)
    return 2 / (c * math.sqrt(actual * air))


def exact(width=0.2):
    m = ((0.45 - width) / (0.45 + width)) ** 2
    return ellipk(m) / ellipk(1 - m) / (c * epsilon_0)


def verify_layout():
    # Cross-sections on the straight run. The rest of the trace, fanouts,
    # bends and pad discontinuities need a separate signal integrity check.
    x = layout.OX + layout.LEFT + 56.925
    top = copper.layer(".gtl")
    plane = copper.layer(".g1")
    for offset in (35.5, 38.5, 41.5):
        y = -layout.OY - layout.TOP - offset
        cut = sh.LineString([(x - 1, y), (x + 1, y)])
        parts = sorted(
            (s.bounds[0] - x, s.bounds[2] - x) for s in sh.get_parts(top.intersection(cut))
        )
        expected = [(-1, -0.575), (-0.325, -0.125), (0.125, 0.325), (0.575, 1)]
        if len(parts) != 4 or not np.allclose(parts, expected, atol=0.001) or not plane.covers(cut):
            raise ValueError(f"Review cross-section and return plane at y={offset}")


def validate():
    for width in (0.17, 0.20):
        if abs(solve("air", width, extent=20) / exact(width) - 1) > 0.005:
            raise ValueError("Vacuum two-strip control differs by over 0.5%")
    for name, width in [(s, 0.20) for s in STACKS] + [("3313", 0.17)]:
        nominal = solve(name, width)
        fine = solve(name, width, step=0.003, extent=6)
        if abs(nominal - fine) > 0.15:
            raise ValueError(f"{name}: review grid convergence")


def main():
    verify_layout()
    validate()
    path = Path("build/usb.csv")
    path.parent.mkdir(exist_ok=True)
    with path.open("w", newline="") as stream:
        out = csv.writer(stream)
        out.writerow(
            ("stack", "height_mm", "er", "width_mm", "gap_mm", "pour_clearance_mm", "ohms")
        )
        for name, (h, k) in STACKS.items():
            for width in (0.16, 0.17, 0.18, 0.19, 0.20, 0.21):
                for side in (0.25, None):
                    z = solve(name, width, side)
                    out.writerow((name, h, k, width, 0.45 - width, side, z))
                    if side and width in (0.17, 0.20):
                        print(f"{name}: {width:.2f} mm, {z:.1f} ohms")


if __name__ == "__main__":
    main()
