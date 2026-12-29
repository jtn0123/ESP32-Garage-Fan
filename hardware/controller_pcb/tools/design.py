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
R1206 = "Resistor_SMD:R_1206_3216Metric"
R0805 = "Resistor_SMD:R_0805_2012Metric"
C0603 = "Capacitor_SMD:C_0603_1608Metric"
C0805 = "Capacitor_SMD:C_0805_2012Metric"
SOT23_6 = "Package_TO_SOT_SMD:SOT-23-6"
TACT = "Button_Switch_SMD:SW_Push_1P1T_XKB_TS-1187A"
TP = "fanctl:TestPoint_Pad_D1.5mm"
HOLE = "MountingHole:MountingHole_2.7mm_M2.5"

# Manufacturer codes in the factory BOM. The 0.1% divider and 1206 damping
# parts have distinct codes even where the resistance matches an ordinary 0603.
R_LCSC = {
    "22": "C23345",
    "2.7k": "C13167",
    "909k": "C138276",  # Yageo AC0603FR-07909KL, USB sink strap
    "267k 0.1%": "C705753",
    "100k 0.1%": "C122538",
    "470": "C23179",
    "1k": "C21190",
    "4.7k": "C23162",
    "10k": "C25804",
    "47k": "C25819",
    "100k": "C25803",
    "180k": "C22827",
    "220k": "C22961",
    "620k": "C23219",
    "1M": "C22935",
    "2M": "C22976",
}
C_LCSC = {
    "1n": ("C1588", C0603),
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
    {"1": "FAN_IN", "2": "FAN_DM", "3": "FAN_DP", "4": "GND", "SH": "GND"},
    "fan",
    at=(0, 17.78),
)
part(
    "U8",
    "Power_Protection:USBLC6-2SC6",
    "USBLC6-2SC6",
    SOT23_6,
    "C7519",
    {
        "1": "FAN_DM",
        "6": "FAN_DM",
        "3": "FAN_DP",
        "4": "FAN_DP",
        "5": "FAN_IN",
        "2": "GND",
    },
    "fan",
    at=(38.1, 17.78),
)
# A lone HIGH on GPIO17 must never command full speed. The two inputs
# default low independently. The gate is powered only from the fan branch.
part(
    "U5",
    "fanctl:SN74LV1T08",
    "SN74LV1T08DBVR",
    "Package_TO_SOT_SMD:SOT-23-5",
    "C2682144",
    {"1": "FAN_ARM", "2": "FAN_PWM", "3": "GND", "4": "FAN_DRV", "5": "FAN_VBUS"},
    "fan",
    at=(88.9, 17.78),
)
# R34, R38 and R39 see the plug-in pulses before the limiter. Use
# Vishay CRCW-HP e3 parts. The standard CRCW has different ratings.
part("R38", "Device:R", "1R", R1206, "C844653", {"1": "FAN_IN", "2": "FAN_VBUS"}, "fan")
R("R40", "10k", "FAN_ARM", "GND", "fan")
R("R17", "470", "FAN_DRV", "FAN_DP", "fan")
R("R16", "10k", "FAN_PWM", "GND", "fan")
R("R18", "10k", "FAN_IN", "FAN_DM", "fan")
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
    "fanctl:USB_C_Receptacle_HRO_TYPE-C-31-M-12",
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
# Keep D+/D- clamping independent of VBUS, even if the module is alive
# without a host. One series resistor at each module pad.
part(
    "U7",
    "fanctl:TPD2EUSB30",
    "TPD2EUSB30DRTR",
    "Package_TO_SOT_SMD:Texas_DRT-3",
    "C97502",
    {"1": "USB_DP", "2": "USB_DM", "3": "GND"},
    "usbc",
    at=(60.96, 15.24),
)
R("R36", "22", "MCU_DM", "USB_DM", "usbc")
R("R37", "22", "MCU_DP", "USB_DP", "usbc")
# Isolate the cable inductance from the input ceramics and limit the direct
# VBUS load. The FUSB303B supplies both dead-battery Rd terminations itself.
part(
    "R39",
    "Device:R",
    "2.2R",
    R1206,
    "C1854860",
    {"1": "USBC_VBUS", "2": "USB_5V"},
    "usbc",
)
R("R35", "2.7k", "USB_5V", "GND", "usbc")
C("C26", "4.7u", "USB_5V", "GND", "usbc")
C("C30", "100n", "USB_5V", "GND", "usbc")
# Sink only (PORT low at sample), autonomous GPIO mode (ADDR floating).
# OUT1 sinks for 1.5 A and 3 A advertisements only. In default-current
# mode D+/D- still work if the controller has its own power.
part(
    "U10",
    "fanctl:FUSB303B",
    "FUSB303BTMX",
    "fanctl:Onsemi_X2QFN-12_1.6x1.6mm_P0.4mm",
    "C895444",
    {
        # Swap the symmetric inputs to cross the pair once on the back.
        # ORIENT floats. No SuperSpeed lanes or orientation mux use it.
        "1": "CC2",
        "2": "CC1",
        "3": "SINK_SEL",
        "4": "USBC_VBUS",
        "5": NC,
        "6": NC,
        "7": "USB_PWR_N",
        "8": NC,
        "9": NC,
        "10": "GND",
        "11": "GND",
        "12": "USB_5V",
    },
    "sink",
    at=(20.32, 16.51),
)
R("R14", "909k", "SINK_SEL", "GND", "sink")
R("R15", "10k", "USB_5V", "USB_PWR_N", "sink")
# The L variant is active low. CT goes to VIN. QOD is deliberately open.
part(
    "U11",
    "fanctl:TPS22917L",
    "TPS22917LDBVR",
    SOT23_6,
    "C3235537",
    {
        "1": "USB_5V",
        "2": "GND",
        "3": "USB_PWR_N",
        "4": "USB_CT",
        "5": NC,
        "6": "USB_SW",
    },
    "sink",
    at=(85.09, 16.51),
)
C("C27", "1n", "USB_5V", "USB_CT", "sink")
part(
    "D2",
    "Device:D_Schottky",
    "SS14",
    "Diode_SMD:D_SMA",
    "C2480",
    {"2": "USB_SW", "1": "VIN_OR"},
    "sink",
)
# Sense the connector itself. TLV3011B has fail-safe inputs with 3V3 off.
# 1.242 x (1 + 267/100) = 4.558 V nominal, active high on IO4.
part(
    "U12",
    "fanctl:TLV3011B",
    "TLV3011BIDBVR",
    SOT23_6,
    "C20345920",
    {
        "OUT": "USB_VALID",
        "V-": "GND",
        "IN+": "USB_SENSE",
        "IN-": "USB_REF",
        "REF": "USB_REF",
        "V+": "+3V3",
    },
    "detect",
    at=(21.59, 16.51),
)
R("R43", "267k 0.1%", "USBC_VBUS", "USB_SENSE", "detect")
R("R44", "100k 0.1%", "USB_SENSE", "GND", "detect")
R("R45", "10k", "+3V3", "USB_VALID", "detect")
C("C28", "100n", "+3V3", "GND", "detect")

