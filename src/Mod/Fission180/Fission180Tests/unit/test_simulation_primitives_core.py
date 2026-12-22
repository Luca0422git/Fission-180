# SPDX-License-Identifier: LGPL-2.1-or-later
"""The smallest cylinder and sphere round points (fission180.simulation_primitives_core)."""

import math
import random
import unittest

from fission180 import simulation_primitives as primitives
from fission180 import simulation_primitives_core as core


def ring(radius, z=0.0, count=60, at=(0.0, 0.0)):
    return [
        (
            at[0] + radius * math.cos(2 * math.pi * i / count),
            at[1] + radius * math.sin(2 * math.pi * i / count),
            z,
        )
        for i in range(count)
    ]


class TestCircle(unittest.TestCase):
    def test_square_and_one_side(self):
        x, y, r = core.circle([(0, 0), (4, 0), (4, 4), (0, 4), (1, 2)])
        self.assertAlmostEqual((x, y, r)[0], 2.0)
        self.assertAlmostEqual(r, math.sqrt(8.0))
        self.assertEqual(core.circle([(3, 3)])[2], 0.0)
        self.assertAlmostEqual(core.circle([(0, 0), (1, 0), (6, 0)])[2], 3.0)

    def test_every_point_is_inside(self):
        rng = random.Random(7)
        points = [(rng.gauss(0, 3), rng.uniform(-5, 9)) for _ in range(800)]
        x, y, r = core.circle(points)
        away = [math.hypot(a - x, b - y) for a, b in points]
        self.assertLessEqual(max(away), r + 1e-6)
        self.assertGreaterEqual(sum(1 for d in away if d > r - 1e-6), 2)  # it touches some


class TestSolids(unittest.TestCase):
    def test_a_disc_with_an_ear_is_not_centred_on_its_box(self):
        """A ring of 10 mm and a point 14 mm out: the circle through (14, 0) and (-10, 0) has
        a diameter of 24 round (2, 0) and holds the ring's sides (sqrt(4 + 100) = 10.2)."""
        points = ring(10.0) + ring(10.0, 5.0) + [(14.0, 0.0, 0.0)]
        found = core.cylinder(points, [(0, 0, 1)])
        self.assertAlmostEqual(found["size"][0], 24.0, places=5)
        self.assertAlmostEqual(found["size"][1], 5.0, places=5)
        for got, want in zip(found["center"], (2.0, 0.0, 2.5)):
            self.assertAlmostEqual(got, want, places=5)

    def test_the_best_axis(self):
        lying = [(z, x, y) for x, y, z in ring(3.0) + ring(3.0, 40.0)]
        found = core.cylinder(lying, [(0, 0, 1), (1, 0, 0), (0, 1, 0)])
        self.assertAlmostEqual(abs(found["axis"][0]), 1.0)
        self.assertAlmostEqual(found["size"][0], 6.0, places=5)
        self.assertAlmostEqual(found["size"][1], 40.0, places=5)

    def test_sphere(self):
        corners = [(x, y, z) for x in (0, 2) for y in (0, 4) for z in (0, 4)]
        found = core.sphere(corners)
        self.assertAlmostEqual(found["size"][0], 6.0, delta=0.01)  # the box's diagonal
        for got, want in zip(found["center"], (1, 2, 2)):
            self.assertAlmostEqual(got, want, delta=0.01)


class TestRows(unittest.TestCase):
    def test_clean(self):
        rows = [
            {"bodies": ["Body"], "shape": "cylinder", "size": [12.0], "axis": "up"},
            {"bodies": [], "shape": "box"},
            {"bodies": ["Body"], "shape": "cone"},
            {"bodies": ["A", "B"], "shape": "box", "size": [1, 0, "3", 9]},
        ]
        self.assertEqual(
            primitives.clean(rows),
            [
                {"bodies": ["Body"], "shape": "cylinder", "axis": "auto", "size": [12.0, None]},
                {"bodies": ["A", "B"], "shape": "box", "axis": "auto", "size": [1.0, None, 3.0]},
            ],
        )

    def test_words(self):
        row = {"shape": "cylinder"}
        self.assertEqual(primitives.describe(["Bolt"], row), "Bolt as a cylinder")
        self.assertEqual(primitives.describe(["Bolt", "Nut", "W"], row), "Bolt and 2 more as a cylinder")


if __name__ == "__main__":
    unittest.main()
