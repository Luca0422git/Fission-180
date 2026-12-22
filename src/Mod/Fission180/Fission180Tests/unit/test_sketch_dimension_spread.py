# SPDX-License-Identifier: LGPL-2.1-or-later
"""Sizes of circles round one centre are written apart (fission180/sketch_dimension_spread.py)."""

import math
import unittest
from types import SimpleNamespace as N

from fission180 import sketch_dimension_spread as spread


class Point:
    def __init__(self, x, y):
        self.x, self.y = x, y

    def __sub__(self, other):
        return Point(self.x - other.x, self.y - other.y)

    @property
    def Length(self):
        return math.hypot(self.x, self.y)


def circle(x=0.0, y=0.0):
    return N(TypeId="Part::GeomCircle", Center=Point(x, y))


def size(curve, angle=0.0, kind="Diameter"):
    return N(Type=kind, First=curve, LabelPosition=angle)


def sketch(circles, sizes):
    return N(Geometry=circles, Constraints=sizes)


class Spread(unittest.TestCase):
    def test_a_washer(self):
        self.assertEqual(spread.crowded(sketch([circle(), circle()], [size(0), size(1)]), {1}), [(1, 45.0)])

    def test_three_round_one_centre(self):
        s = sketch([circle()] * 3, [size(0), size(1, math.radians(45)), size(2, 10, "Radius")])
        self.assertEqual(spread.crowded(s, {2}), [(2, -45.0)])  # (10: FreeCAD's "not set", to the right)

    def test_other_centres_and_one_alone_stay(self):
        self.assertEqual(spread.crowded(sketch([circle(), circle(50)], [size(0), size(1)]), {1}), [])
        self.assertEqual(spread.crowded(sketch([circle()], [size(0)]), {0}), [])

    def test_one_put_aside_by_hand_leaves_room(self):
        s = sketch([circle(), circle()], [size(0, math.radians(90)), size(1)])
        self.assertEqual(spread.crowded(s, {1}), [])

    def test_two_made_at_once(self):
        self.assertEqual(spread.crowded(sketch([circle(), circle()], [size(0), size(1)]), {0, 1}), [(1, 45.0)])

    def test_all_sides_full(self):
        self.assertIsNone(spread.free_side(list(spread.SIDES)))


if __name__ == "__main__":
    unittest.main()
