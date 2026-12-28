"""Where every part sits on the board.

Coordinates are millimetres in the display wing's own frame (Adafruit's board
file for product 4814): x to the right, y down, origin at the wing outline's
top-left corner as seen from above with the wing rotated so its long header
row is at the top. The four wing mounting holes and both header rows are taken
from that file, so the wing drops straight on.

Rotation is KiCad's: degrees counter-clockwise seen from the top.
"""

from design import REV

# Board edges in wing coordinates.
LEFT, TOP, RIGHT, BOTTOM = -2.0, -1.5, 67.0, 60.0
CORNER = 2.0
EDGE_MARGIN = 0.6  # no tracks or vias this close to the board edge
POUR_MARGIN = 0.45  # and no pours: JLCPCB wants 0.4 mm of bare board beside a scored edge
# J2's metal shell lies flat on the board here, with only solder mask between: ground pour only.
USBC_SHELL = (51.98, 55.0, 59.62, BOTTOM)
# No tracks or vias under a standoff or screw head: an eight-sided fence this
# far out from each hole centre (a 5 mm hex standoff reaches 2.9 mm).
HOLE_MARGIN = 2.9
# Both cable shields and the battery/NTC returns need solid copper. J1.4
# would otherwise have just one isolated spoke in the top pour.
SOLID_GROUND_PADS = ("J1", "J2", "J6", "J7")
# Widen in priority order. Give the switching converter, energy storage
# and battery paths first choice, followed by the source-limited feeds.
WIDE_NETS = (
    "/V_SYS",
    "/V_RES",
    "/V_MID",
    "/VBAT",
    "/BAT_IN",
    "/VIN_OR",
    "/FAN_VBUS",
    "/FAN_IN",
    "/USBC_VBUS",
    "/USB_5V",
    "/USB_SW",
)
WIDE_STEPS = (1.2, 1.0, 0.8, 0.6, 0.5, 0.4)
# Sheet offset: wing (0, 0) sits here on the KiCad page.
OX, OY = 100.0, 60.0

# Wing geometry from the Adafruit board file.
WING = (0.0, -0.381, 60.96, 40.132)  # outline incl. mounting ears
# The picture area: 48.55 x 23.705 (250 x 122 dots of 0.1942), 2.73 in from the glass's
# left end and centred top to bottom, from the panel maker's drawing.
WING_GLASS = (3.73, 7.97, 52.28, 31.67)
WING_PANEL = (1.0, 5.22, 60.2, 34.42)  # panel envelope, height defined in stack.py
LONG_ROW = (6.35, 9.652)  # pin 1 (RESET), 16 pins to the right
SHORT_ROW = (16.51, 29.972)  # pin 1 (VBAT), 12 pins to the right

# Footprints KiCad ships without a 3D shape (and our own): the file in 3d/ to
# show for each. tools/gen_3d.py draws them.
MODELS = {
    "USB_A_Jing_C46407_Horizontal": "fan_socket.step",
    "JST_PH_S2B-PH-K_1x02_P2.00mm_Horizontal": "ph_side_entry.step",
    "PinHeader_1x16_P2.54mm_Vertical": "wing_header_16.step",
    "PinHeader_1x12_P2.54mm_Vertical": "wing_header_12.step",
    "Onsemi_X2QFN-12_1.6x1.6mm_P0.4mm": "fusb303b.step",
    "ESP32-S3-MINI-1": "esp32_s3_mini_1.step",
    "SW_Push_1P1T_XKB_TS-1187A": "tact_switch_5mm.step",
    "USB_C_Receptacle_HRO_TYPE-C-31-M-12": "usb_c_socket.step",
    "Supercap_D8_P3.5_Flat": "supercap_8x20_flat.step",
    "WSON-10-1EP_2.2x2mm_P0.4mm_EP0.9x1.5mm": "charger_wson10.step",
    "LED_RGB_1.6x1.5mm": "led_rgb.step",
}
WING_MODEL = "display_wing.step"

# No copper near the module's antenna, which hangs past the wing's right edge.
ANTENNA_KEEPOUT = (61.9, TOP, RIGHT, 41.5)

# Fitted on the underside of the board, by hand.
UNDERSIDE = ("J6", "J7")

