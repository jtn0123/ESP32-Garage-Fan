"""Run the Rev D input, service and single-fault screening cases with ngspice.

These tests are sensitivity studies. No regulator control-loop, source foldback,
connector bounce, component damage, ESD or battery behaviour is inferred.
Run sequentially. Keep the worst netlists and all measurements under build/.
"""

import csv
from io import StringIO
from itertools import product
from pathlib import Path
import re
import subprocess
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "studies"))

from design import PARTS
import monitor_trace as trace
from reservoir import check_board
from sense import probes
from spice import measure

ROOT = Path(__file__).resolve().parents[1]

OUT = ROOT / "build" / "power"
SUPPLIES = (4.75, 5.0, 5.25)
CABLES = (
    (0.075, 0.35),
    (0.075, 0.7),
    (0.1, 1.0),
    (0.18, 1.5),
    (0.22, 2.0),
    (0.12, 2.0),
    (0.4, 2.0),
    (0.08, 2.0),
    (0.3, 3.0),
)
# C1, C2, C3+C4, C26+C30, in uF. Sensitivities for DC bias and tolerance.
CAPS = ((22, 10, 1.1, 4.8), (16, 6, 0.8, 3.0), (12, 4, 0.55, 2.0))
PART = {p["ref"]: p for p in PARTS}


def screen_inputs():
    values = {
        "C1": "22u",
        "C2": "10u",
        "C3": "1u",
        "C4": "100n",
        "C26": "4.7u",
        "C30": "100n",
        "R1": "1k",
        "R2": "180k",
        "R34": "1R",
        "R35": "2.7k",
        "R38": "1R",
        "U15": "INA219BIDCNR",
        "R53": "10",
        "R54": "10",
        "R39": "2.2R",
        "R3": "47k",
        "R4": "47k",
        "C27": "1n",
    }
    if any(PART[ref]["value"] != v for ref, v in values.items()):
        raise ValueError("Update the circuit model for the new input stage")
    for ref, code in (("R34", "C313850"), ("R38", "C844653"), ("R39", "C1854860")):
        if PART[ref]["lcsc"] != code:
            raise ValueError(f"Review the pulse limits for {ref}")
    if "D4" in PART or PART["U9"]["nets"]["IN"] != "V_RES" or PART["U9"]["nets"]["SYS"] != "V_SYS":
        raise ValueError("Unexpected battery power path")
    bridges = [ref for ref, p in PART.items() if {"V_RES", "V_SYS"} <= set(p["nets"].values())]
    if bridges != ["U9"]:
        raise ValueError(f"Bypass path {bridges}")


def run(circuit):
    result = subprocess.run(
        ["ngspice", "-b"], input=circuit, text=True, capture_output=True, cwd=OUT, check=True
    )
    if re.search(
        r"\berror\b|timestep too small|simulation.*aborted", result.stdout + result.stderr, re.I
    ):
        raise RuntimeError(result.stderr + result.stdout[-800:])
    return result.stdout


