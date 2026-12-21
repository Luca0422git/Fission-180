# SPDX-License-Identifier: LGPL-2.1-or-later
"""The spacing of a sketch's adaptive grid in VR (fission180/vr_grid_core.py)."""

import unittest

from fission180 import vr_grid_core as core


class Spacing(unittest.TestCase):
    def test_true_size_has_lines_every_10_mm(self):
        self.assertEqual(core.spacing(1.0, 10.0, 5), 10.0)

    def test_follows_the_zoom(self):
        self.assertAlmostEqual(core.spacing(5.0, 10.0, 5), 2.0)
        self.assertAlmostEqual(core.spacing(0.2, 10.0, 5), 50.0)

    def test_lines_are_never_too_close_or_too_far(self):
        for scale in (0.02, 0.05, 0.3, 0.9, 1.0, 1.7, 4.0, 13.0, 50.0):
            for sub in (2, 5, 10):
                gap = core.spacing(scale, 10.0, sub) * scale / 1000.0
                self.assertGreaterEqual(gap, core.GAP_MIN_M * (1.0 - 1e-6))
                self.assertLess(gap, core.GAP_MIN_M * sub * (1.0 + 1e-6))

    def test_the_grid_shown_holds_near_the_limit(self):
        self.assertEqual(core.spacing(0.95, 10.0, 5, shown=10.0), 10.0)
        self.assertEqual(core.spacing(0.95, 10.0, 5), 50.0)
        self.assertEqual(core.spacing(0.7, 10.0, 5, shown=10.0), 50.0)

    def test_a_spacing_of_another_grid_is_not_kept(self):
        self.assertAlmostEqual(core.spacing(1.0, 25.4 / 2, 5, shown=10.0), 12.7)

    def test_numbers_that_make_no_sense(self):
        for scale, base in ((0.0, 10.0), (-1.0, 10.0), (1.0, 0.0), (float("nan"), 10.0), (1.0, float("inf"))):
            self.assertIsNone(core.spacing(scale, base, 5))

    def test_the_camera_gives_freecads_own_sum_the_spacing(self):
        import math

        for step in (0.4, 2.0, 10.0, 50.0):
            span = core.camera_span(step, 1538, 770, 15)
            count = 1538 // 15
            exponent = 1 + math.floor(math.log(span / count / 10.0) / math.log(5))
            self.assertAlmostEqual(10.0 * 5**exponent, step)
        self.assertIsNone(core.camera_span(10.0, 5, 5, 15))


if __name__ == "__main__":
    unittest.main()
