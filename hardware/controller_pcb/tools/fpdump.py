import os
import sys

from libsym import KICAD
from sexpr import find, first, parse

FP = os.path.join(KICAD, "SharedSupport", "footprints")
for spec in sys.argv[1:]:
    lib, name = spec.split(":")
    t = parse(open(os.path.join(FP, lib + ".pretty", name + ".kicad_mod")).read())
    d = first(t, "descr")
    print("==", spec, "|", (d[1] if d else "")[:110])
    xs = []
    ys = []
    for p in find(t, "pad"):
        at = first(p, "at")
        sz = first(p, "size")
        dr = first(p, "drill")
        x, y = float(at[1]), float(at[2])
        xs.append(x)
        ys.append(y)
        drill = "drill " + " ".join(dr[1:]) if dr else ""
        print(f"   pad {p[1]:>4} {p[2]:<9} at {x:7.3f} {y:7.3f} size {sz[1]}x{sz[2]} {drill}")
    for layer in ("F.CrtYd",):
        pts = []
        for g in find(t, "fp_line") + find(t, "fp_rect"):
            if first(g, "layer")[1] == layer:
                for k in ("start", "end"):
                    a = first(g, k)
                    pts.append((float(a[1]), float(a[2])))
        for g in find(t, "fp_poly"):
            if first(g, "layer")[1] == layer:
                for a in find(first(g, "pts"), "xy"):
                    pts.append((float(a[1]), float(a[2])))
        if pts:
            print(
                "   courtyard",
                min(p[0] for p in pts),
                min(p[1] for p in pts),
                max(p[0] for p in pts),
                max(p[1] for p in pts),
            )
