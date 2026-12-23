# SPDX-License-Identifier: LGPL-2.1-or-later
"""The sizes a workshop needs, worked out from what a drawing view shows: every step and hole
centre measured from one corner (baseline), each hole and round once with how many there are
("4x "). Pure logic (no FreeCAD): add_drawing_dimension type auto and create_drawing dimensions
(ai/actions/drawing_actions.py) make the dimensions it plans.

`elements`: the view's own lines, circles and arcs as drawing.edge_info gives them (visible
ones), in the view's own mm, y up; `vertexes`: [(x, y)] in TechDraw's order (Vertex0, ...)."""

import bisect
import math

TOL = 1e-3
FIRST = 10.0  # mm on the sheet from the view to the first dimension line ...
STEP = 10.0  # ... and from one to the next (at 8 the end of a line ran into the next number)
IN_A_ROW = 4  # this many alike at the same distance (fins, slots, holes) are a row: "8x 7.5"
MOST = 12  # dimensions along one axis at most: more is said, not drawn


def room(count):
    """mm of paper `count` stacked dimension lines take beside a view."""
    return 0.0 if not count else FIRST + STEP * (count - 1) + 5.0


def _add(values, value):
    if all(abs(value - v) > TOL for v in values):
        values.append(value)


def _targets(elements, axis):
    """The coordinates along `axis` (0: x, 1: y) worth a dimension: lines square to it, corners
    of slanted lines, centres of circles and of a slot's ends. A line's end where a round begins is no
    size of its own (the round's radius says it)."""
    round_ends = []
    for e in elements:
        if e["kind"] == "arc":
            round_ends += [tuple(e[k]) for k in ("p1", "p2") if k in e]

    def at_round(p):
        return any(math.hypot(p[0] - q[0], p[1] - q[1]) < TOL for q in round_ends)

    edges, centres = [], []
    for e in elements:
        if e["kind"] == "line":
            p1, p2 = e["p1"], e["p2"]
            if abs(p1[axis] - p2[axis]) < TOL:
                _add(edges, p1[axis])
            elif abs(p1[1 - axis] - p2[1 - axis]) > TOL:
                for p in (p1, p2):
                    if not at_round(p):
                        _add(edges, p[axis])
        elif e["kind"] == "circle":
            _add(centres, e["center"][axis])
        elif e["kind"] == "arc" and "p1" in e and "p2" in e:
            if abs(math.dist(e["p1"], e["p2"]) - 2.0 * e["radius"]) < TOL:
                _add(centres, e["center"][axis])  # (half a circle: a slot's end)
    return edges, centres


def round_sides(elements, axis):
    """Where along `axis` the rounds of a view end or begin: seen from the side each is a line,
    but no edge of the part."""
    out = []
    for e in elements:
        if e["kind"] in ("circle", "arc"):
            c, r = e["center"][axis], e["radius"]
            for value in (c - r, c + r):
                _add(out, value)
            for key in ("p1", "p2"):
                if key in e:
                    _add(out, e[key][axis])
    return out


def _vertex(vertexes, value, axis, side):
    """The index of the vertex at `value` along the axis nearest the side its dimension line is
    on (side +1: the greater end of the other axis), or None."""
    best = None
    for i, p in enumerate(vertexes):
        if abs(p[axis] - value) > TOL:
            continue
        key = -side * p[1 - axis]
        if best is None or key < best[0]:
            best = (key, i)
    return None if best is None else best[1]


def spots_outside(rect, start, size, sides, gap=4.0):
    """Where the middle of a text of `size` (w, h) may stand on the paper beside a view's
    outline `rect`, for the leader of a round at `start` (all mm on the sheet): the shortest
    leader first, the sides the dimension lines stand on (`sides`, as plan's) last."""
    x0, y0, x1, y1 = rect
    w, h = size
    out = []
    for far in (gap, gap + 8.0, gap + 18.0):
        box = (x0 - w / 2.0 - far, y0 - h / 2.0 - far, x1 + w / 2.0 + far, y1 + h / 2.0 + far)
        for turn in range(15, 360, 15):
            if turn % 90 == 0:
                continue  # (a leader along the centre mark)
            c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
            reach = min(
                ((box[2] if c > 0 else box[0]) - start[0]) / c,
                ((box[3] if s > 0 else box[1]) - start[1]) / s,
            )
            if reach <= 0:
                continue  # (the round is not inside the outline)
            spot = (start[0] + c * reach, start[1] + s * reach)
            busy = (spot[1] > y1 if sides[0] > 0 else spot[1] < y0) or (
                spot[0] > x1 if sides[1] > 0 else spot[0] < x0
            )
            out.append((reach + (200.0 if busy else 0.0), spot))
    return [spot for _cost, spot in sorted(out)]


