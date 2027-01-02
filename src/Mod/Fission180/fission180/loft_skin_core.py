# SPDX-License-Identifier: LGPL-2.1-or-later
"""The rules of Fission 180's own loft skin as plain numbers (no FreeCAD, no Qt; unit tested in
Fission180Tests/unit/test_loft_skin_core.py). loft_skin.py builds the faces with them.

  match_pieces    which stretch of every profile's outline lofts to which stretch of the next:
                  the anchors (rails, start points) meet, and between two anchors corner meets
                  corner (as many corners on each) or the same share of the way round
  Spline          a cubic through values, natural, with given ends or periodic
  Fit             how a section is moved so that it touches the rails: one rail a move, two a
                  move, turn and stretch, three and more the nearest stretch (affine) of the
                  section's plane, and what that leaves over spread smoothly along the outline
"""

import bisect
import math
from .i18n import tr


class SkinError(ValueError):
    """The loft cannot be built as asked; the message says why and what to try."""


SAME = 1e-7  # shares of an outline closer than this are one place


# -- small vectors ------------------------------------------------------------------------
def sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def add(a, b):
    return tuple(x + y for x, y in zip(a, b))


def mul(a, k):
    return tuple(x * k for x in a)


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def norm(a):
    return math.sqrt(dot(a, a))


def unit(a):
    size = norm(a)
    if size < 1e-14:
        raise SkinError("internal: a direction of no length")  # no-tr
    return mul(a, 1.0 / size)


def mean(points):
    n = float(len(points))
    return tuple(sum(p[i] for p in points) / n for i in range(len(points[0])))


def basis(normal):
    """Two unit vectors square to `normal` and to each other."""
    n = unit(normal)
    helper = (1.0, 0.0, 0.0) if abs(n[0]) < 0.8 else (0.0, 1.0, 0.0)
    e1 = unit(cross(n, helper))
    return e1, cross(n, e1)


