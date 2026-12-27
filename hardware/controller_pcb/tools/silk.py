"""Silkscreen text: the fixed labels, and a free spot beside each part for its name.

Fixed labels and their positions are in layout.py. Everything else is placed
here: each part's name goes in the nearest spot that covers no pad, no other
part, no other text and stays on the board. Positions are millimetres in the
wing frame, like the rest of the layout.
"""

import layout as L
import pcbnew

mm = pcbnew.FromMM
SILK = pcbnew.F_SilkS


def pt(x, y):
    return pcbnew.VECTOR2I(mm(L.OX + x), mm(L.OY + y))


def box_of(item):
    b = item.GetBoundingBox()
    return (
        pcbnew.ToMM(b.GetLeft()) - L.OX,
        pcbnew.ToMM(b.GetTop()) - L.OY,
        pcbnew.ToMM(b.GetRight()) - L.OX,
        pcbnew.ToMM(b.GetBottom()) - L.OY,
    )


def grow(r, d):
    return (r[0] - d, r[1] - d, r[2] + d, r[3] + d)


def hit(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def merge(rects):
    return (
        min(r[0] for r in rects),
        min(r[1] for r in rects),
        max(r[2] for r in rects),
        max(r[3] for r in rects),
    )


def thickness(size):
    """Stroke width: never thinner than the 0.15 mm a board house prints cleanly."""
    return max(0.15, size * 0.15)


def style(t, s, size):
    t.SetText(s)
    t.SetLayer(SILK)
    t.SetMirrored(False)
    t.SetTextSize(pcbnew.VECTOR2I(mm(size), mm(size)))
    t.SetTextThickness(mm(thickness(size)))
    t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_CENTER)
    t.SetVertJustify(pcbnew.GR_TEXT_V_ALIGN_CENTER)


def text(board, s, x, y, size, rot=0, layer=SILK):
    t = pcbnew.PCB_TEXT(board)
    style(t, s, size)
    t.SetLayer(layer)
    t.SetPosition(pt(x, y))
    t.SetTextAngleDegrees(rot)
    board.Add(t)
    return t


def extent(board, s, size):
    """Width and height of a string as drawn (capitals and digits: no tails)."""
    t = pcbnew.PCB_TEXT(board)
    style(t, s, size)
    t.SetPosition(pt(0, 0))
    r = box_of(t)
    return r[2] - r[0], size + thickness(size)


def body(fp):
    """The rectangle a part occupies: its courtyard, or its drawn body."""
    layer = pcbnew.F_Fab if fp.GetReference() in L.BODY_FROM_FAB else pcbnew.F_CrtYd
    rects = [
        box_of(g)
        for g in fp.GraphicalItems()
        if g.GetLayer() == layer and g.GetClass() == "PCB_SHAPE"
    ]
    return merge(rects) if rects else merge([box_of(p) for p in fp.Pads()])


def spots(b, w, h):
    """Candidate centres around body `b` for a w x h label: (cost, x, y, rot, side)."""
    cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
    out = []
    for gap in (0.05, 0.3, 0.6, 1.0):
        for slide in (0.0, 0.3, -0.3, 0.6, -0.6, 0.9, -0.9, 1.2, -1.2, 1.8, -1.8, 2.4, -2.4):
            cost = gap + abs(slide) * 0.5
            for rot, tw, th in ((0, w, h), (90, h, w)):
                c = cost + (0.4 if rot else 0.0)
                out.append((c, cx + slide, b[1] - gap - th / 2, rot, "above"))
                out.append((c + 0.05, cx + slide, b[3] + gap + th / 2, rot, "below"))
                out.append((c + 0.1, b[0] - gap - tw / 2, cy + slide, rot, "left"))
                out.append((c + 0.1, b[2] + gap + tw / 2, cy + slide, rot, "right"))
    return out


def apart(a, b):
    """Distance between two rectangles, 0 where they touch."""
    dx = max(a[0] - b[2], b[0] - a[2], 0)
    dy = max(a[1] - b[3], b[1] - a[3], 0)
    return (dx * dx + dy * dy) ** 0.5


def rect_at(x, y, w, h, rot):
    if rot:
        w, h = h, w
    return (x - w / 2, y - h / 2, x + w / 2, y + h / 2)


