# SPDX-License-Identifier: LGPL-2.1-or-later
"""A smooth curve through points, spaced by the square root of their distances (no FreeCAD: unit
tested).

FreeCAD's own interpolation spaces the points of a spline by their distances (the "chord length"
rule) and leaves the curve's ends to a guess. Other programs space them by the square root of the
distances ("centripetal"): that one makes no loops where points lie close together after a long gap.
The same points then give two different curves, millimetres apart. The step language's splines take
this one with "fit": "centripetal" (ops/core.py); without it they stay as they were.

- open: the cubic spline with "not-a-knot" ends: the first two stretches are one polynomial, and so
  are the last two. Through 3 points that is one parabola, through 2 a line.
- closed: periodic: it runs through its first point as smoothly as through the others.

through() gives the curve's definition as spline_def.py reads it. Every point is a knot of the
curve, so a Fission sketch shows them all as fit points that can be dragged."""

import math

NEAR = 1e-9  # mm: two points in a row at the same place


class FitError(ValueError):
    pass


def through(points, closed=False):
    """The control_spline definition (spline_def.py) of the curve through `points` ([x, y] or [x,
    y, z]). closed: the first point is not given again at the end (when it is, that is dropped)."""
    points = [tuple(float(v) for v in p) for p in points]
    if closed and len(points) > 1 and _apart(points[0], points[-1]) <= NEAR:
        points = points[:-1]
    if len(points) < (3 if closed else 2):
        raise FitError(
            "a closed spline needs at least 3 points" if closed else "a spline needs at least 2 points"
        )
    knots = spaced(points + points[:1] if closed else points)
    return _periodic(points, knots) if closed else _open(points, knots)


def spaced(points):
    """The curve's parameter at each point: 0, then the square roots of the distances added up."""
    out = [0.0]
    for i, (a, b) in enumerate(zip(points, points[1:])):
        gap = _apart(a, b)
        if gap <= NEAR:
            raise FitError("points %d and %d of a spline are in the same place" % (i + 1, i + 2))
        out.append(out[-1] + math.sqrt(gap))
    return out


def _apart(a, b):
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


def _open(points, u):
    n = len(points)
    if n == 2:
        return _definition(points, [0.0, u[1]], [2, 2], 1, False)
    slopes = _slopes_open(points, u)
    if n == 3:  # (one parabola: written as a cubic with a knot at the middle point)
        pass
    poles = [_blossom(points, slopes, u, 0, (u[0], u[0], u[0]))]
    ext = [u[0]] * 3 + list(u) + [u[-1]] * 3
    for j in range(1, n + 2):  # (n + 2 control points; each is the polar form at three knots)
        three = ext[j + 1 : j + 4]
        poles.append(_blossom(points, slopes, u, _stretch(u, three), three))
    return _definition(poles, u, [4] + [1] * (n - 2) + [4], 3, False)


