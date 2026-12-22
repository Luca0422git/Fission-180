# SPDX-License-Identifier: LGPL-2.1-or-later
"""The outline of a spun part from its slices (fission180/sketch_spun_core.py), by hand."""

import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import sketch_spun_core as core  # noqa: E402


def near(p, q, tol=1e-6):
    return all(abs(a - b) <= tol for a, b in zip(p, q))


def closed(pieces):
    ends = {}
    for piece in pieces:
        for p in (piece[1], piece[-1]):
            ends[p] = ends.get(p, 0) + 1
    return bool(ends) and all(n == 2 for n in ends.values())


class Outline(unittest.TestCase):
    def has(self, pieces, kind, a, b):
        self.assertTrue(
            any(
                p[0] == kind and (near(p[1], a) and near(p[-1], b) or near(p[1], b) and near(p[-1], a))
                for p in pieces
            ),
            (kind, a, b, pieces),
        )

    def test_a_cube_on_its_axis(self):
        r = 5 * math.sqrt(2)  # its corners sweep a cylinder
        out = core.outline(lambda z: [(0.0, r)] if 0 < z < 10 else [], [0, 10, 0])
        self.assertEqual(len(out), 4)
        self.has(out, "line", (0, 0), (0, 10))
        self.has(out, "line", (r, 0), (r, 10))
        self.has(out, "line", (0, 0), (r, 0))
        self.has(out, "line", (0, 10), (r, 10))

    def test_a_block_beside_the_axis_leaves_a_bore(self):
        out = core.outline(lambda z: [(3.0, 8.0)] if 0 < z < 4 else [], [0, 4])
        self.assertEqual(len(out), 4)
        self.assertTrue(closed(out))
        self.has(out, "line", (3, 0), (3, 4))

    def test_a_step(self):
        def slices(z):
            return [] if not 0 < z < 10 else [(0.0, 8.0 if z < 6 else 3.0)]

        out = core.outline(slices, [0, 6, 10])
        self.has(out, "line", (3, 6), (8, 6))
        self.assertTrue(closed(out))
        self.assertEqual(len(out), 7)  # (the axis line in two, one per step)

    def test_a_ball_is_one_arc(self):
        def slices(z):
            return [(0.0, math.sqrt(100 - z * z))] if abs(z) < 10 else []

        out = core.outline(slices, [-10, 10], corners=[(0, -10), (0, 10)])
        self.assertEqual([p[0] for p in out if p[0] == "arc"], ["arc"])
        self.assertEqual(len(out), 2)
        arc = next(p for p in out if p[0] == "arc")
        centre, radius = core.circle_of(*arc[1:])
        self.assertTrue(near(centre, (0, 0), 1e-5) and abs(radius - 10) < 1e-5, (centre, radius))

    def test_a_cross_hole_leaves_a_hollow_on_the_axis(self):
        # a round bar r 10, a hole d 4 across it at z 10: only the ball of radius 2 is never filled
        def slices(z):
            if not 0 < z < 20:
                return []
            return [(math.sqrt(4 - (z - 10) ** 2) if abs(z - 10) < 2 else 0.0, 10.0)]

        out = core.outline(slices, [0, 8, 12, 20], corners=[(0, 8), (0, 12)])
        arc = next(p for p in out if p[0] == "arc")
        centre, radius = core.circle_of(*arc[1:])
        self.assertTrue(near(centre, (0, 10), 1e-5) and abs(radius - 2) < 1e-5)
        self.assertTrue(closed(out))

    def test_a_flat_face_on_the_slant_keeps_to_the_tolerance(self):
        def r(z):
            return math.sqrt(9 + z * z)  # a skew edge sweeps a hyperbola

        for tolerance in (0.1, 0.01, 0.001):
            out = core.outline(
                lambda z: [(0.0, r(z))] if -20 < z < 20 else [], [-20, 20], tolerance
            )
            for piece in out:
                if piece[0] != "arc":
                    continue
                for a, z in core.chords(piece, 40):
                    self.assertLess(abs(a - r(z)), 3 * tolerance)
            self.assertTrue(closed(out))
            self.assertLess(len(out), 40)

    def test_a_range_that_parts_on_the_way(self):
        # two humps joined below z 5: the ranges part at z 5, no edge begins there
        def slices(z):
            if not 0 < z < 10:
                return []
            if z < 5:
                return [(2.0, 12.0)]
            gap = min(3.0, z - 5)
            return [(2.0, 7.0 - gap), (7.0 + gap, 12.0)]

        out = core.outline(slices, [0, 10])
        self.assertTrue(closed(out))
        self.assertTrue(any(near(p[1], (7, 5), 0.01) or near(p[-1], (7, 5), 0.01) for p in out), out)

    def test_ranges_merge(self):
        self.assertEqual(core.merged([(5, 7), (0, 5), (9, 9), (8, 9)]), [(0, 7), (8, 9)])


if __name__ == "__main__":
    unittest.main()
