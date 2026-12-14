# SPDX-License-Identifier: LGPL-2.1-or-later
"""Press Pull's faster face bookkeeping (fission180/presspull_core.py) against the code before it,
without FreeCAD (fake faces and edges; the real parts: test_presspull_speed_freecad.py):

* Tangent Chain by edge hash codes (S10-04) finds the same faces in the same order;
* surfaces compared as plain numbers (S10-11) give the answers FreeCAD's Vector sums gave;
* a click reads the clicked face once, not once per face of the part (S10-12)."""

import math
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from fission180 import presspull_core as pp  # noqa: E402


class Vec:
    """FreeCAD's Base::Vector3d arithmetic (src/Base/Vector3D.cpp): x*x' + y*y' + z*z'."""

    def __init__(self, x, y, z):
        self.x, self.y, self.z = float(x), float(y), float(z)

    def dot(self, o):
        return (self.x * o.x) + (self.y * o.y) + (self.z * o.z)

    def __sub__(self, o):
        return Vec(self.x - o.x, self.y - o.y, self.z - o.z)

    def __add__(self, o):
        return Vec(self.x + o.x, self.y + o.y, self.z + o.z)

    def __mul__(self, f):
        return Vec(self.x * f, self.y * f, self.z * f)

    @property
    def Length(self):
        return math.sqrt((self.x * self.x) + (self.y * self.y) + (self.z * self.z))

    def getAngle(self, o):
        c = self.dot(o) / (self.Length * o.Length)
        return math.acos(max(-1.0, min(1.0, c)))


def old_same_info(ia, ib, tol=1e-6):  # presspull_core._same_info before S10-11
    kind = ia[0]
    if kind != ib[0]:
        return False
    if kind == "Plane":
        na, nb = ia[1], ib[1]
        if abs(abs(na.dot(nb)) - 1.0) > tol:
            return False
        return abs((ib[2] - ia[2]).dot(na)) < 1e-5
    if kind == "Cylinder":
        if abs(ia[3] - ib[3]) > 1e-5:
            return False
        if abs(abs(ia[1].dot(ib[1])) - 1.0) > tol:
            return False
        offset = ib[2] - ia[2]
        return (offset - ia[1] * offset.dot(ia[1])).Length < 1e-5
    if kind == "Sphere":
        return abs(ia[3] - ib[3]) < 1e-5 and (ib[2] - ia[2]).Length < 1e-5
    return False


def _as_floats(info):
    kind, axis, point, radius = info
    xyz = lambda v: None if v is None else (v.x, v.y, v.z)
    return (kind, xyz(axis), xyz(point), radius)


class SameSurfaceAsNumbers(unittest.TestCase):
    def _infos(self, rng):
        """Surfaces, many of them on or within a hair of each other's (the tolerances)."""
        found = []
        for _ in range(60):
            kind = rng.choice(("Plane", "Cylinder", "Sphere", "Toroid"))
            axis = Vec(rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1))
            axis = axis * (1.0 / axis.Length)
            point = Vec(rng.uniform(-50, 50), rng.uniform(-50, 50), rng.uniform(-50, 50))
            radius = rng.choice((2.0, 3.0, 3.0 + 1e-6, 5.0))
            base = (kind, axis if kind in ("Plane", "Cylinder") else None, point, radius)
            if kind == "Toroid":
                base = (kind, None, None, 0.0)
            found.append(base)
            for hair in (0.0, 1e-7, 4e-6, 1e-5, 3e-5):
                moved = point - axis * (rng.choice((-1, 1)) * hair) if base[1] else point
                tilt = Vec(axis.x + hair, axis.y, axis.z) if base[1] else None
                found.append((kind, base[1], moved, radius))
                if tilt is not None:
                    found.append((kind, tilt * (1.0 / tilt.Length), point, radius))
                    found.append((kind, axis * -1.0, point + axis * 7.0, radius))
        return found

    def test_the_same_answers_as_the_vector_sums(self):
        rng = random.Random(7)
        infos = self._infos(rng)
        floats = [_as_floats(i) for i in infos]
        hits = 0
        for i in range(len(infos)):
            for j in range(len(infos)):
                want = old_same_info(infos[i], infos[j])
                self.assertEqual(pp._same_info(floats[i], floats[j]), want, (infos[i], infos[j]))
                hits += want
        self.assertGreater(hits, len(infos))  # surfaces that are the same were compared too

    def test_surface_info_keeps_numbers(self):
        class Plane:
            Axis = Vec(0, 0, 1)
            Position = Vec(1, 2, 3)

        class Face:
            Surface = Plane()

        self.assertEqual(pp._surface_info(Face()), ("Plane", (0.0, 0.0, 1.0), (1.0, 2.0, 3.0), 0.0))


