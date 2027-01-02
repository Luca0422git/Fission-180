# SPDX-License-Identifier: LGPL-2.1-or-later
"""FORM > UTILITIES > Analysis: how thick the wall is and how tightly the clay bends, while it is shaped (no Qt, no
FreeCAD: numpy only).

Thickness: from a place on the surface straight in until the surface is met from the inside, as a print's wall is
measured. Curvature: the tightest bend at a place, as 1 / radius (mm), above 0 where it bulges out and below 0 where
it is hollow; on a crease there is none. Distance: how far the clay lies from a mesh.

look(): the numbers with the worst place, for the dialog and the AI app. colours(): what the view paints: red where a
number is worse than the limit, then orange to green up to twice the limit, the clay's own grey beyond."""

import numpy as np

from . import form_subdiv as fs
from .i18n import tr

THICKNESS, CURVATURE, DISTANCE = KINDS = (tr("Thickness"), tr("Curvature"), tr("Distance to Mesh"))
MOST = 5000  # places a wall is measured from
AT_ONCE = 512
HEAP = 16  # triangles looked at together
LOOKED = [0]  # (triangles the last thickness() held against a way in: a test counts them)
RED, ORANGE, GREEN = (0.90, 0.16, 0.12), (0.98, 0.62, 0.10), (0.30, 0.72, 0.38)
BLUE = (0.16, 0.38, 0.92)  # a hollow that bends too tightly
GREY = (0.66, 0.72, 0.78)


class Surface:
    """The surface of a cage as places with normals and triangles, for measuring."""

    def __init__(self, fine, points=None):
        """fine: a form_subdiv.Refined; points: its places now (a drag), else its own."""
        self.points = fine.points if points is None else np.asarray(points, dtype=float)
        self.quads = q = fine.quads
        a, b, c, d = (self.points[q[:, k]] for k in range(4))
        flat = np.cross(c - a, d - b)
        each = np.repeat(flat, 4, axis=0)
        out = np.stack([np.bincount(q.ravel(), each[:, k], len(self.points)) for k in range(3)], 1)
        self.normals = out / np.maximum(np.linalg.norm(out, axis=1), 1e-300)[:, None]
        self.size = float(np.ptp(self.points[np.unique(q)], axis=0).max())


def _heaps(middle, reach):
    """Triangles (their middles, how far each reaches) in heaps of up to HEAP near each other: (the triangles in the
    order of the heaps, where each heap begins, how many it has, its middle, how far it reaches)."""
    at = middle - middle.min(axis=0)
    at = (at * (1023.0 / max(float(at.max()), 1e-300))).astype(np.int64)
    key = np.zeros(len(at), dtype=np.int64)
    for bit in range(10):  # (the numbers x, y, z woven into one: near each other in space, near in the order)
        for axis in range(3):
            key |= ((at[:, axis] >> bit) & 1) << (3 * bit + axis)
    order = np.argsort(key, kind="stable")
    first = np.arange(0, len(order), HEAP)
    many = np.diff(np.append(first, len(order)))
    centre = np.add.reduceat(middle[order], first) / many[:, None]
    far = np.linalg.norm(middle[order] - np.repeat(centre, many, axis=0), axis=1) + reach[order]
    return order, first, many, centre, np.maximum.reduceat(far, first)


