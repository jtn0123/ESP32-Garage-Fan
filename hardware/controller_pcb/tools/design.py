"""The circuit: every part, its footprint, its JLCPCB number and its nets.

This file is the single source for the schematic. `gen_sch.py` turns it into
`fan_controller.kicad_sch`; the PCB is then built from the netlist KiCad
exports from that schematic, so the two cannot drift.

Net map values: a net name, or NC for a pin deliberately left open. Keys are
pin numbers, or pin names when a name covers several pins (the module's GND).
"""

NC = "NC"
PARTS = []

R0603 = "Resistor_SMD:R_0603_1608Metric"
R0805 = "Resistor_SMD:R_0805_2012Metric"
C0603 = "Capacitor_SMD:C_0603_1608Metric"
C0805 = "Capacitor_SMD:C_0805_2012Metric"
SOT23_6 = "Package_TO_SOT_SMD:SOT-23-6"
TACT = "Button_Switch_SMD:SW_Push_1P1T_XKB_TS-1187A"
TP = "TestPoint:TestPoint_Pad_D1.5mm"
HOLE = "MountingHole:MountingHole_2.7mm_M2.5"

# LCSC numbers, all checked against JLCPCB's assembly catalogue 2026-11-17
# (the battery parts and the lights 2026-12-25; the whole list again 2026-12-26).
R_LCSC = {
    "390": "C23151",
    "470": "C23179",
    "1k": "C21190",
    "4.7k": "C23162",
    "5.1k": "C23186",
    "10k": "C25804",
    "47k": "C25819",
    "100k": "C25803",
    "180k": "C22827",
    "620k": "C23219",
    "1M": "C22935",
    "2M": "C22976",
}
C_LCSC = {
    "22n": ("C21122", C0603),
    "100n": ("C14663", C0603),
    "1u": ("C15849", C0603),
    "4.7u": ("C19666", C0603),
    "10u": ("C15850", C0805),
    "22u": ("C45783", C0805),
}


def part(ref, sym, value, fp, lcsc, nets, group, at=None, note=""):
    PARTS.append(
        dict(
            ref=ref,
            sym=sym,
            value=value,
            fp=fp,
            lcsc=lcsc,
            nets=nets,
            group=group,
            at=at,
            note=note,
        )
    )


def R(ref, value, a, b, group):
    part(ref, "Device:R", value, R0603, R_LCSC[value], {"1": a, "2": b}, group)


def C(ref, value, a, b, group):
    lcsc, fp = C_LCSC[value]
    part(ref, "Device:C", value, fp, lcsc, {"1": a, "2": b}, group)


# ---------------------------------------------------------------- fan port
# The fan SOURCES 5 V on pin 1 and takes PWM on D+. It is not USB.
part(
    "J1",
    "Connector:USB_A",
    "FAN (not USB)",
    "fanctl:USB_A_Jing_C46407_Horizontal",
    "C46407",
    {"1": "FAN_VBUS", "2": "FAN_DM", "3": "FAN_DP", "4": "GND", "SH": "GND"},
    "fan",
    at=(0, 17.78),
)
part(
    "U8",
    "Power_Protection:USBLC6-2SC6",
    "USBLC6-2SC6",
    SOT23_6,
    "C7519",
    {"1": "FAN_DM", "6": "FAN_DM", "3": "FAN_DP", "4": "FAN_DP", "5": "FAN_VBUS", "2": "GND"},
    "fan",
    at=(38.1, 17.78),
)
# Buffer runs from the fan's own 5 V, so it cannot drive an unpowered fan.
# /OE is tied low; the pull-down on A holds the line LOW (= fan off on this
# rig, see docs/HARDWARE.md "polarity gotcha") whenever the ESP32 is in reset.
part(
    "U5",
    "74xGxx:74AHCT1G125",
    "SN74AHCT1G125",
    "Package_TO_SOT_SMD:SOT-23-5",
    "C7484",
    {"1": "GND", "2": "FAN_PWM", "3": "GND", "4": "FAN_DRV", "5": "FAN_VBUS"},
    "fan",
    at=(81.28, 17.78),
)
R("R17", "470", "FAN_DRV", "FAN_DP", "fan")
R("R16", "10k", "FAN_PWM", "GND", "fan")
R("R18", "10k", "FAN_VBUS", "FAN_DM", "fan")
# Bleed. Strong enough that a hot D1's leakage from USB-C cannot look like the fan's 5 V.
R("R1", "1k", "FAN_VBUS", "GND", "fan")
C("C3", "1u", "FAN_VBUS", "GND", "fan")
C("C4", "100n", "FAN_VBUS", "GND", "fan")
part(
    "D1",
    "Device:D_Schottky",
    "SS14",
    "Diode_SMD:D_SMA",
    "C2480",
    {"2": "FAN_VBUS", "1": "VIN_OR"},
    "fan",
)