# -- cubic splines ----------------------------------------------------------------------------
class Spline:
    """A C2 cubic through values[k] (tuples) at the increasing xs[k]. ends: None (natural),
    "periodic" (values[-1] == values[0]) or (slope at the start, slope at the end), where None
    for one of the two is a natural end."""

    def __init__(self, xs, values, ends=None):
        self.xs = [float(x) for x in xs]
        self.values = [tuple(float(c) for c in v) for v in values]
        if len(self.xs) != len(self.values) or len(self.xs) < 2:
            raise SkinError("internal: a spline needs two values or more")  # no-tr
        if any(b <= a for a, b in zip(self.xs, self.xs[1:])):
            raise SkinError("internal: the places of a spline must follow each other")  # no-tr
        self.slopes = self._periodic() if ends == "periodic" else self._open(ends or (None, None))

    def _open(self, ends):
        xs, vs, n = self.xs, self.values, len(self.xs)
        width = len(vs[0])
        h = [b - a for a, b in zip(xs, xs[1:])]
        chord = [mul(sub(b, a), 1.0 / k) for a, b, k in zip(vs, vs[1:], h)]
        low, mid, up, rhs = [0.0] * n, [1.0] * n, [0.0] * n, [(0.0,) * width] * n
        if ends[0] is None:
            mid[0], up[0], rhs[0] = 2.0, 1.0, mul(chord[0], 3.0)
        else:
            rhs[0] = tuple(ends[0])
        if ends[1] is None:
            low[-1], mid[-1], rhs[-1] = 1.0, 2.0, mul(chord[-1], 3.0)
        else:
            rhs[-1] = tuple(ends[1])
        for i in range(1, n - 1):
            low[i], up[i] = h[i], h[i - 1]
            mid[i] = 2.0 * (h[i - 1] + h[i])
            rhs[i] = mul(add(mul(chord[i - 1], h[i]), mul(chord[i], h[i - 1])), 3.0)
        return _tridiagonal(low, mid, up, rhs)

    def _periodic(self):
        xs, vs = self.xs, self.values
        n = len(xs) - 1
        h = [b - a for a, b in zip(xs, xs[1:])]
        chord = [mul(sub(b, a), 1.0 / k) for a, b, k in zip(vs, vs[1:], h)]
        if n == 1:
            return [(0.0,) * len(vs[0])] * 2
        if n == 2:
            # both rows say the same of m0 and m1: 2 (h0 + h1) m0 + (h0 + h1) m1 ...
            total = h[0] + h[1]
            r0 = mul(add(mul(chord[1], h[0]), mul(chord[0], h[1])), 3.0 / total)
            r1 = mul(add(mul(chord[0], h[1]), mul(chord[1], h[0])), 3.0 / total)
            m0 = mul(sub(mul(r0, 2.0), r1), 1.0 / 3.0)
            m1 = mul(sub(mul(r1, 2.0), r0), 1.0 / 3.0)
            return [m0, m1, m0]
        low, mid, up, rhs = [], [], [], []
        for i in range(n):
            before, after = h[i - 1], h[i]
            low.append(after)
            up.append(before)
            mid.append(2.0 * (before + after))
            rhs.append(mul(add(mul(chord[i - 1], after), mul(chord[i], before)), 3.0))
        # Sherman-Morrison: the two corners of the cyclic system
        alpha, beta = up[-1], low[0]
        gamma = -mid[0]
        mid2 = list(mid)
        mid2[0] = mid[0] - gamma
        mid2[-1] = mid[-1] - alpha * beta / gamma
        first = _tridiagonal([0.0] + low[1:], mid2, up[:-1] + [0.0], rhs)
        corner = [(0.0,)] * n
        corner[0], corner[-1] = (gamma,), (alpha,)
        z = _tridiagonal([0.0] + low[1:], mid2, up[:-1] + [0.0], corner)
        top = add(first[0], mul(first[-1], beta / gamma))
        fact = mul(top, 1.0 / (1.0 + z[0][0] + beta * z[-1][0] / gamma))
        slopes = [sub(first[i], mul(fact, z[i][0])) for i in range(n)]
        return slopes + [slopes[0]]

    def at(self, x, order=0):
        """The value (order 1: the slope) at x; carried on past the ends by the end pieces."""
        i = min(max(bisect.bisect_right(self.xs, x) - 1, 0), len(self.xs) - 2)
        a, b = self.xs[i], self.xs[i + 1]
        h = b - a
        t = (x - a) / h
        p, q, m, n = self.values[i], self.values[i + 1], self.slopes[i], self.slopes[i + 1]
        if order == 0:
            c = (
                2 * t**3 - 3 * t**2 + 1,
                (t**3 - 2 * t**2 + t) * h,
                -2 * t**3 + 3 * t**2,
                (t**3 - t**2) * h,
            )
        else:
            c = (
                (6 * t**2 - 6 * t) / h,
                3 * t**2 - 4 * t + 1,
                (-6 * t**2 + 6 * t) / h,
                3 * t**2 - 2 * t,
            )
        return tuple(
            c[0] * w + c[1] * x_ + c[2] * y + c[3] * z for w, x_, y, z in zip(p, m, q, n)
        )


def _tridiagonal(low, mid, up, rhs):
    n = len(mid)
    c, d = [0.0] * n, [None] * n
    c[0] = up[0] / mid[0]
    d[0] = mul(rhs[0], 1.0 / mid[0])
    for i in range(1, n):
        k = mid[i] - low[i] * c[i - 1]
        c[i] = up[i] / k
        d[i] = mul(sub(rhs[i], mul(d[i - 1], low[i])), 1.0 / k)
    out = [None] * n
    out[-1] = d[-1]
    for i in range(n - 2, -1, -1):
        out[i] = sub(d[i], mul(out[i + 1], c[i]))
    return out


def end_slope(xs, values):
    """The slope at xs[0] of the polynomial through the first five (or fewer) values: how a
    column of a loft through stations leaves its first profile (a natural end would flatten
    it there, and the side would leave the rail beside the profile)."""
    count = min(5, len(xs))
    x0 = xs[0]
    total = (0.0,) * len(values[0])
    for i in range(count):
        if i == 0:
            w = sum(1.0 / (x0 - xs[j]) for j in range(1, count))
        else:
            w = 1.0 / (xs[i] - x0)
            for j in range(1, count):
                if j != i:
                    w *= (x0 - xs[j]) / (xs[i] - xs[j])
        total = add(total, mul(values[i], w))
    return total


