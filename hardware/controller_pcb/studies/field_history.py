"""Use timing from the S2 archive without interpreting AC watts as J1 power.

Zero at the wall is a reason to try losing J1 in a model. It is not proof
of a continuous DC outage. A single zero has no observed duration.
"""

import argparse
from collections import Counter
import csv
from dataclasses import replace
from datetime import datetime
import json
import math
from pathlib import Path

import reservoir as r

FIXTURE = Path(__file__).with_name("field_observations.json")
FIELDS = (
    "local_time",
    "commanded_speed",
    "battery_v",
    "whole_fan_at_wall_w",
    "run_stop_transitions",
)


def samples(stream):
    reader = csv.DictReader(stream)
    if tuple(reader.fieldnames or ()) != FIELDS:
        raise ValueError("Expected the redacted Feather power-history export")
    for row in reader:
        if None in row or None in row.values():
            raise ValueError(f"Partial or extra S2 fields on line {reader.line_num}")
        t = datetime.fromisoformat(row["local_time"])
        watts = None if row["whole_fan_at_wall_w"] == "" else float(row["whole_fan_at_wall_w"])
        speed = int(row["commanded_speed"])
        if (
            t.utcoffset() is None
            or t.microsecond
            or not 0 <= speed <= 12
            or (watts is not None and not 0 <= watts < math.inf)
        ):
            raise ValueError(f"Invalid S2 sample on line {reader.line_num}")
        yield int(t.timestamp()), (
            "missing" if watts is None else "zero" if watts == 0 else "positive"
        ), speed


def summarize(stream):
    """Keep only aggregates. Never join runs across a missed five-minute sample."""
    data = list(samples(stream))
    if not data:
        raise ValueError("Empty history")
    counts = Counter(kind for _, kind, _ in data)
    spans = []
    longest_missing = gaps = singletons = start = 0
    for end, (timestamp, kind, _) in enumerate(data):
        following = data[end + 1] if end + 1 < len(data) else None
        adjacent = False
        if following:
            elapsed = following[0] - timestamp
            if elapsed <= 0:
                raise ValueError("Expected increasing observation times")
            adjacent = 270 <= elapsed <= 330
            gaps += int(not adjacent)
            if adjacent and following[1] == kind:
                continue
        seconds = timestamp - data[start][0]
        if kind == "missing":
            longest_missing = max(longest_missing, seconds)
        if kind == "zero" and not seconds:
            singletons += 1
        if kind == "zero" and seconds:
            # Was a run command present on both sides? Avoid using the
            # command as evidence the motor actually ran.
            previous = data[start - 1] if start else None
            requested = bool(
                previous
                and adjacent
                and 270 <= data[start][0] - previous[0] <= 330
                and previous[1] == following[1] == "positive"
                and previous[2]
                and following[2]
            )
            spans.append(
                dict(samples=end - start + 1, span_s=seconds, requested_both_sides=requested)
            )
        start = end + 1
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
        yield dict(
            load=name,
            initial_cap_v=cap,
            status=result["status"],
            modeled_ms=result["completed_ms"],
            empty_to_dwell_s=cold_s + delay,
        )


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
                    row = dict(**event, corner=i, **result)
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
