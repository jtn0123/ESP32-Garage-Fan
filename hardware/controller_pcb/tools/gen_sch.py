#!/usr/bin/env python3
"""Generate fan_controller.kicad_sch (and the project symbol library) from design.py.

Every pin gets a short wire stub and a net label, so connectivity is by name
rather than by drawn wire. Run, then `kicad-cli sch erc` checks the result.
"""

import copy
import os
import uuid

import design
import libsym
from sexpr import Str, dump, find, first

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.dirname(HERE)
PROJECT = "fan_controller"
NS = uuid.UUID("6f1d3c1e-0f0a-4a53-9d0e-66616e63746c")
ROOT = str(uuid.uuid5(NS, "root"))
STUB = 2.54
FONT = ["effects", ["font", ["size", "1.27", "1.27"]]]


def uid(*key):
    return Str(str(uuid.uuid5(NS, "/".join(map(str, key)))))


def num(v):
    s = f"{v:.4f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


# ------------------------------------------------------------ custom symbols
def box_symbol(name, left, right, desc, datasheet):
    """A plain rectangle with pins down each side. Pins: (number, name)."""
    rows = max(len(left), len(right))
    half_h = (rows + 1) * 2.54 / 2
    half_w = 10.16
    top = (rows - 1) * 2.54 / 2

    def prop(key, val, y, hide):
        p = ["property", Str(key), Str(val), ["at", "0", num(y), "0"]]
        if hide:
            p.append(["hide", "yes"])
        p.append(copy.deepcopy(FONT))
        return p

    pins = []
    for side, plist in (("L", left), ("R", right)):
        for i, (number, pname) in enumerate(plist):
            x = -(half_w + 2.54) if side == "L" else half_w + 2.54
            pins.append(
                [
                    "pin",
                    "passive",
                    "line",
                    ["at", num(x), num(top - i * 2.54), "0" if side == "L" else "180"],
                    ["length", "2.54"],
                    ["name", Str(pname), copy.deepcopy(FONT)],
                    ["number", Str(number), copy.deepcopy(FONT)],
                ]
            )
    return [
        "symbol",
        Str(name),
        ["pin_names", ["offset", "1.016"]],
        ["exclude_from_sim", "no"],
        ["in_bom", "yes"],
        ["on_board", "yes"],
        prop("Reference", "U", half_h + 1.27, False),
        prop("Value", name, -half_h - 1.27, False),
        prop("Footprint", "", 0, True),
        prop("Datasheet", datasheet, 0, True),
        prop("Description", desc, 0, True),
        [
            "symbol",
            Str(name + "_0_1"),
            [
                "rectangle",
                ["start", num(-half_w), num(half_h)],
                ["end", num(half_w), num(-half_h)],
                ["stroke", ["width", "0.254"], ["type", "default"]],
                ["fill", ["type", "background"]],
            ],
        ],
        ["symbol", Str(name + "_1_1")] + pins,
    ]


def matched_symbol(lib, original, name, footprint):
    """Retain the KiCad library symbol with the project's exact footprint filter."""
    sym = libsym.load(lib, original)
    sym[1] = Str(name)
    for unit in find(sym, "symbol"):
        unit[1] = Str(unit[1].replace(original + "_", name + "_", 1))
    for prop in find(sym, "property"):
        if prop[1] == "ki_fp_filters":
            prop[2] = Str(footprint)
    return sym


