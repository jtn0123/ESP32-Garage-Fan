"""Check selected reservoir results using an independent ngspice circuit."""

import csv
from dataclasses import replace
import math

import reservoir as r
from spice import measure

OUTPUT = r.ROOT / "build" / "load_spice"
INPUT_CAPS = """C3 fan 0 1.1u
C2 in 0 10u
R34 in damp 1
C1 damp 0 22u"""
OUTPUT_CAPS = """C22 tp3 0 4.7u
Csys sys 0 54u"""


def waveform(profile):
    # Superpose the pulses on the last segment's current. Each edge takes
    # 100 ns and the voltage on the final node represents amperes at 3V3.
    period = sum(t for t, _ in profile)
    base = profile[-1][1]
    pieces = [f"Vrest n0 0 {base/1000}"]
    offset = 0
    for i, (duration, current) in enumerate(profile[:-1]):
        width = duration * 1e-3 - 1e-7
        pieces.append(
            f"Vstep{i} n{i+1} n{i} PULSE(0 {(current-base)/1000} "
            f"{offset}m .1u .1u {width} {period}m)"
        )
        offset += duration
    return "\n".join(pieces)


def circuit(plant, cap, profile, result, local):
    # Measure the first unsupported demand. We do not model device behavior
    # after overload. Never report extrema from beyond that boundary.
    start = result["completed_ms"] / 1000
    seconds = start
    offset = ""
    save = ""
    if result["status"] == "complete":
        measures = ".meas tran lowest min v(tp3)\n.meas tran peak max i(Vprobe)"
    else:
        seconds += 0.3
        condition = (
            f"i(Vprobe)={plant.u9_limit} rise=1"
            if result["status"] == "input_limit"
            else f"v(tp3)={r.MIN_TP3} fall=1"
        )
        # ngspice prints WHEN to six significant digits. 37.009958 s
        # rounded to 37.0100 s lands in the wrong work interval. Measure
        # relative to the model step so the edge check retains precision.
        offset = f"Boffset offset 0 V=time-{start:.6f}"
        save = "v(offset)"
        measures = f".meas tran offset_s find v(offset) when {condition}"
        if local and result["status"] == "input_management":
            # Only used when the bypass network prevents this crossing.
            measures += f"\n.meas tran atstep min v(tp3) from={start} to={start+.001}"
    # For source removal, open D1 completely. The isolated reservoir
    # and output bypasses still supply the downstream load.
    source = ""
    if plant.limit_ma:
        source = f"""Vsource lead 0 {plant.j1}
{f"Rlead lead j1 {plant.source_ohm}" if plant.source_ohm else "Vlead lead j1 0"}
R38 j1 fan {plant.shunt_ohm}
Iaux fan 0 {r.AUX}
Vdiode fan in {plant.diode}
Bu2 in tp3 I=min({plant.limit_ma/1000},max(0,v(in,tp3)/{plant.u2_ohm}))
{INPUT_CAPS if local else ""}"""
    return f"""Rev D 3V3 load demand, no battery, no post-limit device model
.option reltol=1e-6 abstol=1e-10 vntol=1e-7 method=gear
{source}
Ibias tp3 0 {r.BIAS}
R20 tp3 a {plant.esr/2}
C20 a mid {plant.farads*2}
R21 mid b {plant.esr/2}
C21 b 0 {plant.farads*2}
Vprobe tp3 vin 0
Rin vin raw {plant.u9_ohm}
Breg raw sys V=max(0,v(raw)-{plant.regulation})
{OUTPUT_CAPS if local else ""}
{waveform(profile)}
Bload sys 0 I=v(n{len(profile)-1})*{r.VOUT}/{plant.efficiency}/max(2,v(sys))
.ic v(a)={cap} v(mid)={cap/2} v(b)={cap/2}
{offset}
.save v(tp3) v(sys) i(Vprobe) {save}
.tran 250u {seconds} 0 250u
{measures}
.end
"""


