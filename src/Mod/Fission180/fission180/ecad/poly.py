# SPDX-License-Identifier: LGPL-2.1-or-later
"""Polygons with holes in whole numbers: union, difference, intersection, bigger and smaller.

A polygon is [outer ring, hole, hole...], a ring a list of (x, y) in whole nanometres, its first point not repeated. What
comes out: outer rings with a positive area (as the shoelace formula counts it), holes negative, no ring crosses or
doubles itself; two rings may touch in a point. What goes in may touch, overlap, run along or on top of each other,
the rings may turn either way.

How it works, and why it cannot fail on "unlucky" input:

1. Every ring becomes edges that carry a number: how much the winding number changes across them. Equal edges are
   added up; those that cancel are gone.
2. Where two edges cross, the place is worked out as an exact fraction and rounded to a whole point. Every edge that
   passes through the unit square around such a point, or around a corner, is bent to go through that point ("snap
   rounding", J. Hobby 1999; Guibas and Marimont 1998). Theirs is the proof that nothing crosses any more afterwards,
   and that nothing moved by more than the rounding (below one nanometre a step). It is repeated for the bent pieces
   until none passes through a point without a corner there.
3. Now edges meet in their ends only. A line sweeps over them from left to right and keeps those it stands on in their
   order; which side of an edge a point is on is a sign of whole numbers, never a guess. So each edge knows the
   winding number below and above it, and it stays when exactly one of the two sides is wanted.
4. What stays is walked round, and cut where a way touches itself.

The work is local: a grid finds the crossings, the sweep looks things up in a sorted list."""

import math
from functools import cmp_to_key

_MANY = 1 << 40  # packs two winding numbers in one


# ---------------------------------------------------------------------------------------------- small things
def ring_area(ring):
    """Twice the area is a whole number; this is the area, below zero for a ring that turns the other way."""
    total = 0
    ax, ay = ring[-1]
    for bx, by in ring:
        total += ax * by - bx * ay
        ax, ay = bx, by
    return total / 2


def area(polygons):
    """Square nanometres of some polygons that do not overlap, their holes taken off."""
    return sum(abs(ring_area(p[0])) - sum(abs(ring_area(hole)) for hole in p[1:]) for p in polygons if p)


def length(ring):
    return sum(math.dist(p, ring[n - 1]) for n, p in enumerate(ring))


def bounds(polygons):
    """(x1, y1, x2, y2) around them, None for none."""
    points = [p for polygon in polygons for p in polygon[0]]
    if not points:
        return None
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def contains(polygons, x, y):
    """The point is in one of them or on an edge."""
    from .geom import _in_ring

    for polygon in polygons:
        found = _in_ring(polygon[0], x, y)
        if found == -1:
            return True
        if found and not any(_in_ring(hole, x, y) == 1 for hole in polygon[1:]):
            return True
    return False


def moved(polygons, dx, dy):
    return [[[(x + dx, y + dy) for x, y in ring] for ring in polygon] for polygon in polygons]


def hull(points):
    """The smallest convex ring round some points."""
    points = sorted(set(points))
    if len(points) < 3:
        return points
    out = []
    for way in (points, points[::-1]):
        side = []
        for x, y in way:
            while len(side) > 1:
                (ax, ay), (bx, by) = side[-2:]
                if (bx - ax) * (y - ay) - (by - ay) * (x - ax) > 0:
                    break
                side.pop()
            side.append((x, y))
        out += side[:-1]
    return out


# ------------------------------------------------------------------------------------------- 1. rings to edges
def _add(edges, ring, weight):
    """The ring's edges, from the smaller point to the bigger one; `weight` for those that go that way."""
    get = edges.get
    p = ring[-1]
    for q in ring:
        if p < q:
            key = p + q
            edges[key] = get(key, 0) + weight
        elif q < p:
            key = q + p
            edges[key] = get(key, 0) - weight
        p = q


def _add_polygon(edges, polygon, weight):
    """The outer ring counted up inside, the holes down, whichever way they were drawn."""
    first = True
    for ring in polygon:
        if len(ring) > 2:
            ring = [tuple(p) for p in ring] if type(ring[0]) is not tuple else ring
            _add(edges, ring, weight if (ring_area(ring) > 0) == first else -weight)
        first = False


