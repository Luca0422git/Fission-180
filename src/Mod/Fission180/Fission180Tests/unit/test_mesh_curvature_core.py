# SPDX-License-Identifier: LGPL-2.1-or-later
"""Curvatures of a mesh (mesh_curvature_core) against a ball, a tube and a saddle."""

import math
import unittest

import numpy as np

from fission180 import mesh_curvature_core as curvature
from Fission180Tests.unit.test_mesh_region_core import ball


def sheet(height, n=40, size=4.0):
    """The surface z = height(x, y) over a square, its normals up."""
    x, y = (g.reshape(-1) for g in np.meshgrid(*[np.linspace(-size / 2, size / 2, n + 1)] * 2))
    p = np.column_stack([x, y, height(x, y)])
    a = (np.arange(n)[:, None] * (n + 1) + np.arange(n)[None, :]).reshape(-1)
    f = np.vstack([np.column_stack([a, a + 1, a + n + 2]), np.column_stack([a, a + n + 2, a + n + 1])])
    return p, f


def middle(p):
    return int(np.argmin(np.linalg.norm(p[:, :2], axis=1)))


class Curvature(unittest.TestCase):
    def test_a_ball_bulges_the_same_everywhere(self):
        p, f = ball(4)
        k = curvature.principal(p, f)
        self.assertLess(np.abs(k + 0.1).max(), 0.004)  # -1 / 10 mm, both ways

    def test_a_ball_inside_out_is_hollow(self):
        p, f = ball(4)
        k = curvature.principal(p, f[:, ::-1])
        self.assertLess(np.abs(k - 0.1).max(), 0.004)

    def test_a_tube(self):
        # radius 5 along Y: 1 / 5 across, 0 along
        p, f = sheet(lambda x, y: np.sqrt(25.0 - x * x))
        k1, k2 = curvature.principal(p, f)[middle(p)]
        self.assertAlmostEqual(k1, -0.2, places=3)
        self.assertAlmostEqual(k2, 0.0, places=3)

    def test_a_saddle(self):
        # z = (x^2 - y^2) / 8: 1 / 4 up one way, down the other
        p, f = sheet(lambda x, y: (x * x - y * y) / 8.0)
        k = sorted(curvature.principal(p, f)[middle(p)])
        self.assertAlmostEqual(k[0], -0.25, places=2)
        self.assertAlmostEqual(k[1], 0.25, places=2)

    def test_flat_and_empty(self):
        p, f = sheet(lambda x, y: 0.0 * x)
        self.assertLess(np.abs(curvature.principal(p, f)).max(), 1e-9)
        self.assertEqual(curvature.principal(np.zeros((0, 3)), np.zeros((0, 3), int)).shape, (0, 2))
        # a face without area gives no number that is none
        flat = curvature.principal([(0, 0, 0), (1, 0, 0), (2, 0, 0)], [(0, 1, 2)])
        self.assertTrue(np.isfinite(flat).all())
        self.assertFalse(math.isnan(float(flat.sum())))


if __name__ == "__main__":
    unittest.main()
