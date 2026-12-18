# SPDX-License-Identifier: LGPL-2.1-or-later
"""sketch_spline_handle's pure part: which poles a fit point's tangent handle joins, which
knot to raise (docs/fission180/parity/sketch.md, "Spline tangent handles")."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from fission180 import sketch_spline_handle as sh  # noqa: E402

# the poles FreeCAD 1.1.4 gave the cubic through (0,0) (20,15) (40,0) (60,10) once the knot
# at (20, 15) was raised to multiplicity 2 (measured; parity/sketch.md)
POLES = [(0.0, 0.0), (6.95, 16.64), (13.48, 18.32), (26.52, 11.68), (38.88, -4.08), (52.78, -2.05), (60.0, 10.0)]


class Flanking(unittest.TestCase):
    def test_the_two_poles_on_the_tangent_either_side(self):
        self.assertEqual(sh.flanking_poles(POLES, (20.0, 15.0), tol=1e-2), (2, 3))

    def test_the_ends(self):
        self.assertEqual(sh.flanking_poles(POLES, (0.0, 0.0)), (0, 1))
        self.assertEqual(sh.flanking_poles(POLES, (60.0, 10.0)), (5, 6))

    def test_a_point_with_no_such_pair(self):
        self.assertIsNone(sh.flanking_poles(POLES, (40.0, 0.0)))

    def test_too_few_poles(self):
        self.assertIsNone(sh.flanking_poles([(0.0, 0.0)], (0.0, 0.0)))


class Knots(unittest.TestCase):
    def test_knot_at(self):
        knots = [0.0, 25.0, 50.0, 72.36]
        self.assertEqual(sh.knot_at(knots, 25.0), 1)
        self.assertIsNone(sh.knot_at(knots, 30.0))

    def test_raise_an_interior_simple_knot_of_a_cubic_by_one(self):
        self.assertEqual(sh.raise_by([4, 1, 1, 4], 1, 3), 1)

    def test_already_raised_or_an_end(self):
        self.assertEqual(sh.raise_by([4, 2, 1, 4], 1, 3), 0)
        self.assertEqual(sh.raise_by([4, 1, 1, 4], 0, 3), 0)
        self.assertEqual(sh.raise_by([4, 1, 1, 4], 3, 3), 0)
        self.assertEqual(sh.raise_by([4, 1, 1, 4], None, 3), 0)


if __name__ == "__main__":
    unittest.main()
