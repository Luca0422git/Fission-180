# SPDX-License-Identifier: LGPL-2.1-or-later
"""Weld corner reliefs' flat maths (fission180/sheetmetal_weld_core.py), without FreeCAD.

The corner used throughout is sm_flat_weld_linear's (T 1, R 1, K 0.44, gap 1), laid flat from
the bends' inside face, in the corner frame (origin where the two bends' centre lines cross,
x along bend a's centre line): bend a runs along x, its zone y in [-h, h], bend b runs along
y, its zone x in [-h, h], h = BA / 2."""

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

H = math.pi / 2 * 1.44 / 2  # half the 90 degree bend's zone (BA / 2)
S = math.sqrt(2) / 2  # (gap / 2) sqrt 2 for the 1 mm gap
VA, PA = (-H - S, -H), (-H + 1 - S, H)  # bend a's seam: on its start line, on its end line
VB, PB = (-H, -H - S), (H, -H + 1 - S)
VERTEX = (-H, -H)


def outline_edges():
    """The flat's outline near the corner as the unfolder gives it (curved seams as
    chords: only their ends matter)."""
    return [
        ((-50.0, -H), VA),  # the sheet's edge along bend a's start line
        (VA, PA),  # bend a's seam
        (PA, (-H + 1 - S, H + 9)),  # wall a's end
        ((H + 9, -H + 1 - S), PB),  # wall b's end
        (PB, VB),  # bend b's seam
        (VB, VERTEX),
        (VERTEX, VA),
    ]


class WeldShapesTests(unittest.TestCase):
    def test_the_rule_and_closure_lists_hold_the_three_weld_shapes(self):
        for key in core.WELD_SHAPES:
            self.assertIn(key, rules.TWO_BEND_SHAPES)
            self.assertIn(key, bend_core.CLOSURE_RELIEFS)
            self.assertEqual(bend_core.CLOSURE_RELIEF_LABELS[key], core.LABELS[key])
        self.assertEqual(set(core.CUT_WELDS), {"linear_weld", "laser_weld"})


class FindSeamTests(unittest.TestCase):
    def test_finds_each_bends_seam_from_start_line_to_end_line(self):
        edges = outline_edges()
        seam = core.find_seam(edges, (0.0, -H), (0.0, H), (1.0, 0.0), (0.0, 0.0), 12.0)
        self.assertEqual(seam, (VA, PA))
        seam = core.find_seam(edges, (-H, 0.0), (H, 0.0), (0.0, -1.0), (0.0, 0.0), 12.0)
        self.assertEqual(seam, (VB, PB))

    def test_an_edge_out_of_reach_or_along_a_line_is_not_a_seam(self):
        edges = outline_edges()
        self.assertIsNone(
            core.find_seam(edges, (0.0, -H), (0.0, H), (1.0, 0.0), (100.0, 100.0), 5.0)
        )
        along = [((-5.0, -H), (5.0, -H))]
        self.assertIsNone(core.find_seam(along, (0.0, -H), (0.0, H), (1.0, 0.0), (0, 0), 12.0))


class WeldCutTests(unittest.TestCase):
    def test_linear_weld_cuts_between_the_chords_and_the_start_lines_corner(self):
        polygon, circle = core.weld_cut((VA, PA), (VB, PB), VERTEX, "linear_weld", 1.0)
        self.assertIsNone(circle)
        self.assertEqual(polygon, [VA, PA, PB, VB, VERTEX])
        # a simple polygon, concave at the start lines' corner (the sheet's corner stays)
        self.assertGreater(abs(core.polygon_area(polygon)), 0.0)

    def test_laser_weld_adds_the_round_of_the_gap_between_the_seams_starts(self):
        polygon, circle = core.weld_cut((VA, PA), (VB, PB), VERTEX, "laser_weld", 1.0)
        self.assertEqual(polygon, [VA, PA, PB, VB, VERTEX])
        centre, size = circle
        self.assertAlmostEqual(centre[0], (VA[0] + VB[0]) / 2)
        self.assertAlmostEqual(centre[1], (VA[1] + VB[1]) / 2)
        self.assertAlmostEqual(size, 1.0)  # |VA VB| = gap: 2 x (g/2) sqrt2 / sqrt2
        # the round passes through the start lines' corner: tangent to both seams' starts
        self.assertAlmostEqual(math.dist(centre, VERTEX), size / 2)

    def test_a_closed_seam_without_gap_still_cuts_a_triangle(self):
        polygon, _circle = core.weld_cut((VERTEX, PA), (VERTEX, PB), VERTEX, "linear_weld", 0.0)
        self.assertEqual(polygon, [VERTEX, PA, PB])

    def test_arc_weld_is_never_cut(self):
        with self.assertRaises(ValueError):
            core.weld_cut((VA, PA), (VB, PB), VERTEX, "arc_weld", 1.0)

    def test_flat_area_of_the_linear_weld_corner_by_hand(self):
        """sm_flat_weld_linear's outline: plate 48 x 28, BA 2.26195, walls 9."""
        ba = 2 * H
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
        self.assertAlmostEqual(abs(core.polygon_area(outline)), 2204.24310, places=4)


if __name__ == "__main__":
    unittest.main()