CUSTOM = {
    "EDLC": matched_symbol("Device", "C_Polarized", "EDLC", design.SUPERCAP),
    "Battery": matched_symbol(
        "Connector_Generic",
        "Conn_01x02",
        "Battery",
        "Connector_JST:JST_PH_S2B-PH-K_1x02_P2.00mm_Horizontal",
    ),
    "Thermistors": matched_symbol(
        "Connector_Generic", "Conn_01x03", "Thermistors", "fanctl:Pack_NTC_P2.0"
    ),
    "SN74LV1T08": box_symbol(
        "SN74LV1T08",
        [("1", "A"), ("2", "B"), ("3", "GND")],
        [("5", "VCC"), ("4", "Y")],
        "Single-supply level translating AND, SOT-23-5",
        "https://www.ti.com/lit/ds/symlink/sn74lv1t08.pdf",
    ),
    "74LVC1G74": box_symbol(
        "74LVC1G74",
        [("1", "CP"), ("2", "D"), ("6", "/RD"), ("7", "/SD")],
        [("8", "VCC"), ("5", "Q"), ("3", "/Q"), ("4", "GND")],
        "Positive-edge D flip-flop with asynchronous reset, VSSOP-8",
        "https://assets.nexperia.com/documents/data-sheet/74LVC1G74.pdf",
    ),
    "TPD2EUSB30": box_symbol(
        "TPD2EUSB30",
        [("1", "D+"), ("2", "D-")],
        [("3", "GND")],
        "Dual ground-referenced ESD protection",
        "https://www.ti.com/lit/ds/symlink/tpd2eusb30.pdf",
    ),
    "FUSB303B": box_symbol(
        "FUSB303B",
        [
            ("12", "VDD"),
            ("1", "CC1"),
            ("2", "CC2"),
            ("3", "PORT"),
            ("4", "VBUS_DET"),
            ("5", "ADDR"),
        ],
        [
            ("7", "OUT1"),
            ("8", "OUT2"),
            ("6", "OUT3"),
            ("9", "ID"),
            ("11", "EN_N"),
            ("10", "GND"),
        ],
        "Autonomous Type-C port controller, GPIO sink",
        "https://www.onsemi.com/pdf/datasheet/fusb303b-d.pdf",
    ),
    "TPS22917L": box_symbol(
        "TPS22917L",
        [("1", "VIN"), ("3", "/ON"), ("2", "GND")],
        [("6", "VOUT"), ("4", "CT"), ("5", "QOD")],
        "Active-low load switch, controlled rise",
        "https://www.ti.com/lit/ds/symlink/tps22917.pdf",
    ),
    "BQ25186DLH": box_symbol(
        "BQ25186DLH",
        [
            ("10", "IN"),
            ("4", "/CE"),
            ("8", "SCL"),
            ("7", "SDA"),
            ("9", "/INT"),
            ("3", "/PG"),
        ],
        [("1", "SYS"), ("2", "BAT"), ("6", "TS/MR"), ("5", "GND"), ("11", "EP")],
        "I2C 1 A linear Li-ion charger with power path, WSON-10",
        "https://www.ti.com/lit/ds/symlink/bq25186.pdf",
    ),
    "TPS2553DRV": box_symbol(
        "TPS2553DRV",
        [("6", "IN"), ("4", "EN"), ("2", "ILIM"), ("5", "GND"), ("7", "EP")],
        [("1", "OUT"), ("3", "FAULT")],
        "Adjustable current-limited power switch, active-high enable, WSON-6",
        "https://www.ti.com/lit/ds/symlink/tps2553.pdf",
    ),
    "TLV3011B": box_symbol(
        "TLV3011B",
        [("3", "IN+"), ("4", "IN-"), ("5", "REF")],
        [("6", "V+"), ("1", "OUT"), ("2", "V-")],
        "Open-drain comparator with 1.242 V reference, output off during power-up, SOT-23-6",
        "https://www.ti.com/lit/ds/symlink/tlv3011b.pdf",
    ),
    "TPS63020DSJ": box_symbol(
        "TPS63020DSJ",
        [
            ("10", "VIN"),
            ("11", "VIN"),
            ("1", "VINA"),
            ("12", "EN"),
            ("13", "PS/SYNC"),
            ("2", "GND"),
            ("15", "PGND"),
        ],
        [
            ("8", "L1"),
            ("9", "L1"),
            ("6", "L2"),
            ("7", "L2"),
            ("4", "VOUT"),
            ("5", "VOUT"),
            ("3", "FB"),
            ("14", "PG"),
        ],
        "Buck-boost converter, 4 A switches, adjustable output, VSON-14 (DSJ)",
        "https://www.ti.com/lit/ds/symlink/tps63020.pdf",
    ),
}


def get_symbol(lib_id):
    lib, name = lib_id.split(":")
    if lib == "fanctl":
        return copy.deepcopy(CUSTOM[name])
    return libsym.load(lib, name)


