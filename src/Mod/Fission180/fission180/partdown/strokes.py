# SPDX-License-Identifier: LGPL-2.1-or-later
"""The outline of a stroke() of a Partdown sketch, a line with a width: its two sides, its two flat ends, and corners
that go on to a point. Pure logic, no FreeCAD."""

import math

from .shapes import Arc, Cubic, Line, arc_between, cubics
from .text import Trouble
from .values import number

FIT = 2e-6  # mm: how far the side of a curved stroke may lie beside the exact one
SMOOTH = 1e-6  # radians: two pieces that run on without a corner
TOLD = (
    "What the ends and corners of a stroke() look like is not written down; they are made flat at the ends and sharp at"
    " the corners."
)


def _flat(point):
    return number(point[0]), number(point[1])


def middle(shape):
    """The curves of the line itself, piece by piece: [[Line | Arc | Cubic, ...]]."""
    out = []
    for piece in shape["pieces"]:
        if piece["kind"] == "spline":
            out.append(cubics([_flat(p) for p in piece["points"]]))
        elif piece["kind"] == "line":
            out.append([Line(_flat(piece["from"]), _flat(piece["to"]))])
        else:
            ends = _flat(piece["from"]), _flat(piece["to"])
            out.append([arc_between(_flat(piece["center"]), *ends, piece["ccw"])])
    return out


def way(curve, end):
    """The direction (a unit vector) of a curve at its start (0) or end (1)."""
    if isinstance(curve, Line):
        dx, dy = curve.b[0] - curve.a[0], curve.b[1] - curve.a[1]
    elif isinstance(curve, Arc):
        p, s = (curve.b if end else curve.a), math.copysign(1.0, curve.sweep)
        dx, dy = -(p[1] - curve.c[1]) * s, (p[0] - curve.c[0]) * s
    else:
        dx, dy = _slope(curve, end)
    size = math.hypot(dx, dy)
    if size < 1e-12:
        raise Trouble("Two points of this stroke are in the same place.")
    return dx / size, dy / size


def _slope(cubic, t):
    s, p = 1 - t, cubic.poles
    w = (3 * s * s, 6 * s * t, 3 * t * t)
    return tuple(sum(k * (p[i + 1][c] - p[i][c]) for i, k in enumerate(w)) for c in (0, 1))


def _bend(cubic, t):
    """How much it turns per mm there (above 0: to the left)."""
    s, p = 1 - t, cubic.poles
    a, b = ([p[i][c] - 2 * p[i + 1][c] + p[i + 2][c] for c in (0, 1)] for i in (0, 1))
    (dx, dy), (ddx, ddy) = _slope(cubic, t), (6 * (s * a[c] + t * b[c]) for c in (0, 1))
    size = math.hypot(dx, dy)
    return (dx * ddy - dy * ddx) / size**3 if size > 1e-12 else 0.0


def sides(shape):
    """(the right side, the left side), each [[the curves beside piece i, in the direction of the line]]."""
    rows, half = middle(shape), number(shape["width"]) / 2.0
    first, last = rows[0][0].a, rows[-1][-1].b
    if math.dist(first, last) < 1e-7:
        raise Trouble(
            "How a stroke() closes on itself is not written down: draw a closed line of some width as a shape minus the"
            " same shape made smaller with offset()."
        )
    joints = [_square(first, way(rows[0][0], 0), half)]
    for i, (row, after) in enumerate(zip(rows, rows[1:])):
        joints.append(_corner(row[-1], after[0], half, i + 2))
    joints.append(_square(last, way(rows[-1][-1], 1), half))
    return tuple(
        [_beside(row, by, joints[i][s], joints[i + 1][s]) for i, row in enumerate(rows)] for s, by in enumerate((-half, half))
    )


def _square(point, along, half):
    """(the place to the right of a point, the place to its left)"""
    nx, ny = -along[1] * half, along[0] * half
    return (point[0] - nx, point[1] - ny), (point[0] + nx, point[1] + ny)


def _corner(before, after, half, number_):
    u, v, p = way(before, 1), way(after, 0), before.b
    turn = math.atan2(u[0] * v[1] - u[1] * v[0], u[0] * v[0] + u[1] * v[1])
    if abs(turn) < SMOOTH:
        return _square(p, u, half)
    if not (isinstance(before, Line) and isinstance(after, Line)):
        raise Trouble(
            "What a stroke() looks like at a corner beside an arc or a spline is not written down (its piece %d): let"
            " the pieces run on smoothly, or draw two strokes that overlap." % number_
        )
    if abs(turn) > math.radians(179.9):
        raise Trouble("This stroke turns back on itself at its piece %d." % number_)
    far = half / (1.0 + math.cos(turn))
    nx, ny = (-u[1] - v[1]) * far, (u[0] + v[0]) * far
    return (p[0] - nx, p[1] - ny), (p[0] + nx, p[1] + ny)


