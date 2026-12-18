# SPDX-License-Identifier: LGPL-2.1-or-later
"""How far points stray from a mesh (fission180/mesh_distance_core.py, MESH > Reduce's
Tolerance check), against a brute-force answer; no FreeCAD."""

import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import mesh_distance_core as md  # noqa: E402


def _brute(points, tris):
    return np.array(
        [md._distance2(np.repeat(p[None], len(tris), axis=0), tris).min() for p in points]
    ) ** 0.5


class Distance(unittest.TestCase):
    def test_closest_points_of_each_region(self):
        tri = np.array([[[0.0, 0, 0], [4, 0, 0], [0, 4, 0]]])
        cases = {
            (1, 1, 2): 2.0,  # over the face
            (-3, -4, 0): 5.0,  # past corner a
            (2, -1, 0): 1.0,  # past edge ab
            (3, 3, 0): (2 ** 0.5),  # past edge bc
            (6, 0, 0): 2.0,  # past corner b
            (0, 7, 0): 3.0,  # past corner c
        }
        for p, want in cases.items():
            got = md._distance2(np.array([p], dtype=float), tri)[0] ** 0.5
            self.assertAlmostEqual(got, want, places=12, msg=p)

    def test_strays_agrees_with_brute_force(self):
        rng = np.random.default_rng(2)
        tris = rng.uniform(0, 10, (300, 3, 3))
        s = rng.dirichlet([1, 1, 1], 2000)
        j = rng.integers(0, 300, 2000)
        points = np.einsum("ij,ijk->ik", s, tris[j]) + rng.normal(0, 0.05, (2000, 3))
        worst = _brute(points, tris).max()
        surface = md.Surface(tris, 1.0)
        for tol in (0.5 * worst, 0.99 * worst, 1.01 * worst, 2 * worst):
            self.assertEqual(md.strays(points, tris, tol), bool(worst > tol), tol)
        self.assertFalse(surface.strays(points))

    def test_a_point_far_away_strays(self):
        tris = np.array([[[0.0, 0, 0], [1, 0, 0], [0, 1, 0]]])
        self.assertTrue(md.strays([(50.0, 50, 50)], tris, 0.1))
        self.assertTrue(md.strays([(0.2, 0.2, 0.2)], tris, 0.1))
        self.assertFalse(md.strays([(0.2, 0.2, 0.05)], tris, 0.1))


if __name__ == "__main__":
    unittest.main()
