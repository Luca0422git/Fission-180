# SPDX-License-Identifier: LGPL-2.1-or-later
"""Weld corner reliefs' maths (fission180/sheetmetal_weld_core.py), without FreeCAD.

The corner is sm_flat_weld_linear's (T 1, R 1, K 0.44, gap 1): bend a's axis runs along x at
(y 28, z 2), it starts on the plate's top at y 28 and turns up to +y; its end face at the
corner (its seam plane) is x - y = 20 - 0.70711 (the corner's bisector x = y + 20, gap / 2
back toward bend a)."""

import math
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from fission180 import sheetmetal_bend_core as bend_core  # noqa: E402
from fission180 import sheetmetal_core as rules  # noqa: E402
from fission180 import sheetmetal_weld_core as core  # noqa: E402

S = math.sqrt(2) / 2  # (gap / 2) sqrt 2 for the 1 mm gap
N = (S, -S, 0.0)  # bend a's seam plane's normal (toward the gap)
PLANE = (48.0 - S, 28.0, 0.0)  # a point of it: x - y = 20 - S


class WeldShapesTests(unittest.TestCase):
    def test_the_rule_and_closure_lists_hold_the_three_weld_shapes(self):
        for key in core.WELD_SHAPES:
            self.assertIn(key, rules.TWO_BEND_SHAPES)
            self.assertIn(key, bend_core.CLOSURE_RELIEFS)
            self.assertEqual(bend_core.CLOSURE_RELIEF_LABELS[key], core.LABELS[key])
        self.assertEqual(set(core.CUT_WELDS), {"linear_weld", "laser_weld"})


class SeamTests(unittest.TestCase):
    def ends(self, r):
        """Where bend a's start and end lines on the face of radius r meet the seam plane
        (axial x): the bend turns from straight down (-z) to +y about its axis (y 28, z 2)."""
        start = (0.0, 28.0, 2.0 - r)
        end = (0.0, 28.0 + r, 2.0)
        return tuple(
            core.plane_crossing(p, (1.0, 0.0, 0.0), PLANE, N) for p in (start, end)
        )

    def test_the_seams_ends_by_hand(self):
        inner, outer = self.ends(1.0), self.ends(2.0)
        # start lines at y 28: the seam plane there at x = 48 - 0.70711 (both faces)
        self.assertAlmostEqual(inner[0], 48 - S)
        self.assertAlmostEqual(outer[0], 48 - S)
        # end lines at y 29 (inside) and 30 (outside): 1 and 2 further
        self.assertAlmostEqual(inner[1], 49 - S)
        self.assertAlmostEqual(outer[1], 50 - S)

    def test_the_cut_follows_the_inner_chord(self):
        chords = [self.ends(1.0), self.ends(2.0)]
        # the corner lies at larger x: the cut is the chord farther from it at each end
        self.assertEqual(core.inner_chord(chords, 1.0), (48 - S, 49 - S))
        self.assertEqual(core.inner_chord(chords, -1.0), (48 - S, 50 - S))

    def test_straight_on_the_flat_is_in_proportion_to_the_angle(self):
        chord = (48 - S, 49 - S)
        sweep = math.pi / 2
        self.assertAlmostEqual(core.chord_at(chord, 0.0, sweep), 48 - S)
        self.assertAlmostEqual(core.chord_at(chord, sweep / 2, sweep), 48.5 - S)
        self.assertAlmostEqual(core.chord_at(chord, sweep, sweep), 49 - S)
        # laid flat the bend is sweep (R + K T) long: x against the length is a line
        rn = 1.0 + 0.44
        pts = [(a * rn, core.chord_at(chord, a, sweep)) for a in (0.0, 0.3, 0.9, sweep)]
        slope = (pts[-1][1] - pts[0][1]) / (pts[-1][0] - pts[0][0])
        for u, x in pts:
            self.assertAlmostEqual(x, pts[0][1] + slope * u)

    def test_a_plane_along_the_line_is_none(self):
        self.assertIsNone(core.plane_crossing((0, 0, 0), (0, 1, 0), (1, 0, 0), (1, 0, 0)))


class SectionsAndRoundTests(unittest.TestCase):
    def test_one_section_every_15_degrees_at_least_four(self):
        self.assertEqual(len(core.sections(math.pi / 2)), 7)  # 6 pieces
        self.assertEqual(len(core.sections(math.radians(20))), 5)  # at least 4 pieces
        angles = core.sections(math.radians(135))
        self.assertAlmostEqual(angles[-1], math.radians(135))
        self.assertAlmostEqual(angles[1] - angles[0], math.radians(15))

    def test_laser_round_between_the_seams_starts(self):
        a, b = (48 - S, 28.0, 1.0), (48.0, 28 - S, 1.0)
        centre, size = core.laser_round(a, b, 1.0)
        self.assertAlmostEqual(centre[0], 48 - S / 2)
        self.assertAlmostEqual(centre[1], 28 - S / 2)
        self.assertAlmostEqual(size, 1.0)  # the two starts are the gap apart
        # through the start lines' corner (48, 28): the round closes the seams' ends
        self.assertAlmostEqual(math.dist(centre[:2], (48.0, 28.0)), size / 2)
        self.assertEqual(core.laser_round(a, a, 0.4)[1], 0.4)

    def test_flat_area_of_the_linear_weld_corner_by_hand(self):
        """sm_flat_weld_linear's outline (plate 48 x 28, BA 2.26195, walls 9), shoelace."""
        ba = math.pi / 2 * 1.44
        outline = [
            (0, 0),
            (48 + ba + 9, 0),
            (48 + ba + 9, 28 + 1 - S),
            (48 + ba, 28 + 1 - S),
            (48, 28 - S),
            (48, 28),
            (48 - S, 28),
            (48 + 1 - S, 28 + ba),
            (48 + 1 - S, 28 + ba + 9),
            (0, 28 + ba + 9),
        ]
        area = 0.0
        for i, (x1, y1) in enumerate(outline):
            x2, y2 = outline[(i + 1) % len(outline)]
            area += x1 * y2 - x2 * y1
        self.assertAlmostEqual(abs(area) / 2, 2204.24310, places=4)


if __name__ == "__main__":
    unittest.main()