# Losing fan power must disarm the gate even when the reservoir, USB
# or battery keeps the MCU running. U13 senses raw J1 independently of
# the slow ADC divider. Its low output overrides a stuck-high ARM_HOLD.
# Releasing /RD alone never sets the latch. Only a new IO6 edge can arm.
# 1.242 x (1 + 220/100) = 3.974 V nominal. Keep the whole trip range below
# the J1 level where radio bursts stop the board. The 267k at R43 would trip
# at 4.558 V and block the fan on a sagging supply, even with a battery.
part(
    "U13",
    "fanctl:TLV3011B",
    "TLV3011BIDBVR",
    SOT23_6,
    "C20345920",
    {
        "OUT": "ARM_RD_N",
        "V-": "GND",
        "IN+": "J1_SENSE",
        "IN-": "J1_REF",
        "REF": "J1_REF",
        "V+": "+3V3",
    },
    "latch",
    at=(25.4, 12.7),
)
part(
    "U14",
    "fanctl:74LVC1G74",
    "74LVC1G74DC,125",
    "Package_SO:VSSOP-8_2.3x2mm_P0.5mm",
    "C503431",
    {
        "1": "ARM_CLK",
        "2": "+3V3",
        "3": "ARM_Q_N",
        "4": "GND",
        "5": "FAN_ARM",
        "6": "ARM_RD_N",
        "7": "+3V3",
        "8": "+3V3",
    },
    "latch",
    at=(86.36, 12.7),
)
R("R47", "220k", "FAN_IN", "J1_SENSE", "latch")
R("R48", "100k 0.1%", "J1_SENSE", "GND", "latch")
R("R49", "4.7k", "ARM_HOLD", "ARM_RD_N", "latch")
R("R50", "10k", "ARM_HOLD", "GND", "latch")
R("R51", "10k", "ARM_CLK", "GND", "latch")
# The complement has no connection to the output gate. R52 isolates
# the reset pulse on IO18, used as an input after reset. High = unarmed.
R("R52", "1k", "ARM_Q_N", "IO18", "latch")
C("C31", "100n", "+3V3", "GND", "latch")
C("C32", "100n", "+3V3", "GND", "latch")

