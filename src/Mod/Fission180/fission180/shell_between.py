# SPDX-License-Identifier: LGPL-2.1-or-later
"""The inside of a body that runs between two flat ends (a loft, a sweep), moved in by a wall.

OpenCASCADE's thick solid gives up on the best known one: a duct from a square to a circle (a
loft, then Shell with both ends taken away: a fan adapter). Its sides meet square at one end and
smoothly at the other, and no thickness works there, not 0.01 mm (2026-12-22). Each side alone
is moved in without trouble. So the inside is built here:

- the body: two flat, parallel ends and sides that each run from one end to the other;
- at a number of levels between the ends, each side moved in by the wall is cut by the level's
  plane (exact points: the surface's own point and normal, solved for the level), and the curves
  of neighbouring sides are trimmed where they meet;
- a loft through the levels' outlines is the inside. It is exact at every level, and all round where enough points of a
  curve are taken: 17 on a wall that goes nearly all round a part left it 0.015 mm off (random part 133 of seed 23,
  2027-01-01), so the further a side turns the more there are;
- where every side is flat or a cylinder and stands straight up on the ends, one outline of lines and arcs is pushed along
  the body instead: that is exact, and its faces are flat ones and cylinders again.

Only inside walls, and only where the sides lean in or out evenly enough for the curves to meet
(else None: the caller refuses as before; it also measures the wall that comes back). No Qt."""

import math

import FreeCAD as App

LEVELS = 13
SAMPLES = 17  # points on each side's curve at a level, at least
TURN = math.radians(6.0)  # and one for each of these that the side turns
MOST_SAMPLES = 61
MEET = 1e-6  # mm: neighbouring curves that end this close meet there
STEPS = 40  # of the solvers
PAST = 0.25  # of a side's width: how far past its edge its surface is followed to a corner


class _Side:
    """One side: its surface, which way is out, and its borders in order round the body."""

    def __init__(self, face, axis, foot):
        self.surface = face.Surface
        self.u0, self.u1, self.v0, self.v1 = face.ParameterRange
        u, v = (self.u0 + self.u1) / 2.0, (self.v0 + self.v1) / 2.0
        out = face.normalAt(u, v)
        self.sign = 1.0 if self.surface.normal(u, v).dot(out) > 0 else -1.0
        self.axis, self.foot = axis, foot
        low, high = self._height(self.surface.value(u, self.v0)), self._height(self.surface.value(u, self.v1))
        if abs(high - low) < 1e-9:
            raise ValueError("the side does not run along")  # no-tr
        self.rises = high > low
        self.span = abs(high - low)
        self.upright = self._stands_up(type(self.surface).__name__)
        self.samples = min(MOST_SAMPLES, max(SAMPLES, int(self._turn(v) / TURN) + 2))

    def _stands_up(self, kind):
        """A flat side or a cylinder that runs straight along the body: its curve is the same line or arc everywhere."""
        if kind == "Plane":
            return abs(self.surface.Axis.dot(self.axis)) < 1e-9
        return kind == "Cylinder" and self.surface.Axis.cross(self.axis).Length < 1e-9

    def _turn(self, v):
        """How far round the side goes, in all."""
        ways = [self.surface.normal(self.u0 + (self.u1 - self.u0) * k / 24.0, v) for k in range(25)]
        return sum(one.getAngle(two) for one, two in zip(ways, ways[1:]))

    def _height(self, point):
        return (point - self.foot).dot(self.axis)

    def runs_along(self, length):
        """True when the surface's v goes from one end to the other at every u."""
        for k in (0.0, 0.3, 0.7, 1.0):
            u = self.u0 + (self.u1 - self.u0) * k
            ends = sorted(self._height(self.surface.value(u, v)) for v in (self.v0, self.v1))
            if abs(ends[0]) > 1e-4 or abs(ends[1] - length) > 1e-4:
                return False
        return True

    def moved(self, u, v, wall):
        return self.surface.value(u, v) - self.surface.normal(u, v) * (self.sign * wall)

    def at(self, u, height, wall):
        """The point of the side moved in, at parameter u, where it passes this height."""
        step = (self.v1 - self.v0) * 1e-5
        v = self.v0 + (self.v1 - self.v0) * (height if self.rises else self.span - height) / self.span
        for _i in range(STEPS):
            point = self.moved(u, v, wall)
            off = self._height(point) - height
            if abs(off) < 1e-10:
                return point
            slope = (self._height(self.moved(u, v + step, wall)) - self._height(point)) / step
            if abs(slope) < 1e-12:
                break
            v -= off / slope
            if abs(v - self.v0) > 3 * abs(self.v1 - self.v0):
                break
        point = self.moved(u, v, wall)
        if abs(self._height(point) - height) < 1e-8:
            return point
        raise ValueError("the moved side does not reach the level")  # no-tr


