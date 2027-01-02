# SPDX-License-Identifier: LGPL-2.1-or-later
"""Shapes on a board and the gaps between them.

Everything is a Shape: a chain of points (or, when `filled`, the closed area they go round, less its `holes`) grown by
`radius`. A round pad is one point, a track or an oval pad two, a rectangle four points, filled; an arc is a fine chain.
Points are whole nanometres. Gaps come out as floats, right to far below a nanometre; where a rule hangs on "is it
closer than", closer() decides it in whole numbers, so that a gap of exactly the limit is never a finding.

    a = Shape([(0, 0)], 500_000)                          # a round pad of 1 mm
    b = segment(2_000_000, 0, 9_000_000, 0, 200_000)      # a track, 0.2 mm wide
    distance(a, b)     -> 1400000.0
    closer(a, b, 2_000_000) -> 1400000.0                  # None when the gap is 2 mm or more
"""

import math

from .index import Grid

ARC_ERROR = 1_000  # a chain that stands for an arc is off by at most this (nm), where nobody asks for something else
_MANY = 24  # a shape with more edges than this gets a grid of them


class Shape:
    """See the module's text. Never changed after it was made: moved(), grown(), placed() give new ones."""

    __slots__ = ("points", "radius", "filled", "holes", "_bounds", "_edges", "_grid", "_rows")

    def __init__(self, points, radius=0, filled=False, holes=()):
        points = tuple(points)
        if not points:
            raise ValueError("a shape needs a point")  # no-tr
        if filled:
            if len(points) > 1 and points[0] == points[-1]:
                points = points[:-1]
            if len(points) < 3:
                filled, holes = False, ()
        self.points = points
        self.radius = radius
        self.filled = filled
        self.holes = tuple(tuple(ring) for ring in holes if len(ring) > 2)
        self._bounds = self._edges = self._grid = self._rows = None

    def __repr__(self):
        shown = ", ".join("(%s, %s)" % p for p in self.points[:4]) + (", ..." if len(self.points) > 4 else "")
        return "Shape([%s], %s%s%s)" % (
            shown, self.radius, ", filled" if self.filled else "", ", %d holes" % len(self.holes) if self.holes else "")  # no-tr

    def __eq__(self, other):
        return isinstance(other, Shape) and self._all() == other._all()

    def __hash__(self):
        return hash(self._all())

    def _all(self):
        return self.points, self.radius, self.filled, self.holes

    @property
    def bounds(self):
        """(x1, y1, x2, y2) around it, its radius included."""
        if self._bounds is None:
            r, points = self.radius, self.points
            if len(points) == 1:
                x, y = points[0]
                self._bounds = (x - r, y - r, x + r, y + r)
            else:
                xs = [p[0] for p in points]
                ys = [p[1] for p in points]
                self._bounds = (min(xs) - r, min(ys) - r, max(xs) + r, max(ys) + r)
        return self._bounds

    @property
    def edges(self):
        """[(x1, y1, x2, y2)]: the straight pieces of the chain or rings (a single point: one of no length)."""
        if self._edges is None:
            points = self.points
            if len(points) == 1:
                self._edges = [points[0] + points[0]]
            elif self.filled:
                self._edges = [
                    p + q for ring in (points,) + self.holes for p, q in zip(ring, ring[1:] + ring[:1]) if p != q
                ] or [points[0] + points[0]]
            else:
                self._edges = [p + q for p, q in zip(points, points[1:]) if p != q] or [points[0] + points[0]]
        return self._edges

    def edges_near(self, bounds):
        """The edges whose own box may touch `bounds` (all of them for a small shape)."""
        edges = self.edges
        if len(edges) <= _MANY:
            return edges
        if self._grid is None:
            x1, y1, x2, y2 = self.bounds
            around = (x2 - x1) + (y2 - y1) + 1
            grid = Grid(max(around // 60, sum(abs(e[2] - e[0]) + abs(e[3] - e[1]) for e in edges) // len(edges), 1))
            for number, (ax, ay, bx, by) in enumerate(edges):
                grid.add(number, (min(ax, bx), min(ay, by), max(ax, bx), max(ay, by)))
            self._grid = grid
        return [edges[number] for number in sorted(self._grid.near(bounds))]

    def edges_across(self, y):
        """The edges that may meet the level line at `y` (for a shape with many edges)."""
        if self._rows is None:
            _x1, y1, _x2, y2 = self.bounds
            high = max(1, (y2 - y1) // min(4000, max(1, len(self.edges) // 2)))
            rows = {}
            for edge in self.edges:
                a, b = (edge[1], edge[3]) if edge[1] < edge[3] else (edge[3], edge[1])
                for row in range((a - y1) // high, (b - y1) // high + 1):
                    there = rows.get(row)
                    if there is None:
                        rows[row] = [edge]
                    else:
                        there.append(edge)
            self._rows = y1, high, rows
        y1, high, rows = self._rows
        return rows.get((y - y1) // high, ())

    # ---- made from this one
    def moved(self, dx, dy):
        made = Shape([(x + dx, y + dy) for x, y in self.points], self.radius, self.filled,
                     [[(x + dx, y + dy) for x, y in ring] for ring in self.holes])
        if self._bounds:
            a, b, c, d = self._bounds
            made._bounds = (a + dx, b + dy, c + dx, d + dy)
        return made

    def grown(self, by):
        """Bigger by `by` all round (smaller: only as far as the radius goes)."""
        return Shape(self.points, max(self.radius + by, 0), self.filled, self.holes)

    def placed(self, matrix):
        """Turned, turned over and moved by a matrix of place.py (one that keeps sizes)."""
        a, b, c, d, e, f = matrix
        floor = math.floor

        def go(points):
            return [(floor(a * x + c * y + e + 0.5), floor(b * x + d * y + f + 0.5)) for x, y in points]

        return Shape(go(self.points), self.radius, self.filled, [go(ring) for ring in self.holes])

    # ---- asked of it
    def contains(self, x, y):
        """The point is in it or on its edge."""
        return contains(self, x, y)


# ------------------------------------------------------------------------------------------------ easy to make
def disc(x, y, diameter):
    return Shape(((x, y),), diameter // 2)


def segment(x1, y1, x2, y2, width):
    """A straight track, an oval."""
    return Shape(((x1, y1), (x2, y2)) if (x1, y1) != (x2, y2) else ((x1, y1),), width // 2)


def box(x1, y1, x2, y2, radius=0):
    """A rectangle; with `radius`, its corners rounded (the outer size stays)."""
    x1, x2, y1, y2 = min(x1, x2), max(x1, x2), min(y1, y2), max(y1, y2)
    r = max(0, min(radius, (x2 - x1) // 2, (y2 - y1) // 2))
    x1, y1, x2, y2 = x1 + r, y1 + r, x2 - r, y2 - r
    if x2 - x1 <= 1 and r:
        x2 = x1
    if y2 - y1 <= 1 and r:
        y2 = y1
    corners = []
    for p in ((x1, y1), (x2, y1), (x2, y2), (x1, y2)):
        if p not in corners:
            corners.append(p)
    return Shape(corners, r, len(corners) > 2)


def area(polygon, radius=0):
    """The Shape of a polygon [outer ring, hole, ...]."""
    return Shape(polygon[0], radius, True, polygon[1:])


# ------------------------------------------------------------------------------------------------ inside or not
def _in_ring(ring, x, y):
    """1 inside, 0 outside, -1 on the edge. In whole numbers."""
    inside = False
    ax, ay = ring[-1]
    for bx, by in ring:
        if ay != by:
            if (ay > y) != (by > y):
                side = (bx - ax) * (y - ay) - (by - ay) * (x - ax)
                if side == 0:
                    return -1
                if (side > 0) == (by > ay):
                    inside = not inside
            elif (ay == y and ax == x) or (by == y and bx == x):
                return -1
        elif ay == y and (ax <= x <= bx or bx <= x <= ax):
            return -1
        ax, ay = bx, by
    return 1 if inside else 0


def _in_area(shape, x, y):
    """The point is in the filled area (its radius left aside), its edges included."""
    x1, y1, x2, y2 = shape.bounds
    if not (x1 <= x <= x2 and y1 <= y <= y2):
        return False
    if len(shape.edges) > _MANY:
        return _in_big(shape, x, y)
    found = _in_ring(shape.points, x, y)
    if found != 1:
        return found == -1
    for hole in shape.holes:
        found = _in_ring(hole, x, y)
        if found:
            return found == -1
    return True


def _in_big(shape, x, y):
    """As _in_ring over all rings at once, with only the edges at the point's height."""
    inside = False
    for ax, ay, bx, by in shape.edges_across(y):
        if ay != by:
            if (ay > y) != (by > y):
                side = (bx - ax) * (y - ay) - (by - ay) * (x - ax)
                if side == 0:
                    return True
                if (side > 0) != (by > ay):  # the edge is to the left of the point
                    inside = not inside
            elif (ay == y and ax == x) or (by == y and bx == x):
                return True
        elif ay == y and (ax <= x <= bx or bx <= x <= ax):
            return True
    return inside


def contains(shape, x, y):
    """The point is in the shape or on its edge."""
    if shape.filled and _in_area(shape, x, y):
        return True
    r = shape.radius
    limit = r * r
    if type(x) is int and type(y) is int:
        for ax, ay, bx, by in shape.edges_near((x - r, y - r, x + r, y + r)):
            num, den = _point_edge(x, y, ax, ay, bx, by)
            if num <= limit * den:
                return True
        return False
    return any(_place_on(x, y, e)[0] <= limit for e in shape.edges)


# --------------------------------------------------------------------------------------------------- the gap
def _point_edge(x, y, ax, ay, bx, by):
    """The square of the distance from a point to a straight piece, as an exact fraction (numerator, denominator)."""
    dx, dy, px, py = bx - ax, by - ay, x - ax, y - ay
    along = px * dx + py * dy
    if along <= 0:
        return px * px + py * py, 1
    long2 = dx * dx + dy * dy
    if along >= long2:
        px, py = x - bx, y - by
        return px * px + py * py, 1
    across = dx * py - dy * px
    return across * across, long2


def _edge_edge(one, two):
    """The same for two straight pieces; (0, 1) when they meet."""
    ax, ay, bx, by = one
    cx, cy, dx, dy = two
    ux, uy, vx, vy = bx - ax, by - ay, dx - cx, dy - cy
    # the ends of one, seen from the other
    c1 = ux * (cy - ay) - uy * (cx - ax)
    c2 = ux * (dy - ay) - uy * (dx - ax)
    c3 = vx * (ay - cy) - vy * (ax - cx)
    c4 = vx * (by - cy) - vy * (bx - cx)
    if ((c1 > 0 and c2 < 0) or (c1 < 0 and c2 > 0)) and ((c3 > 0 and c4 < 0) or (c3 < 0 and c4 > 0)):
        return 0, 1
    uu, vv = ux * ux + uy * uy, vx * vx + vy * vy
    best, num, den = None, 0, 1
    for px, py, qx, qy, wx, wy, ww, cross in (
        (cx, cy, ax, ay, ux, uy, uu, c1), (dx, dy, ax, ay, ux, uy, uu, c2),
        (ax, ay, cx, cy, vx, vy, vv, c3), (bx, by, cx, cy, vx, vy, vv, c4),
    ):
        px -= qx
        py -= qy
        along = px * wx + py * wy
        if along <= 0:
            n, d = px * px + py * py, 1
        elif along >= ww:
            px -= wx
            py -= wy
            n, d = px * px + py * py, 1
        else:
            n, d = cross * cross, ww
        value = n / d
        if best is None or value < best:
            best, num, den = value, n, d
            if not n:
                break
    return num, den


def _apart(a, b, most=None):
    """(numerator, denominator, edge of a, edge of b): the square of the smallest distance between the two chains or
    areas, their radii left aside; None when it is surely more than `most`. Numerator 0: they meet."""
    pa, pb = a.points, b.points
    if a.filled and _in_area(a, *pb[0]):
        edge = pb[0] + pb[0]
        return 0, 1, edge, edge
    if b.filled and _in_area(b, *pa[0]):
        edge = pa[0] + pa[0]
        return 0, 1, edge, edge
    if len(pa) == 1 and len(pb) == 1:
        (x, y), (u, v) = pa[0], pb[0]
        return (x - u) ** 2 + (y - v) ** 2, 1, pa[0] * 2, pb[0] * 2
    ea, eb = a.edges, b.edges
    if len(ea) > _MANY or len(eb) > _MANY:
        if most is None:  # a first guess that is surely enough: from some points of each to the other's
            step_a, step_b = max(1, len(ea) // 8), max(1, len(eb) // 8)
            most = math.sqrt(min(
                (p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 for p in ea[::step_a] for q in eb[::step_b])) + 1
        reach = math.ceil(most) + 1
        ra, rb = a.radius, b.radius
        x1, y1, x2, y2 = b.bounds
        ea = a.edges_near((x1 + rb - reach, y1 + rb - reach, x2 - rb + reach, y2 - rb + reach))
        x1, y1, x2, y2 = a.bounds
        eb = b.edges_near((x1 + ra - reach, y1 + ra - reach, x2 - ra + reach, y2 - ra + reach))
        if len(ea) * len(eb) > 4000:
            return _apart_many(a, b, ea, eb, most)
    best = None if most is None else (most + 1.0) ** 2
    found = None
    for one in ea:
        ax, ay, bx, by = one
        if ax > bx:
            ax, bx = bx, ax
        if ay > by:
            ay, by = by, ay
        for two in eb:
            cx, cy, dx, dy = two
            if best is not None:  # the boxes are farther apart than what there is
                if cx > dx:
                    cx, dx = dx, cx
                if cy > dy:
                    cy, dy = dy, cy
                gx = cx - bx if cx > bx else ax - dx if ax > dx else 0
                gy = cy - by if cy > by else ay - dy if ay > dy else 0
                if gx * gx + gy * gy > best:
                    continue
            num, den = _edge_edge(one, two)
            value = num / den
            if best is None or value < best:
                best = value
                found = num, den, one, two
                if not num:
                    return found
    return found


def _apart_many(a, b, ea, eb, most):
    """_apart for two shapes with many edges each: every edge of the one with the other's edges round it."""
    if len(ea) > len(eb):
        found = _apart_many(b, a, eb, ea, most)
        return found and (found[0], found[1], found[3], found[2])
    best, found, reach = (most + 1.0) ** 2, None, math.ceil(most) + 1
    for one in ea:
        ax, ay, bx, by = one
        near = b.edges_near((min(ax, bx) - reach, min(ay, by) - reach, max(ax, bx) + reach, max(ay, by) + reach))
        for two in near:
            num, den = _edge_edge(one, two)
            if num / den < best:
                best = num / den
                found = num, den, one, two
                if not num:
                    return found
                reach = math.ceil(math.sqrt(best)) + 1
    return found


def distance(a, b):
    """The gap between the edges of two shapes (nm, a float). 0 or less: they touch or overlap (how much less says
    nothing about how deep, only that the middles are so near)."""
    num, den, _, _ = _apart(a, b)
    return math.sqrt(num / den) - a.radius - b.radius


def _boxes_apart(p, q, limit):
    return p[0] - limit > q[2] or q[0] - limit > p[2] or p[1] - limit > q[3] or q[1] - limit > p[3]


def closer(a, b, limit):
    """The gap when it is smaller than `limit`, else None. Decided in whole numbers for a whole `limit`."""
    if _boxes_apart(a.bounds, b.bounds, limit):
        return None
    reach = limit + a.radius + b.radius
    found = _apart(a, b, max(reach, 0))
    if found is None or reach < 0:
        return None
    num, den = found[0], found[1]
    if num >= reach * reach * den:
        return None
    return math.sqrt(num / den) - a.radius - b.radius


def touches(a, b):
    """They overlap or meet at least at the edge."""
    if _boxes_apart(a.bounds, b.bounds, 0):
        return False
    reach = a.radius + b.radius
    found = _apart(a, b, reach)
    return found is not None and found[0] <= reach * reach * found[1]


def _place_on(x, y, edge):
    """(square of the distance, x, y): the place on a straight piece that is nearest to a point."""
    ax, ay, bx, by = edge
    dx, dy = bx - ax, by - ay
    long2 = dx * dx + dy * dy
    t = 0.0 if not long2 else min(1.0, max(0.0, ((x - ax) * dx + (y - ay) * dy) / long2))
    px, py = ax + t * dx, ay + t * dy
    return (x - px) ** 2 + (y - py) ** 2, px, py


def nearest_pair(a, b, gap=None):
    """((x, y) on the edge of a, (x, y) on the edge of b) where the gap is smallest; where they overlap: twice a place
    that is in both, or nearly. `gap`: what closer() or distance() has said about the two, which makes it much faster
    for areas with many corners."""
    found = None if gap is None else _apart(a, b, max(gap, 0) + a.radius + b.radius + 1)
    num, den, one, two = found or _apart(a, b)
    ax, ay, bx, by = one
    cx, cy, dx, dy = two
    if not num:
        cross = (bx - ax) * (dy - cy) - (by - ay) * (dx - cx)
        if cross:
            t = ((cx - ax) * (dy - cy) - (cy - ay) * (dx - cx)) / cross
            t = min(1.0, max(0.0, t))
            place = (round(ax + t * (bx - ax)), round(ay + t * (by - ay)))
        else:  # along each other: the end that is on the other one
            place = min(
                [(_place_on(x, y, two)[0], x, y) for x, y in ((ax, ay), (bx, by))]
                + [(_place_on(x, y, one)[0], x, y) for x, y in ((cx, cy), (dx, dy))])[1:]
        return place, place
    ways = []
    for x, y in ((cx, cy), (dx, dy)):
        d, px, py = _place_on(x, y, one)
        ways.append((d, px, py, x, y))
    for x, y in ((ax, ay), (bx, by)):
        d, px, py = _place_on(x, y, two)
        ways.append((d, x, y, px, py))
    _, px, py, qx, qy = min(ways)
    apart = math.hypot(qx - px, qy - py)
    ra, rb = a.radius, b.radius
    if ra + rb > apart:  # they overlap: the middle of what they share
        t = (apart - rb + ra) / 2 / apart
        t = min(1.0, max(0.0, t))
        place = (round(px + t * (qx - px)), round(py + t * (qy - py)))
        return place, place
    ux, uy = (qx - px) / apart, (qy - py) / apart
    return (round(px + ux * ra), round(py + uy * ra)), (round(qx - ux * rb), round(qy - uy * rb))


def nearest(a, b, gap=None):
    """(x, y): the place where the two are nearest to each other, half way across the gap. `gap`: as in nearest_pair."""
    (px, py), (qx, qy) = nearest_pair(a, b, gap)
    return (px + qx) // 2, (py + qy) // 2


# ------------------------------------------------------------------------------------------------------ arcs
def arc_center(start, mid, end):
    """(x, y, radius) as floats of the circle through three points; None when they are in one line."""
    ax, ay = start[0] - mid[0], start[1] - mid[1]
    bx, by = end[0] - mid[0], end[1] - mid[1]
    cross = 2 * (ax * by - ay * bx)
    if not cross:
        return None
    a2, b2 = ax * ax + ay * ay, bx * bx + by * by
    ux, uy = (by * a2 - ay * b2) / cross, (ax * b2 - bx * a2) / cross
    return mid[0] + ux, mid[1] + uy, math.hypot(ux, uy)


def arc_sweep(start, mid, end):
    """(angle of the start, sweep) in radians in the board's own axes: angle = atan2(y, x), the sweep signed; None for
    three points in one line."""
    found = arc_center(start, mid, end)
    if found is None:
        return None
    cx, cy, _ = found
    first = math.atan2(start[1] - cy, start[0] - cx)
    last = math.atan2(end[1] - cy, end[0] - cx)
    sweep = (last - first) % (2 * math.pi)
    through = (math.atan2(mid[1] - cy, mid[0] - cx) - first) % (2 * math.pi)
    if start == end:
        sweep = 2 * math.pi
    elif through > sweep:
        sweep -= 2 * math.pi
    return first, sweep


def arc_steps(radius, sweep, error):
    """How many straight pieces a turn of `sweep` radians needs to be off by at most `error`."""
    if radius <= 0 or not sweep:
        return 1
    if error >= radius:
        each = math.pi / 2
    else:
        each = min(2 * math.acos(1 - max(error, 1) / radius), math.pi / 2)
    return max(1, math.ceil(abs(sweep) / each - 1e-9))


def arc_points(start, mid, end, error=ARC_ERROR):
    """The chain of an arc given by its start, a point on it and its end: both ends exact, off by at most `error`."""
    start, mid, end = tuple(start), tuple(mid), tuple(end)
    if start == end:
        if mid == start:
            return [start]
        center = ((start[0] + mid[0]) / 2, (start[1] + mid[1]) / 2)
        return _turned(start, end, center[0], center[1], math.dist(start, center),
                       math.atan2(start[1] - center[1], start[0] - center[0]), 2 * math.pi, error)
    found = arc_center(start, mid, end)
    if found is None or found[2] > 1e12:
        return [start, mid, end] if mid not in (start, end) else [start, end]
    first, sweep = arc_sweep(start, mid, end)
    return _turned(start, end, found[0], found[1], found[2], first, sweep, error)


def _turned(start, end, cx, cy, radius, first, sweep, error):
    steps = arc_steps(radius, sweep, error)
    points = [start]
    for number in range(1, steps):
        turn = first + sweep * number / steps
        points.append((round(cx + radius * math.cos(turn)), round(cy + radius * math.sin(turn))))
    points.append(end)
    return points


def arc_from_bulge(start, end, bulge):
    """The point in the middle of the arc from `start` to `end` with this bulge (DXF: tan of a quarter of its turn;
    above zero: to the left of the way, seen with y up; here y is down, so to the right on the screen's numbers)."""
    (x1, y1), (x2, y2) = start, end
    dx, dy = x2 - x1, y2 - y1
    return round((x1 + x2) / 2 + bulge * dy / 2), round((y1 + y2) / 2 - bulge * dx / 2)


def arc_from_center(center, start, sweep_degrees):
    """(mid, end) of the arc that goes from `start` round `center` (counter-clockwise on the screen when above zero)."""
    cx, cy = center
    out = []
    for part in (0.5, 1.0):
        turn = -math.radians(sweep_degrees * part)
        c, s = math.cos(turn), math.sin(turn)
        x, y = start[0] - cx, start[1] - cy
        out.append((round(cx + x * c - y * s), round(cy + x * s + y * c)))
    return tuple(out)


def arc_length(start, mid, end):
    found = arc_center(start, mid, end)
    if found is None:
        return math.dist(start, end)
    return abs(arc_sweep(start, mid, end)[1]) * found[2]


def circle_points(x, y, radius, error=ARC_ERROR, outside=False):
    """A closed ring (its first point not repeated) of straight pieces for a circle: its corners on the circle, or, with
    `outside`, its sides along it, so that the whole circle is in it."""
    steps = max(8, arc_steps(radius, 2 * math.pi, error))
    steps += -steps % 4
    if outside:
        radius = (radius + 1) / math.cos(math.pi / steps)
    each = 2 * math.pi / steps
    start = each / 2 if outside else 0.0
    return [
        (round(x + radius * math.cos(start + each * n)), round(y + radius * math.sin(start + each * n)))
        for n in range(steps)
    ]


def curve_points(points, error=ARC_ERROR):
    """A Bezier curve (4 points) as a chain off by at most `error`."""
    (x0, y0), (x1, y1), (x2, y2), (x3, y3) = points
    # how far its second difference bends it says how many equal steps are enough
    bend = max(math.hypot(x0 - 2 * x1 + x2, y0 - 2 * y1 + y2), math.hypot(x1 - 2 * x2 + x3, y1 - 2 * y2 + y3))
    steps = max(1, min(400, math.ceil(math.sqrt(0.75 * bend / max(error, 1)))))
    out = [(x0, y0)]
    for number in range(1, steps):
        t = number / steps
        u = 1 - t
        a, b, c, d = u * u * u, 3 * u * u * t, 3 * u * t * t, t * t * t
        out.append((round(a * x0 + b * x1 + c * x2 + d * x3), round(a * y0 + b * y1 + c * y2 + d * y3)))
    out.append((x3, y3))
    return out


# --------------------------------------------------------------------------------------------- as a polygon
def _twice_area(ring):
    total = 0
    ax, ay = ring[-1]
    for bx, by in ring:
        total += ax * by - bx * ay
        ax, ay = bx, by
    return total


def _is_convex(ring):
    """Goes round once, all its corners to the same side (the ring runs the positive way)."""
    turns = 0
    ax, ay = ring[-2]
    bx, by = ring[-1]
    for cx, cy in ring:
        if (bx - ax) * (cy - by) - (by - ay) * (cx - bx) < 0:
            return False
        if (by > ay) and not (cy > by):  # goes over its top once
            turns += 1
        ax, ay, bx, by = bx, by, cx, cy
    return turns <= 1


def polygon(shape, max_error=5_000, outside=True):
    """The shape's outline as one polygon [outer ring, hole, ...] in whole nanometres. Its arcs become straight pieces
    that are off by at most `max_error`: `outside`: the whole shape is in the polygon (a clearance made from it is never
    too small); else: the polygon's corners are on the shape's edge (copper made from it is never too big)."""
    radius, points = shape.radius, shape.points
    if shape.filled and not radius:
        return [list(ring) for ring in (points,) + shape.holes]
    if len(points) == 1:
        return [circle_points(points[0][0], points[0][1], radius, max_error, outside)]
    ring = points
    if shape.filled:
        if _twice_area(ring) < 0:
            ring = ring[::-1]
        simple = not shape.holes and _is_convex(ring)
    else:
        simple = len(points) == 2
    if simple:
        return [_grown_convex(ring, radius, max_error, outside)]
    from . import poly

    return poly.grown_chain(shape, max_error, outside)


def _grown_convex(ring, radius, error, outside):
    """The ring round a convex one (or a two-point one) at `radius`."""
    corners = [p for n, p in enumerate(ring) if p != ring[n - 1]]
    count = len(corners)
    out = []
    ways = []
    for n in range(count):
        (ax, ay), (bx, by) = corners[n], corners[(n + 1) % count]
        ways.append(math.atan2(by - ay, bx - ax))
    for n in range(count):
        x, y = corners[n]
        first, last = ways[n - 1], ways[n]
        sweep = (last - first) % (2 * math.pi)
        if sweep > math.pi + 1e-6:  # rounding made a hollow corner: nothing to go round
            sweep = 0.0
        out += arc_corner(x, y, radius, first - math.pi / 2, sweep, error, outside)
    return [p for n, p in enumerate(out) if p != out[n - 1]]


def arc_corner(x, y, radius, first, sweep, error, outside):
    """The points round a corner at (x, y), from the angle `first` on through `sweep`: with `outside`, the crossings of
    the lines that lie along the circle, else points on it."""
    if abs(sweep) < 1e-9:
        return [(round(x + radius * math.cos(first)), round(y + radius * math.sin(first)))]
    steps = arc_steps(radius, sweep, error)
    each = sweep / steps
    if outside:
        far = (radius + 1) / math.cos(each / 2)
        return [
            (round(x + far * math.cos(first + each * (n + 0.5))), round(y + far * math.sin(first + each * (n + 0.5))))
            for n in range(steps)
        ]
    return [
        (round(x + radius * math.cos(first + each * n)), round(y + radius * math.sin(first + each * n)))
        for n in range(steps + 1)
    ]
