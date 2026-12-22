# SPDX-License-Identifier: LGPL-2.1-or-later
"""Standing a scan square: the flat area under a click and the turns that lay it down."""

import math
import unittest

import numpy as np

from fission180 import mesh_orient_core as core


def grid_box(size=(40.0, 30.0, 10.0), step=1.0, noise=0.0, seed=2):
    """A box as many small triangles, facing out: (points, facets)."""
    points, facets = [], []
    for axis in range(3):
        u, v = (axis + 1) % 3, (axis + 2) % 3
        nu, nv = int(size[u] / step), int(size[v] / step)
        for side in (0, 1):
            base = len(points)
            for i in range(nu + 1):
                for j in range(nv + 1):
                    p = [0.0, 0.0, 0.0]
                    p[axis], p[u], p[v] = side * size[axis], i * step, j * step
                    points.append(p)
            for i in range(nu):
                for j in range(nv):
                    a = base + i * (nv + 1) + j
                    b, c, d = a + nv + 1, a + nv + 2, a + 1
                    for t in ((a, b, c), (a, c, d)):
                        facets.append(t if side else t[::-1])
    P = np.array(points)
    return P + np.random.default_rng(seed).normal(0, noise, P.shape), np.array(facets)


def facet_near(points, facets, place):
    return int(np.argmin(np.linalg.norm(points[facets].mean(axis=1) - np.array(place), axis=1)))


class Flat(unittest.TestCase):
    def test_the_whole_side_of_a_turned_noisy_box(self):
        points, facets = grid_box(noise=0.08)
        turn = core.turn_matrix((1, 2, 0.5), 37.0)
        index = facet_near(points, facets, (12, 9, 0))
        mid, normal, area = core.flat_at(points @ turn.T, facets, index)
        want = turn @ np.array([0, 0, -1.0])
        off = math.degrees(math.acos(min(1.0, float(normal @ want))))
        self.assertLess(off, 0.1)  # (a single triangle there is up to 10 degrees off)
        self.assertGreater(area, 900.0)  # 40 x 30 = 1200
        self.assertAlmostEqual(float((mid - np.zeros(3)) @ want), 0.0, delta=0.05)

    def test_a_coarse_box(self):
        points, facets = grid_box(step=10.0)
        index = facet_near(points, facets, (40, 12, 4))
        _mid, normal, area = core.flat_at(points, facets, index)
        self.assertAlmostEqual(float(normal @ (1, 0, 0)), 1.0, places=9)
        self.assertAlmostEqual(area, 300.0, places=6)


class Turns(unittest.TestCase):
    def test_lay_down_and_square_up(self):
        for n in ((0.3, -0.4, 0.8), (0, 0, 1), (0, 0, -1), (1, 0, 0)):
            n = np.array(n) / np.linalg.norm(n)
            turn = core.lay_down(n)
            self.assertTrue(np.allclose(turn @ n, (0, 0, -1)))
            self.assertAlmostEqual(float(np.linalg.det(turn)), 1.0)
        # a side 20 degrees off X turns back by 20, one 70 degrees off goes to Y
        for angle, want in ((20, (1, 0)), (70, (0, 1)), (-160, (-1, 0))):
            a = math.radians(angle)
            got = core.square_up((math.cos(a), math.sin(a), 0.01)) @ (math.cos(a), math.sin(a), 0)
            self.assertTrue(np.allclose(got[:2], want), got)
        with self.assertRaises(core.OrientError):
            core.square_up((0.05, 0.0, 1.0))


if __name__ == "__main__":
    unittest.main()
