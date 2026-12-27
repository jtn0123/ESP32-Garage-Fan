"""Read the routed board with KiCad's bundled Python. Coordinates in mm."""

import json
from pathlib import Path

import design
import layout as L
import pcbnew

board = pcbnew.LoadBoard("fan_controller.kicad_pcb")
parts = {p["ref"]: p for p in design.PARTS}
pads = []
drills = []
tracks = []
refs = {}
artwork = {
    ".gts": pcbnew.F_Mask,
    ".gbs": pcbnew.B_Mask,
    ".gtp": pcbnew.F_Paste,
    ".gbp": pcbnew.B_Paste,
}
apertures = {suffix: [] for suffix in artwork}


def pad_outline(pad, layer):
    """Export the pad polygon, including rotation, corner radii and chamfers."""
    shape = pcbnew.SHAPE_POLY_SET()
    pad.TransformShapeToPolySet(shape, layer, 0, 200, pcbnew.ERROR_INSIDE)
    if shape.OutlineCount() != 1 or shape.HasHoles():
        raise ValueError("Expected a single solid pad aperture")
    contour = shape.COutline(0)
    vertices = (contour.CPoint(i) for i in range(contour.PointCount()))
    return [(point.x / 1e6, -point.y / 1e6) for point in vertices]


for fp in board.GetFootprints():
    ref = fp.GetReference()
    part = parts[ref]
    name = str(fp.GetFPID().GetLibItemName())
    if name != part["fp"].split(":")[1] or fp.GetValue() != part["value"]:
        raise ValueError(f"Unexpected footprint/value on {ref}")
    if ref in refs:
        raise ValueError(f"Duplicate {ref}")
    at = fp.GetPosition()
    x, y, rotation = L.PLACE[ref]
    if abs(at.x / 1e6 - x - L.OX) > 1e-4 or abs(at.y / 1e6 - y - L.OY) > 1e-4:
        raise ValueError(f"Placement has changed on {ref}. Refresh the case or placement table.")
    if abs((fp.GetOrientationDegrees() - rotation + 180) % 360 - 180) > 1e-4:
        raise ValueError(f"Unexpected rotation on {ref}")
    if fp.IsFlipped() != (ref in L.UNDERSIDE):
        raise ValueError(f"Wrong board face on {ref}")
    if not ref.startswith(L.NO_REFERENCE) and not fp.Reference().IsVisible():
        raise ValueError(f"Missing reference {ref}")
    models = [m.m_Filename for m in fp.Models()]
    if (not ref.startswith(("H", "TP")) and ref != "J7") and not models:
        raise ValueError(f"No 3D model for {ref}")
    refs[ref] = {
        "model": models,
        "angle": fp.GetOrientationDegrees(),
        "back_label": fp.Reference().GetLayer() == pcbnew.B_SilkS,
    }
    for pad in fp.Pads():
        # Include unnumbered stencil windows and non-plated holes too.
        for suffix, layer in artwork.items():
            if pad.IsOnLayer(layer):
                apertures[suffix].append((ref, pad.GetNumber(), pad_outline(pad, layer)))
        pos, size = pad.GetPosition(), pad.GetSize()
        drill = pad.GetDrillSize()
        if drill.x:
            w, h = drill.x / 1e6, drill.y / 1e6
            if w != h:
                rotation = pad.GetOrientationDegrees() % 180
                if rotation not in (0.0, 90.0):
                    raise ValueError(f"Oblique slot on {ref}")
                if rotation == 90:
                    w, h = h, w
            drills.append(
                (pad.GetAttribute() != pcbnew.PAD_ATTRIB_NPTH, pos.x / 1e6, -pos.y / 1e6, w, h)
            )
        layers = [
            i
            for i, ly in enumerate((pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu))
            if pad.IsOnLayer(ly)
        ]
        pads.append(
            [
                ref,
                pad.GetNumber(),
                pad.GetNetname(),
                pos.x / 1e6,
                -pos.y / 1e6,
                size.x / 1e6,
                size.y / 1e6,
                layers,
                pad.IsOnLayer(pcbnew.F_Paste),
                pad.IsOnLayer(pcbnew.F_Mask),
            ]
        )
if set(refs) != set(parts):
    raise ValueError("Board/design mismatch")


def xy(point):
    return (round(point.x / 1e6 - L.OX - L.LEFT, 5), round(point.y / 1e6 - L.OY - L.TOP, 5))


for t in board.GetTracks():
    via = isinstance(t, pcbnew.PCB_VIA)
    if via:
        diameter = t.GetDrillValue() / 1e6
        drills.append((True, t.GetStart().x / 1e6, -t.GetStart().y / 1e6, diameter, diameter))
    if t.GetLayer() in (pcbnew.In1_Cu, pcbnew.In2_Cu) and not via:
        raise ValueError(f"Unexpected routing on a reference plane: {t.GetNetname()}")
    tracks.append(
        [
            t.GetNetname(),
            xy(t.GetStart()),
            xy(t.GetEnd()),
            0.6 if via else t.GetWidth() / 1e6,
            "via" if via else t.GetLayerName(),
        ]
    )
for name, data in (
    ("pads", pads),
    ("drills", drills),
    ("tracks", tracks),
    ("footprints", refs),
    ("apertures", apertures),
):
    Path("build", name + ".json").write_text(json.dumps(data, sort_keys=True))
print(f"Recorded {len(pads)} pads on {len(refs)} parts, {len(tracks)} tracks/vias")
