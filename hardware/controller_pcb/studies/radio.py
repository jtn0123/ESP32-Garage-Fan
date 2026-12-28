"""Optional 3D Meep experiment. A fixed dipole is a probe, not a model of the feed."""

import argparse
import csv
import hashlib
from itertools import product
import json
import math
from pathlib import Path
import tempfile

import meep as mp
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
CHANNELS = {1: 2412, 6: 2437, 11: 2462}
# Meep unit = 10 mm. Dimensionless frequency = f * length / c.
FREQ = [mhz / 29979.2458 for mhz in CHANNELS.values()]
V = mp.Vector3
BOX = (10, 10, 12)
MODELS = ("bare", "plates", "assembly", "no_wing")
MOUNTS = ("off", "standard", "deep")


def surfaces(region):
    for axis, span in enumerate(BOX):
        for sign in (-1, 1):
            size, center = list(BOX), [0.0] * 3
            size[axis] = 0
            center[axis] = sign * span / 2
            yield region(center=V(*center), size=V(*size), weight=sign)


def midpoint(ends):
    return [(a + b) / 2 for a, b in zip(ends[::2], ends[1::2])]


def scatterers(data, model, back, point, res):
    """Simple metal envelopes. No wiring, plastics or fine features."""

    def block(b, material=mp.metal):
        # A coarse Yee grid could miss a thin conductor entirely.
        size = [max((v - u) / 10, 1.01 / res) for u, v in zip(b[::2], b[1::2])]
        return mp.Block(size=V(*size), center=point(*midpoint(b)), material=material)

    if model == "bare":
        return
    if model != "plates":
        yield block(data["strip"], mp.Medium(epsilon=4.0))
        for b in data["caps"]:
            yield mp.Cylinder(
                axis=V(1, 0, 0),
                radius=(b[3] - b[2]) / 20,
                height=(b[1] - b[0]) / 10,
                center=point(*midpoint(b)),
                material=mp.metal,
            )
        for b in back["discs"]:
            yield mp.Cylinder(
                radius=(b[1] - b[0]) / 20,
                height=(b[5] - b[4]) / 10,
                center=point(*midpoint(b)),
                material=mp.metal,
            )
        for b in data["ports"]:
            yield block(b)
    for b in data["copper"]:
        yield block(b)
    yield block(data["shield"])
    if model != "no_wing":
        yield block(data["wing"])


def build(data, model, mount, axis, options):
    # An opposite horizontal current and reflected objects make the
    # tangential E field zero at z = 0 (infinite perfect conductor).
    x, y, z = midpoint(data["antenna"])
    back = data["backs"]["deep" if mount == "deep" else "standard"]
    wall = mount != "off"
    origin = back["wall"] if wall else z
    objects, sources = [], []
    for sign in ([1, -1] if wall else [1]):

        def point(a, b, c, s=sign):
            return V((a - 34.5) / 10, (b - 30.75) / 10, s * (c - origin) / 10)

        objects.extend(scatterers(data, model, back, point, options.resolution))
        pulse = mp.GaussianSource(frequency=FREQ[1], fwidth=0.06, cutoff=4)
        sources.append(
            mp.Source(
                pulse,
                component=mp.Ex if axis == "x" else mp.Ey,
                center=point(x, y + options.shift, z),
                amplitude=sign,
            )
        )
    pml = options.pml / 10
    sim = mp.Simulation(
        cell_size=V(*BOX) + V(1, 1, 1) * (2 * pml + 2),
        resolution=options.resolution,
        boundary_layers=[mp.PML(pml)],
        geometry=objects,
        sources=sources,
        symmetries=[mp.Mirror(mp.Z, phase=-1)] if wall else [],
    )
    return sim, z - origin if wall else None


def sample(sim, wall, post):
    n2f = sim.add_near2far(FREQ, *surfaces(mp.Near2FarRegion))
    flux = sim.add_flux(FREQ, *surfaces(mp.FluxRegion))
    sim.run(until_after_sources=post)
    # The reflected half of the full enclosing surface is fictitious.
    radiated = np.array(mp.get_fluxes(flux)) / (2 if wall else 1)
    if not np.all(np.isfinite(radiated) & (radiated > 0)):
        raise ValueError("Invalid radiated power")
    for elevation in (0, 30, 45, 60, 75):
        theta = math.radians(elevation)
        for azimuth in range(0, 360 if elevation else 1, 15):
            phi = math.radians(azimuth)
            unit = V(
                math.sin(theta) * math.cos(phi), math.sin(theta) * math.sin(phi), math.cos(theta)
            )
            fields = np.asarray(sim.get_farfield(n2f, 2000 * unit)).reshape((len(FREQ), 6))
            power = np.sum(np.abs(fields[:, :3]) ** 2, axis=1)
            if not np.all(np.isfinite(power) & (power > 0)):
                raise ValueError("Invalid field")
            for i, ch in enumerate(CHANNELS):
                yield (ch, elevation, azimuth, power[i], radiated[i])
    sim.reset_meep()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--resolution", type=int, default=6, choices=range(4, 17), help="cells per cm")
    p.add_argument("--model", choices=MODELS, nargs="+", default=["bare", "assembly"])
    p.add_argument("--mount", choices=MOUNTS, nargs="+", default=MOUNTS)
    p.add_argument("--axis", choices=["x", "y"], nargs="+", default=["x", "y"])
    p.add_argument("--shift", type=float, default=0, choices=[-4, 0, 4], help="source offset in mm")
    p.add_argument("--pml", type=int, default=35, choices=[35, 60], help="absorber thickness (mm)")
    p.add_argument("--post", type=int, default=160, choices=[160, 320], help="source-off time")
    p.add_argument("--output", type=Path, default=ROOT / "build" / "radio.csv")
    args = p.parse_args()
    data = json.loads((ROOT / "build" / "radio.json").read_text())
    if "studies/radio_geometry.py" not in data["sources"]:
        raise ValueError("Missing source hashes, rerun radio_geometry.py")
    for name, digest in data["sources"].items():
        if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != digest:
            raise ValueError("Stale geometry, rerun radio_geometry.py")
    mp.verbosity(0)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    # A long interrupted simulation should not replace an earlier result.
    with tempfile.TemporaryDirectory(dir=args.output.parent) as directory:
        result = Path(directory) / "simulation.csv"
        write_cases(result, data, args)
        result.replace(args.output)


def write_cases(result, data, args):
    with result.open("w", newline="") as f:
        out = csv.writer(f)
        out.writerow(
            (
                "cells_cm",
                "pml_mm",
                "post",
                "shift_mm",
                "model",
                "mount",
                "height_mm",
                "axis",
                "channel",
                "tilt_deg",
                "azimuth_deg",
                "field_sq",
                "radiated",
            )
        )
        for model, axis, mount in product(args.model, args.axis, args.mount):
            sim, h = build(data, model, mount, axis, args)
            print(model, mount, axis, "at", args.resolution, "cells/cm", flush=True)
            for row in sample(sim, h is not None, args.post):
                out.writerow(
                    (args.resolution, args.pml, args.post, args.shift, model, mount, h, axis, *row)
                )
            f.flush()


if __name__ == "__main__":
    main()