# ---------------------------------------------------------------- power
# VIN_OR -> 150 mA limiter -> reservoir -> U9 power path -> buck-boost.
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
# R38/R39 damp the supply branches before any bulk capacitance. Retain
# the damped C1 branch and give the limiter a local 10 uF at its input.
C("C1", "22u", "VIN_OR", "C1_LEG", "power")
part("R34", "Device:R", "1R", R0805, "C313850", {"1": "GND", "2": "C1_LEG"}, "power")
C("C2", "10u", "VIN_OR", "GND", "power")
R("R2", "180k", "ILIM", "GND", "power")  # ~128/150/176 mA through U2, including R2 tolerance
# Matched 3.0 V EDLCs. Check the individual voltages as well as the sum.
SUPERCAP = "fanctl:Supercap_D8_P3.5_Flat"
part(
    "C20",
    "fanctl:EDLC",
    "1F 3.0V",
    SUPERCAP,
    "",
    {"1": "V_RES", "2": "V_MID"},
    "power",
    note="hand-solder",
)
part(
    "C21",
    "fanctl:EDLC",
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
    {
        "OUT": "EN_N",
        "V-": "GND",
        "IN+": "VREF",
        "IN-": "EN_SENSE",
        "REF": "VREF",
        "V+": "V_SYS",
    },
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
    at=(170.18, 15.24),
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
# Never bridge IN to SYS. With an open IN joint a live SYS could feed
# the pack through the BATFET independently of the charge controls.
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
# Reverse insertion protection only with the board unpowered and drained.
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
    "fanctl:Battery",
    "BATTERY (optional)",
    "Connector_JST:JST_PH_S2B-PH-K_1x02_P2.00mm_Horizontal",
    "C173752",
    {"1": "BAT_IN", "2": "GND"},
    "battery",
    at=(116.84, 12.7),
    note="hand-solder",
)
# Two sensors in thermal contact with the protected cell. One for U9,
# the second independently checked by the MCU. Both are 10k B3977.
# Only the TS probe has a 120k 1% shunt, installed in the pack harness.
part(
    "J7",
    "fanctl:Thermistors",
    "PACK NTC x2",
    "fanctl:Pack_NTC_P2.0",
    "",
    {"1": "BAT_TS", "2": "GND", "3": "PACK_TEMP"},
    "protect",
    at=(86.36, 13.97),
    note="hand-solder",
)
R("R42", "10k", "+3V3", "PACK_TEMP", "protect")
C("C29", "100n", "PACK_TEMP", "GND", "protect")
# The charger wants at least 1 uF on IN and BAT, counted at their working voltage,
# where a 1 uF part has less than that left.
C("C22", "4.7u", "V_RES", "GND", "battery")
C("C23", "10u", "V_SYS", "GND", "battery")
C("C24", "4.7u", "VBAT", "GND", "battery")
# /CE is high whenever IN can charge, even with a missing 3V3 supply.
# Q3 is the only sink. Its gate is held off across reset and power loss.
R("R26", "10k", "V_RES", "CHG_OFF", "protect")
R("R46", "47k", "CHG_OFF", "GND", "protect")
part(
    "Q3",
    "Transistor_FET:AO3400A",
    "AO3400A",
    "Package_TO_SOT_SMD:SOT-23",
    "C20917",
    {"D": "CHG_OFF", "G": "CHG_REQ", "S": "GND"},
    "protect",
    at=(21.59, 13.97),
)
R("R41", "10k", "CHG_REQ", "GND", "protect")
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
    "IO16": "CHG_REQ",
    # Not IO18: the chip drives that one HIGH for 60 us as it powers up. IO17 only goes low.
    "IO17": "FAN_PWM",
    "IO18": "IO18",
    "USB_D-": "MCU_DM",
    "USB_D+": "MCU_DP",
    "TXD0": "TXD0",
    "RXD0": "RXD0",
    # strapping pins and the PSRAM chip-select stay open
    "IO3": NC,
    "IO45": NC,
    "IO46": NC,
    "IO26": NC,
    "IO4": "USB_VALID",
    "IO5": "PACK_TEMP",
    "IO6": "ARM_CLK",
    "IO7": "ARM_HOLD",
}
part(
    "U1",
    "RF_Module:ESP32-S3-MINI-1",
    "ESP32-S3-MINI-1-N4R2",
    "fanctl:ESP32-S3-MINI-1",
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
    at=(127.0, 25.4),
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
        "V_MID",
        "V_SYS",
        "CHG_OFF",
    ),
    1,
):
    part(f"TP{i}", "Connector:TestPoint", net, TP, "", {"1": net}, "test")
