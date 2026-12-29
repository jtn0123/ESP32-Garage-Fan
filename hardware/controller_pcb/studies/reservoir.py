"""Battery-free Rev D load screen, from a measured J1 rail to the 3V3 load.

Predict demand *up to* an input limit. Never extrapolate a brownout, thermal
shutdown, or real Wi-Fi duty cycle from this averaged circuit.
"""

import csv
from dataclasses import asdict, dataclass
from itertools import product
import math
from pathlib import Path
import sys
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from design import PARTS

ROOT = Path(__file__).resolve().parents[1]

# SI units internally. Load profiles are (duration in ms, total mA on 3V3).
VOUT = 0.5 * (1 + 1000 / 180)
# 6 mA allowance before D1 plus active U15 IN- (typical 20 uA and
# 5.25 V / 320 kohm, rounded up). IN+ is upstream of R38.
AUX = 0.00604
MONITOR_MA = 1  # full active supply budget through the converter, even between shots
BIAS = 0.001  # assumed reservoir leakage, dividers and quiescent current
R38 = 1.01
WAIT_MA = 60 + MONITOR_MA
READY = 4.20
DURATION = 120
# U9 0x05 = 0x20, tracking VINDPM with an empty BAT node. Stop before the
# possible onset of input management, not at an inferred MCU reset voltage.
MIN_TP3 = 3.60 * 1.03
LIMITS = (25230 / 181.8**1.016, 23950 / 180**0.977, 22980 / 178.2**0.94)


def profile(*steps):
    """Turn hypothesized Rev C loads into total Rev D loads, including U15."""
    return tuple((ms, ma + MONITOR_MA) for ms, ma in steps)


OVERLAP = profile((10, 450), (90, 110))
SERIAL = profile((10, 370), (10, 190), (80, 110))
PACED = profile((10, 370), (10, 190), (20, 110), (60, 60))
PLANS = {
    "immediate": (False, OVERLAP),
    "early_split": (False, SERIAL),
    "overlap": (True, OVERLAP),
    "split": (True, SERIAL),
    # Same average load as paced, with the auxiliary work still inside TX.
    "quiet_overlap": (True, profile((10, 450), (30, 110), (60, 60))),
    "paced": (True, PACED),
    "idle80": (True, profile((10, 370), (10, 190), (20, 110), (60, 80))),
    "long_tx": (True, profile((20, 370), (10, 190), (20, 110), (50, 60))),
    "combined": (True, profile((20, 370), (10, 190), (20, 110), (50, 80))),
    # Only defer discretionary work. Never change supervision or OFF service.
    "spaced": (True, profile((20, 370), (10, 190), (20, 110), (150, 80))),
}


