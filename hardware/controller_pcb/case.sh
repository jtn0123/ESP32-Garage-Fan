#!/bin/sh
# Draw the printed case into case/, check it against the board, and picture it.
#   ./case.sh     needs uv (for CadQuery) and KiCad; run after ./fab.sh
set -e
cd "$(dirname "$0")"
K="${KICAD_APP:-/opt/homebrew/Caskroom/kicad/10.0.7/KiCad/KiCad.app/Contents}"
CLI="$K/MacOS/kicad-cli"
PY="$K/Frameworks/Python.framework/Versions/Current/bin/python3"
CQ="uv run --no-project --python 3.12 --with cadquery python"
mkdir -p build

$CQ tools/gen_case.py
"$PY" tools/gen_pcb.py fitted 2>/dev/null >/dev/null

# The assembled board, measured from its top-left corner like the case is:
# once as built without a battery, once with the battery socket fitted.
for v in fitted fitted_battery; do
  "$CLI" pcb export step --subst-models --no-dnp -f --user-origin "98x58.5mm" \
    -o "build/${v}_origin.step" "build/$v.kicad_pcb" 2>/dev/null >/dev/null
done
$CQ tools/gen_case.py check build/fitted_origin.step
$CQ tools/gen_case.py check build/fitted_battery_origin.step battery

VIEW="--quality high --background opaque --perspective -w 1600 -h 1100"
# shellcheck disable=SC2086
{
  "$CLI" pcb render --side top $VIEW --rotate -50,0,-25 --zoom 0.75 -o case/case_closed.png build/cased.kicad_pcb
  "$CLI" pcb render --side top $VIEW --rotate -50,0,-25 --zoom 0.75 -o case/case_open.png build/cased_open.kicad_pcb
  "$CLI" pcb render --side top $VIEW --rotate -78,0,0 --zoom 0.75 -o case/case_cable_end.png build/cased.kicad_pcb
  "$CLI" pcb render --side bottom $VIEW --zoom 0.75 -o case/case_back.png build/cased.kicad_pcb
  "$CLI" pcb render --side top $VIEW --rotate -78,0,0 --zoom 0.75 -o case/case_battery_cable_end.png build/cased_battery.kicad_pcb
} 2>/dev/null >/dev/null || echo "render failed"
$CQ tools/gen_case.py inside case/case_base_inside.png 2>/dev/null >/dev/null || echo "inside picture failed"
$CQ tools/gen_case.py battery case/case_battery_parts.png 2>/dev/null >/dev/null || echo "battery picture failed"

# The separate holder for the two sensor boards on their cable.
$CQ tools/gen_sensor_holder.py
$CQ tools/gen_sensor_holder.py picture case/sensor_holder.png 2>/dev/null >/dev/null || echo "holder picture failed"
$CQ tools/gen_case.py kit case/print_parts.png 2>/dev/null >/dev/null || echo "parts picture failed"
/bin/ls case
