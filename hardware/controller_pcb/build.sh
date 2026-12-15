#!/bin/sh
# Regenerate everything up to the placed, unrouted board.
#   ./build.sh          schematic -> rule check -> netlist -> placed board + .dsn
set -e
cd "$(dirname "$0")"
K="${KICAD_APP:-/opt/homebrew/Caskroom/kicad/10.0.7/KiCad/KiCad.app/Contents}"
PY="$K/Frameworks/Python.framework/Versions/Current/bin/python3"
mkdir -p build
python3 tools/gen_sch.py
"$K/MacOS/kicad-cli" sch erc --severity-all --exit-code-violations -o build/erc.rpt fan_controller.kicad_sch 2>/dev/null | tail -2
"$K/MacOS/kicad-cli" sch export netlist --format kicadsexpr -o build/fan_controller.net fan_controller.kicad_sch 2>/dev/null >/dev/null
"$PY" tools/gen_pcb.py place 2>/dev/null
"$PY" tools/gen_pcb.py dsn 2>/dev/null
