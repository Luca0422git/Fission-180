# SPDX-License-Identifier: LGPL-2.1-or-later
"""form_snap: Object Snap of Edit Form. Runs without FreeCAD."""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from fission180 import form_cage as fc  # noqa: E402
from fission180 import form_snap as fn  # noqa: E402
from fission180 import form_subdiv as fs  # noqa: E402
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


if __name__ == "__main__":
    unittest.main()
