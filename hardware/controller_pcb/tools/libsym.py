"""Load symbols from KiCad's stock libraries, flattening `extends`."""

import copy
import os

from sexpr import Str, find, first, parse

KICAD = os.environ.get("KICAD_APP", "/opt/homebrew/Caskroom/kicad/10.0.7/KiCad/KiCad.app/Contents")
SYMDIR = os.path.join(KICAD, "SharedSupport", "symbols")
_cache = {}


def _lib(lib):
    if lib not in _cache:
        with open(os.path.join(SYMDIR, lib + ".kicad_sym")) as f:
            tree = parse(f.read())
        _cache[lib] = {s[1]: s for s in find(tree, "symbol")}
    return _cache[lib]


def load(lib, name):
    """Return a self-contained (symbol "name" ...) node."""
    syms = _lib(lib)
    sym = copy.deepcopy(syms[name])
    ext = first(sym, "extends")
    if ext is not None:
        parent = load(lib, ext[1])
        own_props = {p[1]: p for p in find(sym, "property")}
        out = []
        for c in parent:
            if isinstance(c, list) and c[0] == "property" and c[1] in own_props:
                out.append(own_props.pop(c[1]))
            elif isinstance(c, list) and c[0] == "symbol":
                c = copy.deepcopy(c)
                c[1] = Str(c[1].replace(ext[1], name, 1))
                out.append(c)
            else:
                out.append(c)
        out[1] = Str(name)
        # any property the child adds that the parent lacks
        idx = max(i for i, c in enumerate(out) if isinstance(c, list) and c[0] == "property")
        for p in own_props.values():
            idx += 1
            out.insert(idx, p)
        sym = out
    return sym


def pins(sym):
    """[(number, name, x, y, angle, etype, unit)] for every pin."""
    res = []
    for unit in find(sym, "symbol"):
        uname = unit[1]
        unit_no = int(uname.rsplit("_", 2)[-2])
        for p in find(unit, "pin"):
            at = first(p, "at")
            res.append(
                (
                    str(first(p, "number")[1]),
                    str(first(p, "name")[1]),
                    float(at[1]),
                    float(at[2]),
                    int(float(at[3])) if len(at) > 3 else 0,
                    p[1],
                    unit_no,
                )
            )
    return res


def prop(sym, key):
    for p in find(sym, "property"):
        if p[1] == key:
            return str(p[2])
    return ""
