import sys

import libsym

for spec in sys.argv[1:]:
    lib, name = spec.split(":")
    s = libsym.load(lib, name)
    print(f"== {spec}  fp={libsym.prop(s,'Footprint')}")
    for num, nm, x, y, a, et, u in sorted(libsym.pins(s), key=lambda p: (p[6], p[2], -p[3])):
        print(f"   u{u} {num:>4} {nm:<22} at {x:7.2f} {y:7.2f} {a:3d} {et}")
