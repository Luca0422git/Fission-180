# SPDX-License-Identifier: LGPL-2.1-or-later
"""An extrude keeps the profile it was made from when its sketch gets more curves: the pure
parts (no FreeCAD). A picked area split by a curve drawn across it is found again as all of
its pieces (sketch_area_id_core.pieces / match_all); step rules 5 makes the AI's whole-sketch
profile keep the areas it covers. The FreeCAD side:
Fission180Tests/headless/extrude_keeps_profile_check.py."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import sketch_area_id_core as core  # noqa: E402
from fission180.ai.ops import step_rules  # noqa: E402


def sig(bounds, point=(0.0, 0.0), area=1.0):
    return core.normalised(bounds, point, area)


# A 40 x 30 rectangle (g0..g3, its inside on their left) with a circle g4 (hole: its right).
PLATE = sig([("g0", "l"), ("g1", "l"), ("g2", "l"), ("g3", "l"), ("g4", "r")], (30, 5), 1149.73)
DISC = sig([("g4", "l")], (10, 10), 50.27)
# A vertical line g9 drawn across it at x = 20: the left piece keeps the hole.
LEFT = sig([("g0", "l"), ("g2", "l"), ("g3", "l"), ("g4", "r"), ("g9", "r")], (5, 25), 549.73)
RIGHT = sig([("g0", "l"), ("g1", "l"), ("g2", "l"), ("g9", "l")], (30, 5), 600.0)
# A second rectangle beside it (g5..g8), never picked.
OTHER = sig([("g5", "l"), ("g6", "l"), ("g7", "l"), ("g8", "l")], (80, 10), 1200.0)


class Split(unittest.TestCase):
    def test_a_line_across_the_area_gives_both_pieces(self):
        current = {"InternalFace1": LEFT, "InternalFace2": DISC, "InternalFace3": RIGHT,
                   "InternalFace4": OTHER}
        gaps = {"InternalFace3": 0.0}
        self.assertEqual(core.match_all(PLATE, current, gaps), ["InternalFace1", "InternalFace3"])

    def test_before_only_the_most_alike_piece_was_kept(self):
        # (what match() alone answers: one piece, the extrude silently half as big)
        current = {"InternalFace1": LEFT, "InternalFace2": DISC, "InternalFace3": RIGHT}
        self.assertIn(core.match(PLATE, current, {"InternalFace3": 0.0}), current)

    def test_the_same_area_unchanged_is_one(self):
        current = {"InternalFace1": DISC, "InternalFace2": PLATE, "InternalFace3": OTHER}
        self.assertEqual(core.match_all(PLATE, current, {}), ["InternalFace2"])

    def test_pieces_that_do_not_add_up_are_no_split(self):
        # the curves moved as well (a dimension changed with the line drawn): not the area
        smaller = dict(RIGHT, area=500.0)
        current = {"InternalFace1": LEFT, "InternalFace2": smaller}
        self.assertIsNone(core.pieces(PLATE, current, {"InternalFace2": 0.0}))

    def test_a_new_area_nobody_picked_is_never_a_piece(self):
        circle = sig([("g10", "l")], (70, 10), 600.0)  # a new circle beside, same size
        current = {"InternalFace1": LEFT, "InternalFace2": circle}
        self.assertIsNone(core.pieces(PLATE, current, {"InternalFace1": 0.0}))

    def test_the_hole_is_never_a_piece(self):
        # the disc is bounded by g4 on its other side: it was a hole, it stays one
        current = {"InternalFace1": LEFT, "InternalFace2": DISC, "InternalFace3": RIGHT}
        self.assertNotIn("InternalFace2", core.pieces(PLATE, current, {"InternalFace1": 0.0}))

    def test_a_curve_around_it_deleted_is_no_split(self):
        current = {"InternalFace1": DISC, "InternalFace2": OTHER}
        self.assertIsNone(core.pieces(PLATE, current, {}))


class Rules(unittest.TestCase):
    def test_rules_5_keeps_the_areas(self):
        self.assertGreaterEqual(step_rules.RULES, step_rules.KEEPS_AREAS)
        self.assertEqual(step_rules.KEEPS_AREAS, 5)
        self.assertTrue(step_rules.keeps_areas({"rules": 5}))
        self.assertTrue(step_rules.keeps_areas({"rules": 6}))
        for rules in (None, 1, 2, 3, 4):
            step = {} if rules is None else {"rules": rules}
            self.assertFalse(step_rules.keeps_areas(step), rules)


if __name__ == "__main__":
    unittest.main()
