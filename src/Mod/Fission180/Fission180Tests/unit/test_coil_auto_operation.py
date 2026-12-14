# SPDX-License-Identifier: LGPL-2.1-or-later
"""coil.auto_operation asks base.isInside for fewer helix points (efficiency sweep S03-07):
points outside the part's exact box are not asked (they cannot be within the tolerance of
the part), and the count stops once the answer (cut / join) is known. The answer must be
the one the full count gave. Stand-in part and points, no FreeCAD needed."""

import importlib
import os
import random
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))


def _sync_package():
    """Point the fission180 package's submodule names at what sys.modules holds again (the
    stand-in imports of this test are gone)."""
    package = sys.modules.get("fission180")
    if package is None:
        return
    for name, value in list(vars(package).items()):
        if isinstance(value, types.ModuleType) and value.__name__ == "fission180." + name:
            current = sys.modules.get(value.__name__)
            if current is None:
                delattr(package, name)
            elif current is not value:
                setattr(package, name, current)


class FakeBox:
    def __init__(self, lo, hi):
        self.lo, self.hi = list(lo), list(hi)

    def enlarge(self, d):
        self.lo = [v - d for v in self.lo]
        self.hi = [v + d for v in self.hi]

    def isValid(self):
        return all(a <= b for a, b in zip(self.lo, self.hi))

    def isInside(self, p):
        return all(a <= v <= b for a, v, b in zip(self.lo, p, self.hi))


class FakePart:
    """A solid whose inside is a set of points, all inside its box (a valid solid)."""

    def __init__(self, inside, lo=(0, 0, 0), hi=(10, 10, 10), failing=(), box=True, gap=5.0):
        self.inside = set(inside)
        self.failing = set(failing)
        self.lo, self.hi, self.box, self.gap = lo, hi, box, gap
        self.Solids = [object()]
        self.asked = 0

    def isNull(self):
        return False

    def optimalBoundingBox(self, use_triangulation, use_tolerance):
        if not self.box:
            raise RuntimeError("no box")
        return FakeBox(self.lo, self.hi)

    def isInside(self, p, tolerance, check_face):
        self.asked += 1
        if p in self.failing:
            raise RuntimeError("classifier failed")
        return p in self.inside

    def distToShape(self, other):
        return (self.gap, None, None)


def old_auto_operation(coil, base, points):
    """auto_operation's choice as it was before (every point asked)."""
    inside = 0
    for p in points:
        try:
            if base.isInside(p, 1e-6, True):
                inside += 1
        except Exception:
            pass
    if inside > len(points) / 2.0:
        return "cut"
    if inside:
        return "join"
    out, inward, along = coil.section_extent({})
    gap = base.distToShape(None)[0]
    return "join" if gap <= max(out, inward, along / 2.0) + 1e-6 else "new_body"


class AutoOperation(unittest.TestCase):
    def setUp(self):
        self._saved = {
            name: sys.modules.get(name) for name in ("FreeCAD", "Part", "fission180.coil")
        }
        self._before = set(sys.modules)
        app = types.ModuleType("FreeCAD")
        app.__getattr__ = lambda name: (lambda *a, **k: None)
        sys.modules["FreeCAD"] = app
        part = types.ModuleType("Part")
        part.makePolygon = lambda points: None
        sys.modules["Part"] = part
        sys.modules.pop("fission180.coil", None)
        coil = importlib.import_module("fission180.coil")  # fresh, with the stand-ins

        self.coil = coil
        self.points = []
        coil.helix_points = lambda ref, options, count=None: list(self.points)
        coil.section_extent = lambda options: (1.0, 1.0, 2.0)

    def tearDown(self):
        for name in set(sys.modules) - self._before:
            del sys.modules[name]
        for name, module in self._saved.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module
        _sync_package()

    def answer(self, base):
        return self.coil.auto_operation(base, None, {})

    def test_same_answers_as_asking_every_point(self):
        rnd = random.Random(180)
        asked_old = asked_new = 0
        for case in range(400):
            n = 121
            # helix points: some in the part's box (0..10), some beside it
            self.points = [
                (rnd.uniform(-5, 15), rnd.uniform(-5, 15), rnd.uniform(0, 10)) for _ in range(n)
            ]
            in_box = [p for p in self.points if all(0 <= v <= 10 for v in p)]
            share = rnd.choice((0.0, 0.01, 0.3, 0.5, 0.51, 0.7, 1.0))
            inside = [p for p in in_box if rnd.random() < share]
            failing = [p for p in in_box if rnd.random() < 0.03]
            kwargs = dict(failing=failing, box=rnd.random() > 0.1, gap=rnd.choice((0.5, 1.0, 3.0)))
            old_base, new_base = FakePart(inside, **kwargs), FakePart(inside, **kwargs)
            want = old_auto_operation(self.coil, old_base, self.points)
            self.assertEqual(self.answer(new_base), want, "case %d" % case)
            self.assertLessEqual(new_base.asked, old_base.asked)
            asked_old += old_base.asked
            asked_new += new_base.asked
        self.assertLess(asked_new * 2, asked_old)

    def test_points_beside_the_part_are_not_asked(self):
        self.points = [(20.0 + i, 0.0, 0.0) for i in range(121)]
        base = FakePart([])
        self.assertEqual(self.answer(base), "new_body")
        self.assertEqual(base.asked, 0)

    def test_a_cut_stops_after_more_than_half(self):
        self.points = [(1.0, 1.0, i / 20.0) for i in range(121)]
        base = FakePart(self.points)
        self.assertEqual(self.answer(base), "cut")
        self.assertEqual(base.asked, 61)

    def test_a_join_stops_when_half_cannot_be_reached(self):
        self.points = [(1.0, 1.0, i / 20.0) for i in range(121)]
        base = FakePart(self.points[:3])
        self.assertEqual(self.answer(base), "join")
        self.assertEqual(base.asked, 64)  # 3 inside + 57 left <= 60.5 after the 64th point


if __name__ == "__main__":
    unittest.main()
