# SPDX-License-Identifier: LGPL-2.1-or-later
"""Where outlines of lines and arcs come nearest (fission180/outline_core.py), against places
worked out by hand. Plain Python."""

import math
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180.outline_core import TURN, Arc, Line, contact, nearest  # noqa: E402


def points(shape, count=400):
    if isinstance(shape, Line):
        return [
            (
                shape.a[0] + (shape.b[0] - shape.a[0]) * i / count,
                shape.a[1] + (shape.b[1] - shape.a[1]) * i / count,
            )
            for i in range(count + 1)
        ]
    return [shape.at(shape.start + shape.sweep * i / count) for i in range(count + 1)]


class Nearest(unittest.TestCase):
    def test_by_hand(self):
        flat = Line((0, 0), (10, 0))
        self.assertAlmostEqual(nearest(flat, Arc((5, 8), 3, 0, TURN, True))[0], 5.0)
        self.assertAlmostEqual(nearest(flat, Line((13, 4), (20, 9)))[0], 5.0)
        self.assertAlmostEqual(
            nearest(Arc((0, 0), 2, 0, TURN, True), Arc((10, 0), 3, 0, TURN, True))[0], 5.0
        )
        # a pin of 3 in a hole of 5, 1 beside its middle: 1 to the wall
        far, spots = nearest(Arc((1, 0), 3, 0, TURN, True), Arc((0, 0), 5, 0, TURN, False))
        self.assertAlmostEqual(far, 1.0)
        self.assertAlmostEqual(spots[0][0][0], 4.0)
        self.assertEqual(len(nearest(flat, Line((2, 3), (8, 3)))[1]), 2)  # side by side

    def test_against_many_points(self):
        rnd = random.Random(7)

        def shape():
            p = (rnd.uniform(-10, 10), rnd.uniform(-10, 10))
            if rnd.random() < 0.5:
                return Line(p, (rnd.uniform(-10, 10), rnd.uniform(-10, 10)))
            return Arc(p, rnd.uniform(1, 6), rnd.uniform(-4, 4), rnd.uniform(0.3, TURN), True)

        for _ in range(150):
            one, other = shape(), shape()
            slow = min(
                math.hypot(p[0] - q[0], p[1] - q[1])
                for p in points(one, 120)
                for q in points(other, 120)
            )
            far = nearest(one, other)[0]
            self.assertLessEqual(far, slow + 1e-9)
            self.assertGreater(far, slow - 0.35)


class Contact(unittest.TestCase):
    """The material of a Line is on its left: (0, 0) -> (10, 0) is the lower side of a block, so
    its outside looks down."""

    def test_room_and_the_way(self):
        pin = Arc((5, -4), 3, 0, TURN, True)
        room, spots, sure = contact(pin, Line((0, 0), (10, 0)), 2.0)
        self.assertTrue(sure)
        self.assertAlmostEqual(room, 1.0)
        self.assertAlmostEqual(spots[0][2][1], 1.0)  # up, from the pin to the block
        self.assertIsNone(contact(pin, Line((0, 5), (10, 5)), 2.0))

    def test_a_little_too_deep(self):
        room, spots, sure = contact(Arc((5, -2.9), 3, 0, TURN, True), Line((0, 0), (10, 0)), 2.0)
        self.assertTrue(sure)
        self.assertAlmostEqual(room, -0.1)
        self.assertAlmostEqual(spots[0][2][1], 1.0)
        self.assertFalse(contact(Arc((5, -1), 3, 0, TURN, True), Line((0, 0), (10, 0)), 2.0)[2])

    def test_flat_on_flat_and_corner_on_corner(self):
        # the right side of a block (going up: material on the left) against a left side (going down)
        right, left = Line((0, 0), (0, 10)), Line((0, 12), (0, 2))
        room, spots, sure = contact(right, left, 1.0)
        self.assertTrue(sure)
        self.assertAlmostEqual(room, 0.0)
        self.assertAlmostEqual(spots[0][2][0], 1.0)
        # the top of the other block ends where its left side begins: it asks nothing here
        room, _spots, sure = contact(right, Line((9, 10), (0, 10)), 1.0)
        self.assertTrue(sure)
        self.assertGreater(room, -1e-9)

    def test_moved(self):
        c, s = math.cos(0.3), math.sin(0.3)
        for shape in (Line((1, 2), (4, 3)), Arc((1, 2), 3, 0.2, 1.1, False)):
            there = shape.moved(c, s, 5.0, -1.0)
            for p, q in zip(points(shape, 5), points(there, 5)):
                self.assertAlmostEqual(q[0], c * p[0] - s * p[1] + 5.0)
                self.assertAlmostEqual(q[1], s * p[0] + c * p[1] - 1.0)


if __name__ == "__main__":
    unittest.main()
