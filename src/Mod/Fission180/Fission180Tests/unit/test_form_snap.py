# SPDX-License-Identifier: LGPL-2.1-or-later
"""form_snap: Object Snap of Edit Form. Runs without FreeCAD."""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from fission180 import form_cage as fc  # noqa: E402
from fission180 import form_entries, form_modify  # noqa: E402, F401  (they fill form_tools.TOOLS)
from fission180 import form_snap as fn  # noqa: E402
from fission180 import form_subdiv as fs  # noqa: E402
from fission180 import form_tools as ft  # noqa: E402
from fission180.form_modify_shape import Triangles  # noqa: E402


def table(height):
    """A level square, 200 wide, facing up."""
    return Triangles([(-100, -100, height), (100, -100, height), (100, 100, height), (-100, 100, height)],
                     [(0, 1, 2), (0, 2, 3)])  # fmt: skip


class Snap(unittest.TestCase):
    def setUp(self):
        self.box = fc.box(20, 20, 20)
        self.at = {tuple(p): i for i, p in enumerate(self.box.points.round(6).tolist())}
        self.top = self.at[(0, 0, 10)]

    def surface(self, cage):
        return fs.Refined(cage, 1).points[: len(cage.points)]

    def test_the_surface_or_the_point_itself(self):
        cage, went = fn.snap(self.box, [self.top], [table(14)])
        self.assertEqual(went, 1)
        self.assertAlmostEqual(self.surface(cage)[self.top][2], 14, places=6)
        cage, _ = fn.snap(self.box, [self.top], [table(14)], "control")
        self.assertAlmostEqual(cage.points[self.top][2], 14, places=9)
        still = [i for i in range(len(self.box.points)) if i != self.top]
        np.testing.assert_allclose(cage.points[still], self.box.points[still], atol=1e-9)

    def test_the_nearest_body_and_the_offset(self):
        cage, _ = fn.snap(self.box, [self.top], [table(40), table(14)], "control", 1.5)
        self.assertAlmostEqual(cage.points[self.top][2], 15.5, places=9)

    def test_along_the_view(self):
        slanted = (1, 0, -1)
        cage, _ = fn.snap(self.box, [self.top], [table(4), table(-40)], "control", 0.0, slanted)
        np.testing.assert_allclose(cage.points[self.top], (6, 0, 4), atol=1e-9)
        cage, went = fn.snap(self.box, [self.top], [table(4)], "control", 0.0, (1, 0, 0))
        self.assertEqual((went, cage is self.box), (0, True))

    def test_the_other_side_follows(self):
        self.box.symmetry = [{"kind": "mirror", "origin": [0, 0, 0], "normal": [1, 0, 0], "on": [[10, 0, 0]]}]
        one, other = self.at[(10, 10, 10)], self.at[(-10, 10, 10)]
        cage, _ = fn.snap(self.box, [one], [table(14)], "control")
        self.assertAlmostEqual(cage.points[one][2], 14, places=9)
        self.assertAlmostEqual(cage.points[other][2], 14, places=9)

    def test_nothing_in_sight(self):
        with self.assertRaisesRegex(fc.FormError, "no other body in sight"):
            fn.snap(self.box, [self.top], [])


class NewPoints(unittest.TestCase):
    """Face, Insert Edge, Subdivide and Insert Point: Object Snap sets the points they add on the bodies."""

    def setUp(self):
        self.box = fc.box(20, 20, 20)
        self.top = [i for i, f in enumerate(self.box.faces) if all(self.box.points[p][2] > 9 for p in f)]
        self.context = ft.Context()
        self.old, fn.targets_in_sight = fn.targets_in_sight, lambda _context: [table(14)]

    def tearDown(self):
        fn.targets_in_sight = self.old

    def ran(self, key, cage, picks, **values):
        return ft.TOOLS[key](cage, picks, dict(values, object_snap=True), self.context)[0]

    def heights(self, cage, first):
        return fs.Refined(cage, 1).points[first : len(cage.points), 2]

    def test_each_tool(self):
        n = len(self.box.points)
        face = self.box.faces[self.top[0]]
        edges = [fc.edge(face[0], face[1]), fc.edge(face[2], face[3])]
        for key, picks in (("Subdivide", {"faces": self.top[:1]}), ("InsertEdge", {"edges": edges[:1]}),
                           ("InsertPoint", {"edges": edges})):  # fmt: skip
            with self.subTest(key):
                cage = self.ran(key, self.box, picks)
                self.assertGreater(len(cage.points), n)
                np.testing.assert_allclose(self.heights(cage, n), 14, atol=1e-5)
                np.testing.assert_allclose(cage.points[:n], self.box.points, atol=1e-9)
                self.context.kind = "control"
                cage = self.ran(key, self.box, picks, snap_offset=1.5)
                np.testing.assert_allclose(cage.points[n:, 2], 15.5, atol=1e-9)
                self.context.kind = "surface"

    def test_a_face_over_a_body(self):
        corners = [(0, 0, 14), (10, 0, 14), (10, 10, 13), (0, 10, 15)]
        cage = self.ran("Face", fc.Cage(np.zeros((0, 3)), []), {"placed": {"corners": corners}})
        np.testing.assert_allclose(self.heights(cage, 0), 14, atol=1e-5)

    def test_both_sides_of_a_symmetry(self):
        self.box.symmetry = [{"kind": "mirror", "origin": [0, 0, 0], "normal": [1, 0, 0], "on": [[10, 0, 0]]}]
        right = next(i for i in self.top if min(self.box.points[p][0] for p in self.box.faces[i]) > -1e-9)
        n = len(self.box.points)
        cage = self.ran("Subdivide", self.box, {"faces": [right]})
        self.assertGreaterEqual(len(cage.points), n + 2)
        np.testing.assert_allclose(self.heights(cage, n), 14, atol=1e-5)
        self.assertEqual(len(cage.symmetry), 1)

    def test_off_nothing_changes_and_no_body_is_said(self):
        same = ft.TOOLS["Subdivide"](self.box, {"faces": self.top[:1]}, {}, self.context)[0]
        self.assertAlmostEqual(same.points[-1][2], 10, places=9)
        fn.targets_in_sight = lambda _context: []
        with self.assertRaisesRegex(fc.FormError, "no other body in sight"):
            self.ran("Subdivide", self.box, {"faces": self.top[:1]})


if __name__ == "__main__":
    unittest.main()