# -- fake faces and edges for Tangent Chain and picks ------------------------------------------------
class _TShape:
    def __init__(self, n):
        self.n = n


class Edge:
    """An edge wrapper as FreeCAD gives it: a new object each time, isSame by its TShape (the
    orientation does not count), hashCode equal for isSame edges."""

    FirstParameter = 0.0
    LastParameter = 1.0

    def __init__(self, tshape, reversed_=False):
        self.tshape, self.reversed = tshape, reversed_

    def isSame(self, other):
        return self.tshape is other.tshape

    def hashCode(self):
        return self.tshape.n % 7  # few codes: different edges share them (collisions)

    def valueAt(self, _u):
        return self.tshape


class Face:
    def __init__(self, name, edges, normals):
        self.name, self._edges, self.normals = name, edges, normals

    @property
    def Edges(self):
        return [Edge(t, r) for t, r in self._edges]


def old_tangent_chain(shape, names):  # presspull_core.tangent_chain before S10-04
    index = {"Face%d" % i: face for i, face in enumerate(shape.Faces, start=1)}
    found = list(names)
    queue = list(names)
    while queue:
        name = queue.pop(0)
        face = index[name]
        for other_name, other in index.items():
            if other_name in found:
                continue
            for edge in face.Edges:
                if not any(edge.isSame(e) for e in other.Edges):
                    continue
                mid = edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0)
                try:
                    a = pp._normal_near(face, mid)
                    b = pp._normal_near(other, mid)
                except Exception:
                    continue
                if a.getAngle(b) < math.radians(1.0):
                    found.append(other_name)
                    queue.append(other_name)
                    break
    return found


class TangentChain(unittest.TestCase):
    def setUp(self):
        self._normal_near = pp._normal_near

        def normal_near(face, point):
            normal = face.normals.get(point.n)
            if normal is None:
                raise ValueError("no normal there")  # (a point the face cannot project)
            return normal

        pp._normal_near = normal_near

    def tearDown(self):
        pp._normal_near = self._normal_near

    def _shape(self, rng, count):
        """Faces sharing edges at random, some joins smooth, some sharp, some unreadable;
        a seam (an edge twice in one face) and an edge shared by three faces."""
        edges = [_TShape(n) for n in range(count * 3)]
        faces = []
        for i in range(count):
            mine = rng.sample(edges, rng.randint(2, 5))
            if i % 5 == 0:
                mine.append(mine[0])  # a seam
            normals = {}
            for t in mine:
                pick = rng.random()
                if pick < 0.5:
                    normals[t.n] = Vec(0, 0, 1)
                elif pick < 0.9:
                    normals[t.n] = Vec(1, 0, rng.choice((0.0, 0.001, 0.1)))
            faces.append(Face("Face%d" % (i + 1), [(t, rng.random() < 0.5) for t in mine], normals))

        class Shape:
            Faces = faces

        return Shape()

    def test_same_faces_in_the_same_order(self):
        rng = random.Random(3)
        longest = 0
        for count in (2, 5, 12, 30):
            for _ in range(20):
                shape = self._shape(rng, count)
                names = ["Face%d" % (i + 1) for i in range(count)]
                for start in names:
                    chain = pp.tangent_chain(shape, [start])
                    self.assertEqual(chain, old_tangent_chain(shape, [start]))
                    longest = max(longest, len(chain))
                pair = rng.sample(names, 2)
                self.assertEqual(pp.tangent_chain(shape, pair), old_tangent_chain(shape, pair))
        self.assertGreater(longest, 5)  # long smooth runs were walked, not only single faces


