"""Rev C stack shared by the component models, both shells and fit tests.

All Z dimensions are mm from the controller's top surface. The socket
dimensions are qualification limits. Measure the actual FeatherWing before
buying the custom headers. Neither the PCB file nor a photo gives wipe depth.
"""

STANDOFF = 15.0
WING_T = 1.6
WING_TOP = STANDOFF + WING_T
PANEL_T = 2.1  # maximum including adhesive, with a further gap in the lid
GLASS_TOP = WING_TOP + PANEL_T

# Samtec HMTSW, single row, lead 09, 0.460 inch exposed post. Trim tails only.
PITCH = 2.54
POST = 0.64
INSULATOR = 2.54
TIP = INSULATOR + 0.460 * 25.4
TAIL = 2.65  # total below insulator, including the PCB
SOCKET_DEPTH = 4.5
SOCKET_WIDTH = 5.2
SLOT = 1.08  # clearance envelope, not a model of the internal spring
CAN_D = 9.0
CAN_L = 22.0
CAN_LIFT = 0.2

# Move the roof and the card opening WITH the stack. The pane stock stays
# fixed. A different cutout must still leave a ledge on every side.
GLASS_ROOM = 1.2
LEDGE_T = 1.25
PANE_BED = 0.6
PANE_T = 0.5
PANE_SIZE = (54.0, 29.2)
PANE_SLACK = 0.35


def roof(glass_top):
    return glass_top + GLASS_ROOM + LEDGE_T + PANE_BED


def validate_stack():
    if min(STANDOFF - SOCKET_DEPTH - CAN_D - CAN_LIFT, STANDOFF - TIP) < 0.6:
        raise ValueError("Insufficient socket-to-can or pin-tip clearance")
    if TIP - (STANDOFF - 3.8) < 2.8:
        raise ValueError("Check contact engagement in the shallowest allowed socket")
    if not 0 < POST < SLOT < PITCH or TAIL <= 1.6:
        raise ValueError("Invalid header dimensions")
    if not 0 < PANE_T < PANE_BED or LEDGE_T < 1.2 or PANE_SLACK < 0.3:
        raise ValueError("Pane retention or support is insufficient")


validate_stack()
