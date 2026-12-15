#!/bin/sh
# Autoroute the placed board with Freerouting, then pour copper and run DRC.
#   FREEROUTING_JAR=/path/to/freerouting-1.9.0.jar ./route.sh
set -e
cd "$(dirname "$0")"
K="${KICAD_APP:-/opt/homebrew/Caskroom/kicad/10.0.7/KiCad/KiCad.app/Contents}"
PY="$K/Frameworks/Python.framework/Versions/Current/bin/python3"
: "${FREEROUTING_JAR:?set FREEROUTING_JAR to the Freerouting .jar}"
rm -f build/fan_controller.ses
# Freerouting 1.9.0 is the release that honours -mp from the command line. It
# opens a window while it works and closes it when done (about 20 seconds).
java -jar "$FREEROUTING_JAR" -de "$PWD/build/fan_controller.dsn" \
  -do "$PWD/build/fan_controller.ses" -dr "$PWD/build/fan_controller.rules" \
  -mp "${PASSES:-40}" -dct 0 > build/freerouting.log 2>&1
test -s build/fan_controller.ses
"$PY" tools/gen_pcb.py ses 2>/dev/null
"$PY" tools/gen_pcb.py finish 2>/dev/null
"$K/MacOS/kicad-cli" pcb drc --severity-all --schematic-parity -o build/drc.rpt fan_controller.kicad_pcb 2>/dev/null | tail -3
