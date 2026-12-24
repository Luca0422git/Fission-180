# SPDX-License-Identifier: LGPL-2.1-or-later
"""fission180/shape_print.py without FreeCAD: where a shape's corners are, in six numbers."""

import math
import random
import types
import unittest

from fission180 import shape_print


def shape(points):
    corners = [types.SimpleNamespace(Point=types.SimpleNamespace(x=x, y=y, z=z)) for x, y, z in points]
    return types.SimpleNamespace(Vertexes=corners)


def ring(count, turn, radius=30.0, z=(0.0, 10.0)):
    steps = [math.radians(turn + 360.0 * i / count) for i in range(count)]
    return [(50 + radius * math.cos(a), 50 + radius * math.sin(a), h) for a in steps for h in z]


class Marks(unittest.TestCase):
    def test_a_ring_of_corners_turned(self):
        for count in (2, 3, 4, 5, 6, 8, 12, 24, 60, 120):
            for turn in (0.01, 1, 180.0 / count, 90.0 / count):
                self.assertNotEqual(shape_print.marks(shape(ring(count, 0))), shape_print.marks(shape(ring(count, turn))), (count, turn))
                self.assertFalse(shape_print.alike(shape(ring(count, 0)), shape(ring(count, turn))))

    def test_one_corner_of_many_moved_a_little(self):
        dice = random.Random(3)
        points = [tuple(dice.uniform(-300, 300) for _ in range(3)) for _ in range(5000)]
        for axis in range(3):
            moved = [list(p) for p in points]
            moved[17][axis] += 0.002
            self.assertNotEqual(shape_print.marks(shape(points)), shape_print.marks(shape(moved)))

    def test_order_and_rounding_noise_are_no_change(self):
        dice, flips = random.Random(5), 0
        for _ in range(60):
            points = [tuple(round(dice.uniform(-200, 200), 2) for _ in range(3)) for _ in range(300)]
            noisy = [tuple(c + dice.uniform(-1e-12, 1e-12) for c in p) for p in points]
            dice.shuffle(noisy)
            flips += shape_print.marks(shape(points)) != shape_print.marks(shape(noisy))
            self.assertTrue(shape_print.alike(shape(points), shape(noisy)))
        self.assertEqual(flips, 0)

    def test_what_cannot_be_read(self):
        self.assertEqual(shape_print.marks(None), ["?"])
        self.assertFalse(shape_print.alike(None, shape([])))


class Kept(unittest.TestCase):
    def test_compared_with_what_older_versions_kept(self):
        now = shape_print.joined("abc", "m1")
        self.assertTrue(shape_print.same(now, now))
        self.assertTrue(shape_print.same("abc", now))
        self.assertFalse(shape_print.same("abd", now))
        self.assertFalse(shape_print.same(shape_print.joined("abc", "m2"), now))
        for nothing in (None, "", 5):
            self.assertFalse(shape_print.same(nothing, now))

    def test_caught_up_only_where_it_is_right(self):
        now = shape_print.joined("abc", "m1")
        self.assertEqual(shape_print.catch_up("abc", now), now)
        self.assertIsNone(shape_print.catch_up(now, now))
        self.assertIsNone(shape_print.catch_up("abd", now))
        self.assertIsNone(shape_print.catch_up(shape_print.joined("abc", "m2"), now))


if __name__ == "__main__":
    unittest.main()