PLACE = {
    # mounting: H1-H4 match the wing's holes, H5/H6 support the button strip
    "H1": (2.54, 2.159, 0),
    "H2": (58.42, 2.159, 0),
    "H3": (2.54, 37.592, 0),
    "H4": (58.42, 37.592, 0),
    "H5": (18.5, 55.5, 0),
    "H6": (64.3, 55.5, 0),
    # wing headers
    "J4": (LONG_ROW[0], LONG_ROW[1], 90),
    "J5": (SHORT_ROW[0], SHORT_ROW[1], 90),
    "C19": (9.5, 13.0, 0),
    # module, antenna to the right
    "U1": (56.75, 19.8, 270),
    "C14": (58.2, 10.6, 0),
    "C13": (58.5, 8.3, 0),
    "R20": (47.5, 9.6, 90),
    "C16": (49.3, 9.6, 90),
    "R22": (51.1, 9.6, 90),
    "C17": (52.9, 9.6, 90),
    "R19": (48.4, 5.8, 0),
    "R21": (52.0, 5.8, 0),
    "R11": (59.0, 29.6, 0),
    "C15": (59.0, 31.4, 0),
    "TP7": (53.36, 29.49, 0),
    "TP8": (50.45, 29.51, 0),
    "TP9": (56.23, 29.61, 0),
    # 22 ohms at the module. Keep the pair over the continuous In1 plane.
    "R36": (44.45, 19.35, 180),
    "R37": (44.45, 20.95, 180),
    # Reservoir: one supercap flat along the top edge, one between the rows
    "C20": (7.6, 3.4, 0),
    "C21": (3.5, 19.8, 0),
    "R3": (3.0, 12.9, 0),
    "R4": (3.0, 14.7, 0),
    # 3.3 V converter, between the header rows
    "U3": (37.5, 17.5, 0),
    "L1": (37.5, 23.0, 180),
    "C5": (42.2, 17.6, 0),
    "C6": (42.2, 15.4, 0),
    "C10": (33.2, 18.45, 180),
    "C11": (33.2, 20.5, 180),
    "C12": (33.2, 22.55, 180),
    "R33": (29.75, 20.5, 90),
    # the parts that sense the 3.3 V, right at the converter's own pins
    "C9": (36.0, 13.65, 90),
    "R9": (32.7, 15.95, 270),
    "R10": (34.22, 15.95, 90),
    # fan port and its driver
    "J1": (3.3, 48.0, 0),
    "U8": (8.88, 43.16, 0),
    "U5": (4.0, 43.0, 0),
    "D1": (11.0, 38.2, 0),
    "R1": (23.25, 33.45, 0),
    "C3": (9.55, 32.9, 0),
    "R38": (12.23, 42.8, 90),
    # J1 power measurement. Each sense resistor sits at its own R38 pad.
    "R53": (14.04, 43.7525, 90),
    "R54": (14.04, 41.8475, 270),
    "U15": (12.85, 32.4, 90),
    "C33": (16.23, 32.95, 0),
    "R40": (1.65, 26.7, 0),
    "C4": (6.5, 39.75, 90),  # beside U5, whose supply pin it steadies
    "R16": (6.46, 34.5, 0),
    "R17": (9.55, 34.5, 0),
    "R18": (6.46, 32.9, 0),
    "TP4": (0.5, 29.5, 0),
    "TP5": (0.5, 32.2, 0),
    "TP6": (3.6, 32.2, 0),
    # Independently latched fan gate and direct sensing of J1.
    "U13": (6.15, 27.05, 0),
    "U14": (12.77, 26.65, 180),
    "R47": (7.55, 31.25, 180),
    "R48": (7.55, 29.69, 0),
    "R49": (16.85, 25.65, 180),
    "R50": (16.85, 27.4, 0),
    "R51": (21.05, 25.65, 0),
    "R52": (21.05, 27.4, 0),
    "C31": (9.40, 26.60, 270),
    "C32": (12.72, 29.20, 0),
    # current limiter
    "U2": (21.5, 36.5, 180),
    "C1": (18.58, 37.3, 90),
    "R34": (16.6, 36.0, 270),
    "C2": (19.55, 33.85, 0),
    "R2": (25.0, 36.5, 90),
    # battery charger and its helpers, right of the comparator
    "U9": (49.5, 36.5, 0),
    "Q3": (49.55, 33.05, 0),
    "C22": (53.0, 35.6, 0),
    "C23": (45.8, 35.1, 180),
    "C24": (45.9, 36.9, 180),
    "R46": (53.0, 37.7, 0),
    "Q1": (45.4, 39.8, 0),
    "R27": (40.6, 5.7, 0),
    "R41": (50.3, 41.2, 180),
    "J7": (36.7, 50.2, 0),
    "R42": (42.0, 1.6, 0),
    "C29": (42.0, 3.4, 0),
    "R28": (43.7, 5.7, 0),
    "C25": (37.45, 5.7, 0),
    "R26": (50.3, 39.5, 0),
    # battery socket, on the underside between the two rows of buttons
    "J6": (30.0, 50.2, 0),
    # enable comparator
    "U4": (38.0, 36.6, 0),
    "Q2": (28.9, 35.6, 180),
    "R25": (29.0, 38.1, 180),
    "R5": (33.0, 33.0, 0),
    "R6": (36.1, 33.0, 0),
    "R7": (39.2, 33.0, 0),
    "C8": (42.3, 33.0, 0),
    "C7": (33.0, 35.6, 0),
    "R8": (33.0, 37.4, 0),
    "TP1": (20.0, 40.65, 0),
    "TP2": (23.5, 40.65, 0),
    "TP3": (27.0, 40.65, 0),
    "TP10": (30.5, 40.65, 0),
    "TP11": (34.0, 40.65, 0),
    "TP12": (16.5, 40.65, 0),
    "TP13": (37.5, 40.65, 0),
    "TP14": (41.0, 40.65, 0),
    # buttons: AUTO/MAN, minus, plus, OFF, then RESET and BOOT below
    "SW1": (18.5, 45.6, 0),
    "SW2": (27.0, 45.6, 0),
    "SW3": (35.5, 45.6, 0),
    "SW4": (44.0, 45.6, 0),
    "SW5": (27.0, 54.5, 0),
    "SW6": (35.5, 54.5, 0),
    # lights, in a column right of OFF: the fan's level with the button row, the
    # air quality's under it
    "D3": (51.5, 45.6, 0),
    "R23": (49.2, 45.6, 90),
    "R29": (53.38, 45.6, 90),
    "R30": (51.5, 47.9, 0),
    "D5": (51.5, 50.6, 0),
    "R31": (49.2, 50.4, 90),
    "R32": (47.4, 50.4, 90),
    # sensor port, barometer, service USB-C
    "J3": (43.5, 56.9, 0),
    "J2": (55.8, 57.25, 0),
    "U10": (59.28, 50.37, 90),
    "U11": (58.32, 46.99, 0),
    "C26": (57.1, 44.2, 0),
    "C27": (61.26, 46.97, 90),
    "C30": (61.55, 50.4, 90),
    "R39": (64.63, 50.96, 180),
    # VBUS monitor, away from the sensitive switch nodes.
    "U12": (47.7, 2.2, 0),
    "C28": (51.4, 1.6, 90),
    "R43": (44.65, 2.0, 90),
    "R44": (45.7, -0.5, 0),
    "R45": (53.95, 1.6, 90),
    "U7": (55.35, 48.5, 180),
    "R14": (60.4, 42.6, 0),
    "R15": (60.42, 44.25, 0),
    "R35": (57.1, 42.5, 0),
    "D2": (64.4, 46.13, 90),
    "U6": (35.1, 2.5, 0),
    "C18": (38.2, 1.6, 0),
    "R24": (38.2, 3.4, 0),
    "R12": (33.9, 5.65, 0),
    "R13": (55.6, 5.7, 0),
}

