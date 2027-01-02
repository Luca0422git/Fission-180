# SPDX-License-Identifier: LGPL-2.1-or-later
"""Curves that stand in a drawing file, as the lines, arcs and cubic pieces of shapes.py, and the closed outlines that
they make. Pure logic, no FreeCAD. A row is a list of pieces, each beginning where the last one ends."""

import math

from .shapes import TURN, Arc, Cubic, Line, arc_between
from .sketching import circle_through
from .strokes import turned, way
from .text import Trouble
from ..i18n import tr

JOIN = 1e-3  # mm: ends this close are one point
FIT = 1e-6  # mm: how far a cubic piece may lie beside a curve that is none
SPLIT = 32  # cubic pieces of a whole ellipse (1e-9 of its size off)


# ---- curves


def conic(c, u, v, t0, t1):
    """c + u cos t + v sin t: arcs of a circle where it is one, else cubic pieces."""

    def at(t):
        return c[0] + u[0] * math.cos(t) + v[0] * math.sin(t), c[1] + u[1] * math.cos(t) + v[1] * math.sin(t)

    whole = abs(abs(t1 - t0) - TURN) < 1e-9
    long, wide, cross = math.hypot(*u), math.hypot(*v), u[0] * v[1] - u[1] * v[0]
    if abs(cross) <= 1e-9 * max(long, wide) ** 2:  # (pressed flat)
        return [] if whole or math.dist(at(t0), at(t1)) < 1e-9 else [Line(at(t0), at(t1))]
    if abs(long - wide) <= 1e-9 * long and abs(u[0] * v[0] + u[1] * v[1]) <= 1e-9 * long * long:
        n = 2 if abs(t1 - t0) > 1.5 * math.pi else 1
        spots = _spots(at, t0, t1, n, whole)
        return [Arc(c, a, b, math.copysign((t1 - t0) / n, cross * (t1 - t0))) for a, b in zip(spots, spots[1:])]
    n = max(1, math.ceil(abs(t1 - t0) / (TURN / SPLIT) - 1e-9))
    spots, out = _spots(at, t0, t1, n, whole), []
    step = (t1 - t0) / n
    reach = 4.0 / 3.0 * math.tan(step / 4.0)
    for k, (a, b) in enumerate(zip(spots, spots[1:])):
        (ax, ay), (bx, by) = (
            (v[0] * math.cos(t) - u[0] * math.sin(t), v[1] * math.cos(t) - u[1] * math.sin(t))
            for t in (t0 + step * k, t0 + step * (k + 1))
        )
        out.append(Cubic(a, (a[0] + reach * ax, a[1] + reach * ay), (b[0] - reach * bx, b[1] - reach * by), b))
    return out


def _spots(at, t0, t1, n, whole):
    spots = [at(t0 + (t1 - t0) * k / n) for k in range(n + 1)]
    return spots[:-1] + spots[:1] if whole else spots


def spline(degree, knots, poles, weights=None):
    """A B-spline: the same curve in cubic pieces, or cubic pieces within FIT of one that is no such curve."""
    out, points = [], [tuple(p[:2]) for p in poles]
    if weights:
        points = [(x * w, y * w, w) for (x, y), w in zip(points, weights)]
    for i in range(degree, len(poles)):
        a, b = knots[i], knots[i + 1]
        if b - a <= 1e-12 * max(1.0, abs(knots[-1] - knots[0])):
            continue
        if weights or degree > 3:
            out += _fitted(lambda t, i=i: _at(degree, knots, points, i, t), a, b)
            continue
        made = [_blossom(degree, knots, points, i, [a] * (degree - k) + [b] * k)[0] for k in range(degree + 1)]
        out.append(Line(*made) if degree == 1 else Cubic(*_cubic(made)))
    for before, after in zip(out, out[1:]):
        _begin(after, before.b)
    return [piece for piece in out if not _is_a_point(piece)]


