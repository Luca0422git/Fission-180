# SPDX-License-Identifier: LGPL-2.1-or-later
"""Outlines that push each other in a plane (pure Python: no FreeCAD, no Qt; unit tested in
Fission180Tests/unit/test_outline_core.py). Most mechanisms move in one plane; seen along the
axis of their joints their upright faces are lines and arcs, and where two of those are nearest
is a formula (some microseconds) where the geometry kernel needs a millisecond or more.
contact.Bumpers uses it. Spec: docs/fission180/parity/joints.md, "Contact that pushes".

A Line runs from `a` to `b`, the part's material on its left; an Arc goes round `c` from angle
`start` over `sweep` (> 0) radians, `solid` True where the material is inside it (a pin), False
round a hole."""

import math

TURN = 2.0 * math.pi


class Line:
    __slots__ = ("a", "b", "way", "length", "low", "high")

    def __init__(self, a, b, low=0.0, high=0.0):
        self.a, self.b = a, b
        dx, dy = b[0] - a[0], b[1] - a[1]
        self.length = math.hypot(dx, dy)
        self.way = (dx / self.length, dy / self.length) if self.length > 0 else (1.0, 0.0)
        self.low, self.high = low, high  # how far it reaches across the plane

    def normal(self):
        return (self.way[1], -self.way[0])  # outwards: the material is on the left

    def out_at(self, _p):
        return self.normal()

    def moved(self, c, s, x, y):
        a, b = self.a, self.b
        out = Line.__new__(Line)
        out.a = (c * a[0] - s * a[1] + x, s * a[0] + c * a[1] + y)
        out.b = (c * b[0] - s * b[1] + x, s * b[0] + c * b[1] + y)
        w = self.way
        out.way = (c * w[0] - s * w[1], s * w[0] + c * w[1])
        out.length, out.low, out.high = self.length, self.low, self.high
        return out

    def ends(self):
        return (self.a, self.b)

    def nearest(self, p):
        """The point of the line nearest to p."""
        t = (p[0] - self.a[0]) * self.way[0] + (p[1] - self.a[1]) * self.way[1]
        t = min(max(t, 0.0), self.length)
        return (self.a[0] + self.way[0] * t, self.a[1] + self.way[1] * t)

    def box(self):
        a, b = self.a, self.b
        return min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])

    def shrunk(self, d):
        """Drawn `d` into the material, and shorter by as much at both ends."""
        n = self.normal()
        cut = min(d, 0.45 * self.length)
        w = self.way
        a = (self.a[0] - n[0] * d + w[0] * cut, self.a[1] - n[1] * d + w[1] * cut)
        b = (self.b[0] - n[0] * d - w[0] * cut, self.b[1] - n[1] * d - w[1] * cut)
        return Line(a, b, self.low, self.high)


class Arc:
    __slots__ = ("c", "r", "start", "sweep", "solid", "low", "high")

    def __init__(self, c, r, start, sweep, solid, low=0.0, high=0.0):
        self.c, self.r, self.start, self.sweep = c, r, start, min(sweep, TURN)
        self.solid, self.low, self.high = solid, low, high

    def moved(self, c, s, x, y):
        p = self.c
        return Arc(
            (c * p[0] - s * p[1] + x, s * p[0] + c * p[1] + y),
            self.r,
            self.start + math.atan2(s, c),
            self.sweep,
            self.solid,
            self.low,
            self.high,
        )

    def at(self, angle):
        return (self.c[0] + self.r * math.cos(angle), self.c[1] + self.r * math.sin(angle))

    def out_at(self, p):
        """The way out of the material at p."""
        x, y = p[0] - self.c[0], p[1] - self.c[1]
        far = math.hypot(x, y) * (1.0 if self.solid else -1.0)
        return (x / far, y / far) if far else (0.0, 0.0)

    def covers(self, angle):
        return (angle - self.start) % TURN <= self.sweep + 1e-12 or self.sweep >= TURN - 1e-9

    def ends(self):
        if self.sweep >= TURN - 1e-9:
            return ()
        return (self.at(self.start), self.at(self.start + self.sweep))

    def nearest(self, p):
        dx, dy = p[0] - self.c[0], p[1] - self.c[1]
        if dx or dy:
            angle = math.atan2(dy, dx)
            if self.covers(angle):
                return self.at(angle)
        elif self.sweep >= TURN - 1e-9:
            return self.at(0.0)
        else:
            return self.at(self.start)
        return min(self.ends(), key=lambda e: _far(e, p))

    def box(self):
        x0, y0, x1, y1 = [], [], [], []
        points = list(self.ends())
        for k in range(4):
            if self.covers(0.5 * math.pi * k):
                points.append(self.at(0.5 * math.pi * k))
        x0, y0 = min(p[0] for p in points), min(p[1] for p in points)
        x1, y1 = max(p[0] for p in points), max(p[1] for p in points)
        return x0, y0, x1, y1

    def shrunk(self, d):
        if self.solid:
            d = min(d, 0.45 * self.r)
        r = self.r - d if self.solid else self.r + d
        cut = 0.0 if self.sweep >= TURN - 1e-9 else min(d / r, 0.45 * self.sweep)
        return Arc(
            self.c, r, self.start + cut, self.sweep - 2.0 * cut, self.solid, self.low, self.high
        )


def _far(p, q):
    return math.hypot(p[0] - q[0], p[1] - q[1])


