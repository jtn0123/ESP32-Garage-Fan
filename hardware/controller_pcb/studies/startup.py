"""Two-stage ngspice sensitivity check of Rev D cold start without a battery.

First, solve the enable divider on a rising V_SYS ramp. Then, starting at
that voltage, ask what current and voltage an assumed linear rise on 3V3
would demand. Stop interpreting behavior on entry to input management.
"""

import csv
from itertools import product

import reservoir as r
from spice import measure

OUTPUT = r.ROOT / "build" / "startup"
DIVIDERS = {
    # Full offset and hysteresis allowances as in tests/board_contract.py.
    "low": (1.223 - 0.017, 0.99, 1.01),
    "nominal": (1.242, 1.0, 1.0),
    "high": (1.260 + 0.017, 1.01, 0.99),
}


def rising(plant, corner):
    # Q2 off, R7 and R8 in series. Assume U2 is limiting throughout the
    # threshold crossing. Start the ramp above U9 UVLO after DC settling.
    ref, top, bottom = DIVIDERS[corner]
    rate = (plant.limit_ma / 1000 - r.BIAS) / plant.farads
    until = 0.7 / rate
    static = ref * (1 + top / bottom * (1 / 0.620 + 1 / 2.1))
    if plant.available(static + 0.01) < plant.limit_ma / 1000:
        raise ValueError("Need the nonlinear part of the input ramp")
    deck = f"""U4 before positive feedback
Vsys sys 0 PWL(0 3.4 {until} 4.1)
R5 sys sense {top*1e6}
R6 sense 0 {bottom*620e3}
R7 sense bb {bottom*2e6}
R8 bb 0 {bottom*100e3}
C8 sense 0 22n
.tran .2m {until}
.meas tran enabled find v(sys) when v(sense)={ref} rise=1
.end
"""
    measured = measure(deck, {"enabled"})["enabled"]
    tau = 22e-9 / (1 / (top * 1e6) + 1 / (bottom * 620e3) + 1 / (bottom * 2.1e6))
    if abs(measured - static - rate * tau) > 1e-4:
        raise ValueError("Unexpected threshold delay")
    return measured, deck


def ramp(p, start, cap_uf, time_ms):
    # Charging C at constant dV/dt takes a linear power ramp, P=C*V*dV/dt.
    # Include U15 throughout the rise as a sensitivity. No MCU, radio
    # or Wing consumption. Apply the same assumed conversion loss.
    watts = cap_uf * 1e-6 * r.VOUT**2 / (time_ms * 0.001 * p.efficiency)
    watts += r.MONITOR_MA * r.VOUT / (1000 * p.efficiency)
    current = p.limit_ma / 1000
    cap = start - (current - r.BIAS) * p.esr
    t = time_ms * 1e-3
    deck = f"""Load needed for linear 3V3 ramp, cap and monitor
.option reltol=1e-7 method=gear
Isrc 0 tp3 {current}
Ibias tp3 0 {r.BIAS}
Rseries tp3 tank {p.esr}
Cstack tank 0 {p.farads}
C22 tp3 0 4.7u
Vmeter tp3 vin 0
RU9 vin sys {p.u9_ohm}
Csys sys 0 54u
Vwatts power 0 PWL(0 0 10u 0 {t+10e-6} {watts} {t+10.01e-6} 0)
Bload sys 0 I=v(power)/max(2,v(sys))
.ic v(tank)={cap}
.tran .5u {t+.0002}
.meas tran peak max i(Vmeter)
.meas tran lowest min v(tp3)
.end
"""
    return measure(deck, {"peak", "lowest"}), deck


def main():
    r.check_board()
    OUTPUT.mkdir(exist_ok=True, parents=True)
    parts = {
        part["ref"]: part["value"]
        for part in r.PARTS
        if part["ref"].startswith("C") and set(part["nets"].values()) == {"+3V3", "GND"}
    }
    if sorted(parts.values()) != ["100n"] * 7 + ["10u"] + ["22u"] * 3:
        raise ValueError("Recheck 76.7 uF output bank")
    with (OUTPUT / "ramp.csv").open("w", newline="") as f:
        out = csv.writer(f)
        out.writerow(
            (
                "divider",
                "enable_v",
                "cap_uf",
                "requested_ms",
                "screen",
                "min_tp3_if_clear",
                "peak_A_if_clear",
            )
        )
        for corner in DIVIDERS:
            p = r.Plant()
            start, deck = rising(p, corner)
            (OUTPUT / f"{corner}.cir").write_text(deck)
            for uf, ms in product((38.35, 76.7), (1, 1.5, 2, 3, 5)):
                v, deck = ramp(p, start, uf, ms)
                result = r.boundary(p, v["lowest"], v["peak"])
                (OUTPUT / f"{corner}-{uf}-{ms}.cir").write_text(deck)
                out.writerow(
                    (
                        corner,
                        start,
                        uf,
                        ms,
                        result or "clear",
                        None if result else v["lowest"],
                        None if result else v["peak"],
                    )
                )

    print("Checked three enable ramps and 30 output rises in", OUTPUT)


if __name__ == "__main__":
    main()
