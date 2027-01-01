# SPDX-License-Identifier: LGPL-2.1-or-later
"""The calculated half of a night run: what a recipe's part is, worked out with plain maths (README.md).

Nothing here knows FreeCAD, OpenCASCADE or Fission 180: a mistake of theirs cannot be in here as well. A part is a
function g(points) in millimetres: above 0 inside, below 0 outside, 0 on the surface. A plane, a cylinder, a cone, a
sphere, a torus has an exact one; join is max, cut is min with the minus of the tool, a round or a bevel is an exact
one inside its corner. Next to the surface the value is the distance to it (sharp corners offset sharply, as the
Shell dialog's "Sharp" does), which is why a wall thickness is a subtraction.

    part(steps) -> g             steps: recipe.py's, in the state asked for (resolved numbers)
    volume(g, box) -> (mm3, how far it may be off)

Frames: a sketch plane's own (u, v, w), w the way a positive distance goes, as Fission 180 has them:
XY = (x, y, z), XZ = (x, z, y), YZ = (y, z, x)."""

import math

import numpy as np

AXES = {"XY": (0, 1, 2), "XZ": (0, 2, 1), "YZ": (1, 2, 0)}
FAR = 1e6


class CannotSay(Exception):
    """The maths does not cover this (the recipe is not used)."""


# -- flat shapes: g(u, v), above 0 inside ----------------------------------------------------------
def outline(shape):
    """The corners of a many-sided flat shape, counterclockwise, or None for a round one."""
    kind = shape["kind"]
    if kind == "rect":
        (x, y), (w, h) = shape["at"], shape["size"]
        points = [(x - w / 2, y - h / 2), (x + w / 2, y - h / 2), (x + w / 2, y + h / 2), (x - w / 2, y + h / 2)]
    elif kind == "corners":
        x, y = shape["at"]
        points = [(x + a, y + b) for a, b in shape["corners"]]
    else:
        return None
    area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1]))
    return points if area > 0 else points[::-1]


def _hull(points):
    """Numbers of the points on the convex hull, counterclockwise (points: a simple outline, counterclockwise). Those
    in the middle of a side count: the two bays of a T are two, and the bay of a U is as wide as its mouth."""
    order = sorted(range(len(points)), key=lambda i: points[i])

    def chain(numbers):
        out = []
        for i in numbers:
            while len(out) > 1:
                (ax, ay), (bx, by), (cx, cy) = points[out[-2]], points[out[-1]], points[i]
                if (bx - ax) * (cy - ay) - (by - ay) * (cx - ax) > -1e-9:
                    break
                out.pop()
            out.append(i)
        return out[:-1]

    return sorted(set(chain(order) + chain(order[::-1])))  # (in the outline's own order)


def _side(a, b, u, v):
    """Distance to the line a > b, above 0 on its left."""
    length = math.hypot(b[0] - a[0], b[1] - a[1])
    return ((b[0] - a[0]) * (v - a[1]) - (b[1] - a[1]) * (u - a[0])) / length


def many_sided(points):
    """g of an outline (counterclockwise): the hull's sides, less its bays, each bay the same way again. A lid (a side
    of the hull that is none of the outline) is no side: it only says that behind it is outside."""

    def g(u, v):
        hull = _hull(points)
        value = np.full(np.shape(u), FAR)
        for a, b in zip(hull, hull[1:] + hull[:1]):
            between = [(a + k) % len(points) for k in range((b - a) % len(points) + 1)]
            side = _side(points[a], points[b], u, v)
            if len(between) == 2:
                value = np.minimum(value, side)
                continue
            bay = [points[i] for i in between][::-1]  # (its lid runs from the last point to the first)
            value = np.minimum(value, -_bay(bay)(u, v))
            value = np.where(side < -1e-9, np.minimum(value, side), value)
        return value

    return g


def _bay(points):
    """g of a bay without its lid (the side from the last point to the first)."""
    whole = points

    def g(u, v):
        hull = _hull(whole)
        value = np.full(np.shape(u), FAR)
        n = len(whole)
        for a, b in zip(hull, hull[1:] + hull[:1]):
            if a == n - 1 and b == 0:
                continue  # the lid
            between = [(a + k) % n for k in range((b - a) % n + 1)]
            side = _side(whole[a], whole[b], u, v)
            if len(between) == 2:
                value = np.minimum(value, side)
                continue
            value = np.minimum(value, -_bay([whole[i] for i in between][::-1])(u, v))
            value = np.where(side < -1e-9, np.minimum(value, side), value)
        return value

    return g


