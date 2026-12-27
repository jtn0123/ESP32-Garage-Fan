#!/bin/sh
# See README.md for KiCad, Python and command options.
set -eu
cd "$(dirname "$0")"
exec python3 tools/release.py route "$@"