# ------------------------------------------------------------ service USB-C
part(
    "J2",
    "Connector:USB_C_Receptacle_USB2.0_16P",
    "USB-C service",
    "Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12",
    "C165948",
    {
        "VBUS": "USBC_VBUS",
        "GND": "GND",
        "CC1": "CC1",
        "CC2": "CC2",
        "D-": "USB_DM",
        "D+": "USB_DP",
        "SBU1": NC,
        "SBU2": NC,
        "SHIELD": "GND",
    },
    "usbc",
    at=(0, 27.94),
)
part(
    "U7",
    "Power_Protection:USBLC6-2SC6",
    "USBLC6-2SC6",
    SOT23_6,
    "C7519",
    {"1": "USB_DM", "6": "USB_DM", "3": "USB_DP", "4": "USB_DP", "5": "USBC_VBUS", "2": "GND"},
    "usbc",
    at=(48.26, 15.24),
)
R("R14", "5.1k", "CC1", "GND", "usbc")
R("R15", "5.1k", "CC2", "GND", "usbc")
# Bleed. While the fan powers the board, two currents reach the empty socket's power pin: D2's
# leakage, and about 1 mA from the module's own 2.2 k pull-up on D+, through U7. A USB-C port
# waits for less than 0.8 V there before it switches on. 390 R holds it near 0.4 V; the 1 k
# first drawn left 0.8 V or more. It takes 13 mA and 64 mW from USB-C while that is plugged in.
R("R35", "390", "USBC_VBUS", "GND", "usbc")
part(
    "D2",
    "Device:D_Schottky",
    "SS14",
    "Diode_SMD:D_SMA",
    "C2480",
    {"2": "USBC_VBUS", "1": "VIN_OR"},
    "usbc",
)

