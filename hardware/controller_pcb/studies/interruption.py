"""Compare ADC and raw sense inputs during source removal and forced dips.

Offline passive-network experiment only. Do not short hardware. Model a quiet
fan port with no cable load, D1 reverse biased, a live independent 3V3 supply,
active U15 bias and high impedance ADC sensing. This predicts voltages, never response
times or guaranteed capture by the comparator, latch or firmware.
"""

import csv
from itertools import product

import reservoir as r
from sense import probes
from spice import measure

# The last level is just under the nominal 3.974 V trip.
TYPES = ("open", "forced_0", "forced_3.5", "forced_3.95")
J1_RATIO = 1 + 220 / 100  # R47 and R48, checked by check_board()
CASES = tuple(product((0.44, 1.1, 1.32), (70, 100, 120), (2, 10, 30)))
TIMES = (1, 10, 50, 100, 200, 500, 1000, 5000)


def circuit(mode, us):
    forced = mode != "open"
    end = us + 6
    voltage = float(mode.split("_")[-1]) if forced else 5
    drive = f"PULSE(5 {voltage} 1u 5n 5n {us}u {2*end}u)" if forced else "5"
    gate = "1" if forced else f"PULSE(1 0 1u 5n 5n {us}u {2*end}u)"
    lines = [
        "J1 interruption test, no fan hardware",
        ".option reltol=1e-6 method=gear",
        f"Vj1 upstream 0 {drive}",
        f"Vgate gate 0 {gate}",
        ".model contact SW(Ron=.01 Roff=1e12 Vt=.5 Vh=.1)",
        ".subckt fixture upstream gate raw tp4 sense adc params: ctp=1.1u cadc=100n cin=10p",
        "S1 upstream raw gate 0 contact",
        "R38 raw tp4 1",
        probes("raw", "tp4", active=True),
        "R1 tp4 0 1k",
        "C34 tp4 0 {ctp}",
        "R47 raw sense 220k",
        "R48 sense 0 100k",
        "Cpar sense 0 {cin}",
        "R19 tp4 adc 100k",
        "R20 adc 0 100k",
        "C16 adc 0 {cadc}",
        ".ends",
        f".tran {end/1200}u {end}u",
    ]
    for n, (ctp, cadc, cin) in enumerate(CASES):
        lines.append(
            f"X{n} upstream gate raw{n} tp{n} s{n} a{n} fixture ctp={ctp}u cadc={cadc}n cin={cin}p"
        )
        for name in ("raw", "tp", "s", "a"):
            lines.append(f".meas tran {name}{n} MIN v({name}{n})")
    return "\n".join(lines + [".end", ""])


def run(mode, us):
    deck = circuit(mode, us)
    data = measure(
        deck, {f"{key}{i}" for key in ("raw", "tp", "s", "a") for i in range(len(CASES))}
    )
    for n, (ctp, cadc, cin) in enumerate(CASES):
        raw, tp, s, a = (data[f"{key}{n}"] for key in ("raw", "tp", "s", "a"))
        yield mode, us, ctp, cadc, cin, raw, tp, s * J1_RATIO, a * 2


def main():
    r.check_board()
    out = r.ROOT / "build"
    out.mkdir(exist_ok=True)
    rows = [row for m, u in product(TYPES, TIMES) for row in run(m, u)]
    with (out / "interruption.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(
            (
                "source",
                "loss_us",
                "C3_C4_uF",
                "C16_nF",
                "stray_pF",
                "min_raw_v",
                "min_tp4_v",
                "u13_referred_v",
                "adc_referred_v",
            )
        )
        writer.writerows(rows)
    for row in rows:
        if (
            row[2:5] == (1.1, 100, 10)
            and row[0] in ("open", "forced_0")
            and row[1] in (50, 100, 200, 500)
        ):
            print(row)
    print(len(rows), "voltage scenarios")


if __name__ == "__main__":
    main()