# Silkscreen text at fixed spots: (text, x, y, size mm, rotation). JLCPCB promises
# sharp letters from 1.0 mm: what a wrong connection would damage gets that size.
LABELS = (
    ("J1 FAN ONLY", 20.4, 50.5, 1.0, 0),
    ("NOT USB", 20.0, 52.0, 1.0, 0),
    ("AUTO", 18.5, 42.13, 0.8, 0),
    ("SPEED -", 27.0, 42.13, 0.8, 0),
    ("SPEED +", 35.5, 42.13, 0.8, 0),
    ("OFF", 44.0, 42.13, 0.8, 0),
    ("FAN", 51.25, 43.7, 0.8, 0),
    ("AIR", 51.2, 52.25, 0.8, 0),
    ("SW5 RESET", 27.0, 58.3, 0.8, 0),
    ("SW6 BOOT", 35.5, 58.3, 0.8, 0),
    ("J3 SENSORS", 43.5, 52.9, 0.8, 0),
    ("J2", 61.6, 56.5, 0.8, 90),
    ("+", 28.3, 50.2, 1.0, 0),
    ("-", 33.7, 50.2, 1.0, 0),
    ("J6 BAT", 31.0, 51.7, 0.8, 0),
    ("GARAGE FAN CONTROLLER", 21.5, 12.35, 0.88, 0),
    (f"rev {REV}", 21.5, 13.85, 0.8, 0),
    ("C20 SUPERCAP 1F 3V", 21.0, 3.4, 0.8, 0),
    ("C21 SUPERCAP 1F 3V", 17.0, 19.8, 0.8, 0),
    # test pads: each name straight above its own pad
    ("GND", 20.36, 39.2, 0.8, 0),
    ("MID", 16.5, 39.2, 0.8, 0),
    ("SYS", 37.5, 39.2, 0.8, 0),
    ("/CE", 41.0, 39.2, 0.8, 0),
    ("3V3", 23.5, 39.2, 0.8, 0),
    ("VRES", 27.0, 39.2, 0.8, 0),
    ("EN", 30.5, 39.2, 0.8, 0),
    ("VBAT", 34.0, 39.2, 0.8, 0),
    ("TX", 53.4, 28.02, 0.8, 0),
    ("RX", 50.45, 28.02, 0.8, 0),
    ("IO18", 56.23, 28.02, 0.8, 0),
    ("FAN 5V", 3.7, 29.5, 0.8, 0),
    ("PWM", 0.5, 33.65, 0.8, 0),
    ("D-", 3.6, 33.65, 0.8, 0),
)