# ---------------------------------------------------------------- power
# VIN_OR -> 150 mA limiter -> supercap reservoir -> charger and its bypass
# diode -> buck-boost -> 3.3 V
part(
    "U2",
    "fanctl:TPS2553DRV",
    "TPS2553DRV",
    "Package_SON:WSON-6-1EP_2x2mm_P0.65mm_EP1x1.6mm",
    "C138719",
    {
        "IN": "VIN_OR",
        "EN": "VIN_OR",
        "ILIM": "ILIM",
        "FAULT": NC,
        "OUT": "V_RES",
        "GND": "GND",
        "EP": "GND",
    },
    "power",
    at=(12.7, 12.7),
)
# Plugging in a live cable makes its inductance ring with C1, and U2 is rated for 7 V at
# most. R34 damps that: by simulation the peak drops from as much as 7.6 V (2 m of heavy
# USB-A to USB-C cable) to 5.3 V. It carries no supply current, only C1's. 0805, to take
# the pulse. C2 sits directly on the input. It is 4.7 uF because, with C1 behind R34, a
# short on U2's output would otherwise lift this node past 7 V as U2 trips.
C("C1", "22u", "VIN_OR", "C1_LEG", "power")
part("R34", "Device:R", "1R", R0805, "C25271", {"1": "GND", "2": "C1_LEG"}, "power")
C("C2", "4.7u", "VIN_OR", "GND", "power")
R("R2", "180k", "ILIM", "GND", "power")  # 129/150/174 mA min/typ/max
# Two 3.0 V supercaps in series, hand-soldered, lying flat. They share up to 5.0 V, and
# unevenly if one is smaller, which could pass 2.7 V. 8 mm dia, 3.5 mm
# pitch, up to 22 mm long, low ESR (well under 1 ohm each).
SUPERCAP = "fanctl:Supercap_D8_P3.5_Flat"
part(
    "C20",
    "Device:C_Polarized",
    "1F 3.0V",
    SUPERCAP,
    "",
    {"1": "V_RES", "2": "V_MID"},
    "power",
    note="hand-solder",
)
part(
    "C21",
    "Device:C_Polarized",
    "1F 3.0V",
    SUPERCAP,
    "",
    {"1": "V_MID", "2": "GND"},
    "power",
    note="hand-solder",
)
R("R3", "47k", "V_RES", "V_MID", "power")  # balancing
R("R4", "47k", "V_MID", "GND", "power")
# Enable with hysteresis: on at 3.84 V rising, off at 2.58 V falling. U4's
# output only pulls down, and floats while its supply comes up, so it drives
# the converter through Q2: floating means Q2 off, converter off.
part(
    "U4",
    "fanctl:TLV3011B",
    "TLV3011BIDBVR",
    SOT23_6,
    "C20345920",
    {"OUT": "EN_N", "V-": "GND", "IN+": "VREF", "IN-": "EN_SENSE", "REF": "VREF", "V+": "V_SYS"},
    "power",
    at=(55.88, 12.7),
)
part(
    "Q2",
    "Transistor_FET:AO3401A",
    "AO3401A",
    "Package_TO_SOT_SMD:SOT-23",
    "C15127",
    {"D": "BB_EN", "S": "V_SYS", "G": "EN_N"},
    "power",
    at=(20.32, 38.1),
)
# 100 k, not more: a damp flux film across U4's pins must not be able to pull EN_N low.
R("R25", "100k", "V_SYS", "EN_N", "power")
C("C7", "100n", "V_SYS", "GND", "power")
R("R5", "1M", "V_SYS", "EN_SENSE", "power")
R("R6", "620k", "EN_SENSE", "GND", "power")
R("R7", "2M", "BB_EN", "EN_SENSE", "power")
# About 7 ms with the resistors above, so that the dip of one Wi-Fi burst does not switch
# the board off while the reservoir still has charge.
C("C8", "22n", "EN_SENSE", "GND", "power")
R("R8", "100k", "BB_EN", "GND", "power")  # low enough to swamp Q2's leakage
part(
    "U3",
    "fanctl:TPS63020DSJ",
    "TPS63020DSJR",
    "Package_DFN_QFN:DFN-14-1EP_3x4mm_P0.5mm_EP1.7x3.3mm",
    "C15483",
    {
        "VIN": "V_SYS",
        "VINA": "VINA",
        "EN": "BB_EN",
        "PS/SYNC": "GND",
        "L1": "SW1",
        "L2": "SW2",
        "VOUT": "+3V3",
        "FB": "FB",
        "PG": NC,
        "GND": "GND",
        "PGND": "GND",
    },
    "power",
    at=(106.68, 15.24),
)
C("C5", "22u", "V_SYS", "GND", "power")
C("C6", "22u", "V_SYS", "GND", "power")
C("C9", "100n", "VINA", "GND", "power")  # must stay <= 220 nF
part(
    "L1",
    "Device:L",
    "1.5uH",
    "Inductor_SMD:L_Cenker_CKCS4020",
    "C5120871",
    {"1": "SW1", "2": "SW2"},
    "power",
)
C("C10", "22u", "+3V3", "GND", "power")
C("C11", "22u", "+3V3", "GND", "power")
C("C12", "22u", "+3V3", "GND", "power")
R("R9", "1M", "+3V3", "FB", "power")
R("R10", "180k", "FB", "GND", "power")  # 0.5 V * (1 + 1M/180k) = 3.28 V
# Bleed: empties the 3.3 V rail while the converter is off. Without it the sense
# dividers would hold the rail part-way up through the module's pins, and the module
# only resets for certain when EN starts below 0.8 V.
R("R33", "4.7k", "+3V3", "GND", "power")

