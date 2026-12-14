# SPDX-License-Identifier: LGPL-2.1-or-later
"""The repair of Coincidents on a full circle's "start" (fission180/sketch_fix.py), with a fake
sketch (no FreeCAD): the same bad constraints are found as before, and the sketch's curves are
read once, not twice for every Coincident (S13-02: it runs after every change in an open sketch,
and each read copies every curve of the sketch)."""

import os
import random
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from fission180 import sketch_fix  # noqa: E402


class Curve:
    def __init__(self, type_id, periodic=False):
        self.TypeId, self.periodic = type_id, periodic

    def isPeriodic(self):
        return self.periodic


class Constraint:
    def __init__(self, kind, first, first_pos, second, second_pos):
        self.Type, self.First, self.FirstPos = kind, first, first_pos
        self.Second, self.SecondPos = second, second_pos


class Sketch:
    """Geometry is copied at every read, as FreeCAD's PropertyGeometryList does."""

    def __init__(self, curves, constraints):
        self._curves, self.Constraints = curves, constraints
        self.reads = 0

    @property
    def Geometry(self):
        self.reads += 1
        return [Curve(c.TypeId, c.periodic) for c in self._curves]


def old_bad_coincidences(sketch):  # sketch_fix.bad_coincidences before S13-02
    def closed(geo_id):
        if geo_id < 0 or geo_id >= len(sketch.Geometry):
            return False
        geometry = sketch.Geometry[geo_id]
        if geometry.TypeId in sketch_fix.CLOSED_CURVES:
            return True
        return geometry.TypeId == "Part::GeomBSplineCurve" and geometry.isPeriodic()

    found = []
    for index, c in enumerate(sketch.Constraints):
        if c.Type != "Coincident":
            continue
        if c.SecondPos in (1, 2) and closed(c.Second):
            found.append((index, c.First, c.FirstPos, c.Second))
        elif c.FirstPos in (1, 2) and closed(c.First):
            found.append((index, c.Second, c.SecondPos, c.First))
    return found


KINDS = (
    ("Part::GeomLineSegment", False),
    ("Part::GeomCircle", False),
    ("Part::GeomEllipse", False),
    ("Part::GeomArcOfCircle", False),
    ("Part::GeomBSplineCurve", True),
    ("Part::GeomBSplineCurve", False),
)


class BadCoincidences(unittest.TestCase):
    def test_the_same_constraints_found_and_curves_read_once(self):
        rng = random.Random(13)
        found_any = 0
        for _ in range(300):
            curves = [Curve(*rng.choice(KINDS)) for _i in range(rng.randint(0, 12))]
            constraints = []
            for _i in range(rng.randint(0, 25)):
                kind = rng.choice(("Coincident", "Coincident", "PointOnObject", "Tangent"))
                constraints.append(
                    Constraint(
                        kind,
                        rng.randint(-3, len(curves) + 1),
                        rng.randint(0, 3),
                        rng.randint(-3, len(curves) + 1),
                        rng.randint(0, 3),
                    )
                )
            sketch = Sketch(curves, constraints)
            want = old_bad_coincidences(sketch)
            sketch.reads = 0
            self.assertEqual(sketch_fix.bad_coincidences(sketch), want)
            coincident = any(c.Type == "Coincident" for c in constraints)
            self.assertEqual(sketch.reads, 1 if coincident else 0)
            found_any += bool(want)
        self.assertGreater(found_any, 20)

    def test_the_trimmed_circle_case(self):
        # a line cut where it crosses a circle at 0 degrees: Coincident with the circle's start
        sketch = Sketch(
            [Curve("Part::GeomLineSegment"), Curve("Part::GeomCircle")],
            [Constraint("Coincident", 0, 1, 1, 1), Constraint("Coincident", 0, 2, 1, 3)],
        )
        self.assertEqual(sketch_fix.bad_coincidences(sketch), [(0, 0, 1, 1)])


if __name__ == "__main__":
    unittest.main()