def lines(port, v, cable, caps, mode, param):
    r, inductance = cable
    a, b, j1, j2 = caps
    usb = port == "J2"
    # Insert with U11 disabled on USB, then ramp it separately on a settled
    # rail. Fault simulation starts with the limiter supplying 100 mA.
    insert = mode in ("insert", "warm")
    source = f"PULSE(0 {v} 1u {param}u .1u 1m 2m)" if insert else str(v)
    tstop = "155u"
    step = "12n"
    series = 2.2 if usb else 1.0
    path = "Rpass rail sw .09" if usb else "Rpass rail sw .0001"
    load = "Ridle inp 0 100k"
    if insert and usb:
        path = "Roff rail sw 100Meg"
    if mode == "fault":
        duration, limit = param
        load = (
            f"Bload inp 0 I={{time<10u ? .1 : (time<{10+duration}u ? "
            f"min({limit},max(0,V(inp)/.13)) : .176)}}"
        )
    if mode == "enable":
        tstop = "7m"
        step = ".3u"
        # Linearised slew sensitivity, not TI's switch macromodel.
        path = f"Bpass rail sw I={{max(0,(min(V(rail),max(0,(time-.0001)*{param}e3))-V(sw))/.09)}}"
        # Otherwise SW floats while the ideal switch and diode are both
        # off. Give the initial operating point a DC reference (<6 nA).
        path += "\nRref sw 0 1G"
        load = "Bload inp 0 I={min(.176,max(0,(V(inp)-2.4)*.50))}"
    # Check the input pin ratings independently of the ADC scale. The
    # physical board has no U15 on the service port.
    probe_checks = (
        ""
        if usb
        else """
.meas tran u15min min par('min(v(mp),v(mn))')
.meas tran u15max max par('max(v(mp),v(mn))')
.meas tran u15diff max par('abs(v(mp,mn))')"""
    )
    return f"""Rev D {port} {mode}
Vsrc src 0 {source}
Rc src a {r}
Lc a jack {inductance}u
Vbranch jack terminal 0
Risolate terminal rail {series}
{"" if usb else probes("jack", "rail", active=mode != "insert")}
Rbleed rail 0 {2700 if usb else 1000}
Clocal rail 0 {j2 if usb else j1}u
{path}
Dsrc sw inp ss14
.model ss14 D(Is=5u N=1.2 Rs=.027 Cjo=110p M=.4 EG=.69 Bv=40 Ibv=.3m)
R34 inp damp 1
Rc1 damp a1 .015
C1 a1 0 {a}u
Rc2 inp a2 .015
C2 a2 0 {b}u
{load}
.tran {step} {tstop} 0 {step}
.meas tran peak max v(inp)
.meas tran local max v(rail)
.meas tran raw max v(jack)
.meas tran imin min v(jack)
.meas tran amps max i(Lc)
.meas tran series max par('abs(i(Vbranch))')
{probe_checks}
.meas tran r34_uj integ par('1e6*v(inp,damp)*v(inp,damp)')
.meas tran r34_w max par('v(inp,damp)*v(inp,damp)')
.meas tran resistor_uj integ par('1e6*v(jack,rail)*v(jack,rail)/{series}')
.meas tran maxwatts max par('v(jack,rail)*v(jack,rail)/{series}')
.end
"""


def transient(mode, ports, params):
    worst = {}
    count = 0
    with (OUT / (mode + ".csv")).open("w", newline="") as file:
        writer = csv.writer(file)
        fields = (
            "peak",
            "local",
            "raw",
            "imin",
            "amps",
            "series",
            "r34_uj",
            "r34_w",
            "resistor_uj",
            "maxwatts",
        )
        writer.writerow(
            (
                "port",
                "supply_V",
                "loop_ohm",
                "loop_uH",
                "C1_uF",
                "C2_uF",
                "fan_uF",
                "usb_uF",
                "rise_us_or_fault_us_A_or_slew_mV_us",
                "U2_V",
                "rail_V",
                "jack_V",
                "jack_min_V",
                "current_A",
                "series_peak_A",
                "R34_energy_uJ",
                "R34_peak_W",
                "R38_or_R39_energy_uJ",
                "R38_or_R39_peak_W",
                "U15_min_V",
                "U15_max_V",
                "U15_peak_differential_V",
            )
        )
        for port, v, cable, caps, param in product(ports, SUPPLIES, CABLES, CAPS, params):
            deck = lines(port, v, cable, caps, mode, param)
            inputs = ("u15min", "u15max", "u15diff")
            values = measure(deck, set(fields + inputs if port == "J1" else fields))
            # Sense actual resistor current independently of the upstream
            # probe bias. Six significant digits in both ngspice measurements
            # can contribute 5 ppm each, twice for the squared current.
            peak = values["series"] ** 2 * (2.2 if port == "J2" else 1.0)
            if values["resistor_uj"] <= 0 or not np.isclose(
                values["maxwatts"], peak, rtol=1.6e-5, atol=0
            ):
                raise ValueError(f"Series resistance / pulse power mismatch in {mode}: {values}")
            if port == "J1" and (
                values["u15min"] < -0.3 or values["u15max"] > 26 or values["u15diff"] > 26
            ):
                raise ValueError(f"U15 input overstress in {mode}: {values}")
            row = [values.get(key) for key in fields + inputs]
            writer.writerow((port, v, *cable, *caps, param, *row))
            for name, value in values.items():
                key = port, name
                if key not in worst or (
                    value < worst[key] if name in ("imin", "u15min") else value > worst[key]
                ):
                    worst[key] = value
                    (OUT / f"{mode}-{port}-{name}.cir").write_text(deck)
            count += 1
    print(f"{mode}: {count} cases")
    for port in ports:
        report = {k: round(value, 5) for (p, k), value in worst.items() if p == port}
        print(port, report, flush=True)
        if worst[port, "local"] > 5.5 or worst[port, "peak"] >= 7.0 or worst[port, "imin"] < -0.3:
            raise ValueError(f"Investigate {mode} rail range on {port}")
        # Conservative rectangular bounds below the lower CRCW0805-HP
        # continuous-pulse curve in Vishay 20043 p. 5. Use the full simulated
        # interval, including the decay. Repetition and temperature need
        # measurements on the real assembly.
        ceiling = 1.0 if mode == "enable" else 20.0  # 7 ms or 155 us
        if max(worst[port, "maxwatts"], worst[port, "r34_w"]) > ceiling:
            raise ValueError(f"Input resistor pulse limit exceeded on {port} in {mode}")