# ----------------------------------------------------- battery (optional)
# U9 sits between the reservoir and the converter. On the fan or USB-C it
# passes the reservoir to V_SYS and charges the battery; when the reservoir
# drops below the battery it switches V_SYS to the battery. Charge rate (5 mA
# up), stop voltage and on/off are set over I2C (address 0x6A).
#
# No battery fitted: D4 feeds V_SYS straight from the reservoir, so the board
# never depends on what the charger does with an empty battery pin. With a
# battery it is reverse-biased and keeps the battery out of the supercaps.
part(
    "U9",
    "fanctl:BQ25186DLH",
    "BQ25186DLHR",
    "fanctl:WSON-10-1EP_2.2x2mm_P0.4mm_EP0.9x1.5mm",
    "C44639442",
    {
        "IN": "V_RES",
        "SYS": "V_SYS",
        "BAT": "VBAT",
        "/PG": NC,
        "/CE": "CHG_OFF",
        "GND": "GND",
        "TS/MR": "BAT_TS",
        "SDA": "SDA",
        "SCL": "SCL",
        "/INT": NC,
        "EP": "GND",
    },
    "battery",
    at=(25.4, 12.7),
)
# Reverse-polarity guard: a pack wired backwards turns Q1 off.
part(
    "Q1",
    "Transistor_FET:AO3401A",
    "AO3401A",
    "Package_TO_SOT_SMD:SOT-23",
    "C15127",
    {"D": "BAT_IN", "S": "VBAT", "G": "GND"},
    "battery",
    at=(81.28, 12.7),
)
# Fitted by hand on the underside, and only when a battery is used. Pin 1 is
# the battery's +, the same way round as the Feather's battery socket.
part(
    "J6",
    "Connector_Generic:Conn_01x02",
    "BATTERY (optional)",
    "fanctl:JST_S2B-PH-K_Horizontal_0.8mm_Holes",
    "C173752",
    {"1": "BAT_IN", "2": "GND"},
    "battery",
    at=(116.84, 12.7),
    note="hand-solder",
)
part(
    "D4",
    "Device:D_Schottky",
    "B5819W",
    "Diode_SMD:D_SOD-123",
    "C8598",
    {"2": "V_RES", "1": "V_SYS"},
    "battery",
)
# Stops charging near freezing and when hot, whatever the firmware asks for.
part(
    "TH1",
    "Device:Thermistor_NTC",
    "10k NTC",
    R0603,
    "C13564",
    {"1": "BAT_TS", "2": "GND"},
    "battery",
)
# The charger wants at least 1 uF on IN and BAT, counted at their working voltage,
# where a 1 uF part has less than that left.
C("C22", "4.7u", "V_RES", "GND", "battery")
C("C23", "10u", "V_SYS", "GND", "battery")
C("C24", "4.7u", "VBAT", "GND", "battery")
# Charger off until the firmware pulls this low. It holds only while the 3.3 V is up.
R("R26", "100k", "+3V3", "CHG_OFF", "battery")
R("R27", "1M", "VBAT", "SENSE_BAT", "battery")
R("R28", "1M", "SENSE_BAT", "GND", "battery")
C("C25", "100n", "SENSE_BAT", "GND", "battery")

# ---------------------------------------------------------------- MCU
MCU = {
    "3V3": "+3V3",
    "GND": "GND",
    "EN": "EN",
    "IO0": "BOOT",
    "IO1": "SENSE_FAN_5V",
    "IO2": "SENSE_RES",
    "IO11": "MOSI",
    "IO12": "SCK",
    "IO13": "MISO",
    "IO33": "EPD_DC",
    "IO34": "EPD_CS",
    "IO48": "SRAM_CS",
    "IO35": "SD_CS",
    "IO47": "WING_D11",
    "IO21": "WING_D12",
    "IO38": "SDA",
    "IO39": "SCL",
    "IO36": "BTN_MODE",
    "IO37": "BTN_DOWN",
    "IO40": "BTN_UP",
    "IO41": "BTN_OFF",
    "IO42": "STATUS_R",
    "IO14": "STATUS_G",
    "IO15": "STATUS_B",
    "IO9": "AIR_R",
    "IO8": "AIR_G",
    "IO10": "SENSE_BAT",
    "IO16": "CHG_OFF",
    # Not IO18: the chip drives that one HIGH for 60 us as it powers up. IO17 only goes low.
    "IO17": "FAN_PWM",
    "IO18": "IO18",
    "USB_D-": "USB_DM",
    "USB_D+": "USB_DP",
    "TXD0": "TXD0",
    "RXD0": "RXD0",
    # strapping pins and the PSRAM chip-select stay open
    "IO3": NC,
    "IO45": NC,
    "IO46": NC,
    "IO26": NC,
    "IO4": NC,
    "IO5": NC,
    "IO6": NC,
    "IO7": NC,
}
part(
    "U1",
    "RF_Module:ESP32-S3-MINI-1",
    "ESP32-S3-MINI-1-N4R2",
    "RF_Module:ESP32-S2-MINI-1",
    "C3013941",
    MCU,
    "mcu",
    at=(27.94, 53.34),
)
C("C13", "10u", "+3V3", "GND", "mcu")
C("C14", "100n", "+3V3", "GND", "mcu")
R("R11", "10k", "+3V3", "EN", "mcu")
C("C15", "1u", "EN", "GND", "mcu")
R("R19", "100k", "FAN_VBUS", "SENSE_FAN_5V", "mcu")
R("R20", "100k", "SENSE_FAN_5V", "GND", "mcu")
C("C16", "100n", "SENSE_FAN_5V", "GND", "mcu")
R("R21", "100k", "V_RES", "SENSE_RES", "mcu")
R("R22", "100k", "SENSE_RES", "GND", "mcu")
C("C17", "100n", "SENSE_RES", "GND", "mcu")