def _periodic(points, u):
    n = len(points)
    slopes = _slopes_closed(points, u)
    ring = points + points[:1]
    turn = u[-1]

    def knot(i):
        return u[i % n] + turn * (i // n)

    poles = []
    for j in range(n):  # (OpenCASCADE's order: the first pole belongs to the knots 1 - 3 + ...)
        three = (knot(j - 2), knot(j - 1), knot(j))
        # the stretch whose polynomial is taken: between the first two of the three knots
        i = (j - 2) % n
        base = knot(j - 2) - u[i]
        poles.append(_blossom(ring, slopes, u, i, tuple(t - base for t in three)))
    return _definition(poles, u, [1] * (n + 1), 3, True)


def _definition(poles, knots, mults, degree, periodic):
    return {
        "degree": degree,
        "control_points": [list(p) for p in poles],
        "knots": [float(k) for k in knots],
        "multiplicities": mults,
        "periodic": periodic,
    }


def _stretch(u, three):
    """A stretch between two knots whose polynomial makes the control point of `three` knots."""
    middle = three[1]
    for i in range(len(u) - 1):
        if u[i] <= middle < u[i + 1]:
            return i
    return len(u) - 2


def _blossom(points, slopes, u, i, three):
    """The polar form of the cubic of stretch i (from its ends and slopes) at three parameters."""
    h = u[i + 1] - u[i]
    a, b, c = ((t - u[i]) / h for t in three)
    p0, p1, m0, m1 = points[i], points[(i + 1) % len(points)], slopes[i], slopes[(i + 1) % len(slopes)]
    out = []
    for x0, x1, s0, s1 in zip(p0, p1, m0, m1):
        b0, b1, b2, b3 = x0, x0 + h * s0 / 3.0, x1 - h * s1 / 3.0, x1  # (Bezier points)
        # de Casteljau with another parameter in each round
        q0, q1, q2 = b0 + (b1 - b0) * a, b1 + (b2 - b1) * a, b2 + (b3 - b2) * a
        r0, r1 = q0 + (q1 - q0) * b, q1 + (q2 - q1) * b
        out.append(r0 + (r1 - r0) * c)
    return tuple(out)


def _slopes_open(points, u):
    """The curve's derivative at each point: smooth to the second derivative, not-a-knot ends."""
    n, dims = len(points), len(points[0])
    h = [u[i + 1] - u[i] for i in range(n - 1)]
    d = [[(points[i + 1][k] - points[i][k]) / h[i] for k in range(dims)] for i in range(n - 1)]
    if n == 3:  # the parabola through the three
        out = []
        bend = [(d[1][k] - d[0][k]) / (h[0] + h[1]) for k in range(dims)]
        for t in u:
            out.append([d[0][k] + bend[k] * (2.0 * t - u[0] - u[1]) for k in range(dims)])
        return out
    low, mid, up = [0.0] * n, [0.0] * n, [0.0] * n
    right = [[0.0] * dims for _ in range(n)]
    for i in range(1, n - 1):
        low[i], mid[i], up[i] = h[i], 2.0 * (h[i - 1] + h[i]), h[i - 1]
        for k in range(dims):
            right[i][k] = 3.0 * (h[i] * d[i - 1][k] + h[i - 1] * d[i][k])
    # third derivatives equal at the second point (and the last but one), with the row of that
    # point used to take out the third unknown, so the rows stay three wide
    a, b = h[0], h[1]
    mid[0], up[0] = b, a + b
    c, e = h[-1], h[-2]
    mid[-1], low[-1] = e, c + e
    for k in range(dims):
        right[0][k] = ((a + 2.0 * (a + b)) * b * d[0][k] + a * a * d[1][k]) / (a + b)
        right[-1][k] = ((c + 2.0 * (c + e)) * e * d[-1][k] + c * c * d[-2][k]) / (c + e)
    return _three_wide(low, mid, up, right)


def _slopes_closed(points, u):
    n, dims = len(points), len(points[0])
    ring = points + points[:1]
    h = [u[i + 1] - u[i] for i in range(n)]
    d = [[(ring[i + 1][k] - ring[i][k]) / h[i] for k in range(dims)] for i in range(n)]
    low = [h[i] for i in range(n)]
    mid = [2.0 * (h[i - 1] + h[i]) for i in range(n)]
    up = [h[i - 1] for i in range(n)]
    right = [[3.0 * (h[i] * d[i - 1][k] + h[i - 1] * d[i][k]) for k in range(dims)] for i in range(n)]
    # the two corners of the ring's matrix (Sherman-Morrison: one more right side)
    gamma = -mid[0]
    first, last = low[0], up[-1]  # (row 0 holds the last slope, the last row the first one)
    mid2 = list(mid)
    mid2[0] -= gamma
    mid2[-1] -= first * last / gamma
    more = [0.0] * n
    more[0], more[-1] = gamma, last
    solved = _three_wide(low, mid2, up, [right[i] + [more[i]] for i in range(n)])
    out = [[0.0] * dims for _ in range(n)]
    z0, zn = solved[0][dims], solved[-1][dims]
    for k in range(dims):
        share = (solved[0][k] + first * solved[-1][k] / gamma) / (1.0 + z0 + first * zn / gamma)
        for i in range(n):
            out[i][k] = solved[i][k] - share * solved[i][dims]
    return out


def _three_wide(low, mid, up, right):
    """Solve a system whose rows hold only an unknown and its two neighbours."""
    n = len(mid)
    up, right = list(up), [list(row) for row in right]
    pivot = mid[0]
    up[0] /= pivot
    right[0] = [v / pivot for v in right[0]]
    for i in range(1, n):
        pivot = mid[i] - low[i] * up[i - 1]
        up[i] /= pivot
        right[i] = [(v - low[i] * w) / pivot for v, w in zip(right[i], right[i - 1])]
    for i in range(n - 2, -1, -1):
        right[i] = [v - up[i] * w for v, w in zip(right[i], right[i + 1])]
    return right