def _known(known, value, total):
    return any(abs(value - k) < 0.01 or abs(total - value - k) < 0.01 for k in known)


def _placed(places, value):
    return any(abs(value - k) < 0.01 for k in places)


def _is_there(values, value):
    """Whether sorted `values` have this one (within 0.002)."""
    i = bisect.bisect_left(values, value - 0.002)
    return i < len(values) and values[i] < value + 0.002


def _series(values, first, pitch):
    """How many of `values` stand `pitch` apart, from the one at `first` on."""
    count = 1
    while _is_there(values, first + count * pitch):
        count += 1
    return count


def rows_in(values):
    """[(first, pitch, count, width or None)]: the rows of alike things in sorted coordinates, each
    said by one distance ("8x 7.5") and, when both sides of each thing are there, its width ("9x 1.5").
    (Nine fins gave 17 dimensions one above the other.)"""
    best = None
    for i, first in enumerate(values):
        for other in values[i + 1 :]:
            pitch = other - first
            if pitch < 0.05 or _is_there(values, first - pitch):
                continue  # (it starts earlier)
            count = _series(values, first, pitch)
            if count >= IN_A_ROW and (best is None or count > best[2]):
                best = (first, pitch, count)
    if best is None:
        return []
    first, pitch, count = best
    width = None
    for v in values:
        if 0.01 < v - first < pitch - 0.01 and _series(values, v, pitch) == count:
            width = v - first
            break
    mine = [first + k * pitch + w for k in range(count) for w in ((0.0,) if width is None else (0.0, width))]
    rest = [v for v in values if not any(abs(v - m) < 0.01 for m in mine)]
    return [(first, pitch, count, width)] + rows_in(rest)