# ---------------------------------------------------------------- lights
# Two three-colour LEDs: status (D3, named FAN) and air quality (D5). Each colour has its own
# pin, which lights it when LOW, so both stay dark until the firmware drives them.
# The datasheet gives green and blue 2.6 to 3.4 V at 20 mA only. At the 1 to 2 mA they get
# here they need less, so 3.3 V is enough; a high one would be a little dimmer. Red gets
# about 3 mA.
# One-wire "smart" LEDs would not do: their datasheets want 3.5 to 4.5 V.
# D5 shows green, amber and red, so its blue is left out.
R("R23", "470", "STATUS_R", "STATUS_RK", "lights")
R("R29", "470", "STATUS_G", "STATUS_GK", "lights")
R("R30", "470", "STATUS_B", "STATUS_BK", "lights")
R("R31", "470", "AIR_R", "AIR_RK", "lights")
R("R32", "470", "AIR_G", "AIR_GK", "lights")
for ref, name, blue, at in (
    ("D3", "STATUS", "STATUS_BK", (10.16, 30.48)),
    ("D5", "AIR", NC, (45.72, 30.48)),
):
    part(
        ref,
        "Device:LED_RAGB",
        f"{name} red/green/blue",
        "fanctl:LED_RGB_1.6x1.5mm",
        "C965840",
        {"1": f"{name}_RK", "2": "+3V3", "3": f"{name}_GK", "4": blue},
        "lights",
        at=at,
    )

# ---------------------------------------------------------------- controls
for ref, net, label in (
    ("SW1", "BTN_MODE", "AUTO/MAN"),
    ("SW2", "BTN_DOWN", "MINUS"),
    ("SW3", "BTN_UP", "PLUS"),
    ("SW4", "BTN_OFF", "OFF"),
    ("SW5", "EN", "RESET"),
    ("SW6", "BOOT", "BOOT"),
):
    part(ref, "Switch:SW_Push", label, TACT, "C318884", {"1": net, "2": "GND"}, "ui")