def _ends(solid):
    """(end, other end, axis from the first to the second, length) of the body, or None. Remembered for the last one:
    it does not depend on the wall, and the search for the thickest one asks at every try."""
    if not _LAST or not _LAST[0][0].isSame(solid):
        _LAST[:] = [(solid, _find_ends(solid))]
    return _LAST[0][1]


_LAST = []  # [(the last body, its ends)]


def _find_ends(solid):
    from . import flat_faces

    faces, best = solid.Faces, None
    both = len(solid.Edges) - (len(faces) - 2)  # (every side has one edge on each end and shares one with the next)
    flat = [
        (f, f.normalAt(*_middle(f)), len(f.Edges)) for f in faces if flat_faces.flat(f) and len(f.Wires) == 1
    ]  # fmt: skip
    for i, (a, na, edges) in enumerate(flat):
        for b, nb, others in flat[i + 1 :]:
            if edges + others != both or na.dot(nb) > -1 + 1e-9:
                continue
            length = (b.CenterOfMass - a.CenterOfMass).dot(nb)
            if length <= 1e-6:
                continue
            if best is None or a.Area + b.Area > best[0]:
                best = (a.Area + b.Area, a, b, nb, length)
    return best[1:] if best else None


def _middle(face):
    u0, u1, v0, v1 = face.ParameterRange
    return (u0 + u1) / 2.0, (v0 + v1) / 2.0


def _round(solid, foot_end, other):
    """[(side face, True when its u runs the way the outline goes)] in order round the body, or
    None when a side is anything but a strip between the two ends."""
    sides = [f for f in solid.Faces if not f.isSame(foot_end) and not f.isSame(other)]
    if len(sides) < 2 or any(len(f.Wires) != 1 or len(f.OuterWire.Edges) != 4 for f in sides):
        return None
    strips = []
    for face in sides:
        u0, u1, v0, _v1 = face.ParameterRange
        strips.append((face, face.valueAt(u0, v0), face.valueAt(u1, v0), face.valueAt(u0, _v1), face.valueAt(u1, _v1)))
    first = strips.pop(0)
    order, end, top = [(first[0], True)], first[2], first[4]
    while strips:
        for i, (face, a, b, at, bt) in enumerate(strips):
            low, high = (end - a).Length, (end - b).Length
            # (the v of a neighbour may run the other way: its corners are looked at both ways)
            if min(low, (top - a).Length) < 1e-4 and min((top - at).Length, (end - at).Length) < 1e-4:
                order.append((face, True))
                end, top = (b, bt) if low < 1e-4 else (bt, b)
                break
            if min(high, (top - b).Length) < 1e-4 and min((top - bt).Length, (end - bt).Length) < 1e-4:
                order.append((face, False))
                end, top = (a, at) if high < 1e-4 else (at, a)
                break
        else:
            return None
        strips.pop(i)
    closes = (end - first[1]).Length < 1e-4 or (end - first[3]).Length < 1e-4
    return order if closes else None


def _corner(one, u_one, other, u_other, height, wall, axis):
    """(u on `one`, u on `other`, the point) where the two moved curves meet at this level."""
    a, b = one.at(u_one, height, wall), other.at(u_other, height, wall)
    if (a - b).Length < MEET:
        return u_one, u_other, (a + b) * 0.5
    x = axis.cross(App.Vector(1, 0, 0) if abs(axis.x) < 0.9 else App.Vector(0, 1, 0)).normalize()
    y = axis.cross(x)
    wide_a, wide_b = one.u1 - one.u0, other.u1 - other.u0
    ha, hb = wide_a * 1e-5, wide_b * 1e-5
    ua, ub = u_one, u_other
    for _i in range(STEPS):
        gap = a - b
        if gap.Length < 1e-10:
            break
        da = (one.at(ua + ha, height, wall) - a) * (1.0 / ha)
        db = (other.at(ub + hb, height, wall) - b) * (1.0 / hb)
        a11, a12, a21, a22 = da.dot(x), -db.dot(x), da.dot(y), -db.dot(y)
        det = a11 * a22 - a12 * a21
        if abs(det) < 1e-14 * max(1e-9, da.Length * db.Length):
            break
        rx, ry = -gap.dot(x), -gap.dot(y)
        ua += max(-0.2 * wide_a, min(0.2 * wide_a, (rx * a22 - a12 * ry) / det))
        ub += max(-0.2 * wide_b, min(0.2 * wide_b, (a11 * ry - a21 * rx) / det))
        if not (-PAST <= (ua - one.u0) / wide_a <= 1 + PAST and -PAST <= (ub - other.u0) / wide_b <= 1 + PAST):
            raise ValueError("the moved sides do not meet")  # no-tr
        a, b = one.at(ua, height, wall), other.at(ub, height, wall)
    if (a - b).Length > MEET:
        raise ValueError("the moved sides do not meet")  # no-tr
    return ua, ub, (a + b) * 0.5


