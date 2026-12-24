# SPDX-License-Identifier: LGPL-2.1-or-later
"""Where the curves of a sketch cross, touch and end on each other, so that each stretch between two such places can be
looked at once: it is an outline of the area all along, or nowhere (no Qt)."""

import math

import Part
from FreeCAD import Base

ON = 1e-6  # mm: a point lies on a curve
SHORT = 1e-3  # mm: a stretch shorter than this is not looked at


def meet(a, b):
    """Where the lines or circles that two curves lie on meet: [(x, y)]; None when one of them is another curve. (Worked
    out here: OpenCASCADE finds no crossing for some pairs of whole circles.)"""
    if isinstance(a, Part.LineSegment) and isinstance(b, Part.LineSegment):
        p, d, q, e = a.StartPoint, a.EndPoint - a.StartPoint, b.StartPoint, b.EndPoint - b.StartPoint
        across = d.x * e.y - d.y * e.x
        if abs(across) < 1e-9 * d.Length * e.Length:
            return []
        t = ((q.x - p.x) * e.y - (q.y - p.y) * e.x) / across
        return [(p.x + d.x * t, p.y + d.y * t)]
    rounds = [c for c in (a, b) if isinstance(c, (Part.Circle, Part.ArcOfCircle))]
    if len(rounds) == 2:
        c, d = a.Center, b.Center
        far = math.hypot(d.x - c.x, d.y - c.y)
        if far < 1e-9:
            return []
        along = (far * far + a.Radius**2 - b.Radius**2) / (2.0 * far)
        return _both(c.x, c.y, (d.x - c.x) / far, (d.y - c.y) / far, along, a.Radius)
    line = a if isinstance(a, Part.LineSegment) else b if isinstance(b, Part.LineSegment) else None
    if line is None or not rounds:
        return None
    p, d, c = line.StartPoint, line.EndPoint - line.StartPoint, rounds[0].Center
    nx, ny = -d.y / d.Length, d.x / d.Length
    return _both(c.x, c.y, nx, ny, (p.x - c.x) * nx + (p.y - c.y) * ny, rounds[0].Radius)


def _both(x, y, nx, ny, along, r):
    """The two points of a circle that lie `along` from its middle in a direction."""
    half = r * r - along * along
    if half < -2.0 * ON * r:
        return []
    half = math.sqrt(max(half, 0.0))
    return [(x + nx * along - ny * s, y + ny * along + nx * s) for s in ((half, -half) if half else (0.0,))]


def flat(curve):
    """The same curve for OpenCASCADE's plane geometry."""
    two, at = Part.Geom2d, Base.Vector2d
    if isinstance(curve, Part.LineSegment):
        a, b = curve.StartPoint, curve.EndPoint
        return two.Line2dSegment(at(a.x, a.y), at(b.x, b.y))
    if isinstance(curve, (Part.Circle, Part.ArcOfCircle)):
        whole = two.Circle2d(at(curve.Center.x, curve.Center.y), curve.Radius)
        if isinstance(curve, Part.Circle):
            return whole
        return two.ArcOfCircle2d(whole, curve.FirstParameter, curve.LastParameter)
    if not isinstance(curve, Part.BSplineCurve):
        curve = curve.toBSpline()
    out = two.BSplineCurve2d()
    out.buildFromPolesMultsKnots([at(p.x, p.y) for p in curve.getPoles()], curve.getMultiplicities(), curve.getKnots(),
                                 curve.isPeriodic(), curve.Degree, curve.getWeights())  # fmt: skip
    return out


class Crossings:
    """All curves of a sketch, sorted into squares."""

    def __init__(self, curves):
        self.rows = []
        for curve in curves:
            box = curve.toShape().BoundBox
            ends = [] if curve.isClosed() else [curve.StartPoint, curve.EndPoint]
            self.rows.append((curve, (box.XMin - ON, box.YMin - ON, box.XMax + ON, box.YMax + ON), ends))
        sides = sorted(max(b[2] - b[0], b[3] - b[1]) for _c, b, _e in self.rows)
        size = max((b[2] for _c, b, _e in self.rows), default=0) - min((b[0] for _c, b, _e in self.rows), default=0)
        high = max((b[3] for _c, b, _e in self.rows), default=0) - min((b[1] for _c, b, _e in self.rows), default=0)
        middle = sides[len(sides) // 2] if sides else 1.0
        self.size = max(middle, max(size, high) / 60.0, 1e-3)
        self.cells, self.flats = {}, {}
        for i, (_curve, box, _ends) in enumerate(self.rows):
            for cell in self._cells(box):
                self.cells.setdefault(cell, []).append(i)

    def _cells(self, box):
        s = self.size
        for i in range(math.floor(box[0] / s), math.floor(box[2] / s) + 1):
            for j in range(math.floor(box[1] / s), math.floor(box[3] / s) + 1):
                yield i, j

    def _flat(self, i):
        if i not in self.flats:
            self.flats[i] = flat(self.rows[i][0])
        return self.flats[i]

    def stretches(self, curve):
        """[(from, to)]: the parameters of a curve between the places where another one meets it."""
        box = curve.toShape().BoundBox
        box = (box.XMin - ON, box.YMin - ON, box.XMax + ON, box.YMax + ON)
        near = {i for cell in self._cells(box) for i in self.cells.get(cell, ())}
        first, last, own = curve.FirstParameter, curve.LastParameter, None
        cuts = {first, last}
        for i in near:
            other, there, ends = self.rows[i]
            if there[0] > box[2] or there[2] < box[0] or there[1] > box[3] or there[3] < box[1]:
                continue
            spots = meet(curve, other)
            if spots is None:
                own = own or flat(curve)
                spots = [(p.x, p.y) for p in own.intersectCC(self._flat(i))]
            for x, y in spots + [(p.x, p.y) for p in ends]:
                p = Base.Vector(x, y, 0)
                try:
                    u = curve.parameter(p)
                except Exception:  # (beside an arc: no point of it lies square to that place)
                    continue
                if first < u < last and (curve.value(u) - p).Length < 10 * ON:
                    cuts.add(u)
        cuts = sorted(cuts)
        pace = max(curve.length() / (last - first), 1e-9) if last > first else 1.0
        return [(a, b) for a, b in zip(cuts, cuts[1:]) if (b - a) * pace > SHORT]
