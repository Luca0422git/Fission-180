# SPDX-License-Identifier: LGPL-2.1-or-later
"""MANUFACTURE: the part of OpenCAMLib that FreeCAD's 3D Surface and Waterline use, on Fission 180's own answer to how low
a tool may go (manufacture_drop.py).

FreeCAD's two operations (Fission's 3D Parallel and 3D Contour) import a compiled library, `ocl`, which the Quest's and the
phone's app has not. They ask it one thing only: along lines and arcs, step by step, how low may the tool's tip go? install()
puts this module in the library's place where there is none; its names and its steps are the library's
(PathDropCutter::sample_span), so that the toolpath has the same points. No FreeCAD, no Qt (numpy; unit tested, and
compared with the library itself in headless/manufacture_ocl_check.py)."""

import math
import sys

from .i18n import tr
from .manufacture_drop import NONE, Drop, Part, np  # noqa: F401 (np: None without numpy)


def install():
    """"ocl" for FreeCAD's CAM: the real one where there is one. True when this module stands in for it."""
    for name in ("ocl", "opencamlib"):
        try:
            __import__(name)
            return sys.modules[name] is sys.modules[__name__]
        except ImportError:
            pass
    sys.modules["ocl"] = sys.modules[__name__]
    return True


class Point:
    def __init__(self, x=0.0, y=0.0, z=0.0):
        self.x, self.y, self.z = float(x), float(y), float(z)


CLPoint = Point  # (where the tip is; the library's also says what it touches there, which nobody asks)


class Line:
    def __init__(self, p1, p2):
        self.p1, self.p2 = p1, p2

    def length(self):
        return math.hypot(self.p2.x - self.p1.x, self.p2.y - self.p1.y)

    def at(self, share):
        a, b = self.p1, self.p2
        return a.x + (b.x - a.x) * share, a.y + (b.y - a.y) * share


class Arc:
    """`left`: counterclockwise from p1 to p2 round c."""

    def __init__(self, p1, p2, c, left):
        self.p1, self.p2, self.c, self.left = p1, p2, c, bool(left)
        self.radius = math.hypot(p1.x - c.x, p1.y - c.y)
        self.begin = math.atan2(p1.y - c.y, p1.x - c.x)
        turn = math.atan2(p2.y - c.y, p2.x - c.x) - self.begin
        turn = turn if self.left else -turn
        turn %= 2.0 * math.pi
        if 1.0 - math.cos(turn) < 1e-10:  # (the library's: from a point to itself it goes nowhere)
            turn = 0.0
        self.turn = turn

    def length(self):
        return self.radius * self.turn

    def at(self, share):
        if share in (0, 1):
            point = self.p2 if share else self.p1
            return point.x, point.y
        angle = self.begin + (self.turn if self.left else -self.turn) * share
        return self.c.x + self.radius * math.cos(angle), self.c.y + self.radius * math.sin(angle)


class Path:
    def __init__(self):
        self.spans = []

    def append(self, span):
        self.spans.append(span)


class Triangle:
    def __init__(self, a, b, c):
        self.corners = [(p.x, p.y, p.z) for p in (a, b, c)]


class STLSurf:
    def __init__(self):
        self.triangles, self._part, self._drops = [], None, {}

    def addTriangle(self, triangle):
        self.triangles.append(triangle.corners)
        self._part, self._drops = None, {}

    def size(self):
        return len(self.triangles)

    def rotate(self, x, y, z):
        """Turned about the X axis, then Y, then Z, in radians."""
        for i, angle in enumerate((x, y, z)):
            if angle:
                c, s, j, k = math.cos(angle), math.sin(angle), (i + 1) % 3, (i + 2) % 3
                for corners in self.triangles:
                    for n, p in enumerate(corners):
                        q = list(p)
                        q[j], q[k] = c * p[j] - s * p[k], s * p[j] + c * p[k]
                        corners[n] = tuple(q)
        self._part, self._drops = None, {}

    def drop(self, cutter):
        """How low `cutter` may go over it (None: there is nothing)."""
        key = (cutter.flat, cutter.corner)
        if key not in self._drops:
            if self._part is None and self.triangles:
                points = [p for corners in self.triangles for p in corners]
                self._part = Part(points, [(i, i + 1, i + 2) for i in range(0, len(points), 3)])
            self._drops[key] = Drop(self._part, *key) if self._part is not None else None
        return self._drops[key]


class _Cutter:
    def __init__(self, flat, corner, length):
        self.flat, self.corner, self.length = float(flat), float(corner), float(length)

    def getDiameter(self):
        return 2.0 * (self.flat + self.corner)

    def getRadius(self):
        return self.flat + self.corner

    def getLength(self):
        return self.length


def CylCutter(diameter, length=0.0):
    return _Cutter(diameter / 2.0, 0.0, length)


def BallCutter(diameter, length=0.0):
    return _Cutter(0.0, diameter / 2.0, length)


def BullCutter(diameter, corner, length=0.0):
    return _Cutter(diameter / 2.0 - corner, corner, length)


def ConeCutter(_diameter, _half_angle, _length=0.0):
    raise ValueError(tr("3D Parallel and 3D Contour cut with a flat, bull nose or ball end mill"))


class BatchDropCutter:
    """How low the tool may go over each point given, never lower than the point."""

    def __init__(self):
        self.surface = self.cutter = None
        self.points = []

    def setSTL(self, surface):
        self.surface = surface

    def setCutter(self, cutter):
        self.cutter = cutter

    def appendPoint(self, point):
        self.points.append(point)

    def run(self):
        drop = self.surface.drop(self.cutter)
        if drop is None or not self.points:
            return
        for point, z in zip(self.points, drop.over([(p.x, p.y) for p in self.points])):
            if z > NONE / 2 and z > point.z:
                point.z = float(z)

    def getCLPoints(self):
        return self.points


class PathDropCutter(BatchDropCutter):
    """The same along a path, a point every `sampling` mm or a little nearer, both its ends among them."""

    def __init__(self):
        super().__init__()
        self.lowest, self.sampling, self.path = 0.0, 0.1, None

    def setZ(self, z):
        self.lowest = float(z)

    def setSampling(self, sampling):
        self.sampling = float(sampling)

    def setPath(self, path):
        self.path = path

    def run(self):
        self.points = []
        for span in self.path.spans:
            steps = int(span.length() / self.sampling + 1)
            self.points += [Point(*span.at(i / steps), self.lowest) for i in range(steps + 1)]
        super().run()