def labels(board):
    """Draw every label. Returns the names that found no room."""
    fps = {fp.GetReference(): fp for fp in board.GetFootprints()}
    bodies = {ref: body(fp) for ref, fp in fps.items()}
    blocked = [grow(box_of(p), 0.22) for fp in fps.values() for p in fp.Pads()]
    # courtyards already stand off from the part, so text may touch their edge
    blocked += [grow(b, -0.1) for b in bodies.values()]
    # each part's own printed outline, where it falls outside the courtyard
    blocked += [
        grow(box_of(g), 0.23)
        for fp in fps.values()
        for g in fp.GraphicalItems()
        if g.GetLayer() == SILK and g.GetClass() == "PCB_SHAPE"
    ]
    blocked.append(L.ANTENNA_KEEPOUT)
    inside = (L.LEFT + 0.6, L.TOP + 0.6, L.RIGHT - 0.6, L.BOTTOM - 0.6)

    for s, x, y, size, rot in L.LABELS:
        text(board, s, x, y, size, rot)
        blocked.append(grow(rect_at(x, y, *extent(board, s, size), rot), 0.22))
    back = [L.ANTENNA_KEEPOUT]
    for ref, fp in fps.items():
        if ref in L.UNDERSIDE or ref.startswith("H"):
            back.append(grow(bodies[ref], 0.3))
        back.extend(grow(box_of(pad), 0.35) for pad in fp.Pads() if pad.IsOnLayer(pcbnew.B_Cu))
        back.extend(
            grow(box_of(g), 0.3)
            for g in fp.GraphicalItems()
            if g.GetLayer() == pcbnew.B_SilkS and g.GetClass() == "PCB_SHAPE"
        )
    for s, x, y, size, rot in L.UNDERSIDE_LABELS:
        back.append(grow(rect_at(x, y, *extent(board, s, size), rot), 0.3))
        text(board, s, x, y, size, rot, layer=pcbnew.B_SilkS).SetMirrored(True)

    for ref, (x, y, rot) in sorted(L.REF_AT.items()):
        t = fps[ref].Reference()
        style(t, ref, L.NAME_SIZE)
        t.SetVisible(True)
        t.SetKeepUpright(True)
        t.SetTextAngleDegrees(rot)
        t.SetPosition(pt(x, y))
        blocked.append(grow(rect_at(x, y, *extent(board, ref, L.NAME_SIZE), rot), 0.22))

    # (ref, text, preferred side or None, is this the part's own reference?)
    wanted = [(ref, name, side, False) for ref, (name, side) in sorted(L.NAMES.items())]
    wanted += [
        (ref, ref, None, True)
        for ref in sorted(fps)
        if not ref.startswith(L.NO_REFERENCE) and ref not in L.REF_AT
    ]
    # the parts a name could be mistaken for: all but the holes, rows and pads
    others = {r: b for r, b in bodies.items() if r != "U1" and not r.startswith(("H", "J", "TP"))}
    size = L.NAME_SIZE
    todo = []
    for ref, s, side, is_ref in wanted:
        w, h = extent(board, s, size)
        todo.append((ref, s, side, is_ref, w, h))

    # Test every candidate once against the fixed geometry. A placed
    # reference can only remove available positions for the remaining parts.
    candidates = {}
    for item in todo:
        ref, s, side, _, w, h = item
        free = []
        for cost, x, y, rot, where in spots(bodies[ref], w, h):
            r = rect_at(x, y, w, h, rot)
            if r[0] < inside[0] or r[1] < inside[1] or r[2] > inside[2] or r[3] > inside[3]:
                continue
            if any(hit(r, o) for o in blocked):
                continue
            if where == side:
                cost -= 0.6
            own = apart(r, bodies[ref])
            if any(o != ref and apart(r, b) < own + 0.05 for o, b in others.items()):
                cost += 2.0
            free.append((cost, x, y, rot, r))
        candidates[item] = free
    failed = []
    while candidates:
        item = min(candidates, key=lambda i: len(candidates[i]))
        ref, s, side, is_ref, w, h = item
        free = candidates.pop(item)
        if not free:
            # A reference directly on the reverse is less ambiguous than
            # printing it several parts away on the front. Never shrink it.
            if not is_ref:
                failed.append(s)
                continue
            pos = fps[ref].GetPosition()
            cx, cy = pcbnew.ToMM(pos.x) - L.OX, pcbnew.ToMM(pos.y) - L.OY
            free = []
            for dx in range(-10, 11):
                for dy in range(-10, 11):
                    for rot in (0, 90):
                        x, y = cx + dx * 0.25, cy + dy * 0.25
                        r = rect_at(x, y, w, h, rot)
                        if (
                            r[0] < inside[0]
                            or r[1] < inside[1]
                            or r[2] > inside[2]
                            or r[3] > inside[3]
                        ):
                            continue
                        if not any(hit(r, b) for b in back):
                            free.append((dx**2 + dy**2 + int(rot > 0), x, y, rot, r))
            if not free:
                failed.append(s)
                continue
            _, x, y, rot, rect = min(free)
            back.append(grow(rect, 0.3))
            t = fps[ref].Reference()
            style(t, s, size)
            t.SetLayer(pcbnew.B_SilkS)
            t.SetMirrored(True)
            t.SetVisible(True)
            t.SetKeepUpright(True)
            t.SetTextAngleDegrees(rot)
            t.SetPosition(pt(x, y))
            continue
        _, x, y, rot, rect = min(free)
        obstacle = grow(rect, 0.22)
        for other, spots_left in candidates.items():
            candidates[other] = [c for c in spots_left if not hit(c[-1], obstacle)]
        if is_ref:
            t = fps[ref].Reference()
            style(t, s, size)
            t.SetVisible(True)
            t.SetKeepUpright(True)
            t.SetTextAngleDegrees(rot)
            t.SetPosition(pt(x, y))
        else:
            text(board, s, x, y, size, rot)
    return failed