# -- matching the outlines --------------------------------------------------------------------
class Outline:
    """One profile's outline as shares 0..1 of its length. `breaks`: where one of its curves
    ends and the next begins (a corner, or a smooth joint kept as an edge); an open outline's
    two ends are breaks as well. `anchors`: a share per rail and start point, in the same order
    on every profile."""

    def __init__(self, breaks, anchors, closed):
        self.closed = bool(closed)
        found = [float(b) % 1.0 if closed else float(b) for b in breaks]
        if not closed:
            found += [0.0, 1.0]
        self.breaks = _distinct(found, closed)
        self.anchors = []
        for a in anchors:
            a = float(a) % 1.0 if closed else min(1.0, max(0.0, float(a)))
            near = [b for b in self.breaks if _apart(a, b, closed) < SAME]
            self.anchors.append(near[0] if near else a)


def _apart(a, b, closed):
    d = abs(a - b)
    return min(d, 1.0 - d) if closed else d


def _distinct(shares, closed):
    found = []
    for s in sorted(shares):
        if closed and 1.0 - s < SAME:
            s = 0.0
        if not any(_apart(s, x, closed) < SAME for x in found):
            found.append(s)
    return sorted(found)


class Piece:
    """One side face of the loft: `nodes` [(x, [share on every profile])], x from 0 to 1 along
    it. Shares grow along the piece (past 1 where a closed outline runs over its start).
    `rails` {anchor index: x}; `ring`: the piece is the whole of a smooth closed outline."""

    def __init__(self, nodes, rails, ring=False):
        self.nodes = nodes
        self.rails = rails
        self.ring = ring


def match_pieces(outlines, names=None):
    """The pieces the outlines (Outline, all running the same way round) share."""
    closed = outlines[0].closed
    count = len(outlines[0].anchors)
    order = _anchor_order(outlines, names)
    if closed:
        if not order:
            raise SkinError("internal: closed outlines need a start point")  # no-tr
        first = order[0]
        starts = [o.anchors[first] for o in outlines]
        # every share measured from the first anchor on: 0 .. 1, back at the anchor again
        turned = [
            Outline([b - s for b in o.breaks], [a - s for a in o.anchors], True)
            for o, s in zip(outlines, starts)
        ]
        marks = [[0.0] * len(outlines)]
        marks += [[t.anchors[k] for t in turned] for k in order[1:]]
        marks.append([1.0] * len(outlines))
        inner = [[b for b in t.breaks if b > SAME] for t in turned]
        ringed = [any(b < SAME for b in t.breaks) for t in turned]
        owners = {k: i for i, k in enumerate(order)}
    else:
        starts = [0.0] * len(outlines)
        marks = [[0.0] * len(outlines)]
        owners = {}
        for k in order:
            here = [o.anchors[k] for o in outlines]
            if all(h < SAME for h in here):
                owners[k] = 0
            elif all(h > 1.0 - SAME for h in here):
                owners[k] = -1  # (the last mark: put right below)
            else:
                marks.append(here)
                owners[k] = len(marks) - 1
        marks.append([1.0] * len(outlines))
        for k, i in owners.items():
            if i == -1:
                owners[k] = len(marks) - 1
        inner = [[b for b in o.breaks if SAME < b < 1.0 - SAME] for o in outlines]
        ringed = [True] * len(outlines)
    for a, b in zip(marks, marks[1:]):
        if any(y - x < SAME for x, y in zip(a, b)):
            raise SkinError(
                tr("Two rails (or a rail and a start point) come to the same place on a profile. "
                "Take one away, or drag the start point to the other side.")
            )
    # places: [(share per profile, is it an edge of the side faces)]
    places = []
    for m, (a, b) in enumerate(zip(marks, marks[1:])):
        sharp = any(ringed) if m == 0 else _is_break(a, inner)
        places.append((a, sharp))
        between = [
            [x for x in own if lo + SAME < x < hi - SAME] for own, lo, hi in zip(inner, a, b)
        ]
        for shares in _paired(between, a, b):
            places.append((shares, True))
    places.append((marks[-1], any(ringed) if closed else True))
    at_mark = {id(m): i for i, m in enumerate(marks)}
    pieces, run = [], []
    for k, (shares, sharp) in enumerate(places):
        run.append((shares, at_mark.get(id(shares))))
        if k > 0 and (sharp or k == len(places) - 1):
            pieces.append(_piece(run, owners, starts, closed, ring=closed and not any(
                s for _p, s in places)))
            run = [run[-1]]
    if closed and count and 0 in owners.values():
        _wrap(pieces, owners, len(marks) - 1)
    return pieces