# The same on the underside, still in top-view coordinates.
UNDERSIDE_LABELS = (
    ("TS", 36.7, 48.45, 0.8, 0),
    ("0", 38.7, 48.45, 0.8, 0),
    ("T", 40.7, 48.45, 0.8, 0),
    ("J7", 43.2, 50.2, 0.9, 0),
    ("+", 26.9, 50.2, 1.0, 0),
    ("-", 35.1, 50.2, 1.0, 0),
    ("J6 BATTERY: 1-CELL LI-ION, 4.2 V", 31.0, 53.2, 1.0, 0),
    ("CHECK + AND - FIRST", 31.0, 54.9, 1.0, 0),
)

# What a part does, printed beside it in the nearest free spot: ref -> (text,
# the side to prefer). tools/silk.py finds the spot.
NAMES = {
    "J4": ("DISPLAY", "left"),
}
# Schematic names at fixed spots: ref -> (x, y, rotation). Three of the
# top buttons carry theirs underneath, and OFF beside its name.
REF_AT = {
    "SW1": (18.5, 49.1, 0),
    "SW2": (27.0, 49.1, 0),
    "SW3": (34.6, 49.2, 0),
    "SW4": (47.4, 42.25, 0),
    # the parts round the two lights
    "D3": (49.1, 43.7, 0),
    "R23": (47.96, 45.6, 90),
    "R29": (53.85, 43.7, 0),
    "R30": (48.95, 47.9, 0),
    "D5": (51.5, 49.19, 0),
    "R31": (48.65, 52.25, 0),
    "R32": (45.4, 50.4, 0),
    "R16": (6.46, 35.92, 0),
    "C8": (42.0, 34.3, 0),
    # crowded spots, where the nearest free place would read as a neighbour's
    "U3": (38.7, 14.5, 0),
    "R9": (32.7, 13.0, 90),
    "R10": (34.22, 13.0, 90),
    "R6": (35.3, 34.3, 0),
    "R20": (46.3, 7.3, 0),
}
# Every other part gets its schematic name (R5, C12, U3 ...) in the nearest
# free spot, except these: holes have nothing to say, test pads carry their
# signal instead, and the rest are already named in LABELS. (The supercaps
# are named twice: in LABELS under the body, and beside it where it shows.)
NO_REFERENCE = ("H", "TP", "J1", "J2", "J3", "J6", "J7", "SW5", "SW6")
NAME_SIZE = 0.8
# Parts whose courtyard is far larger than the part (the module's includes its
# antenna clearance): use the drawn body when finding room for text.
BODY_FROM_FAB = ("U1",)