def _blossom(degree, knots, points, i, at):
    """De Boor's scheme with a parameter of its own for each round. (the point, the last two it lies between)"""
    row = [points[i - degree + j] for j in range(degree + 1)]
    last = row[-1], row[-1]
    for r in range(1, degree + 1):
        last = row[-2], row[-1]
        for j in range(degree, r - 1, -1):
            low, high = knots[j + i - degree], knots[j + 1 + i - r]
            k = (at[r - 1] - low) / (high - low)
            row[j] = tuple(p + (q - p) * k for p, q in zip(row[j - 1], row[j]))
    return row[-1], last


def _at(degree, knots, points, i, t):
    """(where the curve is at t, how fast it goes on)"""
    spot, (before, after) = _blossom(degree, knots, points, i, [t] * degree)
    speed = [degree * (q - p) / (knots[i + 1] - knots[i]) for p, q in zip(before, after)]
    if len(spot) == 2:
        return spot, tuple(speed)
    x, y, w = spot
    return (x / w, y / w), ((speed[0] - speed[2] * x / w) / w, (speed[1] - speed[2] * y / w) / w)


def _fitted(at, a, b, deep=0):
    (p, u), (q, v), h = at(a), at(b), (b - a) / 3.0
    made = Cubic(p, (p[0] + u[0] * h, p[1] + u[1] * h), (q[0] - v[0] * h, q[1] - v[1] * h), q)
    if all(math.dist(made.at(k / 8.0), at(a + (b - a) * k / 8.0)[0]) < FIT for k in range(1, 8)):
        return [made]
    if deep > 14:
        raise Trouble(tr("a spline in it is too wild to be drawn"))
    middle = (a + b) / 2.0
    return _fitted(at, a, middle, deep + 1) + _fitted(at, middle, b, deep + 1)


def _cubic(poles):
    """The same curve with four points."""
    while len(poles) < 4:
        n = len(poles)
        between = [tuple((k * p + (n - k) * q) / n for p, q in zip(poles[k - 1], poles[k])) for k in range(1, n)]
        poles = [poles[0]] + between + [poles[-1]]
    return poles


def _begin(piece, point):
    piece.a = point
    if isinstance(piece, Cubic):
        piece.poles[0] = point


def _is_a_point(piece):
    if isinstance(piece, Cubic):
        return all(math.dist(piece.a, p) < 1e-9 for p in piece.poles[1:])
    return isinstance(piece, Line) and math.dist(piece.a, piece.b) < 1e-9


def ending(piece, a, b):
    """The piece with other ends, a hair away from its own."""
    a, b = tuple(a), tuple(b)
    if isinstance(piece, Line):
        return Line(a, b)
    if isinstance(piece, Cubic):
        p, q, r, s = piece.poles
        return Cubic(a, (q[0] + a[0] - p[0], q[1] + a[1] - p[1]), (r[0] + b[0] - s[0], r[1] + b[1] - s[1]), b)
    if max(math.dist(a, piece.a), math.dist(b, piece.b)) < 1e-7 or math.dist(a, b) < 1e-6:
        return Arc(piece.c, a, b, piece.sweep)
    found = circle_through(a, piece.at(0.5), b)
    return Line(a, b) if found is None else arc_between(found[0], a, b, found[1])


# ---- rows


def closed(row, tolerance=JOIN):
    """The row with its last end on its first point: by a line, or by a hair where it nearly is there."""
    a, b = row[0].a, row[-1].b
    if math.dist(a, b) > tolerance or (len(row) == 1 and isinstance(row[0], Line)):
        return row + [Line(b, a)]
    if a == b:
        return row
    return row[:-1] + [ending(row[-1], row[-1].a, a)]


def size(row):
    """The area inside a closed row, below 0 when it runs clockwise."""
    out = 0.0
    for piece in row:
        (ax, ay), (bx, by) = piece.a, piece.b
        if isinstance(piece, Line):
            out += ax * by - bx * ay
        elif isinstance(piece, Arc):
            out += piece.r**2 * piece.sweep + piece.c[0] * (by - ay) - piece.c[1] * (bx - ax)
        else:
            p = piece.poles
            for t, w in ((0.5 - math.sqrt(0.15), 5 / 18), (0.5, 8 / 18), (0.5 + math.sqrt(0.15), 5 / 18)):
                s, (x, y) = 1 - t, piece.at(t)
                dx, dy = (
                    3 * (s * s * (p[1][c] - p[0][c]) + 2 * s * t * (p[2][c] - p[1][c]) + t * t * (p[3][c] - p[2][c]))
                    for c in (0, 1)
                )
                out += w * (x * dy - y * dx)
    return out / 2.0


