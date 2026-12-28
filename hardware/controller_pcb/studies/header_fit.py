"""Screen the vertical fit of the two display headers. All dimensions in mm.

With no arguments, show catalog corners. For a measured check supply all three
ranges, widened for instrument error. Include all 28 posts and both sockets.
A passing result still requires a real contact, bow and bottoming test.
"""

import argparse
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import stack

GAP = (stack.STANDOFF - 0.1, stack.STANDOFF + 0.1)
DEPTH = (3.8, stack.SOCKET_DEPTH)
# Samtec HMTSW rev AT, sheet 1. Dimension C is the exposed post. The
# insulator height is REF, so this is only a sensitivity calculation.
POST_ERROR = 0.008 * 25.4
CATALOG = (stack.TIP - POST_ERROR, stack.TIP + POST_ERROR)
MIN_SPACE = 0.6
MIN_INSERTION = 2.8


def window(gap, depth):
    return gap[1] - depth[0] + MIN_INSERTION, gap[0] - MIN_SPACE


def inside(measured, allowed):
    low, high = measured
    return allowed[0] <= low + 1e-9 and high <= allowed[1] + 1e-9


def screen(tips, gap, depth):
    for low, high in (tips, gap, depth):
        if not (0 < low <= high and math.isfinite(high)):
            raise ValueError("Use positive finite minima and maxima in that order")
    return (
        inside(gap, GAP)
        and inside(depth, DEPTH)
        and inside(tips, window(gap, depth))
        and gap[0] - depth[1] - stack.CAN_D - stack.CAN_LIFT >= MIN_SPACE
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name, help_text in (
        ("tips", "seated post tips above controller, all 28"),
        ("gap", "controller top to display PCB underside"),
        ("depth", "socket projection below display PCB"),
    ):
        parser.add_argument(
            "--" + name, type=float, nargs=2, metavar=("MIN", "MAX"), help=help_text
        )
    args = parser.parse_args()
    specified = [value is not None for value in vars(args).values()]
    measured = all(specified)
    if any(specified) and not measured:
        parser.error("Supply --tips, --gap and --depth together")
    tips, gap, depth = (args.tips, args.gap, args.depth) if measured else (CATALOG, GAP, DEPTH)
    passed = screen(tips, gap, depth)
    low, high = window(gap, depth)
    print("Measured ranges" if measured else "Catalog sensitivity only, insulator fixed")
    print(f"Tip heights {tips[0]:.4f} to {tips[1]:.4f} mm. Required {low:.4f} to {high:.4f} mm.")
    print(
        f"Minimum insertion {tips[0]+depth[0]-gap[1]:.4f} mm, "
        f"minimum clearance {gap[0]-tips[1]:.4f} mm."
    )
    if not measured:
        print("Measure all 28 tips and the actual display before ordering.")
    elif not passed:
        raise SystemExit("HOLD. Recheck the dimensions and match parts before assembly.")
    else:
        print("Vertical dimensions pass. Check real spring contact and free fit separately.")


if __name__ == "__main__":
    main()