def flat(shape):
    """g(u, v) of a flat shape."""
    kind = shape["kind"]
    if kind == "circle":
        (x, y), r = shape["at"], shape["d"] / 2.0
        return lambda u, v: r - np.hypot(u - x, v - y)
    if kind == "slot":  # length: from middle to middle of its round ends; along "u" or "v"
        (x, y), half, r = shape["at"], shape["length"] / 2.0, shape["width"] / 2.0

        def g(u, v):
            a, b = (u - x, v - y) if shape.get("along", "u") == "u" else (v - y, u - x)
            return r - np.hypot(np.maximum(np.abs(a) - half, 0.0), b)

        return g
    return many_sided(outline(shape))


def is_convex(shape):
    points = outline(shape)
    return points is None or len(_hull(points)) == len(points)


# -- solids: g(P), P an array of points (n, 3) -----------------------------------------------------
def frame(plane, P):
    a, b, c = AXES[plane]
    return P[:, a], P[:, b], P[:, c]


def world(plane, u, v, w):
    out = np.zeros((np.size(u), 3))
    for axis, value in zip(AXES[plane], (u, v, w)):
        out[:, axis] = value
    return out


def upright(plane, shape, low, high, taper=0.0, start=None, side=None):
    """A flat shape pushed from low to high along w; taper: degrees, above 0 it gets wider away from `start`.
    side: g(u, v) of its outline, when that is not the shape's own."""
    g2 = side or flat(shape)
    if taper and not is_convex(shape):
        raise CannotSay("a tapered outline with a bay")
    lean, slope = math.cos(math.radians(taper)), math.tan(math.radians(taper))
    start = low if start is None else start

    def g(P, open_low=False, open_high=False):
        u, v, w = frame(plane, P)
        value = g2(u, v)
        if taper:
            # (pushed one way, the side goes on past the start as it is, where a shell's wall needs it; both ways, it turns)
            away = w - start if start <= low else start - w if start >= high else np.abs(w - start)
            value = (value + away * slope) * lean
        if not open_low and low > -FAR:
            value = np.minimum(value, w - low)
        if not open_high and high < FAR:
            value = np.minimum(value, high - w)
        return value

    return g


def drilled(plane, at, top, way, hole):
    """A hole's whole tool: from w = top, way -1 or +1, as deep as it goes; round, counterbored or countersunk."""
    (x, y), r = at, hole["d"] / 2.0
    depth = FAR if hole.get("through") else hole["depth"]

    def g(P):
        u, v, w = frame(plane, P)
        rho, deep = np.hypot(u - x, v - y), (w - top) * way
        value = np.minimum(r - rho, depth - deep)
        tip = hole.get("tip", 180.0)
        if tip < 180.0 and depth < FAR:  # a cone under the full depth
            half = math.radians(tip / 2.0)
            cone = (r - rho) * math.cos(half) - (deep - depth) * math.sin(half)
            value = np.minimum(r - rho, cone)  # (it goes through the rim of the full depth: no step there)
        if hole.get("head") == "bore":
            value = np.maximum(value, np.minimum(hole["head_d"] / 2.0 - rho, hole["head_deep"] - deep))
        if hole.get("head") == "sink":
            half = math.radians(hole["head_angle"] / 2.0)
            cone = (hole["head_d"] / 2.0 - rho) * math.cos(half) - deep * math.sin(half)
            end = (hole["head_d"] / 2.0 - r) / math.tan(half)  # (where it is as narrow as the hole)
            value = np.maximum(value, np.minimum(cone, end - deep))
        return np.minimum(value, deep)

    return g


def turned(plane, axis, shape, angle=360.0):
    """A flat shape (its u the distance from the axis, its v the height along it) turned round a world axis."""
    g2 = flat(shape)
    along = {"X": 0, "Y": 1, "Z": 2}[axis]
    one, two = [i for i in range(3) if i != along]
    if angle != 360.0:
        raise CannotSay("a part turn")

    def g(P):
        return g2(np.hypot(P[:, one], P[:, two]), P[:, along])

    return g


def ball(at, d):
    return lambda P: d / 2.0 - np.sqrt(((P - np.asarray(at, float)) ** 2).sum(axis=1))


def ring(plane, at, offset, middle_d, tube_d):
    def g(P):
        u, v, w = frame(plane, P)
        return tube_d / 2.0 - np.hypot(np.hypot(u - at[0], v - at[1]) - middle_d / 2.0, w - offset)

    return g


# -- corners: a round or a bevel where two faces meet ----------------------------------------------
def cut_corner(kind, size, a, b):
    """What a round or a bevel leaves of an outside corner; a, b: the distances to its two faces, inside. (Beyond a face
    it takes nothing: a higher boss may stand there.)"""
    if kind == "round":
        return np.where((a < size) & (b < size) & (a > -1e-9) & (b > -1e-9), size - np.hypot(size - a, size - b), FAR)
    return np.where((a > -1e-9) & (b > -1e-9), (a + b - size) / math.sqrt(2.0), FAR)


