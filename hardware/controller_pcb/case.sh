#!/bin/sh
# See README.md for KiCad, Python and command options.
set -eu
cd "$(dirname "$0")"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
if [ -n "${CAD_PYTHON:-}" ]; then
    exec "$CAD_PYTHON" tools/release.py case "$@"
fi
exec uv run --no-project --python 3.12 --with-requirements tools/requirements.txt python tools/release.py case "$@"