for i in range(1, 7):
    part(f"H{i}", "Mechanical:MountingHole", "M2.5", HOLE, "", {}, "mech")

# Read both ends of the existing 1 ohm damping resistor. These two 10 ohm
# parts protect only the sense inputs (TI SBOS448G section 8.4). No extra
# series loss in the fan feed and no connection to the gate or its divider.
part(
    "U15",
    "Sensor_Energy:INA219BxDCN",
    "INA219BIDCNR",
    "fanctl:SOT-23-8_TI_DCN",
    "C962069",
    {
        "1": "J1_PLUS",
        "2": "J1_MINUS",
        "3": "GND",
        "4": "+3V3",
        "5": "SCL",
        "6": "SDA",
        "7": "GND",
        "8": "GND",
    },
    "monitor",
    at=(22.86, 15.24),
)
for ref, tap, sense in (("R53", "FAN_IN", "J1_PLUS"), ("R54", "FAN_VBUS", "J1_MINUS")):
    part(
        ref,
        "Device:R",
        "10",
        "Resistor_SMD:R_0402_1005Metric",
        "C25077",
        {"1": tap, "2": sense},
        "monitor",
    )
C("C33", "100n", "+3V3", "GND", "monitor")

# Nets that need an explicit "this is a supply" marker for the rule check.
POWER_FLAGS = ("GND", "+3V3", "FAN_IN", "FAN_VBUS", "USBC_VBUS", "V_RES", "V_SYS")

REV = "D"
# Bare copper or holes: nothing to buy or place.
NOT_IN_BOM = ("TP", "H", "#")

# Schematic sheet: group origin (mm), title, two-pin parts per row, and where
# the row of two-pin parts starts relative to the origin.
GROUPS = {
    "fan": ((20, 25), "FAN PORT  -  5 V in, PWM out. NOT USB.", 5, (5.08, 50.8)),
    "usbc": ((27.94, 120), "SERVICE USB-C  -  flashing and recovery", 3, (44.45, 38.1)),
    "power": (
        (150, 25),
        "POWER  -  current limit, supercap reservoir, 3.3 V buck-boost",
        13,
        (5.08, 50.8),
    ),
    "battery": (
        (440, 125),
        "POWER PATH  -  I2C charger and optional battery",
        6,
        (5.08, 45.72),
    ),
    "sink": ((20, 321), "USB-C  -  sink, switched power", 6, (5.08, 45.72)),
    "latch": (
        (150, 232),
        "FAN INTERLOCK  -  low J1 or IO7 clears, new IO6 edge arms",
        5,
        (5.08, 38.10),
    ),
    "detect": ((191, 321), "VBUS  -  self-powered detection", 5, (5.08, 45.72)),
    "protect": (
        (348, 321),
        "PACK  -  charge interlock and cell probes",
        6,
        (5.08, 45.72),
    ),
    "mcu": ((150, 125), "ESP32-S3-MINI-1-N4R2", 2, (73.66, 12.7)),
    "wing": (
        (270, 125),
        "DISPLAY WING HEADERS, SENSOR PORT, BAROMETER",
        5,
        (5.08, 68.58),
    ),
    "lights": ((440, 225), "LIGHTS  -  status, and air quality", 5, (5.08, 7.62)),
    "ui": ((20, 232), "BUTTONS", 6, (5.08, 7.62)),
    "test": ((280, 225), "TEST PADS", 7, (5.08, 5.08)),
    "mech": ((20, 280), "MOUNTING HOLES", 6, (5.08, 5.08)),
    "monitor": (
        (442, 278),
        "J1 POWER  -  Kelvin taps at R38, I2C 0x40",
        3,
        (55.88, 15.24),
    ),
}
FLOW_PITCH = {"test": 17.78, "mech": 12.7}
FLAGS_AT = (279.4, 285.75)