def fill_corner(kind, size, a, b):
    """What a round or a bevel adds in an inside corner; a, b: the distances from its two faces, outside."""
    zone = (a < size) & (b < size) & (a > -1e-9) & (b > -1e-9)
    if kind == "round":
        return np.where(zone, np.hypot(size - a, size - b) - size, -FAR)
    return np.where((a > -1e-9) & (b > -1e-9), (size - a - b) / math.sqrt(2.0), -FAR)


def below_fill(kind, size, a, b, value, others):
    """`value` with the distances right below such a filled corner too: a shell's wall goes on round it, 3 mm for a
    round of 0.5 and a wall of 2.5. others: the distances to every face but the corner's own two."""
    deep = np.maximum(-a, -b) > 0
    if kind == "round":
        more = np.where((a < size) & (b < size), np.hypot(size - a, size - b) - size, -FAR)
    else:
        more = (size - a - b) / math.sqrt(2.0)
    return np.where(deep, np.maximum(value, np.minimum(more, others)), value)


def upright_edge(points, k):
    """Corner k of an outline (counterclockwise): (corner, distances(u, v) to its two sides, is it an outside one)."""
    before, here, after = points[k - 1], points[k], points[(k + 1) % len(points)]
    turn = (here[0] - before[0]) * (after[1] - here[1]) - (here[1] - before[1]) * (after[0] - here[0])
    return here, lambda u, v: (_side(before, here, u, v), _side(here, after, u, v)), turn > 0


def corner_round(points, k, r):
    """The round of corner k: g(u, v) that is FAR away from it (any angle between the two sides)."""
    here, sides, outside = upright_edge(points, k)
    before, after = points[k - 1], points[(k + 1) % len(points)]
    one, two = _unit(here, before), _unit(here, after)
    half = math.acos(max(-1.0, min(1.0, one[0] * two[0] + one[1] * two[1]))) / 2.0
    way = (one[0] + two[0], one[1] + two[1])
    length = math.hypot(*way)
    deep = r / math.sin(half)
    middle = (here[0] + way[0] / length * deep, here[1] + way[1] / length * deep)
    reach = r / math.tan(half)

    def zone(u, v):  # between the corner and the two places where the round meets the sides
        a = (u - here[0]) * one[0] + (v - here[1]) * one[1]
        b = (u - here[0]) * two[0] + (v - here[1]) * two[1]
        na, nb = sides(u, v)
        sign = 1.0 if outside else -1.0
        # inside the kite corner - touch point - middle - touch point
        return (a < reach) & (b < reach) & (na * sign > -1e-9) & (nb * sign > -1e-9)

    def g(u, v):
        away = np.hypot(u - middle[0], v - middle[1])
        if outside:
            return np.where(zone(u, v), r - away, FAR)
        return np.where(zone(u, v), away - r, -FAR)

    def near(u, v):
        """How far the round is, for places in front of it."""
        a = (u - here[0]) * one[0] + (v - here[1]) * one[1]
        b = (u - here[0]) * two[0] + (v - here[1]) * two[1]
        return np.where((a < reach) & (b < reach), np.hypot(u - middle[0], v - middle[1]) - r, FAR)

    def below(u, v, value, others=FAR):  # (as below_fill, at any angle, for the outline alone)
        a = (u - here[0]) * one[0] + (v - here[1]) * one[1]
        b = (u - here[0]) * two[0] + (v - here[1]) * two[1]
        side = np.maximum(*sides(u, v))
        deep = (value >= side - 1e-9) & (side > 0) & (a < reach) & (b < reach)
        return np.where(deep, np.maximum(value, np.minimum(np.hypot(u - middle[0], v - middle[1]) - r, others)), value)

    g.below, g.near = below, near
    return g, outside, reach


def corner_bevel(points, k, size):
    here, sides, outside = upright_edge(points, k)
    before, after = points[k - 1], points[(k + 1) % len(points)]
    one, two = _unit(here, before), _unit(here, after)
    a = (here[0] + one[0] * size, here[1] + one[1] * size)
    b = (here[0] + two[0] * size, here[1] + two[1] * size)

    def g(u, v):
        na, nb = sides(u, v)
        # the outline runs counterclockwise and now goes a > b: the part is on the left of it, at either kind of corner
        if outside:
            return np.where((na > -1e-9) & (nb > -1e-9), _side(a, b, u, v), FAR)
        return np.where((na < 1e-9) & (nb < 1e-9), _side(a, b, u, v), -FAR)

    def below(u, v, value, others=FAR):
        side = np.maximum(*sides(u, v))
        return np.where((value >= side - 1e-9) & (side > 0), np.maximum(value, np.minimum(_side(a, b, u, v), others)), value)

    g.below, g.near = below, lambda u, v: _to_stretch(a, b, u, v)
    return g, outside, size