def _beside(row, by, a, b):
    """The side of one piece, `by` to its left, from a to b."""
    curve = row[0]
    if isinstance(curve, Line):
        ux, uy = way(curve, 0)
        if ux * (b[0] - a[0]) + uy * (b[1] - a[1]) < 1e-7:
            raise Trouble("This stroke is too wide for the short piece between two of its corners.")
        return [Line(a, b)]
    if isinstance(curve, Arc):
        if curve.r - math.copysign(by, by * curve.sweep) < 1e-6:
            raise Trouble("This stroke is too wide for its arc: the radius has to be more than half the width.")
        return [arc_between(curve.c, a, b, curve.sweep > 0)]
    out = [made for cubic in row for made in _along(cubic, by, 0.0, 1.0)]
    out[0], out[-1] = Cubic(a, *out[0].poles[1:]), Cubic(*out[-1].poles[:3], b)
    return out


def _along(cubic, by, t0, t1, deep=0):
    """Cubic pieces within FIT of the curve `by` to the left of a part of a cubic piece."""

    def at(t):
        (x, y), (dx, dy) = cubic.at(t), _slope(cubic, t)
        size = math.hypot(dx, dy)
        if size < 1e-12 or 1.0 - by * _bend(cubic, t) < 1e-3:
            raise Trouble("This stroke is too wide for the tightest bend of its spline.")
        return x - dy / size * by, y + dx / size * by

    def slope(t):
        (dx, dy), k = _slope(cubic, t), 1.0 - by * _bend(cubic, t)
        return dx * k, dy * k

    h, a, b, (px, py), (qx, qy) = (t1 - t0) / 3.0, at(t0), at(t1), slope(t0), slope(t1)
    made = Cubic(a, (a[0] + px * h, a[1] + py * h), (b[0] - qx * h, b[1] - qy * h), b)
    if all(math.dist(made.at(k / 8.0), at(t0 + (t1 - t0) * k / 8.0)) < FIT for k in range(1, 8)):
        return [made]
    if deep > 12:
        raise Trouble("The side of this stroke could not be worked out.")
    t = (t0 + t1) / 2.0
    return _along(cubic, by, t0, t, deep + 1) + _along(cubic, by, t, t1, deep + 1)


def chain(shape):
    """The outline: along the right side, the far end, back along the left side, the near end."""
    return [curve for run in runs(shape) for curve in run]


def runs(shape):
    """The same in the pieces that have names: right[0], right[1] ..., end_cap, left[last] ... left[0], start_cap."""
    right, left = sides(shape)
    back = [[turned(curve) for curve in reversed(row)] for row in reversed(left)]
    return right + [[Line(right[-1][-1].b, back[0][0].a)]] + back + [[Line(back[-1][-1].b, right[0][0].a)]]


def turned(curve):
    """The same curve, run the other way."""
    if isinstance(curve, Line):
        return Line(curve.b, curve.a)
    if isinstance(curve, Arc):
        return Arc(curve.c, curve.b, curve.a, -curve.sweep)
    return Cubic(*reversed(curve.poles))


def bands(shape):
    """Closed outlines that cover the stroke together, one for each piece: where the line crosses itself they lie over
    each other."""
    out = []
    for right, left in zip(*sides(shape)):
        back = [turned(curve) for curve in reversed(left)]
        out.append(right + [Line(right[-1].b, back[0].a)] + back + [Line(back[-1].b, right[0].a)])
    return out


def crosses(outline, coarse=1e-2):
    """Does this outline cross or touch itself?"""
    chords = []
    for piece in outline:
        n = piece.many(coarse)
        points = [piece.at(k / n) for k in range(n)] + [piece.at(1)]
        chords += zip(points, points[1:])
    last, alive = len(chords) - 1, []
    for i in sorted(range(len(chords)), key=lambda i: min(chords[i][0][0], chords[i][1][0])):
        low = min(chords[i][0][0], chords[i][1][0])
        alive = [k for k in alive if max(chords[k][0][0], chords[k][1][0]) >= low]
        if any(abs(i - k) not in (1, last) and _meet(*chords[i], *chords[k]) for k in alive):
            return True
        alive.append(i)
    return False


def _meet(a, b, c, d):
    def side(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    if max(c[1], d[1]) < min(a[1], b[1]) or min(c[1], d[1]) > max(a[1], b[1]):
        return False
    return side(a, b, c) * side(a, b, d) <= 0 and side(c, d, a) * side(c, d, b) <= 0