def crossings(one, other):
    """The points two outlines have in common (without lines that lie on each other)."""
    if isinstance(one, Arc) and isinstance(other, Line):
        return crossings(other, one)
    if isinstance(one, Line) and isinstance(other, Line):
        d = one.way[0] * other.way[1] - one.way[1] * other.way[0]
        if abs(d) < 1e-9:
            return []
        x, y = other.a[0] - one.a[0], other.a[1] - one.a[1]
        t = (x * other.way[1] - y * other.way[0]) / d
        u = (x * one.way[1] - y * one.way[0]) / d
        if -1e-12 <= t <= one.length + 1e-12 and -1e-12 <= u <= other.length + 1e-12:
            return [(one.a[0] + one.way[0] * t, one.a[1] + one.way[1] * t)]
        return []
    if isinstance(one, Line):
        x, y = one.a[0] - other.c[0], one.a[1] - other.c[1]
        b = x * one.way[0] + y * one.way[1]
        q = b * b - (x * x + y * y - other.r * other.r)
        if q < 0.0:
            return []
        out = []
        for t in (-b - math.sqrt(q), -b + math.sqrt(q)):
            if -1e-12 <= t <= one.length + 1e-12:
                p = (one.a[0] + one.way[0] * t, one.a[1] + one.way[1] * t)
                if other.covers(math.atan2(p[1] - other.c[1], p[0] - other.c[0])):
                    out.append(p)
        return out
    x, y = other.c[0] - one.c[0], other.c[1] - one.c[1]
    d = math.hypot(x, y)
    if d < 1e-12 or d > one.r + other.r or d < abs(one.r - other.r):
        return []
    a = (d * d + one.r * one.r - other.r * other.r) / (2.0 * d)
    h = math.sqrt(max(0.0, one.r * one.r - a * a))
    out = []
    for sign in (1.0, -1.0):
        p = (
            one.c[0] + (x * a - sign * y * h) / d,
            one.c[1] + (y * a + sign * x * h) / d,
        )
        if one.covers(math.atan2(p[1] - one.c[1], p[0] - one.c[0])) and other.covers(
            math.atan2(p[1] - other.c[1], p[0] - other.c[0])
        ):
            out.append(p)
    return out


def nearest(one, other):
    """(how far apart two outlines are, [(point on one, point on other)]): 0.0 where they
    cross; two pairs of points for lines side by side."""
    hit = crossings(one, other)
    if hit:
        return 0.0, [(p, p) for p in hit]
    tries = []
    for p in one.ends():
        q = other.nearest(p)
        tries.append((_far(p, q), p, q))
    for q in other.ends():
        p = one.nearest(q)
        tries.append((_far(p, q), p, q))
    for a, b, turned in ((one, other, False), (other, one, True)):
        if isinstance(a, Arc):  # the point of the arc towards the other, and the one behind
            centre = b.c if isinstance(b, Arc) else _foot(b, a.c)
            if centre is None:
                continue
            x, y = centre[0] - a.c[0], centre[1] - a.c[1]
            if abs(x) + abs(y) < 1e-12:
                if isinstance(b, Line):
                    x, y = b.normal()
                else:
                    x, y = math.cos(b.start), math.sin(b.start)
            for angle in (math.atan2(y, x), math.atan2(-y, -x)):
                if a.covers(angle):
                    p = a.at(angle)
                    q = b.nearest(p)
                    tries.append((_far(p, q), q, p) if turned else (_far(p, q), p, q))
    best = min(t[0] for t in tries)
    out = []
    for d, p, q in tries:
        if d <= best + 1e-6 and all(_far(p, a) > 1e-3 for a, _b in out):
            out.append((p, q))
    return best, out[:3]


def _foot(line, p):
    """The foot of p on a line, None beside its ends."""
    t = (p[0] - line.a[0]) * line.way[0] + (p[1] - line.a[1]) * line.way[1]
    if not 0.0 <= t <= line.length:
        return None
    return (line.a[0] + line.way[0] * t, line.a[1] + line.way[1] * t)


def contact(one, other, near, draw=0.25):
    """What two outlines let each other: None when they are further apart than `near`, else
    (room, [(point on one, point on other, (x, y) the way from one to the other)], sure): room < 0
    where one is inside the other (by less than `draw`); `sure` False when they cross deeper."""
    far, spots = nearest(one, other)
    if far > near:
        return None
    if far > 1e-7:
        return far, [(p, q, ((q[0] - p[0]) / far, (q[1] - p[1]) / far)) for p, q in spots], True
    inner = other.shrunk(draw)
    if isinstance(other, Arc) and other.solid:
        draw = other.r - inner.r
    deep, spots = nearest(one, inner)
    if deep <= 1e-7:
        return -draw, [], False
    out = []
    for p, q in spots:
        way = ((q[0] - p[0]) / deep, (q[1] - p[1]) / deep)
        n, m = one.out_at(p), other.out_at(q)
        # a face pushes out of its material, never along itself or back into it: two corners on
        # each other would hold one another sideways (what a corner does push, one of its two
        # faces tells)
        if n[0] * way[0] + n[1] * way[1] < 1e-3 or m[0] * way[0] + m[1] * way[1] > -1e-3:
            continue
        out.append((p, (q[0] - way[0] * draw, q[1] - way[1] * draw), way))
    return (deep - draw, out, True) if out else None
