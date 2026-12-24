# SPDX-License-Identifier: LGPL-2.1-or-later
"""The contact pressure shown on both sides of a contact (simulation_touch_core), without FreeCAD."""

import unittest

try:
    import numpy as np

    from fission180 import simulation_touch_core as touch
except ImportError:  # (no NumPy here)
    np = None

LOW = [(0, 0, 0), (4, 0, 0), (0, 4, 0), (4, 4, 0)]
TOP = [(0, 0, 0.001), (3, 0, 0.001), (0, 3, 0.001), (3, 3, 0.001), (40, 40, 0.001)]
PAIR = [([(0, 1, 2), (1, 3, 2)], [(4, 5, 6), (5, 7, 6), (5, 7, 8)])]


@unittest.skipIf(np is None, "NumPy is missing")
class Pressure(unittest.TestCase):
    def shown(self, own, top=TOP):
        return touch.pressure(np.array(LOW + list(top), dtype=float), own, PAIR)

    def test_each_side_carries_half(self):
        got = self.shown([5.0] * 9)
        self.assertAlmostEqual(got[0], 10.0)  # a corner over a corner
        np.testing.assert_allclose(got[4:8], 10.0)  # inside of the other side's faces

    def test_one_side_carries_it_all_and_both_show_it(self):
        got = self.shown([8.0] * 4 + [0.0] * 5)
        np.testing.assert_allclose(got[4:8], 8.0)
        np.testing.assert_allclose(got[:4], 8.0)

    def test_between_the_nodes_it_is_shared_out(self):
        got = self.shown([0.0, 4.0, 0.0, 4.0] + [0.0] * 5)
        np.testing.assert_allclose(got[4:8], [0.0, 3.0, 0.0, 3.0])

    def test_a_side_that_is_away_shows_nothing(self):
        away = [(x, y, 3.0) for x, y, _z in TOP]
        got = self.shown([8.0] * 4 + [0.0] * 5, away)
        np.testing.assert_allclose(got, [8.0] * 4 + [0.0] * 5)

    def test_nothing_pressed_and_no_faces(self):
        self.assertFalse(self.shown([0.0] * 9).any())
        self.assertFalse(self.shown([-3.0] * 9).any())
        got = touch.pressure(np.zeros((2, 3)), [1.0, 2.0], [([], [(0, 1, 1)])])
        np.testing.assert_allclose(got, [1.0, 2.0])

    def test_a_curved_face_becomes_four_flat_ones(self):
        self.assertEqual(len(touch.triangles([(0, 1, 2, 3, 4, 5)])), 4)
        corners = [t[0] for t in touch.triangles([(0, 1, 2, 3, 4, 5)])[:3]]
        self.assertIn(0, corners)

    def test_corners_of_curved_faces_follow_the_middles(self):
        got = touch.corners(np.array([1.0, 2.0, 0.0, 8.0, 6.0, 4.0, 9.0]), [(0, 1, 2, 3, 4, 5)])
        np.testing.assert_allclose(got, [6.0, 7.0, 5.0, 8.0, 6.0, 4.0, 9.0])
        # (a side face shares one edge with the pressed one, and carries nothing)
        got = touch.corners(np.array([1, 1, 1, 8, 8, 8, 1, 0, 0.0]), [(0, 1, 2, 3, 4, 5), (0, 1, 6, 3, 7, 8)])
        np.testing.assert_allclose(got, [8, 8, 8, 8, 8, 8, 0, 0, 0])
        np.testing.assert_allclose(touch.corners(np.ones(3), [(0, 1, 2)]), 1.0)

    def test_a_part_that_rests_on_corners_alone_presses(self):
        got = touch.corners(np.array([0, 7.0, 0, 0, 0, 0]), [(0, 1, 2, 3, 4, 5)])
        np.testing.assert_allclose(got, [0, 7, 0, 0, 0, 0])

    def test_the_rim_of_a_pressed_face(self):
        def mid(a, b):
            return tuple((p + q) / 2 for p, q in zip(a, b))

        def face(a, b, c):
            return [a, b, c, mid(a, b), mid(b, c), mid(c, a)]

        low, flat, side = [(0, 0, 0), (4, 0, 0), (0, 4, 0)], [(0, 0, 0), (4, 0, 0), (0, -4, 0)], (0, 0, -8)
        points = np.array(face(*low) + face(low[1], low[0], side), dtype=float)
        faces = [(0, 1, 2, 3, 4, 5), (1, 0, 8, 3, 10, 11)]
        own = np.array([0, 0, 0, 4, 12, 12, 0, 0, 0, 0, 0, 0.0])
        got = touch.rims(points, own, faces)  # (the side face is twice as big: a third is shown there)
        np.testing.assert_allclose(got[3:6], 12.0)
        points[8] = flat[2]  # (no edge there: the pressure really falls off)
        np.testing.assert_allclose(touch.rims(points, own, [faces[0], (1, 0, 8, 3, 10, 11)]), own)

    def test_the_nearest_place_of_a_triangle(self):
        a, b, c = (np.array([p], dtype=float) for p in ((0, 0, 0), (4, 0, 0), (0, 4, 0)))
        points = np.array([(1, 1, 2), (6, 0, 0), (4, 4, 0), (-3, -4, 0)], dtype=float)
        far, weights = touch._nearest(points, a, b, c)
        np.testing.assert_allclose(far[:, 0], [2, 2, 8**0.5, 5])
        np.testing.assert_allclose(weights[:, 0], [(0.5, 0.25, 0.25), (0, 1, 0), (0, 0.5, 0.5), (1, 0, 0)])


if __name__ == "__main__":
    unittest.main()
