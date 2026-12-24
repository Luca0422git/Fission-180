# SPDX-License-Identifier: LGPL-2.1-or-later
"""How thick a body mostly is (fission180/thickness_core.py): plates, an L, a T, a tube, a block. No FreeCAD."""

import os
import sys
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))

from fission180 import thickness_core  # noqa: E402


def extruded(outline, triangles, high):
    """(points, faces) of an outline (counterclockwise) with its triangles, `high` tall."""
    n = len(outline)
    points = [(x, y, z) for z in (0.0, high) for x, y in outline]
    faces = [(c, b, a) for a, b, c in triangles] + [(a + n, b + n, c + n) for a, b, c in triangles]
    for i in range(n):
        j = (i + 1) % n
        faces += [(i, j, j + n), (i, j + n, i + n)]
    return np.array(points, dtype=float), np.array(faces)


def box(a, b, c):
    return extruded([(0, 0), (a, 0), (a, b), (0, b)], [(0, 1, 2), (0, 2, 3)], c)


def tube(outside, inside, high, many=96):
    turn = 2 * np.pi * np.arange(many) / many
    ring = np.stack([np.cos(turn), np.sin(turn)], axis=1)
    points = [(r * x, r * y, z) for z in (0.0, high) for r in (outside, inside) for x, y in ring]
    faces, n = [], many
    for i in range(n):
        j = (i + 1) % n
        o, p, q, r = i, j, i + n, j + n  # (outside, outside, inside, inside; below)
        u = 2 * n
        faces += [(o, p, p + u), (o, p + u, o + u), (q, r + u, r), (q, q + u, r + u)]
        faces += [(o, q, p), (p, q, r), (o + u, p + u, q + u), (p + u, r + u, q + u)]
    return np.array(points, dtype=float), np.array(faces)


class Mostly(unittest.TestCase):
    def near(self, want, mesh, part=0.06):
        self.assertAlmostEqual(thickness_core.mostly(*mesh) / want, 1.0, delta=part)

    def test_plates_and_blocks(self):
        for size in ((100, 100, 8), (8, 60, 90), (40, 14, 14), (16, 16, 16), (300, 200, 10)):
            self.near(min(size), box(*map(float, size)))

    def test_an_l_and_a_t_are_as_thick_as_their_walls(self):
        self.near(8.0, extruded([(0, 0), (60, 0), (60, 8), (8, 8), (8, 60), (0, 60)],
                                [(0, 1, 2), (0, 2, 3), (0, 3, 4), (0, 4, 5)], 30.0))
        self.near(5.0, extruded([(0, 0), (60, 0), (60, 5), (33, 5), (33, 50), (28, 50), (28, 5), (0, 5)],
                                [(0, 1, 2), (0, 2, 3), (0, 3, 6), (0, 6, 7), (3, 4, 5), (3, 5, 6)], 40.0))

    def test_a_tube_is_as_thick_as_its_wall(self):
        self.near(4.0, tube(20.0, 16.0, 50.0))

    def test_somewhere_else_and_the_other_way_up(self):
        points, faces = box(50.0, 40.0, 6.0)
        turn = np.linalg.qr(np.array([[1.0, 0.4, -0.2], [0.3, 1.0, 0.5], [-0.6, 0.2, 1.0]]))[0]
        if np.linalg.det(turn) < 0:
            turn[:, 0] *= -1
        self.near(6.0, (points @ turn.T + (300.0, -70.0, 12.0), faces))


if __name__ == "__main__":
    unittest.main()
