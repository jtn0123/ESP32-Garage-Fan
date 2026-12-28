"""Batch-only ngspice driver for the battery-free studies."""

import math
import re
import subprocess


def measure(deck, names):
    run = subprocess.run(
        ["ngspice", "-n", "-b"], input=deck, capture_output=True, text=True, timeout=90
    )
    log = run.stdout + run.stderr
    # ngspice can exit successfully with a failed or absent .meas.
    if run.returncode or re.search(
        r"\berror\b|timestep too small|failed|not found|aborted", log, re.I
    ):
        raise RuntimeError(f"{deck.splitlines()[0]}: {log[-600:]}")
    values = {}
    for key, number in re.findall(r"^(\w+)[ \t]*=[ \t]*([0-9eE.+-]+)(?=\s|$)", run.stdout, re.M):
        if key in names:
            if key in values:
                raise ValueError(f"Duplicate ngspice measurement {key}")
            value = float(number)
            if not math.isfinite(value):
                raise ValueError(f"Non-finite ngspice measurement {key}")
            values[key] = value
    if set(names) != values.keys():
        raise ValueError(f"Missing measurements {set(names)-values.keys()}")
    return values