# -------------------------------------------------------------- sheet items
class Sheet:
    def __init__(self):
        self.items = []
        self.lib = {}
        self.n = 0

    def key(self):
        self.n += 1
        return self.n

    def wire(self, x1, y1, x2, y2):
        self.items.append(
            [
                "wire",
                ["pts", ["xy", num(x1), num(y1)], ["xy", num(x2), num(y2)]],
                ["stroke", ["width", "0"], ["type", "default"]],
                ["uuid", uid("w", self.key())],
            ]
        )

    def label(self, net, x, y, rot, just):
        self.items.append(
            [
                "label",
                Str(net),
                ["at", num(x), num(y), str(rot)],
                [
                    "effects",
                    ["font", ["size", "1.27", "1.27"]],
                    ["justify", just, "bottom"],
                ],
                ["uuid", uid("l", self.key())],
            ]
        )

    def no_connect(self, x, y):
        self.items.append(["no_connect", ["at", num(x), num(y)], ["uuid", uid("nc", self.key())]])

    def text(self, s, x, y, size=2.5):
        self.items.append(
            [
                "text",
                Str(s),
                ["exclude_from_sim", "no"],
                ["at", num(x), num(y), "0"],
                [
                    "effects",
                    ["font", ["size", num(size), num(size)], ["bold", "yes"]],
                    ["justify", "left", "bottom"],
                ],
                ["uuid", uid("t", self.key())],
            ]
        )

    def place(self, ref, lib_id, value, x, y, fields, nets, horizontal_labels):
        if lib_id not in self.lib:
            sym = get_symbol(lib_id)
            sym[1] = Str(lib_id)
            self.lib[lib_id] = sym
        sym = self.lib[lib_id]
        pins = libsym.pins(sym)
        inst = [
            "symbol",
            ["lib_id", Str(lib_id)],
            ["at", num(x), num(y), "0"],
            ["unit", "1"],
            ["exclude_from_sim", "no"],
            ["in_bom", "no" if ref.startswith(design.NOT_IN_BOM) else "yes"],
            ["on_board", "yes"],
            ["dnp", "no"],
            ["uuid", uid("sym", ref)],
        ]
        values = {"Reference": ref, "Value": value, **fields}
        for p in find(sym, "property"):
            if p[1].startswith("ki_"):  # library search hints, not instance fields
                continue
            q = copy.deepcopy(p)
            if q[1] in values:
                q[2] = Str(values.pop(q[1]))
            at = first(q, "at")
            at[1], at[2] = num(x + float(at[1])), num(y - float(at[2]))
            # The library places values vertically on the resistor itself.
            # Include the full tolerance without obscuring the next net label.
            if lib_id == "Device:R" and q[1] in ("Reference", "Value"):
                at[1:] = [num(x + 2.54), num(y + (-1.27 if q[1] == "Reference" else 1.27)), "0"]
                q[q.index(first(q, "effects"))] = copy.deepcopy(FONT) + [["justify", "left"]]
            inst.append(q)
        for k, v in values.items():
            inst.append(
                [
                    "property",
                    Str(k),
                    Str(v),
                    ["at", num(x), num(y), "0"],
                    ["hide", "yes"],
                    copy.deepcopy(FONT),
                ]
            )
        seen = {}
        for number, name, px, py, ang, _etype, _unit in pins:
            inst.append(["pin", Str(number), ["uuid", uid("pin", ref, number)]])
            net = nets.get(number, nets.get(name))
            if net is None:
                raise SystemExit(f"{ref}: pin {number} ({name}) has no net")
            ex, ey = round(x + px, 4), round(y - py, 4)
            if (ex, ey) in seen:
                if seen[(ex, ey)] != net:
                    raise SystemExit(f"{ref}: stacked pins at {ex},{ey} disagree")
                continue
            seen[(ex, ey)] = net
            if net == design.NC:
                self.no_connect(ex, ey)
                continue
            dx, dy = {0: (-1, 0), 180: (1, 0), 90: (0, 1), 270: (0, -1)}[ang]
            tx, ty = ex + dx * STUB, ey + dy * STUB
            self.wire(ex, ey, tx, ty)
            if dx:
                self.label(net, tx, ty, 180 if dx < 0 else 0, "right" if dx < 0 else "left")
            elif horizontal_labels:
                self.label(net, tx, ty, 0, "left")
            else:
                self.label(net, tx, ty, 90 if dy < 0 else 270, "left" if dy < 0 else "right")
        unused = set(nets) - {p[0] for p in pins} - {p[1] for p in pins}
        if unused:
            raise SystemExit(f"{ref}: net map names pins the symbol lacks: {sorted(unused)}")
        inst.append(
            [
                "instances",
                [
                    "project",
                    Str(PROJECT),
                    ["path", Str("/" + ROOT), ["reference", Str(ref)], ["unit", "1"]],
                ],
            ]
        )
        self.items.append(inst)