def measures(result, local):
    if result["status"] == "complete":
        return {"lowest", "peak"}
    if local and result["status"] == "input_management":
        return {"offset_s", "atstep"}
    return {"offset_s"}


def check(result, got, local, period_s=0.1):
    """Match the base model to 1 ms. Resolve bypass-induced delays by pulse."""
    if result["status"] == "complete":
        expected = {"lowest": result["min_tp3_v"], "peak": result["peak_u9_ma"] / 1000}
        if expected.keys() != got.keys():
            raise ValueError("Missing or unexpected ngspice measurement")
        for key, value in expected.items():
            error = abs(got[key] - value)
            if not math.isfinite(error) or error > 0.001:
                raise ValueError(f"{key}: {got[key]} vs {value}")
            yield key, value, got[key], 0
        return

    start = result["completed_ms"] / 1000
    actual = got["reached"]
    delta = actual - start
    # The small ceramics may bridge the very end of the triggering pulse.
    # Accept a one-cycle delay only if the original step stayed just above
    # the threshold and the next pulse crosses it at the same phase.
    delayed = (
        local
        and result["status"] == "input_management"
        and r.MIN_TP3 <= got["atstep"] < r.MIN_TP3 + 0.002
        and abs(delta - period_s) <= 0.002
    )
    # Only the basic deck has the exact same elements. With bypass,
    # require a crossing in the same 10 ms load interval or the explicitly
    # verified next pulse above. Never count either as completing the run.
    if local:
        matched = 0 <= delta and int(actual * 100) == result["completed_ms"] // 10
    else:
        matched = -0.00005 <= delta <= 0.00105
    if not (matched or delayed):
        raise ValueError(f"Crossing at {actual} vs {start}")
    yield "reached", start, actual, int(delayed)


def compare(name, plant, plan, lost=False):
    _, cap = plant.cold_start()
    wait, profile = (True, ((100, r.WAIT_MA),)) if plan == "inhibited" else r.PLANS[plan]
    if wait:
        ready = r.qualify(plant, cap, 1 if lost else 10)
        if ready is None:
            raise ValueError(f"{name}: cannot qualify this source")
        _, cap = ready
    if lost:
        plant = replace(plant, j1=0, limit_ma=0)
    result = r.replay(plant, cap, profile, step_ms=1)
    for local in (False, True):
        path = OUTPUT / f"{name}-{'bypass' if local else 'basic'}.cir"
        deck = circuit(plant, cap, profile, result, local)
        path.write_text(deck)
        measurements = measure(deck, measures(result, local))
        if "offset_s" in measurements:
            measurements["reached"] = result["completed_ms"] / 1000 + measurements.pop("offset_s")
        for row in check(result, measurements, local, sum(t for t, _ in profile) / 1000):
            yield name, local, result["status"], *row


def main():
    r.check_board()
    OUTPUT.mkdir(exist_ok=True, parents=True)
    weak = r.Plant()
    slow = replace(
        weak,
        diode=0.25,
        farads=0.65,
        esr=0.44,
        efficiency=0.90,
        u2_ohm=0.1,
        u9_ohm=0.33,
        u9_limit=0.475,
        regulation=4.50,
    )
    cases = (
        ("loss_quiet", weak, "inhibited", True),
        ("loss_busy", weak, "spaced", True),
        ("cold", weak, "immediate"),
        ("overlap", weak, "overlap"),
        ("split", weak, "split"),
        ("delayed", slow, "split"),
        ("paced", weak, "paced"),
        ("idle80", weak, "idle80"),
        ("long_tx", weak, "long_tx"),
        ("combined", weak, "combined"),
        ("spaced", weak, "spaced"),
        ("resistive", replace(weak, j1=5, source_ohm=1.25), "spaced"),
    )
    rows = [row for case in cases for row in compare(*case)]
    with (OUTPUT / "comparison.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(
            ("case", "local_caps", "result", "quantity", "model", "ngspice", "cycles_later")
        )
        writer.writerows(rows)
    print(f"Checked {len(rows)} measures in {2*len(cases)} circuits under {OUTPUT}")


if __name__ == "__main__":
    main()
