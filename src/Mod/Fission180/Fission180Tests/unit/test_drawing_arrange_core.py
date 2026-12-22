# SPDX-License-Identifier: LGPL-2.1-or-later
"""DIMENSIONS > Arrange Dimensions, the numbers (drawing_arrange_core), worked out by hand."""

import math
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from fission180 import drawing_arrange_core as core  # noqa: E402


def level(x0, x1, y, text_x=None):
    """A horizontal dimension of a part whose edge is at y = 100."""
    return {
        "kind": "line",
        "a": (x0, 100.0),
        "b": (x1, 100.0),
        "direction": (1.0, 0.0),
        "text": ((x0 + x1) / 2.0 if text_x is None else text_x, y),
    }


def upright(y0, y1, x):
    return {
        "kind": "line",
        "a": (200.0, y0),
        "b": (200.0, y1),
        "direction": (0.0, 1.0),
        "text": (x, (y0 + y1) / 2.0),
    }


def angle(a, b, text, radius, centre=(50.0, 50.0)):
    at = lambda deg, r: (  # noqa: E731
        centre[0] + r * math.cos(math.radians(deg)),
        centre[1] + r * math.sin(math.radians(deg)),
    )
    return {"kind": "angle", "center": centre, "a": at(a, 30), "b": at(b, 30), "text": at(text, radius)}


class Close(unittest.TestCase):
    def close(self, got, want):
        self.assertEqual(len(got), len(want))
        for g, w in zip(got, want):
            self.assertAlmostEqual(g[0], w[0], 6)
            self.assertAlmostEqual(g[1], w[1], 6)


class Stack(Close):
    def test_below_the_part_the_shortest_first(self):
        # base 20 long at y 92; the 80 (typed first) goes out to 76, the 50 stands at 84
        got = core.arrange(level(0, 20, 92), [level(0, 80, 90), level(0, 50, 60)], "stack", 8.0)
        self.close(got, [(40, 76), (25, 84)])

    def test_above_the_part_it_goes_up(self):
        got = core.arrange(level(0, 20, 110), [level(0, 50, 111)], "stack", 10.0)
        self.close(got, [(25, 120)])

    def test_the_other_side_comes_over_to_the_base(self):
        got = core.arrange(level(0, 20, 92), [level(0, 50, 130)], "stack", 8.0)
        self.close(got, [(25, 84)])

    def test_the_place_along_the_line_is_kept(self):
        got = core.arrange(level(0, 20, 92), [level(0, 50, 60, text_x=70)], "stack", 8.0)
        self.close(got, [(70, 84)])

    def test_upright_to_the_right(self):
        got = core.arrange(upright(0, 10, 206), [upright(0, 30, 250), upright(0, 20, 207)])
        self.close(got, [(222, 15), (214, 10)])

    def test_same_length_keeps_the_order_they_stand_in(self):
        got = core.arrange(level(0, 20, 92), [level(0, 50, 70), level(10, 60, 80)], "stack", 8.0)
        self.close(got, [(25, 76), (35, 84)])

    def test_slanted(self):
        # a line at 45 degrees through (0, 0): one step of 10 square to it is (7.07, -7.07)
        slant = lambda out: {  # noqa: E731
            "kind": "line",
            "a": (0.0, 0.0),
            "b": (40.0, 40.0),
            "direction": (1.0, 1.0),
            "text": (20 + out / math.sqrt(2), 20 - out / math.sqrt(2)),
        }
        got = core.arrange(slant(12), [slant(40)], "stack", 10.0)
        self.close(got, [(20 + 22 / math.sqrt(2), 20 - 22 / math.sqrt(2))])

    def test_a_line_drawn_the_other_way_is_parallel(self):
        other = level(0, 50, 60)
        other["direction"] = (-3.0, 0.0)
        self.close(core.arrange(level(0, 20, 92), [other], "stack", 8.0), [(25, 84)])


class Align(Close):
    def test_a_chain_comes_onto_one_line(self):
        got = core.arrange(level(0, 20, 92), [level(50, 80, 70), level(20, 50, 88)], "align")
        self.close(got, [(65, 92), (35, 92)])

    def test_overlapping_ones_are_refused(self):
        with self.assertRaises(core.ArrangeError) as said:
            core.arrange(level(0, 20, 92), [level(10, 50, 70)], "align")
        self.assertIn("Stack", str(said.exception))


class Angles(Close):
    def test_stack_the_smaller_angle_first(self):
        base = angle(0, 30, 15, 20)
        got = core.arrange(base, [angle(0, 90, 45, 21), angle(0, 60, 30, 60)], "stack", 8.0)
        want = [
            (50 + 36 * math.cos(math.radians(45)), 50 + 36 * math.sin(math.radians(45))),
            (50 + 28 * math.cos(math.radians(30)), 50 + 28 * math.sin(math.radians(30))),
        ]
        self.close(got, want)

    def test_align_puts_them_on_one_arc(self):
        got = core.arrange(angle(0, 30, 15, 20), [angle(30, 90, 60, 44)], "align")
        self.close(got, [(60.0, 50 + 20 * math.sin(math.radians(60)))])
        with self.assertRaises(core.ArrangeError):
            core.arrange(angle(0, 30, 15, 20), [angle(10, 90, 60, 44)], "align")

    def test_the_far_side_of_an_angle_sweeps_the_rest(self):
        start, width = core.sweep(angle(0, 30, 200, 20))
        self.assertAlmostEqual(start, 30.0)
        self.assertAlmostEqual(width, 330.0)

    def test_across_zero(self):
        start, width = core.sweep(angle(350, 20, 5, 20))
        self.assertAlmostEqual(start, 350.0)
        self.assertAlmostEqual(width, 30.0)


class Refused(unittest.TestCase):
    def test_what_does_not_belong_together(self):
        base = level(0, 20, 92)
        self.assertIn("parallel", core.fits(base, upright(0, 10, 206)))
        self.assertIn("angle", core.fits(base, angle(0, 30, 15, 20)))
        self.assertIn("corner", core.fits(angle(0, 30, 15, 20), angle(0, 30, 15, 20, (0, 0))))
        self.assertIsNone(core.fits(base, level(5, 9, 1)))
        with self.assertRaises(core.ArrangeError):
            core.arrange(base, [upright(0, 10, 206)])


if __name__ == "__main__":
    unittest.main()