def thickness(surface, places=None, ways=None):
    """For each place (default: every place of the surface) how thick the wall is under it, inf where the way in
    meets nothing (an open form). ways: outwards there."""
    places = surface.points if places is None else places
    inward = -(surface.normals if ways is None else ways)
    q = surface.quads
    corner = np.concatenate([q[:, [0, 1, 2]], q[:, [0, 2, 3]]])
    a, b, c = (surface.points[corner[:, k]] for k in range(3))
    flat = np.cross(b - a, c - a)
    middle = (a + b + c) / 3
    out = np.full(len(places), np.inf)
    near = 1e-6 * surface.size
    reach = np.sqrt(np.max([((p - middle) ** 2).sum(1) for p in (a, b, c)], axis=0)) * 1.001 + near
    order, first, many, centre, wide = _heaps(middle, reach)
    LOOKED[0] = 0
    steep = 1e-12 * np.linalg.norm(flat, axis=1)
    for k in range(0, len(places), AT_ONCE):
        p, d = places[k:k + AT_ONCE], inward[k:k + AT_ONCE]
        # the heaps a way in comes by, then the triangles of those it comes by
        along = d @ centre.T - (p * d).sum(1)[:, None]
        aside = (centre**2).sum(1)[None] - 2 * (p @ centre.T) + (p**2).sum(1)[:, None] - along**2
        ray, heap = np.nonzero((aside < (wide**2 * (1 + 1e-9) + near**2)[None]) & (along > -wide[None]))
        if not len(ray):
            continue
        each = many[heap]
        LOOKED[0] += int(each.sum())
        step = np.arange(each.sum()) - np.repeat(np.cumsum(each) - each, each)
        tri, ray = order[np.repeat(first[heap], each) + step], np.repeat(ray, each)
        way = middle[tri] - p[ray]
        along = np.einsum("ij,ij->i", way, d[ray])
        by = np.einsum("ij,ij->i", way, way) - along**2 < reach[tri] ** 2
        by &= along > -reach[tri]
        ray, tri = ray[by], tri[by]
        slope = (d[ray] * flat[tri]).sum(1)
        on = slope > steep[tri]  # (met from the inside)
        ray, tri, slope = ray[on], tri[on], slope[on]
        far = ((a[tri] - p[ray]) * flat[tri]).sum(1) / slope
        spot = p[ray] + far[:, None] * d[ray]
        within = far > near
        for one, two in ((a, b), (b, c), (c, a)):
            within &= (np.cross(two[tri] - one[tri], spot - one[tri]) * flat[tri]).sum(1) >= -1e-9 * slope
        np.minimum.at(out, k + ray[within], far[within])
    return out


def curvature(surface, sharp=()):
    """For each place the tightest bend, 1 / mm: above 0 where the clay bulges, below 0 in a hollow. sharp: numbers of
    places on a crease (0 there)."""
    q, n = surface.quads, len(surface.points)
    pairs = np.concatenate([q[:, [i, j]] for i in range(4) for j in range(4) if i != j])
    pairs = np.unique(pairs[:, 0] * n + pairs[:, 1])
    one, two = pairs // n, pairs % n
    on = np.zeros(n, dtype=bool)
    on[list(sharp)] = True
    keep = ~on[one] & ~on[two]
    one, two = one[keep], two[keep]
    up = surface.normals
    x = np.cross(up, np.eye(3)[np.argmin(np.abs(up), axis=1)])
    x /= np.maximum(np.linalg.norm(x, axis=1), 1e-300)[:, None]
    y = np.cross(up, x)
    way = surface.points[two] - surface.points[one]
    u, v = (way * x[one]).sum(1), (way * y[one]).sum(1)
    flat = np.maximum(u * u + v * v, 1e-300)
    # (the height of a neighbour over the plane that touches here is half the bend times the way squared)
    bend = -2.0 * (way * up[one]).sum(1) / flat
    u, v = u / np.sqrt(flat), v / np.sqrt(flat)
    rows = np.stack([u * u, 2 * u * v, v * v], 1)
    square, right = np.zeros((n, 3, 3)), np.zeros((n, 3))
    for i in range(3):
        right[:, i] = np.bincount(one, rows[:, i] * bend, n)
        for j in range(3):
            square[:, i, j] = np.bincount(one, rows[:, i] * rows[:, j], n)
    known = np.bincount(one, minlength=n) >= 3
    square += 1e-9 * np.eye(3)
    a, b, c = np.linalg.solve(square, right[..., None])[..., 0].T
    half, turn = (a + c) / 2, np.sqrt(((a - c) / 2) ** 2 + b * b)
    out = np.where(np.abs(half + turn) >= np.abs(half - turn), half + turn, half - turn)
    return np.where(known, out, 0.0)


def _sharp(cage, fine):
    out = set()
    for e in set(cage.creases) | set(cage.rim()):
        out.update(fine.lines.get(e, ()))
    return sorted(out)


