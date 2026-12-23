# SPDX-License-Identifier: LGPL-2.1-or-later
"""Whether triangles of a mesh go through, touch or lie on each other: a check for tests, of its own (it
knows nothing of how a mesh was made). Pairs whose boxes meet are looked at; where plain numbers say
clearly that a triangle is on one side of the other, that is it; the rest is worked out in whole numbers,
without any rounding. Points as a file keeps them (single precision)."""

import numpy as np

PAIRS = 1 << 18
DIGITS = 60  # binary places kept: single precision numbers down to 1e-11 are whole numbers then


def crossing(points, faces):
    """The pairs of triangles that meet elsewhere than at the corners and sides they have in common."""
    from fission180.mesh_boolean_core import _box_pairs

    p = np.asarray(points, dtype=np.float32).astype(float)
    f = np.asarray(faces, dtype=np.int64)
    low, high = p[f].min(axis=1), p[f].max(axis=1)
    order = np.argsort(low[:, 0], kind="stable")  # (in slices, to need little memory)
    out = []
    for start in range(0, len(f), 40000):
        some = order[start : start + 40000]
        near = np.flatnonzero(
            np.all(high >= low[some].min(axis=0), axis=1) & np.all(low <= high[some].max(axis=0), axis=1))
        one, other = _box_pairs(low, high, some, near, False)
        keep = one < other
        one, other = one[keep], other[keep]
        for k in range(0, len(one), PAIRS):
            a, b = one[k : k + PAIRS], other[k : k + PAIRS]
            left = ~_apart(p, f[a], f[b])
            a, b = a[left], b[left]
            left = ~_apart(p, f[b], f[a])
            a, b = a[left], b[left]
            left = ~_beside(p, f[a], f[b])
            a, b = a[left], b[left]
            left = ~_beside(p, f[b], f[a])
            out += [(i, j) for i, j in zip(a[left].tolist(), b[left].tolist()) if _meet(p, f[i], f[j])]
    return sorted(set(out))


def _apart(p, f, g):
    """Whether all the corners of f that g does not have are clearly on one side of g."""
    u, v = p[g[:, 1]] - p[g[:, 0]], p[g[:, 2]] - p[g[:, 0]]
    n = np.cross(u, v)
    size = np.linalg.norm(u, axis=1) * np.linalg.norm(v, axis=1)
    over = np.ones(len(f), dtype=bool)
    under = over.copy()
    for k in range(3):
        d = p[f[:, k]] - p[g[:, 0]]
        height = np.einsum("ij,ij->i", d, n)
        unsure = 1e-14 * size * np.linalg.norm(d, axis=1)
        shared = (f[:, k][:, None] == g).any(axis=1)
        over &= shared | (height > unsure)
        under &= shared | (height < -unsure)
    return over | under


def _beside(p, f, g):
    """Whether, seen along x, y or z, one side of g has all the corners of f clearly on its outer side,
    but for the side's own ends (so neighbours in one plane are told apart)."""
    out = np.zeros(len(f), dtype=bool)
    for i, j in ((0, 1), (1, 2), (2, 0)):
        x, y = p[:, i], p[:, j]

        def turn(a, b, c):
            u, v = x[b] - x[a], y[b] - y[a]
            s, t = x[c] - x[a], y[c] - y[a]
            return u * t - v * s, 1e-14 * (np.abs(u * t) + np.abs(v * s))

        area, unsure = turn(g[:, 0], g[:, 1], g[:, 2])
        way = np.where(np.abs(area) > unsure, np.sign(area), 0.0)
        for r in range(3):
            clear = way != 0
            a, b = g[:, r], g[:, (r + 1) % 3]
            for k in range(3):
                side, unsure = turn(a, b, f[:, k])
                clear &= (f[:, k] == a) | (f[:, k] == b) | (side * way < -unsure)
            out |= clear
    return out


def _meet(p, f, g):
    f, g = f.tolist(), g.tolist()
    t, u = ([tuple(int(x) for x in np.ldexp(p[i], DIGITS).tolist()) for i in corners] for corners in (f, g))
    return _through(t, u, f, g) or _through(u, t, g, f)


def _sub(a, b):
    return a[0] - b[0], a[1] - b[1], a[2] - b[2]


def _cross(a, b):
    return a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _sign(x):
    return (x > 0) - (x < 0)


def _through(t, u, f, g):
    """Whether a side of triangle t meets triangle u (f, g: their corners' numbers)."""
    n = _cross(_sub(u[1], u[0]), _sub(u[2], u[0]))
    if n == (0, 0, 0):
        return False  # (no area: nothing to go through)
    most = max(range(3), key=lambda k: abs(n[k]))
    i, j = (most + 1) % 3, (most + 2) % 3

    def side(a, b, c):
        return _sign((b[i] - a[i]) * (c[j] - a[j]) - (b[j] - a[j]) * (c[i] - a[i]))

    height = [_sign(_dot(_sub(q, u[0]), n)) for q in t]
    shared = [x in g for x in f]
    for k in range(3):
        m = (k + 1) % 3
        if not shared[k] and height[k] == 0:
            ways = [side(u[r], u[(r + 1) % 3], t[k]) for r in range(3)]
            if not (1 in ways and -1 in ways):
                return True  # (a corner of t in u)
        if shared[k] and shared[m]:
            continue
        if height[k] == 0 and height[m] == 0:
            for r in range(3):
                a, b = u[r], u[(r + 1) % 3]
                if side(t[k], t[m], a) * side(t[k], t[m], b) < 0 and side(a, b, t[k]) * side(a, b, t[m]) < 0:
                    return True  # (in one plane, two sides cross)
            continue
        if not shared[k] and not shared[m] and height[k] * height[m] < 0:
            way = _sub(t[m], t[k])
            ways = [_sign(_dot(_cross(_sub(u[r], t[k]), _sub(u[(r + 1) % 3], t[k])), way)) for r in range(3)]
            if not (1 in ways and -1 in ways):
                return True
    return False
