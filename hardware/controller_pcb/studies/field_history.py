"""Use timing from the S2 archive without interpreting AC watts as J1 power.

Zero at the wall is a reason to try losing J1 in a model. It is not proof
of a continuous DC outage. A single zero has no observed duration.
"""

import argparse
from collections import Counter
import csv
from dataclasses import replace
from datetime import datetime
from itertools import pairwise
import json
import math
from pathlib import Path
from typing import NamedTuple

import reservoir as r

FIXTURE = Path(__file__).with_name("field_observations.json")
FIELDS = (
    "local_time",
    "commanded_speed",
    "battery_v",
    "whole_fan_at_wall_w",
    "run_stop_transitions",
)


class Sample(NamedTuple):
    time_s: int
    kind: str
    speed: int


def meter_state(raw, line):
    if raw == "":
        return "missing"
    watts = float(raw)
    if not 0 <= watts < math.inf:
        raise ValueError(f"Invalid wall power on line {line}")
    return "zero" if watts == 0 else "positive"


def samples(stream):
    reader = csv.DictReader(stream)
    if tuple(reader.fieldnames or ()) != FIELDS:
        raise ValueError("Expected the redacted Feather power-history export")
    for row in reader:
        if None in row or None in row.values():
            raise ValueError(f"Partial or extra S2 fields on line {reader.line_num}")
        t = datetime.fromisoformat(row["local_time"])
        speed = int(row["commanded_speed"])
        if t.utcoffset() is None or t.microsecond or not 0 <= speed <= 12:
            raise ValueError(f"Invalid S2 sample on line {reader.line_num}")
        state = meter_state(row["whole_fan_at_wall_w"], reader.line_num)
        yield Sample(int(t.timestamp()), state, speed)


def adjacent(left, right):
    elapsed = right.time_s - left.time_s
    if elapsed <= 0:
        raise ValueError("Expected increasing observation times")
    return 270 <= elapsed <= 330


def runs(data):
    """Yield inclusive run limits and whether a sampling gap follows."""
    start = 0
    for end, (current, following) in enumerate(pairwise(data)):
        gap = not adjacent(current, following)
        if gap or current.kind != following.kind:
            yield start, end, gap
            start = end + 1
    yield start, len(data) - 1, False


def requested_both_sides(data, start, end):
    # Speed records a command. It cannot establish that the motor ran.
    if start == 0 or end + 1 == len(data):
        return False
    before, after = data[start - 1], data[end + 1]
    return (
        adjacent(before, data[start])
        and adjacent(data[end], after)
        and before.kind == after.kind == "positive"
        and before.speed > 0
        and after.speed > 0
    )


def summarize(stream):
    """Keep only aggregates. Never join runs across a missed five-minute sample."""
    data = list(samples(stream))
    if not data:
        raise ValueError("Empty history")
    counts = Counter(sample.kind for sample in data)
    spans = []
    longest_missing = gaps = singletons = 0
    for start, end, gap in runs(data):
        gaps += int(gap)
        kind = data[start].kind
        seconds = data[end].time_s - data[start].time_s
        if kind == "missing":
            longest_missing = max(longest_missing, seconds)
        elif kind == "zero" and start == end:
            singletons += 1
        elif kind == "zero":
            spans.append(
                {
                    "samples": end - start + 1,
                    "span_s": seconds,
                    "requested_both_sides": requested_both_sides(data, start, end),
                }
            )
    return {
        "source": "Feather S2 five-minute wall-meter archive",
        "rows": len(data),
        "positive": counts["positive"],
        "missing": counts["missing"],
        "gaps": gaps,
        "longest_missing_span_s": longest_missing,
        "single_zeros": singletons,
        "repeated_zero_runs": spans,
    }


def loss_screen(plant, seconds, step_ms=1):
    """Sudden J1 removal just after the light-load dwell. Stop at the first boundary."""
    cold_s, cold = plant.cold_start()
    ready = r.qualify(plant, cold, step_ms)
    if ready is None:
        raise ValueError("Cannot reach the pre-loss condition")
    delay, cap = ready
    absent = replace(plant, j1=0, limit_ma=0)
    # A quiet inhibited board and a radio which continues to retry.
    for name, load in (("inhibited", ((100, r.WAIT_MA),)), ("busy", r.PLANS["spaced"][1])):
        result = r.replay(absent, cap, load, seconds, step_ms)
        yield {
            "load": name,
            "initial_cap_v": cap,
            "status": result["status"],
            "modeled_ms": result["completed_ms"],
            "empty_to_dwell_s": cold_s + delay,
        }


def replay(observations):
    r.check_board()
    output = r.ROOT / "build" / "field_loss.csv"
    output.parent.mkdir(exist_ok=True)
    with output.open("w", newline="") as f:
        writer = None
        for event in observations["repeated_zero_runs"]:
            rows = []
            for i, plant in enumerate(r.corners()):
                for result in loss_screen(plant, event["span_s"]):
                    row = {**event, "corner": i, **result}
                    if writer is None:
                        writer = csv.DictWriter(f, fieldnames=list(row))
                        writer.writeheader()
                    writer.writerow(row)
                    rows.append(row)
            for name in ("inhibited", "busy"):
                group = [row for row in rows if row["load"] == name]
                times = [row["modeled_ms"] for row in group]
                print(
                    event["span_s"],
                    "s conditional loss,",
                    name,
                    Counter(row["status"] for row in group),
                    "modeled ms",
                    min(times),
                    "to",
                    max(times),
                )
    print(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--history", type=Path, help="redacted five-minute CSV, kept local")
    parser.add_argument(
        "--spans",
        action="store_true",
        help="emit retained-request durations for the interlock test",
    )
    args = parser.parse_args()
    if args.history:
        with args.history.open(newline="") as stream:
            observations = summarize(stream)
        dest = r.ROOT / "build" / FIXTURE.name
        dest.parent.mkdir(exist_ok=True)
        dest.write_text(json.dumps(observations, indent=2) + "\n")
    else:
        observations = json.loads(FIXTURE.read_text())
    if args.spans:
        for event in observations["repeated_zero_runs"]:
            if event["requested_both_sides"]:
                print(event["span_s"])
    else:
        replay(observations)


if __name__ == "__main__":
    main()
