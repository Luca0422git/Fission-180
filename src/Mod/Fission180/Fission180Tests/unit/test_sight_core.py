# SPDX-License-Identifier: LGPL-2.1-or-later
"""sight_core: the nearest triangle in front of each place, against values worked out by hand."""

import unittest

import numpy as np

from fission180 import sight_core

# a triangle over (0, 0), (10, 0), (0, 10) on the screen
FLAT = [[(0.0, 0.0), (10.0, 0.0), (0.0, 10.0)]]


def nearest(places, corners, depths, perspective=False):
    far = sight_core.nearest(
        np.array(places, dtype=float), np.array(corners, dtype=float), np.array(depths, dtype=float), perspective
    )
    return far.round(9).tolist()  # (sums of thirds: the 16th digit is not what is asked)


class Nearest(unittest.TestCase):
    def test_inside_on_the_side_and_beside(self):
        far = nearest([(2, 2), (5, 5), (6, 6), (-1, 2)], FLAT, [(7, 7, 7)])
        self.assertEqual(far, [7.0, 7.0, float("inf"), float("inf")])

    def test_a_slope_is_followed(self):
        # 10 at x = 0, 20 at x = 10: halfway 15
        self.assertAlmostEqual(nearest([(5, 0)], FLAT, [(10, 20, 10)])[0], 15.0)

    def test_perspective_changes_by_one_over_the_distance(self):
        # halfway on the screen between 10 and 20 away: 1 / ((1/10 + 1/20) / 2) = 13.333
        self.assertAlmostEqual(nearest([(5, 0)], FLAT, [(10, 20, 10)], True)[0], 40.0 / 3.0, places=8)

    def test_the_nearest_of_several_whatever_the_order(self):
        self.assertEqual(nearest([(9, 0), (2, 2)], FLAT * 3, [(8, 8, 8), (3, 3, 3), (5, 5, 5)]), [3.0, 3.0])

    def test_seen_edge_on_hides_nothing(self):
        self.assertEqual(nearest([(5, 5)], [[(0, 0), (5, 5), (10, 10)]], [(1, 1, 1)]), [float("inf")])

    def test_many_in_pieces_are_the_same(self):
        rnd = np.random.default_rng(4)
        places = rnd.uniform(0, 100, (300, 2))
        corners = rnd.uniform(0, 100, (200, 1, 2)) + rnd.uniform(-20, 20, (200, 3, 2))
        depths = rnd.uniform(1, 50, (200, 3))
        whole = sight_core.nearest(places, corners, depths, True)
        kept, sight_core.PAIRS = sight_core.PAIRS, 500
        try:
            pieces = sight_core.nearest(places, corners, depths, True)
        finally:
            sight_core.PAIRS = kept
        self.assertTrue(np.isfinite(whole).any())
        np.testing.assert_allclose(whole, pieces)

    def test_nothing_there(self):
        self.assertEqual(nearest([(1, 1)], np.zeros((0, 3, 2)), np.zeros((0, 3))), [float("inf")])


if __name__ == "__main__":
    unittest.main()