def bounds(rows):
    """(x0, y0, x1, y1) of the curves themselves."""
    spots = []
    for row in rows:
        for piece in row:
            spots += [piece.a, piece.b]
            if isinstance(piece, Arc):
                spots += [piece.at(t) for t in piece.turns() + _sideways(piece).turns()]
            elif isinstance(piece, Cubic):
                spots += [piece.at(t) for t in piece.turns() + Cubic(*((y, x) for x, y in piece.poles)).turns()]
    xs, ys = [p[0] for p in spots], [p[1] for p in spots]
    return min(xs), min(ys), max(xs), max(ys)


def _sideways(arc):
    return arc.moved(lambda p: (-p[1], p[0]))


def put(row, k, x=0.0, y=0.0):
    """The row k times as large, moved by (x, y)."""

    def at(p):
        return p[0] * k + x, p[1] * k + y

    return [Arc(at(p.c), at(p.a), at(p.b), p.sweep) if isinstance(p, Arc) else p.moved(at) for p in row]


def packed(row):
    """A closed row as plain numbers: its first point, then of each piece what it needs besides."""
    out = [_short(row[0].a)]
    for piece in row:
        if isinstance(piece, Line):
            out.append(_short(piece.b))
        elif isinstance(piece, Arc):
            out.append(_short(piece.c + piece.b) + [piece.sweep])
        else:
            out.append(_short(piece.poles[1] + piece.poles[2] + piece.poles[3]))
    out[-1] = out[-1][:-3] + out[0] + out[-1][-1:] if len(out[-1]) == 5 else out[-1][:-2] + out[0]
    return out


def _short(numbers):
    return [round(v, 9) + 0.0 for v in numbers]


def unpacked(told):
    at, out = tuple(told[0]), []
    for piece in told[1:]:
        if len(piece) == 2:
            out.append(Line(at, piece))
        elif len(piece) == 5:
            out.append(Arc(piece[:2], at, piece[2:4], piece[4]))
        else:
            out.append(Cubic(at, piece[:2], piece[2:4], piece[4:]))
        at = out[-1].b
    return out


# ---- single lines whose ends meet


class _Ends:
    """The points where rows end; ends within a tolerance are the same one."""

    def __init__(self, tolerance):
        self.tolerance, self.cells, self.spots, self.wide = tolerance, {}, [], 0.0

    def number(self, p):
        i, j = (math.floor(v / self.tolerance) for v in p)
        for di in (0, -1, 1):
            for dj in (0, -1, 1):
                for k in self.cells.get((i + di, j + dj), ()):
                    far = math.dist(self.spots[k], p)
                    if far <= self.tolerance:
                        self.wide = max(self.wide, far)
                        return k
        self.cells.setdefault((i, j), []).append(len(self.spots))
        self.spots.append(tuple(p))
        return len(self.spots) - 1


def _twin(row):
    """The same for a row that is drawn a second time, also the other way round."""
    spots = []
    for piece in row:
        ends = sorted(tuple(round(v, 5) + 0.0 for v in p) for p in (piece.a, piece.b))
        spots.append((*ends, tuple(round(v, 5) + 0.0 for v in piece.at(0.5))))
    return tuple(sorted(spots))