# ------------------------------------------------------------------------------------------- 2. snap rounding
class _Cells:
    """The grid for one job: which edges come near which cell."""

    def __init__(self, segments):
        xs1 = min(s[0] for s in segments)
        xs2 = max(s[2] for s in segments)
        ys1 = min(min(s[1], s[3]) for s in segments)
        ys2 = max(max(s[1], s[3]) for s in segments)
        total = 0
        for ax, ay, bx, by in segments:
            total += bx - ax + (by - ay if by > ay else ay - by)
        self.size = size = max(int(total / len(segments)), 4, (xs2 - xs1 + ys2 - ys1) // 100_000)
        self.x, self.y = xs1 - 2, ys1 - 2
        self.rows = (ys2 + 2 - self.y) // size + 2

    def of_edge(self, segment):
        """The numbers of the cells that the edge comes within a nanometre of."""
        ax, ay, bx, by = segment
        size, x0, y0, rows = self.size, self.x, self.y, self.rows
        c1, c2 = (ax - 1 - x0) // size, (bx + 1 - x0) // size
        low, high = (ay, by) if ay < by else (by, ay)
        r1, r2 = (low - 1 - y0) // size, (high + 1 - y0) // size
        if c1 == c2:
            return range(c1 * rows + r1, c1 * rows + r2 + 1)
        if r1 == r2:
            return range(c1 * rows + r1, c2 * rows + r1 + 1, rows)
        if c2 - c1 == 1 and r2 - r1 == 1:
            return c1 * rows + r1, c1 * rows + r2, c2 * rows + r1, c2 * rows + r2
        dx, dy = bx - ax, by - ay
        out = []
        for c in range(c1, c2 + 1):
            left, right = x0 + c * size - 1, x0 + (c + 1) * size + 1
            if left < ax:
                left = ax
            if right > bx:
                right = bx
            if not dx:
                p, q = low, high
            else:
                p, q = ay + dy * (left - ax) // dx, ay + dy * (right - ax) // dx
                if p > q:
                    p, q = q, p
            first, last = max((p - 2 - y0) // size, r1), min((q + 3 - y0) // size, r2)
            out.extend(range(c * rows + first, c * rows + last + 1))
        return out


def _crossings_in(cells, segments, tell):
    """tell(i, j, x, y) for every two edges that truly cross (not in an end), (x, y) their rounded crossing."""
    for there in cells.values():
        count = len(there)
        if count < 2:
            continue
        boxes = []
        for number in there:
            ax, ay, bx, by = segments[number]
            boxes.append((ax, bx, ay, by, number) if ay < by else (ax, bx, by, ay, number))
        boxes.sort()
        for n in range(count - 1):
            x1, x2, y1, y2, i = boxes[n]
            for m in range(n + 1, count):
                u1, _, v1, v2, j = boxes[m]
                if u1 >= x2:
                    break
                if v1 >= y2 or v2 <= y1:
                    continue
                ax, ay, bx, by = segments[i]
                cx, cy, dx, dy = segments[j]
                ux, uy = bx - ax, by - ay
                c1 = ux * (cy - ay) - uy * (cx - ax)
                c2 = ux * (dy - ay) - uy * (dx - ax)
                if (c1 >= 0 and c2 >= 0) or (c1 <= 0 and c2 <= 0):
                    continue
                vx, vy = dx - cx, dy - cy
                c3 = vx * (ay - cy) - vy * (ax - cx)
                c4 = vx * (by - cy) - vy * (bx - cx)
                if (c3 >= 0 and c4 >= 0) or (c3 <= 0 and c4 <= 0):
                    continue
                den = c3 - c4
                if den < 0:
                    den, c3 = -den, -c3
                twice = 2 * den
                tell(i, j, ax + (2 * c3 * ux + den) // twice, ay + (2 * c3 * uy + den) // twice)


def _arrange(edges):
    """Edges {(ax, ay, bx, by): weight} -> the same, bent and cut so that they meet in their ends only."""
    edges = {key: weight for key, weight in edges.items() if weight}
    if not edges:
        return edges
    segments = list(edges)
    grid = _Cells(segments)
    of_edge = grid.of_edge
    cells = {}
    get = cells.get
    size, x0, y0, rows = grid.size, grid.x, grid.y, grid.rows
    for number, segment in enumerate(segments):
        for key in of_edge(segment):
            there = get(key)
            if there is None:
                cells[key] = [number]
            else:
                there.append(number)
    hot = set()
    for ax, ay, bx, by in segments:
        hot.add((ax, ay))
        hot.add((bx, by))
    _crossings_in(cells, segments, lambda i, j, x, y: hot.add((x, y)))
    spots = {}
    for p in hot:
        key = (p[0] - x0) // size * rows + (p[1] - y0) // size
        there = spots.get(key)
        if there is None:
            spots[key] = [p]
        else:
            there.append(p)
    cuts = {}
    for key, points in spots.items():
        there = get(key)
        if there is None:
            continue
        for number in there:
            ax, ay, bx, by = segments[number]
            dx, dy = bx - ax, by - ay
            if dy >= 0:
                low, high, wide = ay, by, dx + dy
            else:
                low, high, wide = by, ay, dx - dy
            for p in points:
                px, py = p
                if ax <= px <= bx and low <= py <= high:
                    c = 2 * (dx * (py - ay) - dy * (px - ax))
                    if -wide < c < wide or c == dx - dy:
                        if (px != ax or py != ay) and (px != bx or py != by):
                            found = cuts.get(number)
                            if found is None:
                                cuts[number] = [p]
                            else:
                                found.append(p)
    if not cuts:
        return edges
    out = {}
    bent = []
    for number, segment in enumerate(segments):
        weight = edges[segment]
        points = cuts.get(number)
        if points is None:
            out[segment] = out.get(segment, 0) + weight
        else:
            bent += _chain(out, segment, points, weight)
    while bent:
        again = []
        bent = list(dict.fromkeys(bent))
        if len(bent) > 30:  # they are much shorter than what they were cut from: a grid that suits them
            grid = _Cells(bent)
            of_edge, size, x0, y0, rows = grid.of_edge, grid.size, grid.x, grid.y, grid.rows
            columns = max(s[2] for s in bent) + 2 - x0
            spots = {}
            for p in hot:
                c, r = p[0] - x0, p[1] - y0
                if 0 <= c <= columns and 0 <= r < rows * size:
                    spots.setdefault(c // size * rows + r // size, []).append(p)
        for segment in bent:
            weight = out.get(segment)
            if weight is None:
                continue
            ax, ay, bx, by = segment
            dx, dy = bx - ax, by - ay
            low, high = (ay, by) if dy >= 0 else (by, ay)
            wide = dx + high - low
            points = []
            for key in of_edge(segment):
                for p in spots.get(key, ()):
                    px, py = p
                    if ax <= px <= bx and low <= py <= high:
                        c = 2 * (dx * (py - ay) - dy * (px - ax))
                        if -wide < c < wide or c == dx - dy:
                            if (px != ax or py != ay) and (px != bx or py != by):
                                points.append(p)
            if points:
                del out[segment]
                again += _chain(out, segment, points, weight)
        bent = again
    return out


def _chain(out, segment, points, weight):
    """Puts the edge in as a chain through the points; returns its pieces when it was bent by that."""
    ax, ay, bx, by = segment
    dx, dy = bx - ax, by - ay
    if len(points) > 1:
        points.sort(key=(lambda p: (p[0], p[1])) if dy >= 0 else (lambda p: (p[0], -p[1])))
    straight = True
    last = (ax, ay)
    made = []
    for p in points + [(bx, by)]:
        if p == last:
            continue
        if straight and dx * (p[1] - ay) != dy * (p[0] - ax):
            straight = False
        if last < p:
            key = last + p
            out[key] = out.get(key, 0) + weight
        else:
            key = p + last
            out[key] = out.get(key, 0) - weight
        made.append(key)
        last = p
    return [] if straight else made


# ----------------------------------------------------------------------------------------------- 3. the sweep
def _slope(one, two):
    """Which of two edges from the same point is the lower one."""
    c = (one[2] - one[0]) * (two[3] - two[1]) - (one[3] - one[1]) * (two[2] - two[0])
    return -1 if c > 0 else 1 if c < 0 else 0


_by_slope = cmp_to_key(_slope)


def _sweep(edges, wanted):
    """The edges {(ax, ay, bx, by): weight} that part what is `wanted` (a function of the winding number) from what is
    not, as a dict {start: [ends]} with the wanted side to the left of the way."""
    starts, ends = {}, {}
    for segment, weight in edges.items():
        if weight:
            ax, ay, bx, by = segment
            there = starts.get((ax, ay))
            if there is None:
                starts[ax, ay] = [segment]
            else:
                there.append(segment)
            ends[bx, by] = ends.get((bx, by), 0) + 1
    known = {}
    out = {}
    active, above = [], []  # the edges under the line, bottom to top, and the winding number over each
    for v in sorted(set(starts) | set(ends)):
        x, y = v
        low, high = 0, len(active)
        while low < high:
            middle = (low + high) >> 1
            ax, ay, bx, by = active[middle]
            if (bx - ax) * (y - ay) - (by - ay) * (x - ax) > 0:
                low = middle + 1
            else:
                high = middle
        gone = ends.get(v, 0)
        new = starts.get(v)
        if new is None:
            del active[low : low + gone]
            del above[low : low + gone]
            continue
        if len(new) > 1:
            new.sort(key=_by_slope)
        winding = above[low - 1] if low else 0
        inside = known.get(winding)
        if inside is None:
            inside = known[winding] = bool(wanted(winding))
        over = []
        for segment in new:
            winding += edges[segment]
            over.append(winding)
            now = known.get(winding)
            if now is None:
                now = known[winding] = bool(wanted(winding))
            if now != inside:
                other = segment[2:]
                if now:
                    there = out.get(v)
                    if there is None:
                        out[v] = [other]
                    else:
                        there.append(other)
                else:
                    there = out.get(other)
                    if there is None:
                        out[other] = [v]
                    else:
                        there.append(v)
                inside = now
        active[low : low + gone] = new
        above[low : low + gone] = over
    return out


# ------------------------------------------------------------------------------------------ 4. edges to rings
def _next(back, here, choices):
    """Which way to go on at a point where several ways leave: the first one clockwise from where we came, so that
    what is to our left is never cut."""
    bx, by = back[0] - here[0], back[1] - here[1]
    best = None
    for way in choices:
        dx, dy = way[0] - here[0], way[1] - here[1]
        c = bx * dy - by * dx
        half = 0 if c < 0 or (c == 0 and bx * dx + by * dy < 0) else 1
        if best is None or half < best[0] or (half == best[0] and best[1] * dy - best[2] * dx > 0):
            best = (half, dx, dy, way)
    return best[3]


def _rings(out):
    """The closed ways: [[(x, y)...]], none of them through a point twice."""
    forks = {v for v, ways in out.items() if len(ways) > 1}
    rings = []
    for start in list(out):
        while out.get(start):
            way = [start]
            here = out[start].pop()
            back, forked = start, start in forks
            while True:
                # the way is round when it is back and would go on as it began
                if here == start and not (forked and out.get(start) and _goes_on(back, here, out[start], way[1])):
                    break
                way.append(here)
                ways = out[here]
                if len(ways) == 1:
                    ahead = ways.pop()
                else:
                    ahead = _next(back, here, ways)
                    ways.remove(ahead)
                if here in forks:
                    forked = True
                back, here = here, ahead
            if forked:
                rings += _cut(way)
            else:
                rings.append(way)
    return rings


def _goes_on(back, here, ways, first):
    """At the point where the way began: True when another way than the first lies before it."""
    return _next(back, here, ways + [first]) != first


def _cut(way):
    """A way that comes through a point again, as several that do not."""
    rings, path, seen = [], [], {}
    for p in way:
        at = seen.get(p)
        if at is not None:
            rings.append(path[at:])
            for q in path[at + 1 :]:
                del seen[q]
            del path[at + 1 :]
        else:
            seen[p] = len(path)
            path.append(p)
    rings.append(path)
    return [ring for ring in rings if len(ring) > 2]


def _straightened(ring):
    """Without the points that lie on a straight way."""
    out = []
    ax, ay = ring[-1]
    count = len(ring)
    for n, (x, y) in enumerate(ring):
        bx, by = ring[n + 1 - count]
        if (x - ax) * (by - y) != (y - ay) * (bx - x):
            out.append((x, y))
            ax, ay = x, y
    # the first point was judged against the last one, which may itself be gone
    while len(out) > 3:
        (ax, ay), (x, y), (bx, by) = out[-1], out[0], out[1]
        if (x - ax) * (by - y) == (y - ay) * (bx - x):
            del out[0]
        else:
            break
    return out


def _polygons(rings):
    """Rings sorted into polygons: outer rings with the holes that are in them."""
    outer, holes = [], []
    for ring in rings:
        (outer if ring_area(ring) > 0 else holes).append(ring)
    if not holes or len(outer) == 1:
        return [[_straightened(ring)] + [_straightened(hole) for hole in holes] for ring in outer]
    owner = {}
    every = outer + holes
    count = len(outer)
    edges = {}
    for number, ring in enumerate(every):
        p = ring[-1]
        for q in ring:
            edges[p + q if p < q else q + p] = number
            p = q
    starts, ends = {}, {}
    for segment in edges:
        starts.setdefault(segment[:2], []).append(segment)
        ends[segment[2:]] = ends.get(segment[2:], 0) + 1
    active = []
    for v in sorted(set(starts) | set(ends)):
        x, y = v
        low, high = 0, len(active)
        while low < high:
            middle = (low + high) >> 1
            ax, ay, bx, by = active[middle]
            if (bx - ax) * (y - ay) - (by - ay) * (x - ax) > 0:
                low = middle + 1
            else:
                high = middle
        new = starts.get(v, [])
        if len(new) > 1:
            new.sort(key=_by_slope)
        active[low : low + ends.get(v, 0)] = new
        for n, segment in enumerate(new):
            number = edges[segment]
            if number >= count and number not in owner:
                below = edges[active[low + n - 1]] if low + n else 0
                owner[number] = below if below < count else owner.get(below, 0)
    out = [[_straightened(ring)] for ring in outer]
    for number in range(count, len(every)):
        out[owner[number]].append(_straightened(every[number]))
    return out


def _made(edges, wanted):
    return _polygons(_rings(_sweep(_arrange(edges), wanted)))


# ------------------------------------------------------------------------------------------- what others call
def union(*groups):
    """All the polygons of all the lists as one: what is in any of them."""
    edges = {}
    for group in groups:
        for polygon in group:
            _add_polygon(edges, polygon, 1)
    return _made(edges, lambda winding: winding > 0)


def _two(one, two, wanted):
    edges = {}
    for polygon in one:
        _add_polygon(edges, polygon, _MANY)
    for polygon in two:
        _add_polygon(edges, polygon, 1)
    half = _MANY >> 1

    def both(winding):
        second = (winding + half) % _MANY - half
        return wanted((winding - second) // _MANY > 0, second > 0)

    return _made(edges, both)


def difference(one, two):
    """What is in `one` and not in `two` (lists of polygons)."""
    return _two(one, two, lambda a, b: a and not b)


def intersection(one, two):
    return _two(one, two, lambda a, b: a and b)


def exclusive(one, two):
    """What is in exactly one of the two."""
    return _two(one, two, lambda a, b: a != b)


def clean(rings, rule="odd"):
    """Loose rings, crossing or not, as proper polygons. `rule`: what counts as inside: "odd" (inside an odd number of
    rings), "nonzero" (whatever a ring goes round), "positive"."""
    edges = {}
    for ring in rings:
        if len(ring) > 2:
            _add(edges, [tuple(p) for p in ring], 1)
    return _made(edges, {
        "odd": lambda winding: winding % 2 == 1,
        "nonzero": lambda winding: winding != 0,
        "positive": lambda winding: winding > 0,
    }[rule])


def crossings(rings):
    """[(number of a ring, number of a ring, (x, y))]: where rings cross themselves or each other. (Touching is none.)"""
    segments, owner = [], []
    for number, ring in enumerate(rings):
        p = tuple(ring[-1])
        for q in ring:
            q = tuple(q)
            if p != q:
                segments.append(p + q if p < q else q + p)
                owner.append(number)
            p = q
    if not segments:
        return []
    grid, cells = _Cells(segments), {}
    for number, segment in enumerate(segments):
        for key in grid.of_edge(segment):
            cells.setdefault(key, []).append(number)
    found = {}

    def tell(i, j, x, y):
        a, b = owner[i], owner[j]
        found[(min(a, b), max(a, b), (x, y))] = True

    _crossings_in(cells, segments, tell)
    return sorted(found)


# --------------------------------------------------------------------------------------- bigger and smaller
def _offset_ring(ring, by, error, outside, join):
    """The way at `by` to the right of the ring's own (to the left when it is below zero): round the corners it goes
    outside of, through the corner itself where it would cut itself. Counting windings, that is the ring's own area and
    a strip along each edge and a pie at each corner added (or taken off)."""
    from .geom import arc_corner

    points = [p for n, p in enumerate(ring) if p != ring[n - 1]]
    count = len(points)
    if count < 2:
        return []
    far = abs(by)
    sign = 1 if by > 0 else -1
    ways = []  # of each edge from point n to the next: (unit x, unit y, length)
    for n in range(count):
        ax, ay = points[n]
        bx, by_ = points[n + 1 - count]
        dx, dy = bx - ax, by_ - ay
        long = math.hypot(dx, dy)
        ways.append((dx / long, dy / long, long))
    out = []
    small = 1 - min(error, far) / far  # the cosine of the half turn that one piece may stand for
    for n in range(count):
        x, y = points[n]
        ux, uy, long1 = ways[n - 1]
        vx, vy, long2 = ways[n]
        cross, dot = ux * vy - uy * vx, ux * vx + uy * vy
        half2 = (1 + dot) / 2  # the square of the cosine of half the turn
        if abs(cross) < 1e-12 and dot > 0:
            out.append((round(x + uy * by), round(y - ux * by)))
            continue
        spike = abs(cross) < 1e-12
        if cross * sign > 0 or spike:  # it goes round the corner
            if join == "miter" and half2 > 0.25:
                k = by / (1 + dot)
                out.append((round(x + (uy + vy) * k), round(y - (ux + vx) * k)))
            elif not outside and half2 > small * small:
                k = by / math.sqrt(2 + 2 * dot)
                out.append((round(x + (uy + vy) * k), round(y - (ux + vx) * k)))
            else:
                turn = math.pi * sign if spike else math.atan2(cross, dot)
                out += arc_corner(x, y, far, math.atan2(-ux * sign, uy * sign), turn, error, outside)
        else:
            trim = far * math.sqrt((1 - half2) / half2) if half2 > 0.1 else math.inf
            if 2 * trim < long1 and 2 * trim < long2:
                k = by / (1 + dot)
                out.append((round(x + (uy + vy) * k), round(y - (ux + vx) * k)))
            else:
                out.append((round(x + uy * by), round(y - ux * by)))
                out.append((x, y))
                out.append((round(x + vy * by), round(y - vx * by)))
    return out


def offset(polygons, by, error=5_000, outside=None, join="round"):
    """The polygons grown by `by` all round, or, below zero, shrunk; for shrinking they must not overlap (union() first).
    Round corners become straight pieces off by at most `error`: `outside` True: what comes out is never smaller than the
    true shape, False: never bigger; left out: never smaller when growing, never bigger when shrinking (so a clearance
    made with it is safe). `join`: "miter" for pointed corners (up to twice as far)."""
    if not by:
        return union(polygons)
    if outside is None:
        outside = by > 0
    by += 1 if outside else -1
    if not by:
        return union(polygons)
    edges = {}
    for polygon in polygons:
        for number, ring in enumerate(polygon):
            if len(ring) < 3:
                continue
            if (ring_area(ring) > 0) != (number == 0):
                ring = ring[::-1]
            made = _offset_ring(ring, by, error, outside == (by > 0), join)
            if made:
                _add(edges, made, 1)
    return _made(edges, lambda winding: winding > 0)


def opened(polygons, half, error=5_000):
    """Without what is thinner than 2 * half: shrunk, then grown back. Never bigger than it was."""
    thin = offset(polygons, -half, error, outside=False)
    return offset(thin, half, error, outside=False) if thin else []


def grown_chain(shape, error=5_000, outside=True):
    """A geom.Shape as one polygon (see geom.polygon)."""
    by = shape.radius + (1 if outside else 0)
    if shape.filled:
        return max(offset([[list(shape.points)] + [list(h) for h in shape.holes]], by, error, outside),
                   key=lambda polygon: abs(ring_area(polygon[0])))
    points = [p for n, p in enumerate(shape.points) if not n or p != shape.points[n - 1]]
    if len(points) < 2 or not by:
        from .geom import circle_points

        return [circle_points(points[0][0], points[0][1], by, error, outside)]
    ring = points + points[-2:0:-1]
    edges = {}
    _add(edges, _offset_ring(ring, by, error, outside, "round"), 1)
    return max(_made(edges, lambda winding: winding > 0), key=lambda polygon: abs(ring_area(polygon[0])))
