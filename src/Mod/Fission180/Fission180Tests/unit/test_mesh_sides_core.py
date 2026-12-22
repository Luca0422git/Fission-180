# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a mesh is made of (mesh_ai_core.overview): the body's own outside is never called a
hole, a recess or a bump. Shapes as rings of points, one above the other, so every size is
known."""

import math
import unittest

from fission180 import mesh_ai_core as ai

N = 24


def ring(rx, ry, z, x=0.0):
    return [
        (x + rx * math.cos(2 * math.pi * k / N), ry * math.sin(2 * math.pi * k / N), z)
        for k in range(N)
    ]


def turned(rings, closed=False):
    """A solid from rings going up its outside (and down its inside); the first and last are
    closed by flat faces, or joined to each other (closed)."""
    points = [p for r in rings for p in r]
    facets = []
    pairs = [(i, i + 1) for i in range(len(rings) - 1)] + ([(len(rings) - 1, 0)] if closed else [])
    for i, j in pairs:
        for k in range(N):
            m = (k + 1) % N
            a, b, c, d = i * N + k, i * N + m, j * N + m, j * N + k
            facets += [(a, b, c), (a, c, d)]
    if not closed:
        last = (len(rings) - 1) * N
        facets += [(0, k + 1, k) for k in range(1, N - 1)]
        facets += [(last, last + k, last + k + 1) for k in range(1, N - 1)]
    return points, facets


def dome(r, z, steps=6):
    turns = [math.pi / 2 * k / steps for k in range(1, steps)]
    return [ring(r * math.cos(t), r * math.cos(t), z + r * math.sin(t)) for t in turns]


def kinds(shape):
    out = ai.overview(*shape)
    return sorted(g["kind"] for g in out["detail_groups"]), out["words"]


class Sides(unittest.TestCase):
    def outside_only(self, shape):
        found, words = kinds(shape)
        self.assertEqual([k.split(" ", 1)[1] for k in found], ["outer side"], words)
        for wrong in ("hole", "recess", "bump", "pocket"):
            self.assertNotIn(wrong, words)
        return words

    def test_a_lofted_knob_a_cone_a_post_a_dome_and_a_bottle(self):
        knob = [ring(30 - 21 * t, 18 - 9 * t, 25 * t, 6 * t) for t in (0, 0.25, 0.5, 0.75, 1)]
        words = self.outside_only(turned(knob))
        self.assertIn("60 x 36 mm, 25 high", words)
        self.outside_only(turned([ring(20, 20, 0), ring(5, 5, 30)]))
        self.outside_only(turned([ring(6, 6, 0), ring(4, 4, 80)]))
        self.outside_only(turned([ring(10, 10, 0), ring(10, 10, 15)] + dome(10, 15)))
        bottle = [ring(20, 20, 0), ring(20, 20, 50), ring(8, 8, 65), ring(8, 8, 80)]
        self.outside_only(turned(bottle))

    def test_a_ring_has_one_hole(self):
        found, words = kinds(
            turned([ring(20, 20, 0), ring(20, 20, 8), ring(10, 10, 8), ring(10, 10, 0)], True)
        )
        self.assertEqual(found, ["round outer side", "round through hole"], words)
        self.assertIn("round through hole about 20 x 20 mm, through the 8 mm", words)

    def test_a_vase_has_a_pocket(self):
        outside = [ring(15, 15, 0), ring(22, 22, 30), ring(18, 18, 60)]
        flat_rim = turned(outside + [ring(15, 15, 60), ring(19, 19, 30), ring(12, 12, 4)])
        found, words = kinds(flat_rim)
        self.assertEqual(found, ["round outer side", "round recess"], words)
        self.assertIn("56 deep", words)
        # a rim of its own shape, no flat ring: outside and inside are one surface
        sharp = turned(outside + [ring(16.5, 16.5, 61), ring(15, 15, 60), ring(12, 12, 4)])
        found, words = kinds(sharp)
        self.assertEqual(found, ["round outer side"], words)
        self.assertIn("with a pocket", words)

    def test_rounded_corners_are_edges_not_recesses(self):
        corner = []
        for cx, cy, a in ((26, 16, 0), (-26, 16, 90), (-26, -16, 180), (26, -16, 270)):
            for k in range(7):
                t = math.radians(a + 15 * k)
                corner.append((cx + 4 * math.cos(t), cy + 4 * math.sin(t)))
        n = len(corner)
        points = [(x, y, z) for z in (0, 10) for x, y in corner]
        facets = [(0, k + 1, k) for k in range(1, n - 1)]
        facets += [(n, n + k, n + k + 1) for k in range(1, n - 1)]
        for k in range(n):
            m = (k + 1) % n
            facets += [(k, m, n + m), (k, n + m, n + k)]
        found, words = kinds((points, facets))
        self.assertEqual(found, ["rounded edge"], words)
        self.assertIn("4 equal rounded edges", words)


if __name__ == "__main__":
    unittest.main()