def _wrap(pieces, owners, last):
    """The first anchor of a closed outline is also where its last piece ends."""
    for k, mark in owners.items():
        if mark == 0:
            pieces[-1].rails.setdefault(k, 1.0)


def _is_break(shares, inner):
    return any(any(abs(s - b) < SAME for b in own) for s, own in zip(shares, inner))


def _paired(between, a, b):
    """The breaks between two anchors, paired over the profiles: one by one when every
    profile has as many, else each at the same share of the way on all of them."""
    counts = {len(x) for x in between}
    if len(counts) == 1:
        return [list(row) for row in zip(*between)]
    ways = []
    for own, lo, hi in zip(between, a, b):
        for x in own:
            w = (x - lo) / (hi - lo)
            if not any(abs(w - y) < 1e-6 for y in ways):
                ways.append(w)
    return [[lo + (hi - lo) * w for lo, hi in zip(a, b)] for w in sorted(ways)]


def _piece(run, owners, starts, closed, ring):
    lo, hi = run[0][0], run[-1][0]
    nodes, rails = [], {}
    for shares, mark in run:
        x = sum((s - p) / (q - p) for s, p, q in zip(shares, lo, hi)) / len(shares)
        nodes.append((x, [s + t for s, t in zip(shares, starts)]))
        for k, m in owners.items():
            if m == mark and mark is not None:
                rails[k] = x
    nodes[0] = (0.0, nodes[0][1])
    nodes[-1] = (1.0, nodes[-1][1])
    return Piece(nodes, rails, ring)


def _anchor_order(outlines, names=None):
    """The anchors in the order they come along the outline, the same on every profile."""
    count = len(outlines[0].anchors)
    if not count:
        return []
    closed = outlines[0].closed
    orders = []
    for o in outlines:
        base = o.anchors[0] if closed else 0.0
        way = [((a - base) % 1.0 if closed else a) for a in o.anchors]
        way = [0.0 if closed and 1.0 - w < SAME else w for w in way]
        orders.append(sorted(range(count), key=lambda k: (way[k], k)))
    if any(order != orders[0] for order in orders[1:]):
        kinds = set(names or ["rails"])
        if kinds == {"rails"}:
            raise SkinError(
                tr("The rails cross each other between the profiles: they come in another order round one "
                "profile than round another.")
            )
        if kinds == {"starts"}:
            raise SkinError(
                tr("The start points cross each other between the profiles: they come in another order round one "
                "profile than round another.")
            )
        raise SkinError(
            tr("The rails and The start points cross each other between the profiles: they come in another order "
            "round one profile than round another.")
        )
    return orders[0]


def share_map(nodes, index):
    """x (0..1 along a piece) -> the share on profile `index`, as a Spline through the piece's
    nodes that never turns back."""
    xs = [x for x, _s in nodes]
    ys = [(s[index],) for _x, s in nodes]
    smooth = Spline(xs, ys)
    steps = 16 * (len(xs) - 1)
    if len(xs) > 2 and any(smooth.at(k / float(steps), 1)[0] <= 0.0 for k in range(steps + 1)):
        smooth.slopes = _monotone(xs, ys)  # (Fritsch-Carlson)
    return smooth


def _monotone(xs, ys):
    h = [b - a for a, b in zip(xs, xs[1:])]
    d = [(b[0] - a[0]) / k for a, b, k in zip(ys, ys[1:], h)]
    slopes = [d[0]]
    for i in range(1, len(d)):
        w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]
        slopes.append((w1 + w2) / (w1 / d[i - 1] + w2 / d[i]))
    slopes.append(d[-1])
    return [(s,) for s in slopes]


# -- moving a section onto the rails -----------------------------------------------------------
LINE = 0.03  # contacts this flat (their short reach over the long one) are on one line


