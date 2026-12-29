"""Complete Rev D release inventories. Also runs on CI without CAD packages."""

import hashlib
from pathlib import Path

PRINTS = (
    "case_base",
    "case_lid",
    "case_button",
    "case_button_short",
    "case_faceplate",
    "case_base_battery",
    "case_base_battery_long",
    "case_battery_shield",
    "fan_cable_tag",
    "sensor_holder",
)
# KiCad's file function and polarity must agree with the order filename.
PLOTS = {
    "B_Cu.gbl": ("Copper,L4,Bot", "Positive"),
    "B_Mask.gbs": ("Soldermask,Bot", "Negative"),
    "B_Paste.gbp": ("Paste,Bot", "Positive"),
    "B_Silkscreen.gbo": ("Legend,Bot", "Positive"),
    "Edge_Cuts.gm1": ("Profile,NP", None),
    "F_Cu.gtl": ("Copper,L1,Top", "Positive"),
    "F_Mask.gts": ("Soldermask,Top", "Negative"),
    "F_Paste.gtp": ("Paste,Top", "Positive"),
    "F_Silkscreen.gto": ("Legend,Top", "Positive"),
    "In1_Cu.g1": ("Copper,L2,Inr", "Positive"),
    "In2_Cu.g2": ("Copper,L3,Inr", "Positive"),
    "NPTH.drl": ("NonPlated,1,4,NPTH", None),
    "PTH.drl": ("Plated,1,4,PTH", None),
}
OUTPUTS = {
    "fab": {
        "assembly_bottom.pdf",
        "assembly_top.pdf",
        "fit_check.pdf",
        "schematic.pdf",
        "board_angle.png",
        "board_bottom.png",
        "board_top.png",
        "board_with_display.png",
        "bom_jlcpcb.csv",
        "cpl_jlcpcb.csv",
        "drc_report.txt",
        "erc_report.txt",
        "fan_controller.step",
        "fan_controller_battery.step",
        "fan_controller_with_display.step",
        "fan_controller_gerbers.zip",
        *(f"gerbers/fan_controller-{name}" for name in PLOTS),
    },
    "case": {
        *(f"{name}.{ext}" for name in PRINTS for ext in ("stl", "step")),
        "assembly.step",
        "assembly_battery.step",
        "assembly_battery_long.step",
        "case_extras_battery.step",
        "case_extras_battery_long.step",
        "case_extras_fitted.step",
        "case_extras_open.step",
        "case_back.png",
        "case_base_inside.png",
        "case_battery_cable_end.png",
        "case_battery_long_parts.png",
        "case_battery_parts.png",
        "case_cable_end.png",
        "case_closed.png",
        "case_open.png",
        "print_parts.png",
        "sensor_holder.png",
    },
}
# Leave local notes alone. Never silently publish beside an old order or print.
EXPORT_SUFFIXES = {".stp", ".step", ".stl", ".zip", ".csv", ".gbr", ".3mf"} | {
    Path(name).suffix for name in PLOTS
}


def check_destination(root, mode):
    folder = root / mode
    if folder.is_symlink():
        raise RuntimeError(f"Linked release directory {folder}")
    for path in folder.rglob("*"):
        if path.is_symlink():
            raise RuntimeError(f"Linked release entry {path}")
        name = path.relative_to(folder).as_posix()
        if name not in OUTPUTS[mode] and path.suffix.lower() in EXPORT_SUFFIXES:
            raise RuntimeError(f"Unexpected export {path}. Move it out of the release directory.")


def contents(root, mode, inputs):
    """Build the canonical inventory independently of the supplied checksum list."""
    check_destination(root, mode)
    digests = inputs.copy()
    for name in OUTPUTS[mode]:
        key = Path(mode) / name
        path = root / key
        if not path.is_file() or path.stat().st_size == 0:
            raise RuntimeError(f"Missing or empty export {path}")
        digests[key] = hashlib.sha256(path.read_bytes()).hexdigest()
    return "".join(f"{digest}  {path}\n" for path, digest in sorted(digests.items()))


def verify(root, mode, inputs):
    want = contents(root, mode, inputs).splitlines()
    got = (root / mode / "SHA256SUMS").read_text().splitlines()
    if got != want:
        missing = sorted(set(want) - set(got))
        paths = [line[66:] for line in missing]
        why = ", ".join(paths) if paths else "unexpected, duplicate or reordered entries"
        raise RuntimeError(f"Invalid {mode} manifest: {why}")