# -- picks -----------------------------------------------------------------------------------------
_SURFACES = {}  # kind -> a class named like FreeCAD's (Plane, Cylinder)


class Counted:
    """A face whose Surface, Area and CenterOfMass reads are counted."""

    def __init__(self, tshape, kind, area, center, info):
        self.tshape, self.kind, self.area, self.center, self.info = tshape, kind, area, center, info
        self.reads = 0

    def isSame(self, other):
        return self.tshape is other.tshape

    @property
    def Surface(self):
        self.reads += 1
        surface = _SURFACES.setdefault(self.kind, type(self.kind, (), {}))()
        axis, point, radius = self.info
        surface.Axis, surface.Position, surface.Center, surface.Radius = axis, point, point, radius
        return surface

    @property
    def Area(self):
        self.reads += 1
        return self.area

    @property
    def CenterOfMass(self):
        self.reads += 1
        return self.center


class Picks(unittest.TestCase):
    def _faces(self, rng, count):
        found = []
        for i in range(count):
            kind = rng.choice(("Plane", "Cylinder"))
            axis = rng.choice((Vec(0, 0, 1), Vec(1, 0, 0)))
            point = Vec(0, 0, rng.choice((0.0, 10.0, 20.0)))
            center = Vec(rng.randint(0, 3), 0, rng.randint(0, 3))
            area = rng.choice((10.0, 20.0, 20.0 + 1e-9))
            found.append(Counted(_TShape(i), kind, area, center, (axis, point, 2.0)))
        return found

    def test_the_same_face_and_the_picked_face_read_once(self):
        rng = random.Random(11)
        on_face = pp._on_face
        pp._on_face = lambda face, point, tol=1e-5: point is face.center
        try:
            for _ in range(200):
                faces = self._faces(rng, 15)

                class Base:
                    Faces = faces

                picked = rng.choice(faces + self._faces(rng, 3))
                if rng.random() < 0.5:  # a face of the preview: the same place, a new face
                    picked = Counted(
                        _TShape(-1), picked.kind, picked.area, picked.center, picked.info
                    )
                point = rng.choice((None, picked.center, Vec(9, 9, 9)))
                picked.reads = 0
                got = pp.match_pick(Base(), picked, point)
                self.assertLessEqual(picked.reads, 4)  # its Surface, Area, centre, surface info
                self.assertEqual(got, self._old_match_pick(faces, picked, point))
        finally:
            pp._on_face = on_face

    @staticmethod
    def _old_match_pick(faces, picked, point):
        def same_face(a, b, tol=1e-6):
            if a.isSame(b):
                return True
            if type(a.Surface) is not type(b.Surface):
                return False
            if abs(a.Area - b.Area) > tol * max(1.0, a.Area):
                return False
            return (a.CenterOfMass - b.CenterOfMass).Length < 1e-5

        def info(face):
            surface = face.Surface
            kind = type(surface).__name__
            if kind == "Plane":
                return (kind, surface.Axis, surface.Position, 0.0)
            return (kind, surface.Axis, surface.Center, surface.Radius)

        for i, face in enumerate(faces, start=1):
            if same_face(face, picked):
                return "Face%d" % i
        candidates = [
            ("Face%d" % i, f)
            for i, f in enumerate(faces, start=1)
            if old_same_info(info(f), info(picked))
        ]
        if point is not None:
            for name, face in candidates:
                if point is face.center:
                    return name
        return candidates[0][0] if candidates else None


if __name__ == "__main__":
    unittest.main()
