# SPDX-License-Identifier: LGPL-2.1-or-later
"""Splines, ellipses and conics in the sketch Offset (no FreeCAD, no Qt: unit tested).

sketch_offset_core knows lines, arcs and circles by their numbers. Any other curve is a tuple
("free", Free): a curve given by functions of its parameter. Moved sideways it stays exact (the
point of the curve plus the distance along its normal); it is made into a spline only when it
goes into the sketch (sketch_offset_build.fitted).

- Past its ends a Free runs straight on (an arc of an ellipse: on along its ellipse), so the
  offsets of neighbours can be extended to where they meet, as Fusion does at a corner.
- On the inside of a bend the offset of a curve turns back on itself where the distance is
  more than the bend's radius: too_tight() finds that (the tool then stops at the largest that
  fits), crossing() a loop that closes further away.
"""

import math

FREE = "free"
SMOOTH = 1.0 - 1e-6  # (the cosine of the largest turn that still counts as no corner)


class Free:
    """A smooth curve: d1(u) -> (point, first derivative), d2(u) -> second derivative, u from lo
    to hi. marks: parameters where it changes its formula (a spline's knots). closed: a loop
    without a corner. around: it goes on past its ends by itself, up to one round of `around` (an
    arc of an ellipse). offset: moved so far to the right of its own direction. a, b: the part
    of it that is kept (may run past lo and hi). pins: the points it must end on, or None."""

    def __init__(self, d1, d2, lo, hi, marks=(), closed=False, around=None, kinked=False):
        self.d1, self.d2 = d1, d2
        self.lo, self.hi = lo, hi
        self.marks = sorted(m for m in marks if lo < m < hi)
        self.closed = closed
        self.around = around
        self.kinked = kinked
        self.offset = 0.0
        self.a, self.b = lo, hi
        self.pins = (None, None)
        self.table = self._sampled()

    def copy(self, **changes):
        other = Free.__new__(Free)
        other.__dict__.update(self.__dict__)
        other.__dict__.update(changes)
        return other

    def _sampled(self):
        """[(u, point, unit direction, curvature)] along the curve, close enough together to draw
        it, with its tightest bends in it."""
        edges = [self.lo] + self.marks + [self.hi]
        count = max(8, int(math.ceil(96.0 / (len(edges) - 1))))
        us = []
        for a, b in zip(edges, edges[1:]):
            us += [a + (b - a) * k / count for k in range(count)]
        us.append(self.hi)
        bends = [abs(self._raw(u)[2]) for u in us]
        extra = []
        for i in range(1, len(us) - 1):
            if bends[i] > bends[i - 1] and bends[i] >= bends[i + 1]:
                extra.append(self._tightest(us[i - 1], us[i + 1]))
        return [(u,) + self._raw(u) for u in sorted(set(us) | set(extra))]

    def _tightest(self, a, b):
        for _ in range(40):
            m, n = a + (b - a) * 0.382, a + (b - a) * 0.618
            if abs(self._raw(m)[2]) < abs(self._raw(n)[2]):
                a = m
            else:
                b = n
        return 0.5 * (a + b)

    # -- the curve it was made from ----------------------------------------------------------
    def _raw(self, u):
        """(point, unit direction, curvature: + when it turns left) at u."""
        p, d = self._first(u)
        speed = math.hypot(*d) or 1e-15
        t = (d[0] / speed, d[1] / speed)
        if self.around is None and not self.lo <= u <= self.hi:
            return p, t, 0.0
        dd = self.d2(u)
        return p, t, (d[0] * dd[1] - d[1] * dd[0]) / speed**3

    def _first(self, u):
        if self.around is None and not self.lo <= u <= self.hi:
            end = self.lo if u < self.lo else self.hi
            p, d = self.d1(end)
            return (p[0] + d[0] * (u - end), p[1] + d[1] * (u - end)), d
        return self.d1(u)

    # -- as it lies now ------------------------------------------------------------------------
    def _aside(self, p, t):
        return (p[0] + t[1] * self.offset, p[1] - t[0] * self.offset)

    def at(self, u):
        p, t, _k = self._raw(u)
        return self._aside(p, t)

    def direction(self, u):
        return self._raw(u)[1]

    def moved(self, d):
        return self.copy(offset=self.offset + d)

    def samples(self, wide=0.0, end=0):
        """[(u, point)] of the kept part; wide: carried on that far (mm) past its start (end -1)
        or its end (1)."""
        a, b = self.a, self.b
        ends = []
        if wide > 0 and end and not self.closed:
            last = self.lo if end < 0 else self.hi
            if self.around is not None:
                spare = 0.999 * (self.around - (self.hi - self.lo))
                ends = [last + end * spare * k / 96.0 for k in range(1, 97)]
            else:
                speed = math.hypot(*self.d1(last)[1]) or 1e-15
                ends = [last + end * wide / speed * 0.7**k for k in range(32)]
            a, b = min(ends + [a]), max(ends + [b])
        found = [(u, self._aside(p, t)) for u, p, t, _k in self.table if a < u < b]
        found += [(u, self.at(u)) for u in ends + [a, b]]
        return sorted(set(found))

    def nearest(self, point, wide=0.0, end=0):
        """(u, the point there, its distance) of the place nearest to `point`."""
        run = self.samples(wide, end)
        i = min(range(len(run)), key=lambda k: _far(run[k][1], point))
        a, b = run[max(i - 1, 0)][0], run[min(i + 1, len(run) - 1)][0]
        for _ in range(60):
            m, n = a + (b - a) * 0.382, a + (b - a) * 0.618
            if _far(self.at(m), point) < _far(self.at(n), point):
                b = n
            else:
                a = m
        u = 0.5 * (a + b)
        for _ in range(3):  # (a search by distance alone stops half way to the last digits)
            p, t = self.at(u), self.direction(u)
            h = 1e-6 * (self.hi - self.lo)
            q = self.at(u + h)
            speed = ((q[0] - p[0]) * t[0] + (q[1] - p[1]) * t[1]) / h
            step = ((point[0] - p[0]) * t[0] + (point[1] - p[1]) * t[1]) / speed if speed else 0.0
            if _far(self.at(u + step), point) > _far(p, point):
                break
            u += step
        ends = [e for e in (run[0], run[-1]) if _far(e[1], point) <= _far(self.at(u), point)]
        u = ends[0][0] if ends else u
        return u, self.at(u), math.sqrt(_far(self.at(u), point))

    def too_tight(self):
        """True when the kept part turns back on itself: the offset is more than the radius of a
        bend on its inside."""
        inside = [k for u, _p, _t, k in self.table if self.a <= u <= self.b]
        inside += [self._raw(self.a)[2], self._raw(self.b)[2]]
        return any(1.0 + self.offset * k <= 1e-6 for k in inside)


