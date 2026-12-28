#!/bin/sh
# Host-only. No PlatformIO project settings, network, USB or GPIO access.
set -eu
cd "$(dirname "$0")/.."
d=$(mktemp -d "${TMPDIR:-/tmp}/fan-commission.XXXXXX")
trap 'rm -rf "$d"' EXIT
cxx=${CXX:-c++}
python3 studies/field_history.py --spans > "$d/retained"
for name in commissioning charge_timing fan_timing power_monitor; do
    "$cxx" -std=c++17 -Wall -Werror -Wextra "tests/$name.cpp" -o "$d/$name"
    "$d/$name" < "$d/retained"
done

# The ESP32 Arduino build supplies the IDF target through sdkconfig.h.
# Test a real preprocessor, not just the presence of an #error string.
src=../../firmware/arduino/src
printf '#include "feather_target.h"\n' > "$d/probe.cpp"
for target in ESP32S2 ESP32S3 ESP32 UNKNOWN; do
    printf '#define CONFIG_IDF_TARGET_%s 1\n' "$target" > "$d/sdkconfig.h"
    if "$cxx" -std=c++17 -fsyntax-only -DARDUINO_ARCH_ESP32 -I"$d" -I"$src" "$d/probe.cpp" 2>"$d/check"; then
        if [ "$target" != ESP32S2 ]; then
            echo "Feather firmware accepted $target" >&2
            exit 1
        fi
    elif [ "$target" = ESP32S2 ] || ! grep -q 'Feather S2 firmware cannot drive' "$d/check"; then
        cat "$d/check" >&2
        exit 1
    fi
done
python3 tests/board_contract.py
python3 tests/performance.py
"$d/power_monitor" --synthetic > "$d/trace.csv"
python3 tests/power_data.py "$d/trace.csv"
if [ "${1:-}" != "--logic-only" ]; then
    python3 tests/reports.py
fi
