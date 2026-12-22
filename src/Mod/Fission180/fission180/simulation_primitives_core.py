# SPDX-License-Identifier: LGPL-2.1-or-later
"""The smallest cylinder and sphere round points (no FreeCAD; unit tested in
test_simulation_primitives_core.py)."""

import math
import random

EPS = 1e-9


def circle(points):
    """(x, y, radius) of the smallest circle round 2D points (Welzl's method, point by point,
    each in random order: quick for thousands of them)."""
    rows = sorted({(round(x, 7), round(y, 7)) for x, y in points})
    random.Random(1).shuffle(rows)
    if not rows:
        return 0.0, 0.0, 0.0

    def inside(c, p):
        return math.hypot(p[0] - c[0], p[1] - c[1]) <= c[2] + 1e-7

    def of_two(a, b):
        x, y = (a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0
        return x, y, math.hypot(a[0] - x, a[1] - y)

    def of_three(a, b, c):
        d = 2.0 * (a[0] * (b[1] - c[1]) + b[0] * (c[1] - a[1]) + c[0] * (a[1] - b[1]))
        if abs(d) < EPS:
            return max((of_two(a, b), of_two(b, c), of_two(a, c)), key=lambda found: found[2])
        aa, bb, cc = (p[0] ** 2 + p[1] ** 2 for p in (a, b, c))
        x = (aa * (b[1] - c[1]) + bb * (c[1] - a[1]) + cc * (a[1] - b[1])) / d
        y = (aa * (c[0] - b[0]) + bb * (a[0] - c[0]) + cc * (b[0] - a[0])) / d
        return x, y, math.hypot(a[0] - x, a[1] - y)

    best = (rows[0][0], rows[0][1], 0.0)
    for i, p in enumerate(rows):
        if inside(best, p):
            continue
        best = (p[0], p[1], 0.0)
        for j, q in enumerate(rows[:i]):
            if inside(best, q):
                continue
            best = of_two(p, q)
            for r in rows[:j]:
                if not inside(best, r):
                    best = of_three(p, q, r)
    return best


def _frame(axis):
    """Two directions square to `axis` and to each other."""
    size = math.sqrt(sum(c * c for c in axis))
    a = [c / size for c in axis]
    other = [1.0, 0.0, 0.0] if abs(a[0]) < 0.9 else [0.0, 1.0, 0.0]
    u = [
        a[1] * other[2] - a[2] * other[1],
        a[2] * other[0] - a[0] * other[2],
        a[0] * other[1] - a[1] * other[0],
    ]
    size = math.sqrt(sum(c * c for c in u))
    u = [c / size for c in u]
    v = [a[1] * u[2] - a[2] * u[1], a[2] * u[0] - a[0] * u[2], a[0] * u[1] - a[1] * u[0]]
    return a, u, v


def cylinder(points, axes):
    """The smallest cylinder round 3D points along one of `axes`: {"center", "axis", "size":
    [diameter, height]}."""
    best = None
    for axis in axes:
        a, u, v = _frame(axis)
        along = [sum(p[i] * a[i] for i in range(3)) for p in points]
        low, high = min(along), max(along)
        x, y, r = circle(
            (sum(p[i] * u[i] for i in range(3)), sum(p[i] * v[i] for i in range(3)))
            for p in points
        )
        volume = math.pi * r * r * (high - low)
        # (the first of the axes wins a tie: Z, X, Y)
        if best is None or volume < best[0] * (1 - 1e-4):
            middle = (low + high) / 2.0
            center = [x * u[i] + y * v[i] + middle * a[i] for i in range(3)]
            best = (volume, {"center": center, "axis": a, "size": [2.0 * r, high - low]})
    return best[1]


def sphere(points):
    """A sphere round 3D points, as small as it gets within about 0.1 %: {"center", "axis",
    "size": [diameter]} (towards the farthest point again and again, in smaller steps)."""
    lows = [min(p[i] for p in points) for i in range(3)]
    highs = [max(p[i] for p in points) for i in range(3)]
    center = [(a + b) / 2.0 for a, b in zip(lows, highs)]

    def farthest(c):
        return max(points, key=lambda p: sum((p[i] - c[i]) ** 2 for i in range(3)))

    def radius(c):
        p = farthest(c)
        return math.sqrt(sum((p[i] - c[i]) ** 2 for i in range(3)))

    best = (radius(center), list(center))
    for step in range(1, 200):
        p = farthest(center)
        center = [center[i] + (p[i] - center[i]) / (step + 1.0) for i in range(3)]
        now = radius(center)
        if now < best[0] * (1 - 1e-7):
            best = (now, list(center))
    return {"center": best[1], "axis": [0.0, 0.0, 1.0], "size": [2.0 * best[0]]}