def _far(a, b):
    return (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2


# -- where curves cross ----------------------------------------------------------------------
def meet(one, end, other, end2, near_to, wide, side_of=None):
    """Where the Free `one` crosses `other` (each carried on by `wide` past the end that meets
    the other: end, end2 as in samples), the crossing nearest to `near_to`; None when they do not
    cross. other: a Free, or None with side_of(point): a number that changes its sign across a
    line or a circle."""
    run = one.samples(wide, end)
    found = []
    if side_of is not None:
        values = [side_of(p) for _u, p in run]
        for (u, p), (v, q), a, b in zip(run, run[1:], values, values[1:]):
            if a == 0.0:
                found.append(p)
            elif a * b < 0.0:
                found.append(_root(one, side_of, u, v, a))
        if values and values[-1] == 0.0:
            found.append(run[-1][1])
    else:
        run2 = other.samples(wide, end2)
        for i, j in _pairs([p for _u, p in run], [p for _u, p in run2]):
            point = _both(one, other, run[i][0], run[i + 1][0], run2[j][0], run2[j + 1][0])
            if point is not None:
                found.append(point)
    return min(found, key=lambda p: _far(p, near_to)) if found else None


def _root(one, side_of, u, v, at_u):
    for _ in range(80):
        m = 0.5 * (u + v)
        if m in (u, v):
            break
        value = side_of(one.at(m))
        if value == 0.0:
            return one.at(m)
        if value * at_u > 0:
            u = m
        else:
            v = m
    return one.at(0.5 * (u + v))


def _both(one, other, u0, u1, v0, v1):
    """The common point of two curves near the crossing of their chords (secant steps)."""
    u, v = 0.5 * (u0 + u1), 0.5 * (v0 + v1)
    hu, hv = 1e-6 * (one.hi - one.lo), 1e-6 * (other.hi - other.lo)
    for _ in range(30):
        p, q = one.at(u), other.at(v)
        gap = (q[0] - p[0], q[1] - p[1])
        if math.hypot(*gap) < 1e-11:
            return p
        pu, qv = one.at(u + hu), other.at(v + hv)
        a = ((pu[0] - p[0]) / hu, (pu[1] - p[1]) / hu)
        b = ((qv[0] - q[0]) / hv, (qv[1] - q[1]) / hv)
        den = a[0] * -b[1] + b[0] * a[1]
        if abs(den) < 1e-30:
            return None
        u += (gap[0] * -b[1] + b[0] * gap[1]) / den
        v += (a[0] * gap[1] - a[1] * gap[0]) / den
    return one.at(u) if math.hypot(*gap) < 1e-7 else None


def _pairs(one, other=None):
    """The pairs of pieces of two polylines that cross (of one polyline with itself: the pieces
    that are not neighbours), looked for from left to right."""
    alone = other is None
    lines = [(0, i, a, b) for i, (a, b) in enumerate(zip(one, one[1:]))]
    if not alone:
        lines += [(1, i, a, b) for i, (a, b) in enumerate(zip(other, other[1:]))]
    lines.sort(key=lambda s: min(s[2][0], s[3][0]))
    open_, found = [], []
    last = len(one) - 2
    round_ = alone and len(one) > 2 and _far(one[0], one[-1]) < 1e-12
    for line in lines:
        which, i, a, b = line
        left, low, high = min(a[0], b[0]), min(a[1], b[1]), max(a[1], b[1])
        open_ = [s for s in open_ if max(s[2][0], s[3][0]) >= left]
        for which2, j, c, d in open_:
            if alone:
                if abs(i - j) <= 1 or (round_ and abs(i - j) == last):
                    continue
            elif which == which2:
                continue
            if max(c[1], d[1]) < low or min(c[1], d[1]) > high:
                continue
            if _cross(a, b, c) * _cross(a, b, d) <= 0 and _cross(c, d, a) * _cross(c, d, b) <= 0:
                found.append((i, j) if which == 0 else (j, i))
        open_.append(line)
    return found


def _cross(a, b, p):
    return (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])


def crossing(points):
    """True when a polyline runs through itself."""
    return bool(_pairs([p for i, p in enumerate(points) if i == 0 or p != points[i - 1]]))
