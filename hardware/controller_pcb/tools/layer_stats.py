"""Print track length per copper layer and the via count. Run with KiCad's Python."""

import collections
import os
import sys

import pcbnew

board = pcbnew.LoadBoard(
    sys.argv[1]
    if len(sys.argv) > 1
    else os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fan_controller.kicad_pcb"
    )
)
stats = collections.Counter()
for t in board.GetTracks():
    if t.GetClass() == "PCB_VIA":
        stats["vias"] += 1
    else:
        stats[board.GetLayerName(t.GetLayer()) + " mm"] += t.GetLength() / 1e6
print({k: round(v) for k, v in stats.items()})