# -------------------------------------------------------------------- for the view
def values(kind, cage, fine, points=None, scan=None):
    """The numbers at every place of `fine`, the surface as the view draws it. scan: form_wrap.Scan, for DISTANCE."""
    surface = Surface(fine, points)
    if kind == CURVATURE:
        return curvature(surface, _sharp(cage, fine))
    if kind == DISTANCE:
        return np.linalg.norm(scan.nearest(surface.points) - surface.points, axis=1)
    many = len(surface.points)
    if many <= MOST:
        return thickness(surface)
    # (measured at the places of the coarser faces; between them as the surface itself runs)
    steps = fine._steps[1:-1]
    first = fine._steps[0].count
    if first > MOST:
        steps, first = fine._steps[:-1], len(cage.points) if not cage.tees else fine._steps[0].count
    some = thickness(surface, surface.points[:first], surface.normals[:first])
    wide = 10.0 * surface.size
    out = np.minimum(some, wide)[:, None]
    for step in steps:
        out = step(np.repeat(out, 3, axis=1))[:, :1] if out.shape[1] == 1 else step(out)
    out = out[:, 0]
    return np.where(out > 0.5 * wide, np.inf, out)


def colours(kind, numbers, limit):
    """(n, 3): red where a number is worse than the limit, orange to green up to twice as good, then grey."""
    numbers = np.asarray(numbers, dtype=float)
    if kind == THICKNESS:
        good = numbers / max(limit, 1e-12)
    elif kind == CURVATURE:  # (limit: the radius it may bend to)
        good = 1.0 / np.maximum(np.abs(numbers) * limit, 1e-12)
    else:
        good = 2.0 - numbers / max(limit, 1e-12)  # (on the mesh: grey turns to green; at the limit: red)
    t = np.clip(good - 1.0, 0.0, 1.0)[:, None]
    red, orange, green, grey = (np.array(c) for c in (RED, ORANGE, GREEN, GREY))
    out = np.where(t < 0.5, orange + (green - orange) * 2 * t, green + (0 if kind == DISTANCE else grey - green) * (2 * t - 1))
    worst = np.broadcast_to(red, out.shape).copy()
    if kind == CURVATURE:
        worst[numbers < 0] = BLUE
    return np.where((good < 1.0)[:, None], worst, out)


# -------------------------------------------------------------------- in words
def look(cage, fine=None):
    """{"thinnest": (mm, place) or None (the form is open), "tightest": (radius mm, place, "out" | "in") or None}."""
    fine = fine or fs.Refined(cage, 3 if len(cage.faces) <= 100 else 2 if len(cage.faces) <= 500 else 1)
    surface, out = Surface(fine), {"thinnest": None, "tightest": None}
    used = np.unique(fine.quads)
    if cage.is_closed():
        some = used if len(used) <= MOST else used[:: len(used) // MOST + 1]
        far = thickness(surface, surface.points[some], surface.normals[some])
        i = int(far.argmin())
        if np.isfinite(far[i]):
            out["thinnest"] = float(far[i]), surface.points[some[i]]
    bend = curvature(surface, _sharp(cage, fine))
    i = int(np.abs(bend).argmax())
    if abs(bend[i]) > 1e-9:
        out["tightest"] = float(1.0 / abs(bend[i])), surface.points[i], "out" if bend[i] > 0 else "in"
    return out


def words(kind, numbers, places, limit):
    """What the dialog says of the numbers at the places."""
    def spot(p):
        return ", ".join("%.4g" % (round(float(x), 2) + 0.0) for x in p)

    def mm(x):
        return "%.3g" % x

    numbers = np.asarray(numbers, dtype=float)
    if kind == THICKNESS:
        i = int(np.argmin(numbers))
        if not np.isfinite(numbers[i]):
            return tr("⚠ The form is open, so it has no wall yet: Fill Hole or Thicken first.")
        text = tr("The thinnest wall is {thickness} mm, near ({place}).", thickness=mm(numbers[i]), place=spot(places[i]))
        return ("⚠ " if numbers[i] < limit else "") + text
    if kind == CURVATURE:
        i = int(np.argmax(np.abs(numbers)))
        if abs(numbers[i]) < 1e-9:
            return tr("Nothing bends here.")
        text = tr("The tightest bend has a radius of {radius} mm, near ({place}).", radius=mm(1 / abs(numbers[i])), place=spot(places[i]))
        return ("⚠ " if abs(numbers[i]) * limit > 1 else "") + text
    i = int(np.argmax(numbers))
    text = tr("The clay lies {average} mm from the mesh on average, {most} mm at most, near ({place}).",
        average=mm(numbers.mean()), most=mm(numbers[i]), place=spot(places[i]))  # fmt: skip
    return ("⚠ " if numbers[i] > limit else "") + text
