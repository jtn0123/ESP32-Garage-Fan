"""Check what was written, not just the in-memory solids used for export."""

from pathlib import Path
import sys

from gen_sensor_holder import check_mounts
from kit_manifest import PRINTS
import numpy as np
from PIL import Image
from pypdf import PdfReader
import stack
from verify_fit import read, require


def check_surface(name, source, target):
    """Check every vertex, edge midpoint and face centre against the other surface."""
    import vtk
    from vtk.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray

    points = vtk.vtkPoints()
    points.SetData(numpy_to_vtk(np.asarray(target.vertices), deep=True))
    cells = vtk.vtkCellArray()
    cells.SetData(
        3, numpy_to_vtkIdTypeArray(np.asarray(target.faces, dtype=np.int64).ravel(), deep=True)
    )
    data = vtk.vtkPolyData()
    data.SetPoints(points)
    data.SetPolys(cells)
    locator = vtk.vtkStaticCellLocator()
    locator.SetDataSet(data)
    locator.BuildLocator()

    closest = [0.0] * 3
    index, sub, squared = vtk.mutable(0), vtk.mutable(0), vtk.mutable(0.0)
    mids = source.vertices[source.edges_unique].mean(axis=1)
    for sample in np.vstack((source.vertices, mids, source.triangles_center)):
        locator.FindClosestPoint(sample, closest, index, sub, squared)
        if int(index) < 0 or not 0 <= float(squared) <= 0.02**2:
            raise ValueError(f"{name}: STL and STEP surfaces differ at {sample} mm")


def check_print_shape(name, mesh, step):
    """Volume and outside dimensions alone miss mirrored or relocated cutouts."""
    import trimesh

    # Join the coloured lettering to its body before comparing the exterior.
    # The only intended change in coordinates is a vertical move to the bed.
    solid, *others = step.Solids()
    if others:
        solid = solid.fuse(*others).clean()
    seated = solid.translate((0, 0, -solid.BoundingBox().zmin))
    vertices, faces = seated.tessellate(0.02, 0.1)
    reference = trimesh.Trimesh([v.toTuple() for v in vertices], faces)
    require(reference.is_volume, f"{name}: invalid STEP tessellation")
    check_surface(name, mesh, reference)
    check_surface(name, reference, mesh)


def walls(path, mesh):
    """Seeded ray sampling catches thin ribs in the PA12 prints.

    Test only nearly opposing faces, to skip bevels and tangential hits.
    This heuristic supplements actual cross-sections in verify_fit.
    """
    import trimesh
    import vtk

    reader = vtk.vtkSTLReader()
    reader.SetFileName(str(path))
    reader.Update()
    data = reader.GetOutput()
    locator = vtk.vtkStaticCellLocator()
    locator.SetDataSet(data)
    locator.BuildLocator()
    cell = vtk.vtkGenericCell()
    t, sub, index = vtk.mutable(0.0), vtk.mutable(0), vtk.mutable(0)
    point, uvw = [0.0] * 3, [0.0] * 3
    raw = trimesh.load_mesh(path, process=False)
    require(
        data.GetNumberOfCells() == len(raw.faces),
        f"{path}: inconsistent triangle count",
    )
    pts, ids = trimesh.sample.sample_surface(mesh, 100000, seed=100)
    for p, n in zip(pts, mesh.face_normals[ids]):
        if locator.IntersectWithLine(
            p - 0.002 * n, p - 1.01 * n, 1e-7, t, point, uvw, sub, index, cell
        ):
            if 0.002 + 1.008 * float(t) < 0.99 and np.dot(n, raw.face_normals[int(index)]) < -0.85:
                raise ValueError(f"{path}: thin opposing walls at {p}")


def prints(folder):
    import manifold3d
    import trimesh

    for name in PRINTS:
        path = folder / (name + ".stl")
        step = read(path.with_suffix(".step"))
        m = trimesh.load_mesh(path, process=False)
        m.merge_vertices()
        require(
            m.is_volume
            and m.is_watertight
            and m.is_winding_consistent
            and len(m.split(only_watertight=False)) == 1
            and m.area_faces.min() > 1e-10,
            f"{name}: invalid print mesh",
        )
        body = manifold3d.Manifold(
            manifold3d.Mesh(
                np.asarray(m.vertices, dtype="float32"),
                np.asarray(m.faces, dtype="uint32"),
            )
        )
        require(body.status() == manifold3d.Error.NoError, f"{name}: non-manifold STL")
        d = abs(m.volume / step.Volume() - 1.0)
        require(
            d < 0.001 and abs(m.bounds[0, 2]) < 1e-5,
            f"{name}: volume or bed datum mismatch",
        )
        dims = step.BoundingBox()
        require(
            np.allclose(m.extents, [dims.xlen, dims.ylen, dims.zlen], rtol=0, atol=0.02),
            f"{name}: size mismatch",
        )
        if name == "sensor_holder":
            require(check_mounts(step), "Sensor holder mounting features failed")
        check_print_shape(name, m, step)
        if name not in ("case_faceplate", "fan_cable_tag"):
            walls(path, m)
        print(
            f"{name}: {len(m.faces)} triangles, STEP volume difference {d:.3%}",
            flush=True,
        )
    for extra in (
        "case_extras_fitted",
        "case_extras_battery",
        "case_extras_battery_long",
        "case_extras_open",
    ):
        read(folder / (extra + ".step"))


