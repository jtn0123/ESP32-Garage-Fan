"""Generate in a clean staging directory. Publish only after every check succeeds.

The routed source, order package and enclosure are independent products.
"build" writes only an inspection copy under build/placement. "route"
recreates the placement and imports the checked session. A fresh autoroute
is an explicit option. Run fab and case on the exact saved routed board.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

import layout

ROOT = Path(__file__).resolve().parents[1]
K = Path(
    os.environ.get("KICAD_APP", "/opt/homebrew/Caskroom/kicad/10.0.7/KiCad/KiCad.app/Contents")
)
CLI = K / "MacOS/kicad-cli"
PY = K / "Frameworks/Python.framework/Versions/Current/bin/python3"
SCH = "fan_controller.kicad_sch"
BOARD = "fan_controller.kicad_pcb"
PROJECT = "fan_controller.kicad_pro"
SYMBOLS = ["fanctl.kicad_sym", "sym-lib-table"]
NET = "build/fan_controller.net"
SES = "build/fan_controller.ses"
FITTED = "build/fitted.kicad_pcb"
MODELS = set(layout.MODELS.values()) | {layout.WING_MODEL}


def require(path):
    path = Path(path)
    if not path.is_file() or path.stat().st_size == 0:
        raise RuntimeError(f"Missing or empty {path}")
    return path


def run(*args, out=None, quiet=False):
    result = subprocess.run(args, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if result.returncode:
        raise RuntimeError(
            f"{' '.join(map(str,args))} exited {result.returncode}\n{result.stdout[-1500:]}"
        )
    if not quiet:
        for line in result.stdout.splitlines():
            if not any(
                word in line
                for word in ("wxApp", "CTFont", "Fontconfig", "Adding duplicate image handler")
            ):
                print(line, flush=True)
    if out:
        require(out)


def kicad(*args, out):
    run(CLI, *args, out=out, quiet=True)


def clean_report(kind, report):
    """Accept the complete KiCad 10.0.7 report, ignoring blank lines and timestamps."""
    lines = [line.strip() for line in report.splitlines() if line.strip()]
    if kind == "drc":
        return (
            len(lines) >= 2
            and lines[0] == f"** Drc report for {BOARD} **"
            and lines[1].startswith("** Created on ")
            and lines[2:]
            == [
                "** Report includes: Errors, Warnings, Exclusions **",
                "** Found 0 DRC violations **",
                "** Found 0 unconnected pads **",
                "** Found 0 Footprint errors **",
                "** Ignored checks **",
                "- None",
                "** End of Report **",
            ]
        )
    return (
        kind == "erc"
        and bool(lines)
        and lines[0].startswith("ERC report (")
        and lines[1:]
        == [
            "Report includes: Errors, Warnings, Exclusions",
            "***** Sheet /",
            "** ERC messages: 0  Errors 0  Warnings 0",
            "** Ignored checks:",
            "- None",
        ]
    )


def checked_report(kind):
    path = Path("build") / (kind + ".rpt")
    if not clean_report(kind, require(path).read_text()):
        raise RuntimeError(f"Unclean or incomplete KiCad check in {path}")


def pcb(command, out=None):
    run(PY, "tools/gen_pcb.py", command, out=out)


def prepare(mode):
    Path("build").mkdir()
    for d in ("tools", "fanctl.pretty"):
        shutil.copytree(ROOT / d, d, ignore=shutil.ignore_patterns("__pycache__"))
    for f in (PROJECT, "fp-lib-table"):
        shutil.copy2(require(ROOT / f), f)
    run(sys.executable, "tools/gen_sch.py", out=SCH)
    if mode not in ("build", "route"):
        # Verify the checked-in inputs against their source before making a BOM.
        for name in (SCH, *SYMBOLS):
            if Path(name).read_bytes() != require(ROOT / name).read_bytes():
                raise RuntimeError(f"Stale {name}. Regenerate and review the routing.")
        shutil.copy2(require(ROOT / BOARD), BOARD)
        Path("3d").mkdir()
        for file in MODELS:
            shutil.copy2(require(ROOT / "3d" / file), "3d")
    kicad(
        "sch",
        "erc",
        "--severity-all",
        "--exit-code-violations",
        "-o",
        "build/erc.rpt",
        SCH,
        out="build/erc.rpt",
    )
    checked_report("erc")
    kicad("sch", "export", "netlist", "--format", "kicadsexpr", "-o", NET, SCH, out=NET)


def board_check():
    kicad(
        "pcb",
        "drc",
        "--severity-all",
        "--schematic-parity",
        "--exit-code-violations",
        "-o",
        "build/drc.rpt",
        BOARD,
        out="build/drc.rpt",
    )
    checked_report("drc")
    run(PY, "tools/board_data.py", out="build/footprints.json")
    for ref, row in json.loads(Path("build/footprints.json").read_text()).items():
        for model in row["model"]:
            path = model.replace("${KIPRJMOD}", str(ROOT)).replace(
                "${KICAD10_3DMODEL_DIR}", str(K / "SharedSupport/3dmodels")
            )
            require(path)


def route(mode, autoroute):
    pcb("place", out=BOARD)
    dsn = "build/fan_controller.dsn"
    rules = "build/fan_controller.rules"
    pcb("dsn", out=dsn)
    require(rules)
    if mode == "build":
        return [
            (item, "build/placement/" + Path(item).name)
            for item in [
                BOARD,
                SCH,
                PROJECT,
                "fp-lib-table",
                *SYMBOLS,
                dsn,
                rules,
                NET,
                "build/erc.rpt",
                "fanctl.pretty",
            ]
        ]
    if autoroute:
        if not os.environ.get("FREEROUTING_JAR"):
            raise ValueError("Set FREEROUTING_JAR for --autoroute")
        jar = require(Path(os.environ["FREEROUTING_JAR"]))
        run(
            "java",
            "-Xmx1800m",
            "-XX:ActiveProcessorCount=3",
            "-jar",
            jar,
            "-de",
            Path(dsn).resolve(),
            "-do",
            Path(SES).resolve(),
            "-dr",
            Path(rules).resolve(),
            "-mp",
            os.environ.get("PASSES", "40"),
            "-dct",
            "0",
            out=SES,
        )
    else:
        shutil.copy2(require(ROOT / "routing/rev_c.ses"), SES)
    pcb("ses")
    pcb("finish")
    board_check()
    return [
        (p, p)
        for p in (SCH, BOARD, *SYMBOLS, NET, dsn, rules, SES, "build/drc.rpt", "build/erc.rpt")
    ]


def step(src, dest):
    xy = f"{layout.OX+layout.LEFT:g}x{layout.OY+layout.TOP:g}mm"
    args = ["--user-origin", xy]
    kicad("pcb", "export", "step", "--subst-models", "--no-dnp", *args, "-o", dest, src, out=dest)
    aligned = Path("build/aligned.step")
    run(sys.executable, "tools/align_step.py", dest, aligned, out=aligned, quiet=True)
    os.replace(aligned, dest)


def picture(src, name, side="top", angle=None, zoom=0.8):
    view = ["--perspective", "--rotate", angle, "--zoom", str(zoom)] if angle else []
    kicad(
        "pcb",
        "render",
        "--side",
        side,
        "--quality",
        "high",
        "--background",
        "opaque",
        *view,
        "-w",
        "1600",
        "-h",
        "1100" if angle else "1450",
        "-o",
        name,
        src,
        out=name,
    )


def fab():
    checks = ["erc", "drc"]
    Path("fab/gerbers").mkdir(parents=True)
    for check in checks:
        shutil.copy2("build/" + check + ".rpt", "fab/" + check + "_report.txt")
    layers = "F.Cu,In1.Cu,In2.Cu,B.Cu,F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts"
    kicad(
        "pcb",
        "export",
        "gerbers",
        "-o",
        "fab/gerbers/",
        "--no-x2",
        "--no-netlist",
        "--subtract-soldermask",
        "--layers",
        layers,
        BOARD,
        out="fab/gerbers/fan_controller-F_Cu.gtl",
    )
    kicad(
        "pcb",
        "export",
        "drill",
        "-o",
        "fab/gerbers/",
        "--format",
        "excellon",
        "--excellon-separate-th",
        BOARD,
        out="fab/gerbers/fan_controller-PTH.drl",
    )
    with zipfile.ZipFile(
        "fab/fan_controller_gerbers.zip", "w", compression=zipfile.ZIP_DEFLATED
    ) as archive:
        for file in sorted(Path("fab/gerbers").iterdir()):
            if file.suffix == ".gbrjob":
                file.unlink()
            else:
                archive.write(require(file), file.name)
    kicad(
        "pcb",
        "export",
        "pos",
        "--format",
        "csv",
        "--units",
        "mm",
        "--side",
        "front",
        "-o",
        "build/pos.csv",
        BOARD,
        out="build/pos.csv",
    )
    run(sys.executable, "tools/gen_fab.py")
    run(sys.executable, "tools/check_copper.py")
    run(sys.executable, "tools/fit_sheet.py", out="fab/fit_check.pdf")
    kicad("sch", "export", "pdf", "-o", "fab/schematic.pdf", SCH, out="fab/schematic.pdf")
    for side, mask in (
        ("top", "F.Fab,F.SilkS,Edge.Cuts,Dwgs.User"),
        ("bottom", "B.Fab,B.SilkS,Edge.Cuts"),
    ):
        pdf = "fab/assembly_" + side + ".pdf"
        kicad(
            "pcb",
            "export",
            "pdf",
            "--mode-single",
            "--layers",
            mask,
            *(["--mirror"] if side == "bottom" else []),
            "-o",
            pdf,
            BOARD,
            out=pdf,
        )
    pcb("fitted", out=FITTED)
    bare = "build/bare.kicad_pcb"
    step(bare, "fab/fan_controller.step")
    step(FITTED, "fab/fan_controller_with_display.step")
    step("build/fitted_battery.kicad_pcb", "fab/fan_controller_battery.step")
    picture(bare, "fab/board_top.png")
    picture(bare, "fab/board_bottom.png", "bottom")
    picture(bare, "fab/board_angle.png", angle="-50,0,-25")
    picture(FITTED, "fab/board_with_display.png", angle="-50,0,-25")
    run(sys.executable, "tools/check_exports.py", "fab")
    return [("fab", "fab")]


def enclosure():
    run(sys.executable, "tools/gen_case.py", out="case/case_lid.stl")
    run(sys.executable, "tools/gen_sensor_holder.py", out="case/sensor_holder.stl")
    # The combined build must not accept an old display-only rendering
    # in place of a missing assembly export.
    for old in Path("build").glob("*.kicad_pcb"):
        old.unlink()
    pcb("fitted", out=FITTED)
    for key in ("fitted", "fitted_battery"):
        dest = f"build/{key}_origin.step"
        step(f"build/{key}.kicad_pcb", dest)
        run(
            sys.executable,
            "-u",
            "tools/gen_case.py",
            "check",
            dest,
            *(["battery"] if "battery" in key else []),
        )
    for suffix in ("", "_battery", "_battery_long"):
        step(f"build/cased{suffix}.kicad_pcb", f"case/assembly{suffix}.step")
    for source, file, angle in (
        ("cased", "closed", "-50,0,-25"),
        ("cased_open", "open", "-50,0,-25"),
        ("cased", "cable_end", "-78,0,0"),
        ("cased_battery", "battery_cable_end", "-76,0,0"),
    ):
        picture(f"build/{source}.kicad_pcb", f"case/case_{file}.png", angle=angle, zoom=0.75)
    picture("build/cased.kicad_pcb", "case/case_back.png", "bottom")
    for mode, file in (
        ("inside", "case_base_inside"),
        ("battery", "case_battery_parts"),
        ("long", "case_battery_long_parts"),
        ("kit", "print_parts"),
    ):
        run(sys.executable, "tools/gen_case.py", mode, f"case/{file}.png", out=f"case/{file}.png")
    run(
        sys.executable,
        "tools/gen_sensor_holder.py",
        "picture",
        "case/sensor_holder.png",
        out="case/sensor_holder.png",
    )
    run(sys.executable, "tools/check_exports.py", "case")
    return [("case", "case")]


def release_inputs():
    paths = [
        ROOT / f for f in (SCH, BOARD, PROJECT, *SYMBOLS, "fp-lib-table", "tools/requirements.txt")
    ]
    for subdir, pattern in (
        ("fanctl.pretty", "*.kicad_mod"),
        ("3d", "*.step"),
        ("tools", "*.py"),
        ("routing", "*.ses"),
    ):
        paths.extend((ROOT / subdir).glob(pattern))
    return {p.relative_to(ROOT): hashlib.sha256(require(p).read_bytes()).hexdigest() for p in paths}


def manifest(mode, inputs):
    """Tie each export to the exact inputs present at the start of the run."""
    folder = Path(mode)
    digests = inputs.copy()
    for path in folder.rglob("*"):
        if path.is_file():
            digests[path] = hashlib.sha256(require(path).read_bytes()).hexdigest()
    with (folder / "SHA256SUMS").open("w") as f:
        for path, digest in sorted(digests.items()):
            f.write(f"{digest}  {path}\n")


def publish(products):
    """Only replace generated files. Preserve other files and roll back on failure."""
    backup = Path("previous")
    changed = []
    try:
        for src, dst in products:
            src = Path(src)
            files = sorted(p for p in src.rglob("*") if p.is_file()) if src.is_dir() else [src]
            for file in files:
                require(file)
                key = Path(dst) / file.relative_to(src) if src.is_dir() else Path(dst)
                target = ROOT / key
                target.parent.mkdir(parents=True, exist_ok=True)
                last = None
                if target.exists():
                    if not target.is_file() or target.is_symlink():
                        raise RuntimeError(f"Unexpected target {target}")
                    last = backup / key
                    last.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(target, last)
                changed.append((target, last))
                os.replace(file, target)
    except BaseException:
        for target, last in reversed(changed):
            if last is None:
                target.unlink(missing_ok=True)
            else:
                os.replace(last, target)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("build", "route", "fab", "case"))
    parser.add_argument(
        "--autoroute",
        action="store_true",
        help="Use Freerouting instead of the reviewed session (route only)",
    )
    parser.add_argument(
        "--with-case",
        action="store_true",
        help="Validate and publish both packages together (fab only)",
    )
    args = parser.parse_args()
    if args.with_case and args.mode != "fab":
        parser.error("--with-case requires fab")
    if args.autoroute and args.mode != "route":
        parser.error("--autoroute requires route")
    if os.environ.get("FREEROUTING_JAR"):
        os.environ["FREEROUTING_JAR"] = str(Path(os.environ["FREEROUTING_JAR"]).resolve())
    # Keep two releases from interleaving their publish steps.
    import fcntl

    (ROOT / "build").mkdir(exist_ok=True)
    lock = (ROOT / "build/release.lock").open("a")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise RuntimeError("Another release is in progress") from None
    stage = Path(tempfile.mkdtemp(dir=ROOT / "build", prefix=args.mode + "-"))
    try:
        os.chdir(stage)
        inputs = release_inputs() if args.mode in ("fab", "case") else {}
        prepare(args.mode)
        if args.mode in ("build", "route"):
            products = route(args.mode, args.autoroute)
        else:
            board_check()
            run(sys.executable, "tools/check_exports.py", "models")
            products = fab() if args.mode == "fab" else enclosure()
            if args.with_case:
                products.extend(enclosure())
            if inputs != release_inputs():
                raise RuntimeError("Sources changed during the export. Run the release again.")
            for path, _ in products:
                manifest(path, inputs)
        publish(products)
    except BaseException:
        print(f"Generation failed. Diagnostics retained in {stage}", file=sys.stderr)
        raise
    else:
        print("Validated and published", args.mode)
        os.chdir(ROOT)
        shutil.rmtree(stage)
    finally:
        os.chdir(ROOT)
        lock.close()


if __name__ == "__main__":
    main()