# ------------------------------------------------- display wing and sensors
# The e-ink FeatherWing carries female sockets, so these are male pin rows.
part(
    "J4",
    "Connector_Generic:Conn_01x16",
    "WING long row",
    "Connector_PinHeader_2.54mm:PinHeader_1x16_P2.54mm_Vertical",
    "",
    {
        "1": "EN",
        "2": "+3V3",
        "3": NC,
        "4": "GND",
        "5": NC,
        "6": NC,
        "7": NC,
        "8": NC,
        "9": NC,
        "10": NC,
        "11": "SCK",
        "12": "MOSI",
        "13": "MISO",
        "14": NC,
        "15": NC,
        "16": NC,
    },
    "wing",
    at=(5.08, 30.48),
    note="hand-solder",
)
part(
    "J5",
    "Connector_Generic:Conn_01x12",
    "WING short row",
    "Connector_PinHeader_2.54mm:PinHeader_1x12_P2.54mm_Vertical",
    "",
    {
        "1": NC,
        "2": NC,
        "3": NC,
        "4": NC,
        "5": "WING_D12",
        "6": "WING_D11",
        "7": "EPD_DC",
        "8": "EPD_CS",
        "9": "SRAM_CS",
        "10": "SD_CS",
        "11": NC,
        "12": NC,
    },
    "wing",
    at=(45.72, 30.48),
    note="hand-solder",
)
C("C19", "100n", "+3V3", "GND", "wing")
part(
    "J3",
    "Connector_Generic_MountingPin:Conn_01x04_MountingPin",
    "SENSORS (STEMMA QT)",
    "Connector_JST:JST_SH_SM04B-SRSS-TB_1x04-1MP_P1.00mm_Horizontal",
    "C160404",
    {"1": "GND", "2": "+3V3", "3": "SDA", "4": "SCL", "MP": "GND"},
    "wing",
    at=(81.28, 20.32),
)
part(
    "U6",
    "Sensor:BME280",
    "BME280",
    "Package_LGA:Bosch_LGA-8_2.5x2.5mm_P0.65mm_ClockwisePinNumbering",
    "C92489",
    {
        "VDD": "+3V3",
        "VDDIO": "+3V3",
        "GND": "GND",
        "CSB": "+3V3",
        "SDI": "SDA",
        "SCK": "SCL",
        "SDO": "BME_ADDR",
    },
    "wing",
    at=(106.68, 25.4),
)
R("R24", "10k", "+3V3", "BME_ADDR", "wing")  # SDO high = I2C address 0x77
C("C18", "100n", "+3V3", "GND", "wing")
R("R12", "4.7k", "+3V3", "SDA", "wing")
R("R13", "4.7k", "+3V3", "SCL", "wing")

# ---------------------------------------------------------------- test pads
for i, net in enumerate(
    (
        "GND",
        "+3V3",
        "V_RES",
        "FAN_VBUS",
        "FAN_DP",
        "FAN_DM",
        "TXD0",
        "RXD0",
        "IO18",
        "BB_EN",
        "VBAT",
    ),
    1,
):
    part(f"TP{i}", "Connector:TestPoint", net, TP, "", {"1": net}, "test")
for i in range(1, 7):
    part(f"H{i}", "Mechanical:MountingHole", "M2.5", HOLE, "", {}, "mech")

# Nets that need an explicit "this is a supply" marker for the rule check.
POWER_FLAGS = ("GND", "+3V3", "FAN_VBUS", "USBC_VBUS", "V_RES", "V_SYS")

REV = "B"
# Bare copper or holes: nothing to buy or place.
NOT_IN_BOM = ("TP", "H", "#")

# Schematic sheet: group origin (mm), title, two-pin parts per row, and where
# the row of two-pin parts starts relative to the origin.
GROUPS = {
    "fan": ((20, 25), "FAN PORT  -  5 V in, PWM out. NOT USB.", 5, (5.08, 50.8)),
    "usbc": ((27.94, 120), "SERVICE USB-C  -  flashing and recovery", 3, (48.26, 40.64)),
    "power": (
        (150, 25),
        "POWER  -  current limit, supercap reservoir, 3.3 V buck-boost",
        12,
        (5.08, 50.8),
    ),
    "battery": (
        (440, 125),
        "OPTIONAL BATTERY  -  I2C charger, bypass diode, reverse guard",
        6,
        (5.08, 45.72),
    ),
    "mcu": ((150, 125), "ESP32-S3-MINI-1-N4R2", 2, (73.66, 12.7)),
    "wing": ((270, 125), "DISPLAY WING HEADERS, SENSOR PORT, BAROMETER", 5, (5.08, 68.58)),
    "lights": ((440, 225), "LIGHTS  -  status, and air quality", 5, (5.08, 7.62)),
    "ui": ((20, 232), "BUTTONS", 6, (5.08, 7.62)),
    "test": ((280, 225), "TEST PADS", 11, (5.08, 5.08)),
    "mech": ((20, 280), "MOUNTING HOLES", 6, (5.08, 5.08)),
}
FLOW_PITCH = {"test": 12.7, "mech": 12.7}
FLAGS_AT = (149.86, 261.62)
