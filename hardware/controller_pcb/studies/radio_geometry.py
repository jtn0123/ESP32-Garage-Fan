"""Read the assembled STEP envelopes for the optional steel-wall study."""

import hashlib
import json
from pathlib import Path
import sys

import cadquery as cq

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import layout

ROOT = Path(__file__).resolve().parents[1]


def bounds(solid):
    """Millimetres from the PCB's top left, cable edge at positive Y."""
    b = solid.BoundingBox()
    return [round(x, 4) for x in (b.xmin, b.xmax, -b.ymax, -b.ymin, b.zmin, b.zmax)]


def solids_of(parts, width, count):
    (selected,) = [
        p for p in parts if abs(p.BoundingBox().xlen - width) < 0.01 and len(p.Solids()) == count
    ]
    return selected.Solids()


def read_data():
    sources = {
        name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
        for name in ("tools/layout.py", "studies/radio_geometry.py")
    }

    def load(file):
        path = ROOT / file
        sources[file] = hashlib.sha256(path.read_bytes()).hexdigest()
        return cq.importers.importStep(str(path)).val()

    # Use unique envelopes, not an exporter's ordering of children.
    parts = list(load("fab/fan_controller_with_display.step"))
    module = solids_of(parts, 20.5, 3)
    antenna = max(module, key=lambda s: s.BoundingBox().xmin)
    wing = max(solids_of(parts, 61.654, 12), key=lambda s: s.BoundingBox().xlen)
    can_bodies = [
        max(p.Solids(), key=lambda s: s.Volume())
        for p in parts
        if abs(p.BoundingBox().xlen - 22.3) < 0.01 and len(p.Solids()) == 4
    ]
    if len(can_bodies) != 2:
        raise ValueError("Need both capacitor bodies")
    (board,) = solids_of(parts, 69.0, 1)
    _, xmax, _, ymax, _, _ = bounds(board)
    x0, _, x1, y1 = layout.ANTENNA_KEEPOUT
    stop, end = x0 - layout.LEFT, y1 - layout.TOP
    if (
        x1 != layout.RIGHT
        or xmax != layout.RIGHT - layout.LEFT
        or ymax != layout.BOTTOM - layout.TOP
    ):
        raise ValueError("Review the antenna cutout and board outline")
    margin = layout.POUR_MARGIN
    backs = {}
    for name, suffix, extra in (("standard", "", "fitted"), ("deep", "_battery", "battery")):
        base = load(f"case/case_base{suffix}.step")
        accessories = load(f"case/case_extras_{extra}.step")
        discs = [bounds(d) for d in accessories.Solids() if abs(d.BoundingBox().xlen - 10) < 0.01]
        if len(discs) != 6:
            raise ValueError("Expected six magnet envelopes")
        backs[name] = {"wall": round(base.BoundingBox().zmin, 4), "discs": discs}
    return {
        "antenna": bounds(antenna),
        "shield": bounds(max(module, key=lambda s: s.BoundingBox().zmax)),
        "wing": bounds(wing),
        "caps": [bounds(c) for c in can_bodies],
        "ports": [
            bounds(max(solids_of(parts, w, n), key=lambda s: s.Volume()))
            for w, n in [(14.4, 12), (8.94, 8)]
        ],
        # Approximate conductors, not discrete traces. Preserve the copper-free strip.
        "copper": [
            [margin, stop, margin, ymax - margin, -1.6, 0],
            [stop, xmax - margin, end, ymax - margin, -1.6, 0],
        ],
        "strip": [stop, xmax, 0, end, -1.6, 0],
        "backs": backs,
        "sources": sources,
    }


if __name__ == "__main__":
    out = ROOT / "build" / "radio.json"
    data = read_data()
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(data, indent=2) + "\n")
    print("Recorded antenna and surrounding bodies in", out)
