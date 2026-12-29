"""Fast fail-closed tests for pin assignments, operating limits and hand assembly."""

from itertools import product
import math
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import design
import gen_fab
import stack

ROOT = Path(__file__).resolve().parents[1]


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


parts = {p["ref"]: p for p in design.PARTS}
pins = {k: p["nets"] for k, p in parts.items()}
value = {k: p["value"] for k, p in parts.items()}


def wiring():
    require(len(parts) == len(design.PARTS), "Duplicate reference")
    header = (ROOT / "commissioning/rev_d.h").read_text()
    for const, net in (
        ("Sda", "SDA"),
        ("Scl", "SCL"),
        ("ChargeRequest", "CHG_REQ"),
        ("PackTemperature", "PACK_TEMP"),
        ("FanHold", "ARM_HOLD"),
        ("FanClock", "ARM_CLK"),
        ("ArmReadbackN", "IO18"),
        ("FanPwm", "FAN_PWM"),
        ("FanRail", "SENSE_FAN_5V"),
        ("Reservoir", "SENSE_RES"),
        ("Battery", "SENSE_BAT"),
        ("UsbValid", "USB_VALID"),
    ):
        m = re.search(rf"\bk{const}\s*=\s*(\d+)", header)
        require(
            m and design.MCU["IO" + m[1]] == net,
            f"Fixture pin k{const} disagrees with U1",
        )
    src = ROOT.parents[1] / "firmware/arduino/src"
    for name in ("config.h", "fan/rehearsal_main.cpp"):
        require(
            '#include "feather_target.h"' in (src / name).read_text(),
            f"No target guard in {name}",
        )
    require(
        value["U5"] == "SN74LV1T08DBVR"
        and pins["U5"]
        == {
            "1": "FAN_ARM",
            "2": "FAN_PWM",
            "3": "GND",
            "4": "FAN_DRV",
            "5": "FAN_VBUS",
        },
        "Fan gate",
    )
    require(
        pins["U14"]
        == {
            "1": "ARM_CLK",
            "2": "+3V3",
            "3": "ARM_Q_N",
            "4": "GND",
            "5": "FAN_ARM",
            "6": "ARM_RD_N",
            "7": "+3V3",
            "8": "+3V3",
        }
        and value["U14"] == "74LVC1G74DC,125"
        and pins["U13"]
        == {
            "OUT": "ARM_RD_N",
            "V-": "GND",
            "V+": "+3V3",
            "REF": "J1_REF",
            "IN-": "J1_REF",
            "IN+": "J1_SENSE",
        }
        and value["U13"] == "TLV3011BIDBVR",
        "Wrong fan loss detector or latch",
    )
    for ref, first, second, resistance in (
        ("R47", "FAN_IN", "J1_SENSE", "220k"),
        ("R48", "J1_SENSE", "GND", "100k 0.1%"),
        ("R49", "ARM_HOLD", "ARM_RD_N", "4.7k"),
        ("R52", "ARM_Q_N", "IO18", "1k"),
    ):
        require(
            value[ref] == resistance and set(pins[ref].values()) == {first, second},
            f"Wrong fan interlock connection {ref}",
        )
    require(
        pins["TP9"]["1"] == "IO18" and "FAN_ARM" not in design.MCU.values(),
        "Latch bypass",
    )
    for ref, net in (
        ("R50", "ARM_HOLD"),
        ("R51", "ARM_CLK"),
        ("R16", "FAN_PWM"),
        ("R40", "FAN_ARM"),
        ("R41", "CHG_REQ"),
    ):
        require(
            value[ref] == "10k" and set(pins[ref].values()) == {net, "GND"},
            f"{ref} pulldown",
        )
    require(
        pins["Q3"] == {"D": "CHG_OFF", "S": "GND", "G": "CHG_REQ"}
        and pins["U9"]["/CE"] == "CHG_OFF"
        and pins["U9"]["TS/MR"] == "BAT_TS"
        and pins["U9"]["IN"] == "V_RES"
        and pins["U9"]["SYS"] == "V_SYS"
        and pins["U9"]["BAT"] == "VBAT"
        and pins["Q1"] == {"D": "BAT_IN", "S": "VBAT", "G": "GND"},
        "Charger inhibit",
    )
    require(
        pins["J7"] == {"1": "BAT_TS", "2": "GND", "3": "PACK_TEMP"}
        and pins["J6"] == {"1": "BAT_IN", "2": "GND"},
        "Pack connector polarity",
    )
    require(
        value["R26"] == "10k"
        and value["R46"] == "47k"
        and set(pins["R26"].values()) == {"CHG_OFF", "V_RES"}
        and set(pins["R46"].values()) == {"CHG_OFF", "GND"},
        "Missing independent /CE bias",
    )
    require(
        [r for r, n in pins.items() if {"V_RES", "V_SYS"} <= set(n.values())] == ["U9"]
        and "D4" not in parts,
        "Charger bypass",
    )
    require(
        pins["J1"] == {"1": "FAN_IN", "2": "FAN_DM", "3": "FAN_DP", "4": "GND", "SH": "GND"}
        and pins["D1"] == {"1": "VIN_OR", "2": "FAN_VBUS"}
        and pins["D2"] == {"1": "VIN_OR", "2": "USB_SW"},
        "Fan connector or supply isolation",
    )
    require(
        pins["J2"]["D-"] == "USB_DM"
        and pins["J2"]["D+"] == "USB_DP"
        and pins["U1"]["USB_D-"] == "MCU_DM"
        and pins["U1"]["USB_D+"] == "MCU_DP"
        and pins["J3"] == {"1": "GND", "2": "+3V3", "3": "SDA", "4": "SCL", "MP": "GND"},
        "Service pair or STEMMA QT cable",
    )
    for ref, ohms, a, b in (
        ("R3", "47k", "V_RES", "V_MID"),
        ("R4", "47k", "V_MID", "GND"),
        ("R17", "470", "FAN_DRV", "FAN_DP"),
        ("R36", "22", "MCU_DM", "USB_DM"),
        ("R37", "22", "MCU_DP", "USB_DP"),
        ("R38", "1R", "FAN_IN", "FAN_VBUS"),
        ("R39", "2.2R", "USBC_VBUS", "USB_5V"),
        ("R42", "10k", "+3V3", "PACK_TEMP"),
        ("R43", "267k 0.1%", "USBC_VBUS", "USB_SENSE"),
        ("R44", "100k 0.1%", "USB_SENSE", "GND"),
    ):
        require(value[ref] == ohms and set(pins[ref].values()) == {a, b}, f"Check {ref}")
    require(
        value["U10"] == "FUSB303BTMX"
        and pins["U10"]["7"] == "USB_PWR_N"
        and pins["U10"]["10"] == pins["U10"]["11"] == "GND"
        and pins["U10"]["5"] == pins["U10"]["9"] == "NC"
        and value["R14"] == "909k"
        and set(pins["R14"].values()) == {"SINK_SEL", "GND"},
        "USB-C sink only",
    )
    require(
        value["U11"] == "TPS22917LDBVR"
        and pins["U11"]
        == {
            "1": "USB_5V",
            "2": "GND",
            "3": "USB_PWR_N",
            "4": "USB_CT",
            "5": "NC",
            "6": "USB_SW",
        }
        and set(pins["C27"].values()) == {"USB_CT", "USB_5V"}
        and value["C27"] == "1n",
        "USB-C switch must be the active-low variant with QOD open",
    )
    require(
        pins["U12"]["IN+"] == "USB_SENSE"
        and pins["U12"]["IN-"] == pins["U12"]["REF"]
        and pins["U12"]["OUT"] == "USB_VALID"
        and value["U12"] == value["U13"] == "TLV3011BIDBVR",
        "USB VBUS comparator",
    )
    require(
        [parts[ref]["lcsc"] for ref in ("R34", "R38", "R39")] == ["C313850", "C844653", "C1854860"],
        "Recheck pulse ratings and the input simulation before changing damping resistors",
    )
    for ref, net in (
        ("TP1", "GND"),
        ("TP2", "+3V3"),
        ("TP3", "V_RES"),
        ("TP4", "FAN_VBUS"),
        ("TP5", "FAN_DP"),
        ("TP6", "FAN_DM"),
        ("TP7", "TXD0"),
        ("TP8", "RXD0"),
        ("TP9", "IO18"),
        ("TP10", "BB_EN"),
        ("TP11", "VBAT"),
        ("TP12", "V_MID"),
        ("TP13", "V_SYS"),
        ("TP14", "CHG_OFF"),
    ):
        require(pins[ref]["1"] == value[ref] == net, f"Unsafe service label at {ref}")
    for ref, plus, minus in (("C20", "V_RES", "V_MID"), ("C21", "V_MID", "GND")):
        require(
            pins[ref] == {"1": plus, "2": minus} and value[ref] == "1F 3.0V",
            f"{ref} polarity",
        )
    require(
        design.REV == "D"
        and pins["R38"] == {"1": "FAN_IN", "2": "FAN_VBUS"}
        and pins["R53"] == {"1": "FAN_IN", "2": "J1_PLUS"}
        and pins["R54"] == {"1": "FAN_VBUS", "2": "J1_MINUS"}
        and pins["C33"] == {"1": "+3V3", "2": "GND"}
        and value["C33"] == "100n"
        and all(value[r] == "10" and parts[r]["lcsc"] == "C25077" for r in ("R53", "R54"))
        and all(
            {ref for ref, nets in pins.items() if net in nets.values()} == {tap, "U15"}
            for net, tap in (("J1_PLUS", "R53"), ("J1_MINUS", "R54"))
        ),
        "J1 shunt direction, bypass or sense-only resistors",
    )
    require(
        value["U15"] == "INA219BIDCNR"
        and parts["U15"]["fp"] == "fanctl:SOT-23-8_TI_DCN"
        and parts["U15"]["lcsc"] == "C962069"
        and gen_fab.JLC_FIX["C962069"] == (180, 0, 0)
        and pins["U15"]
        == {
            "1": "J1_PLUS",
            "2": "J1_MINUS",
            "3": "GND",
            "4": "+3V3",
            "5": "SCL",
            "6": "SDA",
            "7": "GND",
            "8": "GND",
        },
        "INA219B DCN pinout, assembly or address 0x40",
    )
    yes, no = gen_fab.fitted()
    require(
        len(yes) == 117
        and len({p["lcsc"] for p in yes}) == 49
        and {p["ref"] for p in no} == {"C20", "C21", "J4", "J5", "J6", "J7"},
        "BOM partition",
    )
    print("Rev D pins, S2 guard, fan, USB, /CE, polarity and population checks passed.")