def check_board():
    parts = {part["ref"]: part for part in PARTS}
    for ref, (value, pin1, pin2) in {
        "R1": ("1k", "FAN_VBUS", "GND"),
        "R2": ("180k", "ILIM", "GND"),
        "R38": ("1R", "FAN_IN", "FAN_VBUS"),
        "R53": ("10", "FAN_IN", "J1_PLUS"),
        "R54": ("10", "FAN_VBUS", "J1_MINUS"),
        "C33": ("100n", "+3V3", "GND"),
        "R21": ("100k", "V_RES", "SENSE_RES"),
        "R22": ("100k", "SENSE_RES", "GND"),
        "C17": ("100n", "SENSE_RES", "GND"),
        "D1": ("SS14", "VIN_OR", "FAN_VBUS"),
        "R3": ("47k", "V_RES", "V_MID"),
        "R4": ("47k", "V_MID", "GND"),
        "R5": ("1M", "V_SYS", "EN_SENSE"),
        "R6": ("620k", "EN_SENSE", "GND"),
        "R7": ("2M", "BB_EN", "EN_SENSE"),
        "R8": ("100k", "BB_EN", "GND"),
        "R9": ("1M", "+3V3", "FB"),
        "R10": ("180k", "FB", "GND"),
        "C8": ("22n", "EN_SENSE", "GND"),
        "C16": ("100n", "SENSE_FAN_5V", "GND"),
        "R19": ("100k", "FAN_VBUS", "SENSE_FAN_5V"),
        "R20": ("100k", "SENSE_FAN_5V", "GND"),
        "R47": ("220k", "FAN_IN", "J1_SENSE"),
        "R48": ("100k 0.1%", "J1_SENSE", "GND"),
        "C20": ("1F 3.0V", "V_RES", "V_MID"),
        "C21": ("1F 3.0V", "V_MID", "GND"),
        "C3": ("1u", "FAN_VBUS", "GND"),
        "C4": ("100n", "FAN_VBUS", "GND"),
        "C2": ("10u", "VIN_OR", "GND"),
        "R34": ("1R", "GND", "C1_LEG"),
        "C1": ("22u", "VIN_OR", "C1_LEG"),
        "C22": ("4.7u", "V_RES", "GND"),
        "C23": ("10u", "V_SYS", "GND"),
        "C5": ("22u", "V_SYS", "GND"),
        "C6": ("22u", "V_SYS", "GND"),
    }.items():
        if parts[ref]["value"] != value or parts[ref]["nets"] != {"1": pin1, "2": pin2}:
            raise ValueError(f"Revisit screen for {ref}")
    for ref, code, rails in (
        ("U15", "C962069", {"1": "J1_PLUS", "2": "J1_MINUS", "3": "GND", "4": "+3V3"}),
        ("U2", "C138719", {"IN": "VIN_OR", "OUT": "V_RES", "ILIM": "ILIM"}),
        ("U9", "C44639442", {"IN": "V_RES", "SYS": "V_SYS", "BAT": "VBAT"}),
        ("U3", "C15483", {"VIN": "V_SYS", "VOUT": "+3V3"}),
    ):
        part = parts[ref]
        if part["lcsc"] != code or any(part["nets"].get(pin) != net for pin, net in rails.items()):
            raise ValueError(f"Revisit power path at {ref}")


class Point(NamedTuple):
    source: float
    reservoir: float
    system: float
    demand: float