def build():
    sh = Sheet()
    cursor = {}
    for g, (origin, title, _per_row, _flow) in design.GROUPS.items():
        sh.text(title, origin[0], origin[1] - 5)
        cursor[g] = 0
    for p in design.PARTS:
        (gx, gy), _title, per_row, (fx, fy) = design.GROUPS[p["group"]]
        sym_pins = libsym.pins(get_symbol(p["sym"]))
        if p["at"]:
            x, y = gx + p["at"][0], gy + p["at"][1]
        else:
            sideways = any(pp[4] in (0, 180) for pp in sym_pins)
            slots = 2 if sideways else 1
            pitch = design.FLOW_PITCH.get(p["group"], 22.86)
            col = cursor[p["group"]] % per_row
            if col + slots > per_row and col:
                cursor[p["group"]] += per_row - col
                col = 0
            row = cursor[p["group"]] // per_row
            x = gx + fx + col * pitch + (pitch / 2 if sideways else 0)
            # Long vertical net labels under the test pads need extra height.
            y = gy + fy + row * (25.4 if p["group"] == "test" else 17.78)
            cursor[p["group"]] += slots
        x, y = round(x / 1.27) * 1.27, round(y / 1.27) * 1.27
        fields = {"Footprint": p["fp"]}
        if p["lcsc"]:
            fields["LCSC"] = p["lcsc"]
        if p["note"]:
            fields["Assembly"] = p["note"]
        sh.place(
            p["ref"],
            p["sym"],
            p["value"],
            x,
            y,
            fields,
            p["nets"],
            horizontal_labels=len(sym_pins) == 2,
        )
    # supply markers for the electrical rule check
    fx, fy = design.FLAGS_AT
    sh.text("SUPPLY MARKERS (rule check only)", fx, fy - 5)
    for i, net in enumerate(design.POWER_FLAGS):
        sh.place(
            f"#FLG{i + 1:02d}",
            "power:PWR_FLAG",
            "PWR_FLAG",
            fx + 5.08 + i * 12.7,
            fy + 2.54,
            {},
            {"1": net},
            horizontal_labels=False,
        )

    sh.text(f"REV {design.REV}  /  BENCH PROTOTYPE", 447, 20)
    for i, line in enumerate(
        (
            "Fan feeds 5 V into J1. Never connect to a computer.",
            "J2 cold start needs 5 V USB-C advertising 1.5 A or 3 A.",
            "Keep J6 and J7 empty for the first build.",
            "Keep IO6, IO7, IO16 and IO17 low throughout bring-up.",
            "Confirm TP9 high and TP5 low before connecting the fan.",
            "Use only the S3 pin map. The Feather build is incompatible.",
            "J7 pack harness, fitted separately after qualification",
            "1 to 2   10k B3977 NTC in parallel with 120k 1%.",
            "3 to 2   second independent 10k B3977 NTC.",
            "Both probes attach to the pack. Never bridge IN and SYS.",
        )
    ):
        sh.text(line, 447, 30 + i * 6, 1.65)
    sh.text("SERVICE  /  ISOLATE ALL SOURCES", 452, 316)
    for i, line in enumerate(
        (
            "Verify polarity across BOTH capacitors.",
            "100 ohms from VRES to MID and a second",
            "100 ohms from MID to GND at the same time.",
            "Check each voltage again after rebound.",
            "Never jumper IN to SYS. See the bench limits.",
        )
    ):
        sh.text(line, 452, 326 + i * 6, 1.65)
    doc = [
        "kicad_sch",
        ["version", "20260306"],
        ["generator", Str("fan_controller_gen")],
        ["generator_version", Str("10.0")],
        ["uuid", Str(ROOT)],
        ["paper", Str("A2")],
        [
            "title_block",
            ["title", Str("Garage fan controller")],
            ["rev", Str(design.REV)],
            [
                "comment",
                "1",
                Str("Source of record is tools/design.py and tools/gen_sch.py"),
            ],
        ],
        ["lib_symbols"] + list(sh.lib.values()),
    ]
    doc += sh.items
    doc.append(["sheet_instances", ["path", Str("/"), ["page", Str("1")]]])
    doc.append(["embedded_fonts", "no"])
    with open(os.path.join(OUT, PROJECT + ".kicad_sch"), "w") as f:
        f.write(dump(doc) + "\n")

    lib = [
        "kicad_symbol_lib",
        ["version", "20251024"],
        ["generator", Str("fan_controller_gen")],
        ["generator_version", Str("10.0")],
    ] + [copy.deepcopy(s) for s in CUSTOM.values()]
    with open(os.path.join(OUT, "fanctl.kicad_sym"), "w") as f:
        f.write(dump(lib) + "\n")
    with open(os.path.join(OUT, "sym-lib-table"), "w") as f:
        f.write(
            '(sym_lib_table\n\t(version 7)\n\t(lib (name "fanctl")(type "KiCad")'
            '(uri "${KIPRJMOD}/fanctl.kicad_sym")(options "")'
            '(descr "Parts KiCad does not ship"))\n)\n'
        )
    print(f"{len(design.PARTS)} parts, {len(sh.items)} sheet items")


if __name__ == "__main__":
    build()