def datum(shape):
    headers = [p for p in shape if len(p.Solids()) in (13, 17)]
    require(
        len(headers) == 2 and all(abs(p.BoundingBox().zmax - stack.TIP) < 1e-5 for p in headers),
        "Header seat must be z=0",
    )
    (board,) = [p.BoundingBox() for p in shape if abs(p.BoundingBox().xlen - 69) < 1e-4]
    require(
        abs(board.xmin) < 1e-5 and abs(board.ymax) < 1e-5 and abs(board.ymin + 61.5) < 1e-5,
        "Assembly XY origin",
    )


def dimensions(s):
    b = s.BoundingBox()
    return [s.Volume(), s.Area(), *s.Center().toTuple(), b.xlen, b.ylen, b.zlen]


def assemblies(folder):
    """Re-match every exported solid to its independently checked loose part."""
    for suffix in ("", "_battery", "_battery_long"):
        fitted = "fitted_battery" if suffix else "fitted"
        source = read(Path(f"build/{fitted}_origin.step"))
        datum(source)
        public = Path("fab/fan_controller" + ("_battery" if suffix else "_with_display") + ".step")
        if Path("fab").exists():
            require(
                model_signature(public) == model_signature(Path(f"build/{fitted}_origin.step")),
                f"Case checked against a different board than {public}",
            )
        members = [source]
        for name in (
            "case_base" + suffix,
            "case_lid",
            "case_faceplate",
            "case_extras" + (suffix or "_fitted"),
        ):
            members.append(read(folder / (name + ".step")))
        file = folder / f"assembly{suffix}.step"
        model = read(file)
        datum(model)
        actual = np.array([dimensions(s) for s in model.Solids()])
        expected = [dimensions(s) for m in members for s in m.Solids()]
        require(len(actual) == len(expected), f"Missing solid in {file}")
        # OCC's second STEP write perturbs areas/volumes of curved shells
        # by a few units in the fourth decimal. Position tolerance is 0.1 um.
        tolerance = np.array([0.001, 0.001] + [1e-4] * 6)
        for row in expected:
            indices = np.flatnonzero(np.all(np.abs(actual - row) <= tolerance, axis=1))
            require(len(indices) > 0, f"{file}: missing or shifted solid at {row[2:5]}")
            actual[indices[0]] = np.inf
        print(
            f"{file}: all {len(actual)} solids match their tested sizes and positions",
            flush=True,
        )


def model_signature(path):
    # STEP times, identifiers and order of presentation styles vary between
    # writes. Compare the physical solids after the full export round trip.
    values = []
    for solid in read(path).Solids():
        bounds = solid.BoundingBox()
        vector = [
            solid.Volume(),
            solid.Area(),
            len(solid.Faces()),
            len(solid.Edges()),
            *solid.Center().toTuple(),
            bounds.xmin,
            bounds.xmax,
            bounds.ymin,
            bounds.ymax,
            bounds.zmin,
            bounds.zmax,
        ]
        values.append(tuple(round(v, 5) for v in vector))
    return sorted(values)


def check_models():
    import gen_3d
    import layout

    # Execute exactly the model generator's normal entry point, directing
    # the output into a private folder next to this staged script.
    expected = set(layout.MODELS.values()) | {layout.WING_MODEL}
    dest = Path("build/models")
    dest.mkdir()
    gen_3d.write(dest)
    require({p.name for p in dest.glob("*.step")} == expected, "Local model list changed")
    for name in sorted(expected):
        require(
            model_signature(dest / name) == model_signature(Path("3d") / name),
            f"Stale component {name}. Run tools/gen_3d.py before exporting.",
        )
    print(f"Rebuilt and matched all {len(expected)} custom models.")


def order(folder):
    for file, components in (
        ("fan_controller", 122),
        ("fan_controller_with_display", 123),
        ("fan_controller_battery", 124),
    ):
        shape = read(folder / (file + ".step"))
        datum(shape)
        require(len(list(shape)) == components, f"Missing parts in {file}")
        print(f"{file}: {components} groups, {len(shape.Solids())} valid solids")
    for name in ("schematic", "assembly_top", "assembly_bottom"):
        reader = PdfReader(folder / (name + ".pdf"))
        require(
            len(reader.pages) == 1 and len(reader.pages[0].get_contents().get_data()) > 3000,
            f"Empty {name}",
        )


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    if folder.name == "models":
        check_models()
        sys.exit(0)
    if folder.name == "case":
        prints(folder)
        assemblies(folder)
    elif folder.name == "fab":
        order(folder)
    else:
        raise ValueError(folder)
    for image in folder.glob("*.png"):
        with Image.open(image, formats=("PNG",)) as pic:
            pic.load()
            require(
                min(pic.size) >= 900 and np.asarray(pic.convert("L")).std() > 4,
                f"Blank/small render {image}",
            )
