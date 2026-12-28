#!/usr/bin/env python3
"""Write the two spreadsheets JLCPCB's assembly order asks for.

  fab/bom_jlcpcb.csv   what to fit: one row per LCSC part number
  fab/cpl_jlcpcb.csv   where to fit it: one row per placed part

The parts list comes from design.py. Positions come from KiCad's own placement
export (build/pos.csv, written by fab.sh). Parts without an LCSC number, and
parts marked hand-solder, are left out of both files and listed on screen.
"""

import csv
import math
import os
import re

import design

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.dirname(HERE)

# JLCPCB draws each part from its own library, whose zero angle and centre are not
# always KiCad's. This table says how each part differs: LCSC number -> (degrees to
# add, then x and y in mm from KiCad's origin to the part's centre, y up, with the
# footprint unrotated). Each row comes from laying the pads of the library's drawing
# for that exact number over KiCad's, pin by pin (Rev C, then Rev D additions).
# Use the part number. The same package can have different rotations. USBLC6 and
# TLV3011B are both SOT-23-6 and sit 90 degrees apart. Parts not listed agree.
# JLCPCB's placement preview is still the check that counts.
JLC_FIX = {
    "C7519": (270, 0, 0),  # U8: fan ESD protection
    "C2682144": (270, 0, 0),  # U5: translating AND
    "C962069": (180, 0, 0),  # U15: DCN pin 1 at lower right in the supplier drawing
    "C503431": (180, 0, 0),  # U14: fan interlock latch
    "C97502": (270, 0, 0),  # U7: two-line USB TVS
    "C895444": (270, 0, 0),  # U10: Type-C sink
    "C3235537": (180, 0, 0),  # U11: load switch
    "C20917": (180, 0, 0),  # Q3: charge request
    "C15127": (180, 0, 0),  # Q1, Q2: transistors
    "C20345920": (180, 0, 0),  # U4, U12: comparators
    "C15483": (270, 0, 0),  # U3: converter
    "C44639442": (270, 0, 0),  # U9: charger
    "C92489": (90, 0, 0),  # U6: barometer
    "C965840": (180, 0, 0),  # D3, D5: lights
    "C3013941": (0, 0, -2.55),  # U1: KiCad centres the module, JLCPCB its pads
    "C165948": (0, 0, 1.57),  # J2: USB-C
    "C46407": (0, 3.5, -1.35),  # J1: KiCad's origin is pin 1
}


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
        w = csv.writer(f, lineterminator="\n")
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
    want = {p["ref"]: JLC_FIX.get(p["lcsc"], (0, 0, 0)) for p in parts}
    with open(os.path.join(OUT, "build", "pos.csv"), newline="") as f:
        placed = {r["Ref"]: r for r in csv.DictReader(f)}
    missing = sorted(set(want) - set(placed), key=natural)
    if missing:
        raise SystemExit(f"no position exported for: {missing}")
    path = os.path.join(OUT, "fab", "cpl_jlcpcb.csv")
    with open(path, "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
        for ref in sorted(want, key=natural):
            r = placed[ref]
            turn, dx, dy = want[ref]
            rot = float(r["Rot"])
            c, n = math.cos(math.radians(rot)), math.sin(math.radians(rot))
            x = float(r["PosX"]) + dx * c - dy * n
            y = float(r["PosY"]) + dx * n + dy * c
            w.writerow(
                [
                    ref,
                    f"{x:.3f}mm",
                    f"{y:.3f}mm",
                    r["Side"].capitalize(),
                    f"{(rot + turn) % 360:g}",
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
