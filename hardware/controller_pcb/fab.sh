#!/bin/sh
# Export the order package from the routed board into fab/.
#   ./fab.sh      Gerbers + drills (zipped), JLCPCB BOM and placement files,
#                 schematic and assembly drawings, pictures, 3D models for the case
set -e
cd "$(dirname "$0")"
K="${KICAD_APP:-/opt/homebrew/Caskroom/kicad/10.0.7/KiCad/KiCad.app/Contents}"
CLI="$K/MacOS/kicad-cli"
PY="$K/Frameworks/Python.framework/Versions/Current/bin/python3"
B=fan_controller.kicad_pcb
rm -rf fab
mkdir -p fab/gerbers build

# The package is only worth ordering if both checks are clean of errors.
"$CLI" sch erc --severity-all --exit-code-violations -o build/erc.rpt fan_controller.kicad_sch 2>/dev/null >/dev/null
"$CLI" pcb drc --severity-error --schematic-parity --exit-code-violations -o build/drc_errors.rpt "$B" 2>/dev/null >/dev/null
"$CLI" pcb drc --severity-all --schematic-parity -o build/drc.rpt "$B" 2>/dev/null >/dev/null
cp build/erc.rpt fab/erc_report.txt
cp build/drc.rpt fab/drc_report.txt

"$CLI" pcb export gerbers -o fab/gerbers/ --no-x2 --no-netlist --subtract-soldermask \
  --layers F.Cu,In1.Cu,In2.Cu,B.Cu,F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts "$B" 2>/dev/null >/dev/null
"$CLI" pcb export drill -o fab/gerbers/ --format excellon --excellon-separate-th "$B" 2>/dev/null >/dev/null
rm -f fab/gerbers/*.gbrjob
(cd fab/gerbers && zip -q -X ../fan_controller_gerbers.zip ./*)

"$CLI" pcb export pos --format csv --units mm --side front -o build/pos.csv "$B" 2>/dev/null >/dev/null
python3 tools/gen_fab.py

"$CLI" sch export pdf -o fab/schematic.pdf fan_controller.kicad_sch 2>/dev/null >/dev/null
"$CLI" pcb export pdf --mode-single --layers F.Fab,F.SilkS,Edge.Cuts,Dwgs.User -o fab/assembly_top.pdf "$B" 2>/dev/null >/dev/null

# Pictures and 3D models: the board alone, and with the display wing fitted.
# The wing lives only in a throwaway copy, so it never reaches an order file.
for f in esp32_s3_mini_1 tact_switch_5mm usb_c_socket supercap_8x20_flat charger_wson10 led_rgb display_wing; do
  [ -f "3d/$f.step" ] || echo "3d/$f.step is missing: run tools/gen_3d.py (see README)"
done
"$PY" tools/gen_pcb.py fitted 2>/dev/null >/dev/null
W=build/fitted.kicad_pcb
VIEW="--quality high --background opaque"
ANGLE="--perspective --rotate -50,0,-25 --zoom 0.8 -w 1600 -h 1100"
"$CLI" pcb export step --subst-models --no-dnp -f -o fab/fan_controller.step "$B" 2>/dev/null >/dev/null || echo "3D model export failed (not needed for the order)"
"$CLI" pcb export step --subst-models --no-dnp -f -o fab/fan_controller_with_display.step "$W" 2>/dev/null >/dev/null || echo "3D model export failed (not needed for the order)"
# shellcheck disable=SC2086
{
  "$CLI" pcb render --side top $VIEW -w 1600 -h 1450 -o fab/board_top.png "$B"
  "$CLI" pcb render --side bottom $VIEW -w 1600 -h 1450 -o fab/board_bottom.png "$B"
  "$CLI" pcb render --side top $VIEW $ANGLE -o fab/board_angle.png "$B"
  "$CLI" pcb render --side top $VIEW $ANGLE -o fab/board_with_display.png "$W"
} 2>/dev/null >/dev/null || echo "render failed (not needed for the order)"
/bin/ls fab fab/gerbers