@dataclass(frozen=True)
class Plant:
    j1: float = 4.75
    diode: float = 0.45
    limit_ma: float = LIMITS[0]
    farads: float = 0.45
    esr: float = 0.80
    efficiency: float = 0.80
    u2_ohm: float = 0.15
    u9_ohm: float = 0.47
    u9_limit: float = 0.445
    regulation: float = 4.41
    enable: float = 1.242 * (1 + 1 / 0.62 + 1 / 2.1)

    # Zero source resistance means j1 is already the loaded measurement.
    # With a fitted load line j1 is its intercept, before the measured sag.
    source_ohm: float = 0.0
    shunt_ohm: float = R38

    @property
    def supply(self):
        return self.j1 - self.diode - (self.source_ohm + self.shunt_ohm) * AUX

    @property
    def series(self):
        return self.source_ohm + self.shunt_ohm + self.u2_ohm

    def available(self, voltage):
        return min(self.limit_ma / 1000, max(0.0, (self.supply - voltage) / self.series))

    def ceiling_ma(self, internal):
        """Largest quasi-static load before U9 needs more than its input limit."""
        i = self.u9_limit
        src = min(
            self.limit_ma / 1000,
            max(0.0, (self.supply - internal + self.esr * (i + BIAS)) / (self.series + self.esr)),
        )
        sys_v = min(self.regulation, internal + self.esr * (src - i - BIAS) - i * self.u9_ohm)
        return 1000 * self.efficiency * i * sys_v / VOUT

    def sustainable_ma(self, voltage):
        """DC budget at this TP3 voltage, no net current from the capacitors."""
        i = max(0.0, self.available(voltage) - BIAS)
        return 1000 * self.efficiency * i * min(self.regulation, voltage - i * self.u9_ohm) / VOUT

    def operating_point(self, internal, load_ma):
        """Solve source, EDLC and constant-power converter demand together.

        Start with a linear Thevenin source. If the diode is reverse biased
        or U2 is current limiting, solve again on the appropriate branch.
        """
        p = VOUT * load_ma / (1000 * self.efficiency)
        rs, rc = self.series, self.esr
        source = 0.0
        limit = self.limit_ma / 1000
        if self.supply > 0 and limit > 0:
            resistance = rs * rc / (rs + rc)
            v = (rs * internal + rc * self.supply) / (rs + rc) - BIAS * resistance
            demand = required_current(p, v, resistance + self.u9_ohm, self.regulation)
            source = (self.supply - internal + rc * (demand + BIAS)) / (rs + rc)
        # With no J1, D1 isolates the reservoir. Never solve the fictitious
        # reverse current into a dead source before testing this branch.
        if source <= 0 or source >= limit:
            source = min(limit, max(0.0, source))
            v = internal + rc * (source - BIAS)
            demand = required_current(p, v, rc + self.u9_ohm, self.regulation)
        res = internal + rc * (source - demand - BIAS)
        return Point(source, res, min(self.regulation, res - self.u9_ohm * demand), demand)

    def cold_start(self):
        """Time and capacitor voltage at the nominal comparator rising edge."""
        i = self.available(self.enable)
        if i <= BIAS:
            raise ValueError("U4 cannot reach its rising threshold")
        cap = self.enable - (i - BIAS) * self.esr
        limited = self.limit_ma / 1000
        knee = self.supply - limited * self.series - (limited - BIAS) * self.esr
        knee = max(0.0, knee)
        t = min(knee, cap) * self.farads / (limited - BIAS)
        if cap > knee:
            final = self.supply - self.series * BIAS
            t += self.farads * (self.series + self.esr) * math.log((final - knee) / (final - cap))
        return t, cap

    def lowest_j1(self, load_ma):
        """Lowest loaded J1 that carries a steady load without a battery.

        Either TP3 sits at the U9 boundary, or U2 is at its limit and TP3
        must rise until that current is enough. Bursts need more.
        """
        power = VOUT * load_ma / (1000 * self.efficiency)
        limit = self.limit_ma / 1000 - BIAS
        if power / limit > self.regulation:
            raise ValueError("U2 cannot carry this load at any voltage")
        tp3 = max(MIN_TP3, power / limit + self.u9_ohm * limit)
        i = required_current(power, tp3, self.u9_ohm, self.regulation) + BIAS
        drop = (self.shunt_ohm + self.u2_ohm) * i + self.shunt_ohm * AUX
        return tp3 + self.diode + drop

    def step(self, cap, load_ma, dt):
        # Heun integration. The derivative is positive when charging.
        first = self.operating_point(cap, load_ma)
        rate = (first.source - first.demand - BIAS) / self.farads
        trial = self.operating_point(cap + dt * rate, load_ma)
        cap += 0.5 * dt * (rate + (trial.source - trial.demand - BIAS) / self.farads)
        # Check limits at the corrected state before the next load transition.
        return cap, first, self.operating_point(cap, load_ma)


def required_current(power, voltage, resistance, regulation):
    # Positive-voltage branch of I*(V-R*I)=P. Rounding away the small
    # root would give a poor estimate for light loads.
    disc = voltage**2 - 4 * resistance * power
    if disc < 0:
        raise ValueError("Outside constant-power operating range")
    return max(power / regulation, 2 * power / (voltage + math.sqrt(disc)))


def boundary(plant, low, peak):
    if peak >= plant.u9_limit:
        return "input_limit"
    if low <= MIN_TP3:
        return "input_management"
    return None


def qualify(plant, start, step_ms, wait_ma=WAIT_MA):
    """Require a continuous 100 ms under the assumed waiting load."""
    if step_ms <= 0 or 100 % step_ms or not (0 < wait_ma < math.inf):
        raise ValueError("Invalid wait step or load")
    if plant.sustainable_ma(READY) <= wait_ma:
        return None
    dwell = 0
    for ms in range(0, 30000, step_ms):
        start, first, last = plant.step(start, wait_ma, step_ms / 1000)
        low = min(first.reservoir, last.reservoir)
        if boundary(plant, low, max(first.demand, last.demand)):
            return None
        dwell = dwell + step_ms if low >= READY else 0
        if dwell >= 100:
            return (ms + step_ms) / 1000, start
    return None