def plan(
    elements, vertexes, scale=1.0, sides=(1, 1), known=((), ()), rounds=((), ()), placed=((), ())
):
    """{"dimensions": [...], "left": [sentences], "covered": (xs, ys) said by a row (rows_in)}. A dimension is {"type": "DistanceX" |
    "DistanceY", "vertexes": (i, j), "at": (x, y), "value"} or {"type": "Diameter" | "Radius",
    "element": name, "at", "value", "count"}. sides: where the dimension lines go, (+1 above |
    -1 below, +1 right | -1 left). known: sizes along x and y other views give already.
    rounds: coordinates along x and y where only a round's side is seen (round_sides of the view
    this one is lined up with): no edge to measure to. placed: coordinates along x and y other
    views have located already (a size alone does not say which place it is of: 40 to a step was
    taken for the 40 of a hole from the other end, and nothing gave the hole)."""
    s = scale or 1.0
    out, left, covered = [], [], ([], [])
    seen = [e for e in elements if not e.get("hidden") and not e.get("cosmetic")]
    points = []
    for e in seen:
        if e["kind"] == "line":
            points += [tuple(e["p1"]), tuple(e["p2"])]
        elif "center" in e:
            (cx, cy), r = e["center"], e["radius"]
            if e["kind"] == "circle":
                points += [(cx - r, cy - r), (cx + r, cy + r)]
            else:
                points += [tuple(e[k]) for k in ("p1", "p2") if k in e]
    if not points:
        return {"dimensions": [], "left": ["the view shows nothing to measure"], "covered": covered}
    low = [min(p[a] for p in points) for a in (0, 1)]
    high = [max(p[a] for p in points) for a in (0, 1)]
    for axis in (0, 1):
        edges, centres = _targets(seen, axis)
        values = sorted(v for v in edges if all(abs(v - r) > TOL for r in rounds[axis]))
        values_of_edges = list(values)
        for c in centres:
            _add(values, c)
        values.sort()
        if len(values) < 2:
            continue
        # (from the part's own edge; a round part has none there: from its first centre)
        start, total = values[0], values[-1] - values[0]
        rest = [
            v
            for v in values[1:]
            if not _known(known[axis], v - start, total) and not _placed(placed[axis], v)
        ]
        side = sides[axis]
        edge = high[1 - axis] if side > 0 else low[1 - axis]
        base = _vertex(vertexes, start, axis, side)
        if base is None:
            continue
        def across(a, b, row, count=1):
            ends = _vertex(vertexes, a, axis, side), _vertex(vertexes, b, axis, side)
            if None in ends:
                return False
            line = edge + side * (FIRST + row * STEP) / s
            middle = (a + b) / 2.0
            one = {
                "type": ("DistanceX", "DistanceY")[axis],
                "vertexes": ends,
                "at": (middle, line) if axis == 0 else (line, middle),
                "value": b - a,
            }
            out.append(dict(one, count=count) if count > 1 else one)
            return True

        row = 0
        for first, pitch, count, width in rows_in(values_of_edges) + rows_in(sorted(centres)):
            mine = [first + k * pitch for k in range(count)]
            if width is not None:
                mine += [v + width for v in mine]
            if not any(any(abs(v - m) < TOL for m in mine) for v in rest):
                continue  # (another view says it)
            # (apart from each other and from the corner all the others start at: a line of one
            # ran through the number of the next)
            here, there = first + (count // 4) * pitch, first + (count * 3 // 4) * pitch
            if not across(here, here + pitch, row, count - 1):
                continue
            row += 1
            if width is not None:
                row += across(there, there + width, row, count)
            covered[axis].extend(mine)
            keep = (first, values[-1])
            rest = [v for v in rest if v in keep or not any(abs(v - m) < 0.01 for m in mine)]
        if len(rest) > MOST:
            left.append(
                "%d more sizes along %s (type ordinate takes many points on one line)"
                % (len(rest) - MOST, "xy"[axis])
            )
            rest = rest[: MOST - 1] + [rest[-1]]
        for value in rest:
            row += across(start, value, row)
    out += _rounds(seen, s, sides)
    return {"dimensions": out, "left": left, "covered": covered}


def _rounds(seen, s, sides):
    """One Diameter per hole size, one Radius per round size, each with its count."""
    out = []
    for kind, name in (("circle", "Diameter"), ("arc", "Radius")):
        groups = []
        for e in seen:
            if e["kind"] != kind:
                continue
            says = e.get("says", "")  # (a hole 5 deep is not one of the "2x" that go through)
            found = next(
                (
                    g
                    for g in groups
                    if abs(g[0]["radius"] - e["radius"]) < TOL and g[0].get("says", "") == says
                ),
                None,
            )
            if found is None:
                groups.append([e])
            elif not any(
                math.hypot(e["center"][0] - g["center"][0], e["center"][1] - g["center"][1]) < TOL
                for g in found
            ):
                found.append(e)
        for group in groups:
            # (the one farthest from the corner the other dimensions stand at: free paper)
            e = min(group, key=lambda g: g["center"][0] * sides[1] + g["center"][1] * sides[0])
            r, (cx, cy) = e["radius"], e["center"]
            reach = r + 7.0 / s
            dx, dy = -sides[1] * reach * 0.8, -sides[0] * reach * 0.6
            if kind == "arc" and "p1" in e and "p2" in e:
                mx = (e["p1"][0] + e["p2"][0]) / 2.0 - cx
                my = (e["p1"][1] + e["p2"][1]) / 2.0 - cy
                length = math.hypot(mx, my)
                if length > TOL:
                    dx, dy = mx / length * reach, my / length * reach
            out.append(
                {
                    "type": name,
                    "element": e["name"],
                    "at": (cx + dx, cy + dy),
                    "value": 2.0 * r if kind == "circle" else r,
                    "count": len(group),
                    "says": e.get("says", ""),
                }
            )
    return out
