# SPDX-License-Identifier: LGPL-2.1-or-later
"""MESH > Smooth keeps the volume (fission180/mesh_core.taubin_keep_volume, from 2026-12-18;
FreeCAD's smoothing shrank a sphere 13 % at Smoothness 0.5); no FreeCAD."""

import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import mesh_core as core  # noqa: E402


def sphere(r=10.0, around=24, down=12, centre=(0.0, 0.0, 0.0)):
    cx, cy, cz = centre
    points = [(cx, cy, cz + r), (cx, cy, cz - r)]
    for j in range(1, down):
        t = math.pi * j / down
        for i in range(around):
            p = 2 * math.pi * i / around
            points.append((cx + r * math.sin(t) * math.cos(p), cy + r * math.sin(t) * math.sin(p),
                           cz + r * math.cos(t)))

    def v(j, i):
        return 2 + (j - 1) * around + (i % around)

    facets = []
    for i in range(around):
        facets.append((0, v(1, i), v(1, i + 1)))
        facets.append((1, v(down - 1, i + 1), v(down - 1, i)))
    for j in range(1, down - 1):
        for i in range(around):
            a, b, c, d = v(j, i), v(j, i + 1), v(j + 1, i), v(j + 1, i + 1)
            facets += [(a, c, d), (a, d, b)]
    return points, facets


class KeepVolume(unittest.TestCase):
    def test_a_sphere_keeps_its_volume_and_changes_shape(self):
        points, facets = sphere()
        before = core.signed_volume(points, facets)
        for rounds in (2, 30, 60):
            smoothed = core.taubin_keep_volume(points, facets, rounds)
            after = core.signed_volume(smoothed, facets)
            self.assertLess(abs(after - before), 1e-3 * before, rounds)
        moved = max(math.dist(p, q) for p, q in zip(points, smoothed))
        self.assertGreater(moved, 1e-3)

    def test_far_from_the_origin_too(self):
        points, facets = sphere(centre=(1500.0, -2500.0, 800.0))
        before = core.signed_volume(points, facets)
        after = core.signed_volume(core.taubin_keep_volume(points, facets, 30), facets)
        self.assertLess(abs(after - before), 1e-3 * abs(before))

    def test_an_open_rim_stays(self):
        points, facets = sphere()
        facets = facets[3:]  # a hole at the top
        smoothed = core.taubin_keep_volume(points, facets, 20)
        # the points of the hole's rim (on an edge of one facet only) did not move
        edges = {}
        for f in facets:
            for k in range(3):
                key = tuple(sorted((f[k], f[(k + 1) % 3])))
                edges[key] = edges.get(key, 0) + 1
        rim = {p for e, n in edges.items() if n == 1 for p in e}
        self.assertTrue(rim)
        for p in rim:
            self.assertEqual(tuple(smoothed[p]), tuple(points[p]))

    def test_nothing_to_do(self):
        points, facets = sphere()
        self.assertEqual(core.taubin_keep_volume(points, facets, 0), [tuple(p) for p in points])


if __name__ == "__main__":
    unittest.main()