def joined(rows, tolerance=JOIN):
    """(the closed rows that these rows make where their ends meet, how many are left open, how many were drawn twice,
    how wide the widest gap was)"""
    seen, once = set(), []
    for row in rows:
        twin = _twin(row)
        if twin not in seen:
            seen.add(twin)
            once.append(row)
    ends = _Ends(tolerance)
    lines = [(ends.number(row[0].a), ends.number(row[-1].b), row) for row in once]
    at = {}
    for i, (a, b, _row) in enumerate(lines):
        at.setdefault(a, []).append(i)
        at.setdefault(b, []).append(i)
    left, loose = set(range(len(lines))), [n for n, here in at.items() if len(here) == 1]
    while loose:  # (a line that ends nowhere, and the one before it)
        for i in at[loose.pop()]:
            if i in left:
                left.discard(i)
                for n in lines[i][:2]:
                    at[n].remove(i)
                    if len(at[n]) == 1:
                        loose.append(n)
    for n, here in at.items():
        if len(here) % 2:
            raise Trouble(
                tr(
                    "{count} of its lines meet at {x}, {y}: which of them go on together is not clear",
                    count=len(here),
                    x="%.6g" % ends.spots[n][0],
                    y="%.6g" % ends.spots[n][1],
                )
            )
    found, open_ = [], len(lines) - len(left)
    for first in range(len(lines)):
        if first not in left:
            continue
        path, node = [], lines[first][0]
        been = {node: 0}
        while True:
            i = next((i for i in at[node] if i in left), None)
            if i is None:
                break  # (all of it is used)
            left.discard(i)
            a, b, row = lines[i]
            path.append(row if a == node else [turned(p) for p in reversed(row)])
            node = b if a == node else a
            if node in been:
                k = been[node]
                found.append(_one_row(path[k:]))
                path = path[:k]
                been = {n: j for n, j in been.items() if j <= k}
            else:
                been[node] = len(path)
    return [row for row in found if abs(size(row)) > 1e-9], open_, len(rows) - len(once), ends.wide


def _one_row(path):
    """Rows end to end as one closed row, without the gaps between them."""
    out = []
    for row in path:
        start = out[-1].b if out else path[-1][-1].b
        out += [ending(row[0], start, row[0].b)] + row[1:]
    out[0] = ending(out[0], out[-1].b, out[0].b)
    return out


# ---- the outline of an area


def around(lines):
    """Closed rows that have the area on their left, of [(the number of its first point, of its last one, its pieces)].
    Where the area only touches itself, its parts stay apart."""
    leaving = {}
    for i, (a, _b, _row) in enumerate(lines):
        leaving.setdefault(a, []).append(i)
    out = []
    for first in range(len(lines)):
        if first not in leaving.get(lines[first][0], ()):
            continue
        path, node, been = [], lines[first][0], {lines[first][0]: 0}
        i = first
        while True:
            leaving[node].remove(i)
            path.append(lines[i][2])
            node = lines[i][1]
            if node in been:
                k = been[node]
                out.append(_smoothed(_one_row(path[k:])))
                path = path[:k]
                been = {n: j for n, j in been.items() if j <= k}
            else:
                been[node] = len(path)
            here = leaving.get(node, [])
            if not path:
                break
            if not here:
                raise Trouble(tr("the outline of its shapes could not be closed"))
            i = here[0] if len(here) == 1 else min(here, key=lambda k: _turn(path[-1][-1], lines[k][2][0]))
    return out


def _turn(before, after):
    """How far to turn, clockwise from where a piece comes from, to where the next one goes."""
    (ux, uy), (vx, vy) = way(before, 1), way(after, 0)
    return (math.atan2(-uy, -ux) - math.atan2(vy, vx)) % TURN or TURN


def _smoothed(row):
    """Lines and arcs that go on as they were are one piece."""
    out = []
    for piece in row:
        if out:
            one = _together(out[-1], piece)
            if one is not None:
                out[-1] = one
                continue
        out.append(piece)
    if len(out) > 2:
        one = _together(out[-1], out[0])
        if one is not None:
            out = [one] + out[1:-1]
    return out


def _together(p, q):
    if type(p) is not type(q) or isinstance(p, Cubic):
        return None
    (ux, uy), (vx, vy) = way(p, 1), way(q, 0)
    if abs(ux * vy - uy * vx) > 1e-7 or ux * vx + uy * vy < 0:
        return None
    if isinstance(p, Line):
        return Line(p.a, q.b)
    if math.dist(p.c, q.c) > 1e-7 or p.sweep * q.sweep < 0 or abs(p.sweep + q.sweep) > 1.5 * math.pi:
        return None
    return Arc(p.c, p.a, q.b, p.sweep + q.sweep)