def _to_stretch(a, b, u, v):
    """Distance to the stretch from a to b."""
    (x, y), length = _unit(a, b), math.hypot(b[0] - a[0], b[1] - a[1])
    along = np.clip((u - a[0]) * x + (v - a[1]) * y, 0.0, length)
    return np.hypot(u - a[0] - x * along, v - a[1] - y * along)


def but_corner(points, k, inside):
    """others(u, v) for corner k of an outline: the distance to all of it but that corner's own two sides. inside:
    {corner: (g, reach)} of the inside corners that are rounded or bevelled."""
    n, stretches = len(points), []
    for j in range(n):
        if j in (k, (k - 1) % n):
            continue
        a, b = points[j], points[(j + 1) % n]
        x, y = _unit(a, b)
        if j in inside:
            a = (a[0] + x * inside[j][1], a[1] + y * inside[j][1])
        if (j + 1) % n in inside:
            b = (b[0] - x * inside[(j + 1) % n][1], b[1] - y * inside[(j + 1) % n][1])
        if (b[0] - a[0]) * x + (b[1] - a[1]) * y > 1e-9:
            stretches.append((a, b))

    def others(u, v):
        found = [_to_stretch(a, b, u, v) for a, b in stretches] + [g.near(u, v) for j, (g, _r) in inside.items() if j != k]
        return np.min(found, axis=0) if found else FAR

    return others


def _unit(a, b):
    length = math.hypot(b[0] - a[0], b[1] - a[1])
    return (b[0] - a[0]) / length, (b[1] - a[1]) / length


# -- copies ----------------------------------------------------------------------------------------
def moved(g, back):
    """The same solid somewhere else; back(P): the points brought back to where it was made."""
    return lambda P: g(back(P))


def shift(by):
    by = np.asarray(by, float)
    return lambda P: P - by


def turn(axis, degrees):
    c, s = math.cos(math.radians(-degrees)), math.sin(math.radians(-degrees))
    i, j = {"X": (1, 2), "Y": (2, 0), "Z": (0, 1)}[axis]

    def back(P):
        Q = P.copy()
        Q[:, i], Q[:, j] = c * P[:, i] - s * P[:, j], s * P[:, i] + c * P[:, j]
        return Q

    return back


def flipped(plane):
    axis = AXES[plane][2]

    def back(P):
        Q = P.copy()
        Q[:, axis] = -Q[:, axis]
        return Q

    return back


def onto(g, P, rounds=4, h=1e-4):
    """The points moved onto the surface of g: those that get there and have inside and outside next to them (where
    two solids of a join touch, g is 0 as well, in the middle of the part)."""
    for _ in range(rounds):
        value = g(P)
        way = np.stack([(g(P + step) - g(P - step)) / (2 * h) for step in np.eye(3) * h], axis=1)
        long = np.maximum((way**2).sum(axis=1), 1e-9)
        P = P - way * (np.clip(value, -5, 5) / long)[:, None]
    P = P[np.abs(g(P)) < 1e-5]
    way = np.stack([(g(P + step) - g(P - step)) / (2 * h) for step in np.eye(3) * h], axis=1)
    way = 0.01 * way / np.maximum(np.sqrt((way**2).sum(axis=1)), 1e-9)[:, None]
    return P[(g(P + way) > 0.005) & (g(P - way) < -0.005)]


# -- volume ----------------------------------------------------------------------------------------
def volume(g, box, cells=1_000_000, seed=1, near=None):
    """(mm3, how far off it may be): one point by chance in each of about `cells` equal boxes. near: a list that gets
    the points close to the surface."""
    low, high = np.asarray(box[0], float), np.asarray(box[1], float)
    size = high - low
    edge = (size.prod() / cells) ** (1 / 3)
    count = np.maximum(8, np.ceil(size / edge)).astype(int)
    draw = np.random.default_rng(seed)
    step = size / count
    inside, mixed = 0, 0
    grid_y, grid_z = np.meshgrid(np.arange(count[1]), np.arange(count[2]), indexing="ij")
    base = np.stack([np.zeros(grid_y.size), grid_y.ravel(), grid_z.ravel()], axis=1)
    reach = float(np.linalg.norm(step))
    for start in range(0, count[0], 8):
        columns = range(start, min(count[0], start + 8))
        P = np.concatenate([base + (i, 0, 0) for i in columns])
        P = low + (P + draw.random(P.shape)) * step
        value = g(P)
        inside += int((value > 0).sum())
        close = np.abs(value) < reach
        mixed += int(close.sum())
        if near is not None:
            near.append(P[close])
    cell = float(step.prod())
    return inside * cell, 4.0 * 0.5 * math.sqrt(mixed) * cell + 1e-6
