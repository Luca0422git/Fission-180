# SPDX-License-Identifier: LGPL-2.1-or-later
"""Resizing a construction plane by dragging its edges (fission180/plane_resize.py): where
the four arrows stand and the square a drag gives. Plain Python."""

import unittest

from fission180 import plane_resize as pr

BOX = (58.0, 82.0, 48.0, 72.0)  # x0, x1, y0, y1 in the plane's own frame


class Grips(unittest.TestCase):
    def test_one_arrow_at_the_middle_of_each_edge_pointing_out(self):
        found = pr.sides(BOX)
        self.assertEqual(sorted(found), sorted(pr.SIDES))
        for side, (origin, direction, value) in found.items():
            x = origin[0] + direction[0] * value
            y = origin[1] + direction[1] * value
            want = {"x1": (82, 60), "x0": (58, 60), "y1": (70, 72), "y0": (70, 48)}[side]
            self.assertAlmostEqual(x, want[0])
            self.assertAlmostEqual(y, want[1])
            self.assertGreater(value, 0)

    def test_a_drag_moves_that_edge_and_the_opposite_one_stays(self):
        _o, _d, value = pr.sides(BOX)["x1"]
        self.assertEqual(pr.moved(BOX, "x1", value + 10), (58.0, 92.0, 48.0, 72.0))
        _o, _d, value = pr.sides(BOX)["x0"]
        self.assertEqual(pr.moved(BOX, "x0", value + 5), (53.0, 82.0, 48.0, 72.0))
        _o, _d, value = pr.sides(BOX)["y1"]
        self.assertEqual(pr.moved(BOX, "y1", value - 4), (58.0, 82.0, 48.0, 68.0))
        _o, _d, value = pr.sides(BOX)["y0"]
        self.assertEqual(pr.moved(BOX, "y0", value + 1), (58.0, 82.0, 47.0, 72.0))

    def test_never_thinner_than_the_least_side(self):
        x0, x1, _y0, _y1 = pr.moved(BOX, "x1", -100)
        self.assertAlmostEqual(x1 - x0, pr.MIN_SIDE)
        self.assertEqual(x0, 58.0)
        _x0, _x1, y0, y1 = pr.moved(BOX, "y0", -100)
        self.assertAlmostEqual(y1 - y0, pr.MIN_SIDE)
        self.assertEqual(y1, 72.0)


if __name__ == "__main__":
    unittest.main()
