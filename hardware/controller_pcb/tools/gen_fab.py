#!/usr/bin/env python3
"""Write the two spreadsheets JLCPCB's assembly order asks for.

  fab/bom_jlcpcb.csv   what to fit: one row per LCSC part number
  fab/cpl_jlcpcb.csv   where to fit it: one row per placed part

The parts list comes from design.py. Positions come from KiCad's own placement
export (build/pos.csv, written by fab.sh). Parts without an LCSC number, and
parts marked hand-solder, are left out of both files and listed on screen.
"""

import csv
import os
import re

import design

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.dirname(HERE)

# JLCPCB measures rotation from how the part sits in its reel, KiCad from its
# own footprint drawing. These are the long-standing community corrections
# (footprint name pattern -> degrees to add). They are a starting point: the
# pin-1 dots in JLCPCB's placement preview are the check that counts.
ROTATION_FIX = (
    (r"^SOT-23", 180),
    (r"^WSON-", 270),
    (r"^DFN-", 270),
)


def fitted():
    """Parts the factory places, and the ones it does not."""
    yes, no = [], []
    for p in design.PARTS:
        if p["ref"].startswith(design.NOT_IN_BOM):
            continue
        (yes if p["lcsc"] and p["note"] != "hand-solder" else no).append(p)
    return yes, no


def natural(ref):
    m = re.match(r"([A-Z]+)(\d+)", ref)
    return m.group(1), int(m.group(2))


def bom(parts):
    rows = {}
    for p in parts:
        key = p["lcsc"]
        row = rows.setdefault(key, {"values": [], "fp": p["fp"].split(":")[1], "refs": []})
        if row["fp"] != p["fp"].split(":")[1]:
            raise SystemExit(f"{p['ref']}: {key} is used with two different footprints")
        if p["value"] not in row["values"]:  # buttons share a part but not a label
            row["values"].append(p["value"])
        row["refs"].append(p["ref"])
    path = os.path.join(OUT, "fab", "bom_jlcpcb.csv")
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #"])
        for key, row in sorted(
            rows.items(), key=lambda kv: natural(sorted(kv[1]["refs"], key=natural)[0])
        ):
            w.writerow(
                [
                    " / ".join(row["values"]),
                    ",".join(sorted(row["refs"], key=natural)),
                    row["fp"],
                    key,
                ]
            )
    return len(rows)


def cpl(parts):
    want = {p["ref"] for p in parts}
    with open(os.path.join(OUT, "build", "pos.csv"), newline="") as f:
        placed = {r["Ref"]: r for r in csv.DictReader(f)}
    missing = sorted(want - set(placed), key=natural)
    if missing:
        raise SystemExit(f"no position exported for: {missing}")
    path = os.path.join(OUT, "fab", "cpl_jlcpcb.csv")
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
        for ref in sorted(want, key=natural):
            r = placed[ref]
            rot = float(r["Rot"])
            for pattern, add in ROTATION_FIX:
                if re.search(pattern, r["Package"]):
                    rot += add
                    break
            w.writerow(
                [
                    ref,
                    f"{float(r['PosX']):.3f}mm",
                    f"{float(r['PosY']):.3f}mm",
                    r["Side"].capitalize(),
                    f"{rot % 360:g}",
                ]
            )


if __name__ == "__main__":
    os.makedirs(os.path.join(OUT, "fab"), exist_ok=True)
    yes, no = fitted()
    lines = bom(yes)
    cpl(yes)
    print(f"factory fits {len(yes)} parts ({lines} BOM lines)")
    print(
        "you fit:",
        ", ".join(
            f"{p['ref']} ({p['value']})" for p in sorted(no, key=lambda p: natural(p["ref"]))
        ),
    )