class Fit:
    """The change of a section (lying about square to `normal`) that takes the points `here`
    to `there`: apply(p) for a point or control point. For three points and more the affine
    part is the best fit and `left` what it leaves over at each (0 for three points). even:
    two points size the section the same all ways (towards the point of a loft), not only
    along the line between them."""

    def __init__(self, here, there, normal, along_line=False, even=False):
        from . import surface_core

        self.normal = unit(normal)
        self.middle = mean(here)
        self.move = mean(there)
        if len(here) == 1:
            self.rows = None
            self.shift = sub(there[0], here[0])
        elif len(here) == 2 or along_line:
            i, j = _farthest(here)
            try:
                sized = surface_core.similarity if even else surface_core.stretch_similarity
                self.rows = sized(here[i], here[j], there[i], there[j])
            except surface_core.SurfaceError as exc:
                raise SkinError(str(exc))
        else:
            self._plane(here, there)
        self.left = [sub(t, self.apply(h)) for h, t in zip(here, there)]

    def _plane(self, here, there):
        e1, e2 = basis(self.normal)
        a11 = a12 = a22 = 0.0
        r1, r2 = (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)
        for h, t in zip(here, there):
            d = sub(h, self.middle)
            x, y = dot(d, e1), dot(d, e2)
            z = sub(t, self.move)
            a11, a12, a22 = a11 + x * x, a12 + x * y, a22 + y * y
            r1, r2 = add(r1, mul(z, x)), add(r2, mul(z, y))
        det = a11 * a22 - a12 * a12
        if det <= 1e-12 * (a11 + a22) ** 2:
            raise SkinError(tr("The rails meet here, so the profile would shrink to nothing."))
        f1 = mul(sub(mul(r1, a22), mul(r2, a12)), 1.0 / det)
        f2 = mul(sub(mul(r2, a11), mul(r1, a12)), 1.0 / det)
        rows = []
        for i in range(3):
            line = [f1[i] * e1[j] + f2[i] * e2[j] + self.normal[i] * self.normal[j] for j in range(3)]
            rows.append(line + [self.move[i] - dot(line, self.middle)])
        self.rows = rows

    def apply(self, p):
        if self.rows is None:
            return add(p, self.shift)
        return tuple(dot(row[:3], p) + row[3] for row in self.rows)


def _farthest(points):
    pairs = [(i, j) for i in range(len(points)) for j in range(i + 1, len(points))]
    return max(pairs, key=lambda ij: norm(sub(points[ij[0]], points[ij[1]])))


def on_one_line(points, normal):
    """True when the points (three or more) lie about on one line, seen along `normal`."""
    if len(points) < 3:
        return False
    e1, e2 = basis(normal)
    m = mean(points)
    xs = [(dot(sub(p, m), e1), dot(sub(p, m), e2)) for p in points]
    a = sum(x * x for x, _y in xs)
    b = sum(x * y for x, y in xs)
    c = sum(y * y for _x, y in xs)
    root = math.sqrt((a - c) ** 2 + 4 * b * b)
    long_, short = (a + c + root) / 2.0, max(0.0, (a + c - root) / 2.0)
    return short <= LINE * LINE * long_


class Leftover:
    """What Fit leaves over at the rails, spread along the outline: places 0..1 of the rails
    along it (`corner`: the rail runs through a corner of it). Between two rails on corners a
    straight side stays straight; round a smooth stretch it is a smooth curve."""

    def __init__(self, places, corners, lefts, closed):
        order = sorted(range(len(places)), key=lambda k: places[k])
        self.closed = closed
        xs = [places[k] for k in order]
        ds = [tuple(lefts[k]) for k in order]
        sharp = [corners[k] for k in order]
        self.none = max(norm(d) for d in ds) < 1e-9
        self.runs = []
        if self.none:
            return
        if closed:
            cut = next((i for i, s in enumerate(sharp) if s), None)
            i = cut or 0
            xs = xs[i:] + [x + 1.0 for x in xs[: i + 1]]
            ds = ds[i:] + ds[: i + 1]
            sharp = sharp[i:] + sharp[: i + 1]
            if cut is None:
                self.runs.append(Spline(xs, ds, "periodic"))
                return
            start = 0
            for k in range(1, len(xs)):
                if sharp[k]:
                    self.runs.append(Spline(xs[start : k + 1], ds[start : k + 1]))
                    start = k
            return
        still = (0.0, 0.0, 0.0)
        start = 0
        for k in range(1, len(xs)):
            if sharp[k] or k == len(xs) - 1:
                a = still if start == 0 and xs[0] > SAME else None
                b = still if k == len(xs) - 1 and xs[k] < 1.0 - SAME else None
                self.runs.append(Spline(xs[start : k + 1], ds[start : k + 1], (a, b)))
                start = k

    def at(self, x, order=0, before=False):
        """The change at x (before: just before x, where two runs meet)."""
        zero = (0.0, 0.0, 0.0)
        if self.none or not self.runs:
            return zero
        lo, hi = self.runs[0].xs[0], self.runs[-1].xs[-1]
        if self.closed:
            x = lo + (x - lo) % 1.0
            if before and x - lo < SAME:
                x = hi
        elif x < lo or x > hi:
            end = self.runs[0].values[0] if x < lo else self.runs[-1].values[-1]
            return end if order == 0 else zero
        for run in self.runs:
            if x < run.xs[-1] - SAME or (before and x <= run.xs[-1] + SAME):
                return run.at(x, order)
        return self.runs[-1].at(x, order)


