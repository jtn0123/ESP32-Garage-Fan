"""Set the component seating plane to z=0 in the KiCad 10.0.7 STEP export.

The CLI can set the XY origin but exports the component plane at +1.595.
Change only the placement points in the root representation, retaining
the product structure, reference designators, colors and exact surfaces.
The final assemblies are re-read and compared with every separate body.
"""

import sys

from OCP.IFSelect import IFSelect_RetDone
from OCP.STEPControl import STEPControl_Reader, STEPControl_Writer
from OCP.StepGeom import StepGeom_Axis2Placement3d
from OCP.StepShape import StepShape_ShapeRepresentation

SEAT = 1.595


def align(source, dest):
    reader = STEPControl_Reader()
    if reader.ReadFile(source) != IFSelect_RetDone:
        raise ValueError(f"Cannot read {source}")
    model = reader.StepModel()
    # All KiCad root products have >100 instances. No individual footprint does.
    (root,) = (
        o
        for i in range(1, model.NbEntities() + 1)
        if isinstance(o := model.Value(i), StepShape_ShapeRepresentation) and o.NbItems() > 100
    )

    def placement(i):
        item = root.ItemsValue(i)
        if not isinstance(item, StepGeom_Axis2Placement3d):
            raise ValueError("Unexpected STEP representation")
        return item.Location()

    origin = placement(1)
    if any(origin.CoordinatesValue(j) != 0 for j in range(1, 4)):
        raise ValueError("Unexpected STEP datum")
    points = [placement(i) for i in range(2, root.NbItems() + 1)]
    zs = [p.CoordinatesValue(3) for p in points]
    if zs.count(SEAT) < 105 or zs.count(0.0) != 1 or set(zs) - {0.0, SEAT, -0.085}:
        raise ValueError(f"Unexpected KiCad seat heights {set(zs)}")
    for p, height in zip(points, zs):
        coord = p.Coordinates()
        coord.SetValue(3, height - SEAT)
        p.SetCoordinates(coord)
    if origin.CoordinatesValue(3) != 0:
        raise ValueError("Shared STEP datum")
    writer = STEPControl_Writer(reader.WS(), False)
    if writer.Write(dest) != IFSelect_RetDone:
        raise ValueError(f"Cannot write {dest}")


if __name__ == "__main__":
    align(*sys.argv[1:])
