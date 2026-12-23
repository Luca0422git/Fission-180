# SPDX-License-Identifier: LGPL-2.1-or-later
"""Where the parts' names are printed: beside their part, on no pad, no other print, under no other part, on the board.

    changed = arrange(design, uids=None)     # the uids of the footprints whose name moved (None: every one, not locked)

For each part the places round it are tried, level and upright, then a smaller print; the place with the least trouble is
taken. Names that nobody could read anywhere stay the least bad."""

from . import geom, items, model, place
from .units import MM

GAP = 150_000  # between the print and what is round it
SIZES = (1 * MM, 800_000)


def _meet(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def _body(fp):
    """The part's pads and print, without its texts: a box on the board."""
    matrix = place.footprint_matrix(fp)
    boxes = []
    for one in fp.graphics:
        if one.kind not in ("text", "textbox") and one.points and one.layer.endswith((".SilkS", ".Fab")):
            boxes += [shape.bounds for shape in items.graphic_shapes(one, matrix)]
    for pad in fp.pads:
        boxes += [shape.bounds for shape in items.pad_shapes(pad, place.pad_matrix(fp, pad))]
    if not boxes:
        return fp.x - MM, fp.y - MM, fp.x + MM, fp.y + MM
    return min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)


def _places(body, wide, high):
    """(what it costs, x, y, angle) of the text's middle."""
    x1, y1, x2, y2 = body
    cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
    out = []
    for turned in (0, 1):
        w, h = (high, wide) if turned else (wide, high)
        for near in (GAP, 3 * GAP, 7 * GAP):
            more = near / GAP * 0.1 + turned * 0.6
            left, right = x1 - near - w // 2, x2 + near + w // 2
            up, down = y1 - near - h // 2, y2 + near + h // 2
            for n, (x, y) in enumerate(((cx, up), (cx, down), (right, cy), (left, cy))):
                out.append((more + n * 0.1, x, y, 90 * turned))
            sides, levels = (x1 + w // 2, x2 - w // 2), (y1 + h // 2, y2 - h // 2)
            for n, (x, y) in enumerate(((sides[0], up), (sides[1], up), (sides[0], down), (sides[1], down),
                                        (right, levels[0]), (right, levels[1]), (left, levels[0]), (left, levels[1]))):
                out.append((more + 0.5 + n * 0.02, x, y, 90 * turned))
        out.append((3 + turned * 0.5, cx, cy, 90 * turned))  # (on the part itself: hidden once it is soldered)
    return out


def arrange(design, uids=None):
    board = design.board
    state = items.Items(board, texts=True)
    yards = {side: [(one.uid, one.shape.bounds) for one in items.courtyards(board, layer)[0]]
             for side, layer in (("front", "F.CrtYd"), ("back", "B.CrtYd"))}
    edges = state.on("Edge.Cuts")
    rings, _problems = items.outline(board)
    land = [geom.area(ring) for ring in rings]
    changed = []
    parts = [fp for fp in board.footprints if (uids is None or fp.uid in uids) and not fp.locked]
    for fp in sorted(parts, key=lambda one: len(one.pads)):
        name = model.find_field(fp, "Reference")
        if name is None or name.hidden or not name.value or not name.layer.endswith(".SilkS"):
            continue
        side = name.layer.split(".")[0]
        matrix, body = place.footprint_matrix(fp), _body(fp)
        strangers = [box for uid, box in yards[fp.side] if uid != fp.uid]
        before = (name.x, name.y, name.angle, name.style.height, name.style.width, name.style.thickness, name.style.justify)
        best = None
        for small, size in enumerate(SIZES):
            name.style.height = name.style.width = size
            name.style.thickness, name.style.justify = max(120_000, size * 15 // 100), ""
            name.angle, name.x, name.y = -fp.angle, 0, 0
            boxes = [one.shape.bounds for one in items.of_field(name, fp, (1, 0, 0, 1, 0, 0), board)]
            if not boxes:
                break
            x1, y1, x2, y2 = min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)
            wide, high = x2 - x1, y2 - y1
            for cost, x, y, angle in _places(body, wide, high):
                cost += small * 1.5
                if best is not None and cost >= best[0]:
                    continue
                w, h = (high, wide) if angle else (wide, high)
                box = (x - w // 2, y - h // 2, x + w // 2, y + h // 2)
                cost += _trouble(state, side, name, box, strangers, edges, land)
                if best is None or cost < best[0]:
                    middle = (x1 + x2) // 2, (y1 + y2) // 2
                    off = (middle[1], -middle[0]) if angle else middle
                    best = cost, x - off[0], y - off[1], angle, size
            if best is not None and best[0] < 1.5:
                break
        if best is None:
            name.x, name.y, name.angle, name.style.height, name.style.width, name.style.thickness, name.style.justify = before
            continue
        _cost, x, y, angle, size = best
        a, b, c, d, e, f = matrix
        name.x, name.y = place.apply((a, c, b, d, 0, 0), x - e, y - f)
        name.angle = (angle - fp.angle) % 360
        name.style.height = name.style.width = size
        name.style.thickness = max(120_000, size * 15 // 100)
        state.update(fp)
        if (name.x, name.y, name.angle, name.style.height) != before[:4]:
            changed.append(fp.uid)
    return changed


def _trouble(state, side, name, box, strangers, edges, land):
    shape = geom.box(*box)
    cost = 0
    for item in state.near(side + ".Mask", box, GAP):
        if item.kind != "via" and geom.closer(shape, item.shape, GAP // 2) is not None:
            cost += 10
    for item in state.near(side + ".SilkS", box, GAP):
        if item.thing is not name and geom.closer(shape, item.shape, GAP) is not None:
            cost += 6
    for item in state.near("holes", box, GAP):
        if geom.closer(shape, item.shape, GAP // 2) is not None:
            cost += 2 if item.kind == "hole" else 10
    cost += sum(5 for other in strangers if _meet(box, other))
    if any(geom.closer(shape, one.shape, 2 * GAP) is not None for one in edges):
        cost += 20
    if land and not any(geom.contains(one, (box[0] + box[2]) // 2, (box[1] + box[3]) // 2) for one in land):
        cost += 20
    return cost