# -- a Spline as a B-spline ------------------------------------------------------------------------
def poles_of(spline):
    """The control points of the clamped cubic B-spline that is `spline` (its knots: xs, the
    two ends four times): one more at each end than there are values."""
    xs, vs, ms = spline.xs, spline.values, spline.slopes
    h = [b - a for a, b in zip(xs, xs[1:])]
    out = [vs[0], add(vs[0], mul(ms[0], h[0] / 3.0))]
    for k in range(1, len(xs) - 1):
        a, b = h[k - 1], h[k]
        # half the second derivative at xs[k], from the piece after it
        chord = mul(sub(vs[k + 1], vs[k]), 1.0 / b)
        half = mul(sub(mul(chord, 3.0), add(mul(ms[k], 2.0), ms[k + 1])), 1.0 / b)
        pole = add(vs[k], mul(ms[k], (b - a) / 3.0))
        out.append(sub(pole, mul(half, a * b / 3.0)))
    out.append(sub(vs[-1], mul(ms[-1], h[-1] / 3.0)))
    out.append(vs[-1])
    return out


def turned(vector, before, after):
    """`vector` turned with the smallest turn that takes the direction `before` to `after`."""
    a, b = unit(before), unit(after)
    axis = cross(a, b)
    s, c = norm(axis), dot(a, b)
    if s < 1e-12:
        return tuple(vector)
    k = mul(axis, 1.0 / s)
    return add(
        add(mul(vector, c), mul(cross(k, vector), s)), mul(k, dot(k, vector) * (1.0 - c))
    )


def spun(vector, axis, angle):
    """`vector` turned by `angle` about the unit vector `axis`."""
    c, s = math.cos(angle), math.sin(angle)
    return add(
        add(mul(vector, c), mul(cross(axis, vector), s)), mul(axis, dot(axis, vector) * (1.0 - c))
    )


class Turn:
    """How a section travels from one profile to the next: its plane turns about the line the
    two profiles' planes share (a bend), or moves straight (parallel planes). n0, n1: the
    profiles' unit normals, the way the loft goes; c0, c1: their middles."""

    def __init__(self, n0, n1, c0, c1):
        self.n0, self.c0, self.c1 = n0, c0, c1
        self.axis, self.angle, self.spot = None, 0.0, None
        axis = cross(n0, n1)
        size = norm(axis)
        angle = math.atan2(size, dot(n0, n1))
        if angle < 1e-6:
            return
        if size > 1e-6:
            d0, d1 = dot(n0, c0), dot(n1, c1)
            spot = mul(add(mul(cross(n1, axis), d0), mul(cross(axis, n0), d1)), 1.0 / size**2)
            axis = mul(axis, 1.0 / size)
        else:  # there and back (a U): it turns by way of the direction to the other profile
            axis = cross(n0, sub(c1, c0))
            if norm(axis) < 1e-9 * max(1.0, norm(sub(c1, c0))):
                raise SkinError(
                    tr("Two profiles that follow each other face opposite ways on one line. Put "
                    "one more profile between them.")
                )
            axis = unit(axis)
            spot = mul(add(c0, c1), 0.5)
        self.axis, self.angle = axis, angle
        ahead = [dot(cross(axis, sub(c, spot)), n) for c, n in ((c0, n0), (c1, n1))]
        if min(ahead) > 0.0:
            self.spot = spot

    def vector(self, v, t):
        return tuple(v) if self.axis is None else spun(v, self.axis, self.angle * t)

    def normal(self, t):
        return self.vector(self.n0, t)

    def middle(self, t):
        if self.spot is None:
            return add(mul(self.c0, 1.0 - t), mul(self.c1, t))
        out = sub(self.c0, self.spot)
        back = spun(sub(self.c1, self.spot), self.axis, -self.angle)
        return add(self.spot, self.vector(add(mul(out, 1.0 - t), mul(back, t)), t))