def trip_window(ratio, tolerance):
    """TLV3011B trip range with a 0.1% lower resistor, from -10 to 60 C.

    Reference 1.223-1.260 V at 25 C, 100 ppm/C drift. Offset 9 mV over
    temperature plus 8 mV hysteresis. Resistors at 100 ppm/C, opposed.
    """
    drift = 100e-6 * 35
    trips = [
        (ref * (1 + d) + err) * (1 + ratio * a / b)
        for ref, d, err, a, b in product(
            (1.223, 1.260),
            (-drift, drift),
            (-0.017, 0.017),
            (1 - tolerance - drift, 1 + tolerance + drift),
            (0.999 - drift, 1.001 + drift),
        )
    ]
    return min(trips), max(trips)


def limits():
    # TI TPS2553 equations 1-3. These apply at U2, not the cable.
    require(value["R2"] == "180k", "Check limiter")
    lo, nom, hi = (
        25230 / (180 * 1.01) ** 1.016,
        23950 / 180**0.977,
        22980 / (180 * 0.99) ** 0.94,
    )
    require(127 < lo < 128 and 149 < nom < 151 and 175 < hi < 177, "U2 current window")
    # Conservative combined reference, offset and full hysteresis allowance.
    require(value["R43"] == "267k 0.1%" and value["R44"] == "100k 0.1%", "VBUS divider")
    usb = trip_window(2.67, 0.001)
    require(usb[0] > 4.35 and usb[1] < 4.75, "USB VBUS window")

    # U13 stops the fan when J1 is lost, not when it only sags. Allow 1% R47.
    require(value["R47"] == "220k" and value["R48"] == "100k 0.1%", "J1 divider")
    j1 = trip_window(2.2, 0.01)
    require(j1[0] > 3.75 and j1[1] < 4.18, "J1 loss window")
    header = (ROOT / "commissioning/rev_d.h").read_text()
    low, high = (
        int(re.search(rf"\bk{name}FanMv = (\d+)", header)[1]) / 1000 for name in ("Min", "Max")
    )
    # Worst GPIO1 readings of TP4 at the ends of the approved J1 range. R38
    # carries U2 plus 6 mA at the low end and only bleeder R1 at the high end.
    require(value["R19"] == value["R20"] == "100k" and value["R38"] == "1R", "TP4 reading")
    floor = 2 * (0.495 * (4.75 - 1.01 * (hi / 1000 + 0.00604)) - 0.05)
    ceiling = 2 * (0.505 * 5.25 * (1 - 0.99 / 1010) + 0.05)
    require(low < floor and high > ceiling, "Fixture refuses an approved source")
    # The lowest real TP4 that passes the reading, J1 can only be higher.
    require((low / 2 - 0.05) / 0.505 > j1[1], "Fixture limit below the U13 trip")
    # Worst fast share from zero with a matched 1.10 ratio, plus ESR.
    # Static leakage exercise uses 3 uA mismatch and opposing 1% balancers.
    require(value["R3"] == value["R4"] == "47k", "Balance")
    fast = 5.25 * 1.1 / 2.1 + hi / 1000 * 0.4
    steady = (5.25 + 47000 * 0.99 * 3e-6) * 1.01 / 2
    require(max(fast, steady) < 2.9, "EDLC screening window")

    # Vishay NTCLE203E3103FB0 + a 120k shunt on the TS probe only.
    # Vary bias, reference, 1% R25, 1% shunt and 0.75% beta. Envelope
    # both a simple B fit and Vishay's 3977 K material curve (doc 29049).
    # Require resistance checks on the finished loom and live tests of U9.
    def points(volts):
        results = []
        for v, i, r, b, k in product(
            volts, (36.5, 39.5), (9900, 10100), (0.9925, 1.0075), (118800, 121200)
        ):
            ntc = 1 / (i * 1e-6 / v - 1 / k)
            q = math.log(ntc / r) / b
            results.append(1 / (1 / 298.15 + q / 3977) - 273.15)
            results.append(
                1 / (3.354016e-3 + 2.569850e-4 * q + 2.620131e-6 * q**2 + 6.383091e-8 * q**3)
                - 273.15
            )
        return results

    hot = points((0.175, 0.195))
    cold = points((0.7775, 0.860))
    require(
        0 < min(cold) <= max(cold) < 15 and 35 < min(hot) <= max(hot) < 45,
        "TS guard band",
    )
    stack.validate_stack()
    print(
        f"U2 min/nom/max {lo:.2f}/{nom:.2f}/{hi:.2f} mA. "
        f"J1 loss {j1[0]:.3f}..{j1[1]:.3f} V. USB VBUS {usb[0]:.3f}..{usb[1]:.3f} V."
    )
    print(f"TP4 readings from an approved source {floor:.3f}..{ceiling:.3f} V.")
    print(f"EDLC fast {fast:.3f} V, steady {steady:.3f} V. Confirm individual cans under load.")
    print(
        f"Approximate TS trips {min(cold):.1f}..{max(cold):.1f} "
        f"and {min(hot):.1f}..{max(hot):.1f} C."
    )


if __name__ == "__main__":
    wiring()
    limits()