def _outline(sides, ways, height, wall, axis, exact=False):
    """The closed wire of the inside at this level; exact: of lines and arcs (every side stands upright)."""
    import Part

    count = len(sides)
    starts, stops, points = [None] * count, [None] * count, [None] * count
    for i in range(count):
        j = (i + 1) % count
        one, other = sides[i], sides[j]
        u_one = one.u1 if ways[i] else one.u0
        u_other = other.u0 if ways[j] else other.u1
        stops[i], starts[j], points[j] = _corner(one, u_one, other, u_other, height, wall, axis)
    edges = []
    for i, side in enumerate(sides):
        if (stops[i] - starts[i]) * (1 if ways[i] else -1) <= 1e-9:
            raise ValueError("nothing is left of a side")  # no-tr
        last = points[(i + 1) % count]
        if exact:
            middle = side.at((starts[i] + stops[i]) / 2.0, height, wall)
            flat = type(side.surface).__name__ == "Plane"
            edges.append(Part.makeLine(points[i], last) if flat else Part.Arc(points[i], middle, last).toShape())
            continue
        inner = [
            side.at(starts[i] + (stops[i] - starts[i]) * k / (side.samples - 1.0), height, wall)
            for k in range(1, side.samples - 1)
        ]
        curve = Part.BSplineCurve()
        curve.interpolate([points[i]] + inner + [last])
        edges.append(curve.toShape())
    wire = Part.Wire(edges)
    if not wire.isClosed():
        raise ValueError("the outline is not closed")  # no-tr
    return wire


def inside(solid, wall, openings=()):
    """The solid to take out of `solid` so that a wall of `wall` stays: up to an end that is one of
    `openings` (faces of the solid), one wall short of the others. None when the body is not of
    this kind, or its sides moved in do not meet."""
    import Part

    try:
        found = _ends(solid)
        if found is None:
            return None
        foot_end, other, axis, length = found
        around = _round(solid, foot_end, other)
        if around is None or not all(f.isSame(foot_end) or f.isSame(other) for f in openings):
            return None
        sides = [_Side(face, axis, foot_end.CenterOfMass) for face, _way in around]
        ways = [way for _face, way in around]
        if not all(side.runs_along(length) for side in sides):
            return None
        low = 0.0 if any(f.isSame(foot_end) for f in openings) else wall
        high = length - (0.0 if any(f.isSame(other) for f in openings) else wall)
        if high - low < 1e-3:
            return None
        if all(side.upright for side in sides):
            made = Part.Face(_outline(sides, ways, low, wall, axis, True)).extrude(axis * (high - low))
        else:
            wires = []
            for k in range(LEVELS):
                # (closer together at the ends, where the corners change most)
                share = (1.0 - math.cos(math.pi * k / (LEVELS - 1.0))) / 2.0
                wires.append(_outline(sides, ways, low + (high - low) * share, wall, axis))
            made = Part.makeLoft(wires, True, False)
        core = made.Solids[0] if made.Solids else None
        if core is None or not core.isValid():
            return None
        if core.Volume < 0:
            core.reverse()
        return core
    except Exception:
        return None


def shelled(solid, openings, wall):
    """`solid` with an inside wall, `openings` (its ends, one or both) taken away; None when it
    cannot be built this way."""
    core = inside(solid, wall, openings)
    if core is None:
        return None
    try:
        result = solid.cut(core)
        if len(result.Solids) != 1:
            return None
        left = result.Solids[0]
        if abs(left.Volume - (solid.Volume - core.Volume)) > 1e-4 * solid.Volume:
            return None
        return left
    except Exception:
        return None
