"""Fail a private copy at several release steps. No real outputs are overwritten."""

import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import release

ROOT = Path(__file__).resolve().parents[1]

# Run the real CLI except at the fault under test. Symlink the resources and
# bundled Python from a private fake Contents folder, leaving KiCad untouched.
SHIM = """#!/bin/sh
set -eu
case "$FAIL_AT:$1 $2 ${3:-}" in
    "erc:sch erc "*) exit 42;;
    "drc:pcb drc "*) exit 43;;
    "revision:pcb export gerbers")
        "$REAL_CLI" "$@"
        plot=fab/gerbers/fan_controller-F_Cu.gtl
        sed '/TF.ProjectId/s/,D[*]/,C*/' "$plot" > build/previous.gtl
        mv build/previous.gtl "$plot"
        exit 0;;
    "rotate:pcb export pos")
        "$REAL_CLI" "$@"
        # The quoted U14 value itself contains a comma. Rotation is penultimate.
        awk 'BEGIN { FS=OFS="," } /^"U14",/ { $(NF-1)=13 } { print }' build/pos.csv > build/bad.csv
        mv build/bad.csv build/pos.csv
        exit 0;;
    "zip:pcb export pos")
        "$REAL_CLI" "$@"
        echo 'stale' >> fab/gerbers/fan_controller-B_Cu.gbl
        exit 0;;
    "step:pcb export step") exit 44;;
    "empty:pcb export step") exit 0;;
    "render:pcb render "*) exit 45;;
    "report:sch erc "*)
        for arg in "$@"; do
            if [ "$arg" = "build/erc.rpt" ]; then echo 'Found 1 violation' > "$arg"; exit 0; fi
        done
        exit 46;;
esac
exec "$REAL_CLI" "$@"
"""


def fingerprint(root):
    return {
        str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).digest()
        for p in root.rglob("*")
        if p.is_file() and p.relative_to(root).parts[0] != "build" and "__pycache__" not in p.parts
    }


def rollback(base):
    dest = base / "dest"
    stage = base / "stage"
    stage.mkdir()
    dest.mkdir()
    old_root = release.ROOT
    here = Path.cwd()
    try:
        os.chdir(stage)
        release.ROOT = dest
        (dest / "a").write_text("original")
        (dest / "c").mkdir()
        for name in ("a", "b", "c"):
            Path(name).write_text("new")
        try:
            release.publish([(n, n) for n in ("a", "b", "c")])
        except RuntimeError as err:
            if "Unexpected target" not in str(err):
                raise
        else:
            raise RuntimeError("Failed to exercise rollback")
        if (
            (dest / "a").read_text() != "original"
            or (dest / "b").exists()
            or not (dest / "c").is_dir()
        ):
            raise RuntimeError("Publication was only partially rolled back")
        print("Rollback restored both overwritten and previously absent files.", flush=True)
    finally:
        release.ROOT = old_root
        os.chdir(here)


def invalid_commands(root):
    before = fingerprint(root)
    for command in (
        ("tools/gen_case.py", "check"),
        ("tools/gen_case.py", "check", "bad.step", "battrey"),
        ("tools/gen_case.py", "check", "missing.step"),
        ("tools/gen_case.py", "inside"),
        ("tools/gen_sensor_holder.py", "picture"),
    ):
        result = subprocess.run(
            [sys.executable, *command], cwd=root, capture_output=True, text=True, timeout=60
        )
        if result.returncode == 0 or fingerprint(root) != before:
            raise RuntimeError(f"Invalid command accepted or changed files: {command}")
        if "missing.step" not in command and result.returncode != 2:
            raise RuntimeError(f"Expected usage error for {command}: {result.stderr[-500:]}")
    print("Invalid CAD commands and missing STEP rejected without writing exports.", flush=True)


def test():
    with TemporaryDirectory(prefix="fan-release-") as temp:
        base = Path(temp)
        rollback(base)
        root = base / "project"
        shutil.copytree(
            ROOT,
            root,
            ignore=shutil.ignore_patterns(
                "build", ".pio", "__pycache__", "logs", "case", "fab", "*.kicad_prl"
            ),
        )
        fake = base / "Contents"
        cli = fake / "MacOS/kicad-cli"
        cli.parent.mkdir(parents=True)
        cli.write_text(SHIM)
        cli.chmod(0o755)
        for item in ("SharedSupport", "Frameworks"):
            (fake / item).symlink_to(release.K / item)
        for name in (
            "case/case_lid.stl",
            "fab/fan_controller.step",
            "fab/fan_controller_gerbers.zip",
            "fab/board_top.png",
        ):
            path = root / name
            path.parent.mkdir(exist_ok=True)
            path.write_text("previous release")
        invalid_commands(root)
        # Catch random object IDs changing which power trace gets room
        # to widen, even if both results independently pass DRC.
        before = fingerprint(root)
        subprocess.run(
            [str(root / "route.sh")],
            cwd=base,
            env=dict(os.environ, CAD_PYTHON=sys.executable),
            check=True,
            timeout=240,
        )
        if before != fingerprint(root):
            raise RuntimeError("Saved session failed to reproduce the routed board exactly")
        print("Replayed the saved route byte-for-byte.", flush=True)
        for test, mode, expected in (
            ("erc", "build", "exited 42"),
            ("report", "route", "Unclean or incomplete KiCad check"),
            ("drc", "route", "exited 43"),
            ("stale", "fab", "Stale fan_controller.kicad_sch"),
            ("missing", "case", "Missing or empty"),
            ("revision", "fab", "Wrong board revision in fan_controller-F_Cu.gtl"),
            ("rotate", "fab", "Wrong assembly position or angle for U14"),
            ("zip", "fab", "Stale ZIP member fan_controller-B_Cu.gbl"),
            ("step", "fab", "exited 44"),
            ("empty", "fab", "Missing or empty fab/fan_controller.step"),
            ("render", "fab", "exited 45"),
        ):
            if test == "stale":
                (root / release.SCH).write_text("stale schematic")
            if test == "missing":
                (root / "3d/display_wing.step").unlink()
            env = dict(
                os.environ,
                REAL_CLI=str(release.CLI),
                KICAD_APP=str(fake),
                FAIL_AT=test,
                CAD_PYTHON=sys.executable,
            )
            before = fingerprint(root)
            run = subprocess.run(
                [str(root / (mode + ".sh"))],
                cwd=base,
                env=env,
                capture_output=True,
                text=True,
                timeout=240,
            )
            if run.returncode == 0 or expected not in run.stderr or before != fingerprint(root):
                raise RuntimeError(
                    f"{test} failed to preserve release or missed diagnostics\n{run.stderr[-1500:]}"
                )
            print(f"{test} rejected. Previous release unchanged.", flush=True)
            if test == "stale":
                shutil.copy2(ROOT / release.SCH, root)
            if test == "missing":
                shutil.copy2(ROOT / "3d/display_wing.step", root / "3d")


if __name__ == "__main__":
    subprocess.run([sys.executable, ROOT / "tests/order_files.py"], check=True, timeout=120)
    subprocess.run([sys.executable, ROOT / "tests/print_files.py"], check=True, timeout=120)
    test()