def discharge():
    """Compare the old stack bleed at 0.5 V with a bleed across each can.

    Include the new /CE divider in the unpowered state. Stop on *both*
    readings, not elapsed time. Rebound and leakage need a physical test.
    """
    reversed_stack = 0
    with (OUT / "service.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(
            (
                "C20_F",
                "C21_F",
                "initial20_V",
                "initial21_V",
                "load_ohm",
                "method",
                "time_s",
                "V20_min_V",
                "V21_min_V",
            )
        )
        for (a, b), initial, load, method in product(
            ((0.9, 1.3), (1.3, 0.9), (1.0, 1.0)), (2.1, 2.4, 2.7), (0, 33), ("stack", "each")
        ):
            other = round(4.8 - initial, 3)
            bleed = "Ra top 0 100" if method == "stack" else "Ra top mid 100\nRb mid 0 100"
            sink = (
                "Rload top x 33\nSload x 0 top 0 sw1 ON\n"
                ".model sw1 SW(RON=.01 ROFF=1G VT=3.3 VH=.5)"
                if load
                else ""
            )
            deck = f"""Service, {method}
C20 a mid {a} IC={initial}
R20 top a .22
C21 b 0 {b} IC={other}
R21 mid b .22
R3 top mid 47k
R4 mid 0 47k
Rsense top 0 200k
Rce top 0 57k
Esmall v1 0 a mid 1
{bleed}
{sink}
.tran .1 520 uic
.control
set wr_singlescale
run
wrdata discharge.dat v(top) v(v1) v(b)
quit
.endc
.end
"""
            (OUT / "discharge.dat").unlink(missing_ok=True)
            run(deck)
            data = np.loadtxt(OUT / "discharge.dat")
            stop = (
                data[:, 1] <= 0.5 if method == "stack" else np.max(abs(data[:, 2:]), axis=1) <= 0.10
            )
            i = np.flatnonzero(stop)[0]
            lows = data[: i + 1, 2:].min(axis=0)
            writer.writerow((a, b, initial, other, load, method, data[i, 0], *lows))
            if min(lows) < 0:
                if method == "each":
                    raise ValueError("Reverse polarity with individual bleeds")
                reversed_stack += 1
    if not reversed_stack:
        raise ValueError("Negative control failed to exercise reversal")
    print(
        f"Service: {reversed_stack}/18 stack cases reversed before 0.5 V, "
        "0/18 individual cases reversed before both reached 0.10 V."
    )


