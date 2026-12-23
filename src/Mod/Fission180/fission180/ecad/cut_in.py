# SPDX-License-Identifier: LGPL-2.1-or-later
"""Areas with holes as contours without holes, for Gerber regions and for whoever fills one closed line.

A hole is joined to what surrounds it by a level cut of no width ("cut-in", as the Gerber format describes it): from the
hole's leftmost corner to the left until the next edge. Works in whole nanometres; no edge is moved by more than half of one."""


def contours(polygon):
    """[ring]: the outer ring with every hole of `polygon` ([outer, hole, ...]) cut in. A polygon without holes comes back
    as it is; rings with less than 3 different corners are left out."""
    rings = [_tidy(ring) for ring in polygon]
    if not rings or len(rings[0]) < 3:
        return []
    outer, holes = rings[0], [ring for ring in rings[1:] if len(ring) > 2]
    if not holes:
        return [outer]
    # (a hole is walked the other way round than the outline: a reader may count the turns)
    way = _twice_area(outer) > 0
    rings = [outer] + [ring[::-1] if (_twice_area(ring) > 0) == way else ring for ring in holes]
    holes = rings[1:]
    starts = [None]  # for each ring the index of its leftmost corner
    for ring in holes:
        starts.append(min(range(len(ring)), key=lambda i: ring[i]))
    order = {index: rank for rank, index in enumerate(sorted(range(1, len(rings)), key=lambda i: rings[i][starts[i]]), 1)}
    order[0] = 0

    # the edges in level strips, so that a hole only looks at those at its height
    low = min(y for _x, y in outer)
    high = max(y for _x, y in outer)
    count = sum(len(ring) for ring in rings)
    strip = max(1, (high - low) // max(1, min(4096, count // 8 + 1)) + 1)
    strips = {}
    wanted = {}
    for index in range(1, len(rings)):
        wanted.setdefault((rings[index][starts[index]][1] - low) // strip, []).append(index)
    for number, ring in enumerate(rings):
        x0, y0 = ring[-1]
        for i, (x1, y1) in enumerate(ring):
            if y0 != y1:
                a, b = (y0, y1) if y0 < y1 else (y1, y0)
                for key in range((a - low) // strip, (b - low) // strip + 1):
                    if key in wanted:
                        strips.setdefault(key, []).append((number, i, x0, y0, x1, y1))
            x0, y0 = x1, y1

    joins = {}  # (ring, the edge that ends in corner i) -> [(place along it, hole)]
    for key, inside in wanted.items():
        edges = strips.get(key, ())
        for index in inside:
            hx, hy = rings[index][starts[index]]
            best = None
            for number, i, x0, y0, x1, y1 in edges:
                if number == index or order[number] >= order[index] or not (y0 <= hy < y1 or y1 <= hy < y0):
                    continue
                if (x0 if x0 < x1 else x1) > hx:
                    continue
                # where the edge is at this height, times (y1 - y0): exact
                deep = y1 - y0
                x = x0 + (x1 - x0) * (hy - y0) / deep
                if x <= hx + 0.5 and (best is None or x > best[0]):
                    best = (x, number, i, abs(hy - y0))
            if best is None:
                continue  # (a hole outside its area: there is nothing to take away)
            x, number, i, along = best
            joins.setdefault((number, i), []).append((along, index, int(x + 0.5) if x >= 0 else -int(-x + 0.5), hy))

    out = []
    # walk round the outer ring; at a join go to the hole, round it, and back
    stack = [(0, 0, len(outer), 0, None)]  # ring, first corner, corners left, join number, where to come back to
    while stack:
        number, i, left, done, back = stack.pop()
        ring = rings[number]
        waiting = sorted(joins.get((number, i), ()))
        if left == 0:
            if back is not None:
                out.append(back)
            continue
        # (the edge that ends in corner i carries the joins; the first corner of a hole is reached without its edge)
        if done < len(waiting):
            _along, hole, x, y = waiting[done]
            stack.append((number, i, left, done + 1, back))
            out.append((x, y))
            first = starts[hole]
            corners = rings[hole]
            out.append(corners[first])
            stack.append((hole, (first + 1) % len(corners), len(corners), 0, (x, y)))
            continue
        out.append(ring[i])
        stack.append((number, (i + 1) % len(ring), left - 1, 0, back))
    return [_tidy(out)]


def _twice_area(ring):
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:] + ring[:1]))


def _tidy(ring):
    """Whole numbers, no corner twice in a row, not closed."""
    out = []
    for x, y in ring:
        p = (int(x), int(y))
        if not out or out[-1] != p:
            out.append(p)
    while len(out) > 1 and out[0] == out[-1]:
        out.pop()
    return out
