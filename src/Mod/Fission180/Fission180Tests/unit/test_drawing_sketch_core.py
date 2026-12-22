# SPDX-License-Identifier: LGPL-2.1-or-later
"""DRAWING > CREATE > Create Sketch: the shapes (fission180/drawing_sketch_core.py)."""

import math
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))

from fission180 import drawing_sketch_core as core  # noqa: E402

SHAPES = [
    {"line": [0.0, 0.0, 30.0, 0.0]},
    {"rect": [10.0, 10.0, 20.0, 16.0]},
    {"circle": [40.0, 20.0, 5.0]},
    {"text": "ABC", "at": [0.0, 40.0], "size": 5.0},
]


def twice(p):
    """A view at (100, 50), scale 2, turned 90 degrees: (x, y) -> (100 - 2y, 50 + 2x)."""
    return (100.0 - 2.0 * p[1], 50.0 + 2.0 * p[0])


class Shapes(unittest.TestCase):
    def test_a_shape_is_checked(self):
        self.assertEqual(core.shape({"line": [0, 0, 3, 4]}), {"line": [0.0, 0.0, 3.0, 4.0]})
        self.assertEqual(core.shape({"text": "A", "at": [1, 2]})["size"], 3.5)
        for wrong, said in (
            ({}, "a line, a rect, a circle or a text"),
            ({"line": [0, 0, 1, 1], "circle": [0, 0, 1]}, "a line, a rect"),
            ({"line": [1, 1, 1, 1]}, "same point"),
            ({"line": [1, 1, 1]}, "4 numbers"),
            ({"rect": [0, 0, 10, 0]}, "opposite corner"),
            ({"circle": [0, 0, 0]}, "more than 0"),
            ({"circle": [0, 0, float("nan")]}, "3 numbers"),
            ({"text": "  ", "at": [0, 0]}, "Type the text"),
            ({"text": "A", "at": [0, 0], "size": 900}, "between 0.5 and 100"),
        ):
            with self.assertRaises(core.SketchError) as caught:
                core.shape(wrong)
            self.assertIn(said, str(caught.exception), wrong)

    def test_on_a_turned_view(self):
        line = core.prims_of(SHAPES[0], twice, 2.0)[0]
        self.assertEqual(line[:5], ("line", 100.0, 50.0, 100.0, 110.0))
        circle = core.prims_of(SHAPES[2], twice, 2.0)[0]
        self.assertEqual(circle[:4], ("circle", 60.0, 130.0, 10.0))
        rect = core.prims_of(SHAPES[1], twice, 2.0)[0]
        self.assertEqual(rect[1], [(80.0, 70.0), (80.0, 90.0), (68.0, 90.0), (68.0, 70.0)])
        text = core.prims_of(SHAPES[3], twice, 2.0)[0]
        self.assertEqual((text[3], text[6]), (5.0, 0.0))  # (its size and reading stay)

    def test_snaps(self):
        points = core.snaps(SHAPES)
        self.assertEqual(len(points), 2 + 4 + 1)
        self.assertEqual(core.snap(points, (29.0, 0.5), 2.0), (30.0, 0.0))
        self.assertIsNone(core.snap(points, (25.0, 0.5), 2.0))
        self.assertEqual(core.straightened((0, 0), (30.0, 0.8), 1.0), (30.0, 0))
        self.assertEqual(core.straightened((0, 0), (-0.8, 30.0), 1.0), (0, 30.0))
        self.assertEqual(core.straightened((0, 0), (30.0, 5.0), 1.0), (30.0, 5.0))
        self.assertEqual(core.straightened((0, 0), (0.5, 0.5), 1.0), (0.5, 0.5))

    def test_typed_width_and_height(self):
        corner = core.rect_corner
        self.assertEqual(corner((10.0, 10.0), (17.0, 4.0)), (17.0, 4.0))
        self.assertEqual(corner((10.0, 10.0), (17.0, 4.0), 20.0), (30.0, 4.0))
        self.assertEqual(corner((10.0, 10.0), (3.0, 4.0), 20.0, 8.0), (-10.0, 2.0))

    def test_moved(self):
        self.assertEqual(core.moved(SHAPES[0], 1, 2), {"line": [1.0, 2.0, 31.0, 2.0]})
        self.assertEqual(core.moved(SHAPES[2], 1, 2), {"circle": [41.0, 22.0, 5.0]})
        self.assertEqual(core.moved(SHAPES[3], 1, 2)["at"], [1.0, 42.0])
        self.assertEqual(SHAPES[0], {"line": [0.0, 0.0, 30.0, 0.0]})

    def test_distance(self):
        here = lambda p: tuple(p)  # noqa: E731
        d = [core.distance(core.prims_of(s, here, 1.0), (40.0, 26.0)) for s in SHAPES[:3]]
        self.assertAlmostEqual(d[0], math.hypot(10.0, 26.0))
        self.assertAlmostEqual(d[1], math.hypot(20.0, 10.0))
        self.assertAlmostEqual(d[2], 1.0)
        # the middle of a rectangle is not on it: the view under a large one can be clicked
        inside = core.distance(core.prims_of(SHAPES[1], here, 1.0), (15.0, 13.0))
        self.assertAlmostEqual(inside, 3.0)
        self.assertEqual(core.distance(core.prims_of(SHAPES[3], here, 1.0), (4.0, 40.0)), 0.0)

    def test_said(self):
        self.assertEqual(core.said(SHAPES + SHAPES[:1]), "2 lines, a rectangle, a circle, a text")
        self.assertEqual(core.said([]), "nothing")


if __name__ == "__main__":
    unittest.main()