FIT_SHUNT = 1.009
FIT_OFFSET_UV = 200
FIT_CABLE = 0.75


def calibration_trace(levels, voltage):
    # Each plateau lasts exactly five logger periods after one settling sample.
    # Use a separate load on the filtered input to isolate source identification.
    demand = [20] + [ma for ma in levels for _ in range(5)]
    wave = ["0 20m"]
    for i in range(1, len(demand)):
        if demand[i] != demand[i - 1]:
            wave.extend([f"{20 * i - 0.01}m {demand[i-1]}m", f"{20 * i}m {demand[i]}m"])
    deck = [f"""Synthetic J1 load
Vsrc lead 0 {voltage}
Rlead lead raw {FIT_CABLE}
Rdiv raw 0 367k
R38 raw tp4 {FIT_SHUNT}
{probes("raw", "tp4", active=True)}
Bdrop diff 0 V=v(mp)-v(mn)
R1 tp4 0 1k
Cinput tp4 0 1.1u
R19 tp4 adc 100k
R20 adc 0 100k
C16 adc 0 100n
Iload tp4 0 PWL({' '.join(wave)})
.tran 50u {20 * len(demand)}m"""]
    signals = set()
    for i in range(len(demand)):
        # Approximate the two successive integrations and later filtered ADC.
        t = i * 20000
        deck.extend(
            [
                f".meas tran d{i} avg v(diff) from={t+300}u to={t+832}u",
                f".meas tran b{i} avg v(mn) from={t+832}u to={t+1364}u",
                f".meas tran a{i} find v(adc) at={t+2900}u",
            ]
        )
        signals.update((f"d{i}", f"b{i}", f"a{i}"))
    values = measure("\n".join([*deck, ".end", ""]), signals)
    rows = [trace.HEADER]
    for i in range(len(demand)):
        # Model finite code steps, nominal on-board arithmetic and a measured offset.
        drop = 80 * round((values[f"d{i}"] * 1e6 + FIT_OFFSET_UV) / 80)
        mv = 4 * round(values[f"b{i}"] * 250)
        adc = 2 * round(values[f"a{i}"] * 1000)
        j1 = mv * 1000 + drop
        # TP3 is fixed inside the fit window. This exercise stops at the input.
        rows.append(f"{i},{20000*i},0,3000,{mv},{drop},{j1},{drop},{j1*drop//1000000},4200,{adc}")
    return trace.read(StringIO("\n".join(rows)), FIT_SHUNT, FIT_OFFSET_UV)


def source_fit_check():
    """Check the full CSV importer against independently simulated voltage and current."""
    check_board()
    first = trace.fit(*calibration_trace([35, 67, 103, 135, 160], 5.0))
    repeat = [158, 115, 89, 62, 32]
    check = trace.validate(first, *calibration_trace(repeat, 5.0))
    if (
        abs(first["intercept_v"] - 5.0) > 0.004
        or abs(first["effective_ohm"] - FIT_CABLE) > 0.03
        or check["max_residual_v"] > 0.005
    ):
        raise ValueError("Failed to recover the simulated cable or predict its second run")
    changed = calibration_trace(repeat, 5.04)
    try:
        trace.validate(first, *changed)
    except ValueError as exc:
        if "20 mV" not in str(exc):
            raise
    else:
        raise ValueError("Accepted a 40 mV supply change")
    print(
        f"Source check recovered {first['intercept_v']:.4f} V, {first['effective_ohm']:.4f} ohms. "
        f"Repeat error {check['max_residual_v'] * 1000:.2f} mV. Rejected changed supply."
    )


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    screen_inputs()
    source_fit_check()
    discharge()
    transient("insert", ("J1", "J2"), (0.1, 5.0, 20.0))
    transient("warm", ("J1",), (0.1, 5.0, 20.0))
    transient("fault", ("J1", "J2"), tuple(product((1, 2, 3), (10, 50))))
    transient("enable", ("J2",), (1.5, 2.3, 4.0))