def cycle_load(profile, step_ms):
    if step_ms <= 0 or sum(t for t, _ in profile) not in (100, 200):
        raise ValueError("Expected a 100 or 200 ms cycle with whole steps")
    if any(t <= 0 or t % step_ms or not (0 <= i < math.inf) for t, i in profile):
        raise ValueError("Invalid duration, step or current")
    return [i for t, i in profile for _ in range(0, t, step_ms)]


def replay(plant, cap, profile, duration=DURATION, step_ms=10):
    if not isinstance(duration, int) or duration <= 0 or not 0 < cap < math.inf:
        raise ValueError("Use a finite positive initial voltage and positive whole seconds")
    cycle = cycle_load(profile, step_ms)
    low, peak = math.inf, 0.0
    feed_min, feed_max = math.inf, 0.0
    local = AUX if plant.j1 > 0 else 0.0
    dt = step_ms / 1000
    prev = cap
    for ms in range(0, duration * 1000, step_ms):
        if ms == (duration - 1) * 1000:
            prev = cap
        cap, first, end = plant.step(cap, cycle[(ms // step_ms) % len(cycle)], dt)
        low = min(low, first.reservoir, end.reservoir)
        peak = max(peak, first.demand, end.demand)
        feed_min = min(feed_min, first.source, end.source)
        feed_max = max(feed_max, first.source, end.source)
        reason = boundary(plant, low, peak)
        if reason:
            # Discard the step that crossed a boundary. No post-limit estimates.
            return {
                "status": reason,
                "completed_ms": ms,
                "min_tp3_v": None,
                "peak_u9_ma": None,
                "last_second_mv": None,
            }
    return {
        "status": "complete",
        "completed_ms": duration * 1000,
        "min_tp3_v": low,
        "min_feed_a": feed_min + local,
        "max_feed_a": feed_max + local,
        "peak_u9_ma": 1000 * peak,
        "last_second_mv": 1000 * (cap - prev),
    }


def corners(voltages=(4.75, 5.0, 5.25)):
    for j1, vf, limit, cap, esr in product(
        voltages, (0.25, 0.35, 0.45), LIMITS, (0.45, 0.5, 0.65), (0.44, 0.8)
    ):
        plant = Plant(j1, vf, limit, cap, esr)
        yield plant
        yield Plant(j1, vf, limit, cap, esr, 0.90, 0.10, 0.33, 0.475, 4.50)


def screen(plant, step_ms=10):
    try:
        t, cold = plant.cold_start()
    except ValueError:
        # A measured weak source may never lift V_SYS to the U4 threshold.
        for name in PLANS:
            yield dict(**asdict(plant), plan=name, status="no_start")
        return
    ready = qualify(plant, cold, step_ms)
    for name, (wait, profile) in PLANS.items():
        start = ready if wait else (0.0, cold)
        row = dict(
            **asdict(plant),
            plan=name,
            cold_s=t,
            dc_at_ready_ma=plant.sustainable_ma(READY),
            period_ms=sum(t for t, _ in profile),
            mean_load_ma=sum(t * i for t, i in profile) / sum(t for t, _ in profile),
        )
        if start is None:
            yield dict(row, status="no_margin")
            continue
        delay, cap = start
        yield dict(
            row,
            wait_s=delay,
            start_ceiling_ma=plant.ceiling_ma(cap),
            **replay(plant, cap, profile, step_ms=step_ms),
        )


def main():
    check_board()
    out = ROOT / "build" / "reservoir.csv"
    out.parent.mkdir(exist_ok=True)
    rows = [row for plant in corners() for row in screen(plant)]
    with out.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(dict.fromkeys(k for row in rows for k in row)))
        writer.writeheader()
        writer.writerows(rows)
    for name in PLANS:
        group = [r for r in rows if r["plan"] == name]
        print(name, sum(r["status"] == "complete" for r in group), "/", len(group))
    print(out)


if __name__ == "__main__":
    main()
