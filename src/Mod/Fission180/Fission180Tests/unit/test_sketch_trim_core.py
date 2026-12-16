# SPDX-License-Identifier: LGPL-2.1-or-later
"""The rules of Trim (fission180/sketch_trim_core.py), without FreeCAD. Luca, 2026-12-15: Trim
tied a line's new end to an identical line lying on it (a redundant constraint), deleted and
re-added the line's Horizontal, and left the twin whole."""

import math
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from fission180 import sketch_trim_core as core  # noqa: E402

U = core.GEO_UNDEF
N, S, E, M = core.NONE, core.START, core.END, core.MID


def con(kind, first, fpos=N, second=U, spos=N, third=U, tpos=N):
    return (kind, first, fpos, second, spos, third, tpos)


class SegmentsOverlap(unittest.TestCase):
    def test_identical_twins_either_way(self):
        self.assertTrue(core.segments_overlap((50, 0), (100, 0), (50, 0), (100, 0)))
        self.assertTrue(core.segments_overlap((50, 0), (100, 0), (100, 0), (50, 0)))

    def test_sharing_part_of_the_line(self):
        self.assertTrue(core.segments_overlap((0, 0), (100, 0), (70, 0), (150, 0)))
        self.assertTrue(core.segments_overlap((0, 0), (100, 0), (60, 0), (80, 0)))  # inside
        self.assertTrue(core.segments_overlap((60, 0), (80, 0), (0, 0), (100, 0)))  # around

    def test_slanted(self):
        self.assertTrue(core.segments_overlap((0, 0), (30, 40), (15, 20), (60, 80)))

    def test_end_to_end_is_no_overlap(self):
        self.assertFalse(core.segments_overlap((0, 0), (100, 0), (100, 0), (150, 0)))
        self.assertFalse(core.segments_overlap((0, 0), (100, 0), (120, 0), (150, 0)))  # a gap

    def test_parallel_or_crossing_is_no_overlap(self):
        self.assertFalse(core.segments_overlap((0, 0), (100, 0), (0, 0.01), (100, 0.01)))
        self.assertFalse(core.segments_overlap((0, 0), (100, 0), (50, -10), (50, 10)))
        self.assertFalse(core.segments_overlap((0, 0), (100, 0), (0, 0), (100, 1)))  # one end on

    def test_tolerance(self):
        self.assertTrue(core.segments_overlap((0, 0), (100, 0), (0, 1e-9), (100, -1e-9)))
        self.assertFalse(core.segments_overlap((0, 0), (0, 0), (0, 0), (10, 0)))  # no length


class ArcsOverlap(unittest.TestCase):
    def test_same_arc(self):
        span = (0.0, math.pi)
        self.assertTrue(core.arcs_overlap((0, 0), 20, span, (0, 0), 20, span))

    def test_sharing_part(self):
        # 0..90 deg and 60..180 deg share 60..90 deg
        self.assertTrue(
            core.arcs_overlap(
                (0, 0), 20, (0.0, math.pi / 2), (0, 0), 20, (math.pi / 3, 2 * math.pi / 3)
            )
        )

    def test_wrapping_past_zero(self):
        # 300..420 deg (to 60) and 0..30 deg
        self.assertTrue(
            core.arcs_overlap(
                (0, 0),
                5,
                (math.radians(300), math.radians(120)),
                (0, 0),
                5,
                (0.0, math.radians(30)),
            )
        )

    def test_end_to_end_is_no_overlap(self):
        self.assertFalse(
            core.arcs_overlap(
                (0, 0), 20, (0.0, math.pi / 2), (0, 0), 20, (math.pi / 2, math.pi / 2)
            )
        )

    def test_other_circle(self):
        span = (0.0, math.pi)
        self.assertFalse(core.arcs_overlap((0, 0), 20, span, (0, 0), 21, span))
        self.assertFalse(core.arcs_overlap((0, 0), 20, span, (1, 0), 20, span))

    def test_circle_and_arc(self):
        self.assertTrue(
            core.arcs_overlap((0, 0), 20, (0.0, 2 * math.pi), (0, 0), 20, (math.radians(200), 0.5))
        )


class CutBackPlan(unittest.TestCase):
    """Line 0's end (2) is cut back; its start (1) stays."""

    def plan(self, cons, kind="line", pos=E, partner=(1, S), removed=()):
        return core.cut_back_plan(cons, 0, pos, kind, partner, lambda i, ref: ref in removed)

    def test_report_horizontal_stays_where_it_is(self):
        # Luca's line: Horizontal, its start joined to the twin, its end on a corner
        cons = [
            con("Coincident", 0, E, 1, S),
            con("Horizontal", 0),
            con("Coincident", 0, S, 4, E),
            con("Parallel", 0, N, 2, N),
            con("Perpendicular", 0, N, 1, N),
            con("Tangent", 0, N, 7, N),
            con("Angle", 0, N, 3, N),
            con("Symmetric", 5, S, 6, S, 0, N),
            con("Block", 0),
        ]
        self.assertEqual(self.plan(cons), {})  # nothing goes, nothing is added again

    def test_coincidences_are_left_to_freecad(self):
        cons = [con("Coincident", 0, E, 1, S), con("Coincident", 9, E, 0, E)]
        self.assertEqual(self.plan(cons), {})

    def test_end_dimensions_move_to_the_partner(self):
        cons = [
            con("DistanceX", -1, S, 0, E),  # from the origin to the end
            con("Distance", 0, E, 5, N),  # from the end to a line
            con("PointOnObject", 0, E, 6, N),  # the end on a curve
            con("DistanceY", 0, E),  # the end's height
        ]
        self.assertEqual(
            self.plan(cons),
            {
                0: con("DistanceX", -1, S, 1, S),
                1: con("Distance", 1, S, 5, N),
                2: con("PointOnObject", 1, S, 6, N),
                3: con("DistanceY", 1, S),
            },
        )

    def test_end_ties_go_without_a_partner(self):
        cons = [con("DistanceX", -1, S, 0, E), con("PointOnObject", 0, E, 6, N)]
        self.assertEqual(self.plan(cons, partner=None), {0: None, 1: None})

    def test_other_ties_of_the_end_go(self):
        cons = [
            con("Tangent", 0, E, 3, S),  # end to end
            con("Perpendicular", 0, E, 3, N),
            con("Symmetric", 0, E, 4, S, 5, N),
            con("Angle", 0, N, 3, N, 0, E),  # via the end
            con("Horizontal", 0, E, 4, S),  # two points level
        ]
        self.assertEqual(self.plan(cons), {0: None, 1: None, 2: None, 3: None, 4: None})

    def test_a_tie_to_the_partner_itself_goes(self):
        # the end on the partner's own curve: the partner on its own curve would be nonsense
        cons = [con("PointOnObject", 0, E, 1, N), con("Distance", 0, E, 1, S)]
        self.assertEqual(self.plan(cons), {0: None, 1: None})

    def test_length_measured_to_the_partner(self):
        cons = [con("Distance", 0), con("DistanceX", 0), con("DistanceY", 0)]
        self.assertEqual(
            self.plan(cons),
            {
                0: con("Distance", 0, S, 1, S),
                1: con("DistanceX", 0, S, 1, S),
                2: con("DistanceY", 0, S, 1, S),
            },
        )

    def test_length_when_the_start_is_cut_back(self):
        # DistanceX of the line = end.x - start.x: the partner takes the start's place
        self.assertEqual(
            self.plan([con("DistanceX", 0)], pos=S, partner=(7, E)),
            {0: con("DistanceX", 7, E, 0, E)},
        )

    def test_length_goes_without_a_partner_or_on_an_arc(self):
        self.assertEqual(self.plan([con("Distance", 0)], partner=None), {0: None})
        self.assertEqual(self.plan([con("Distance", 0)], kind="arc"), {0: None})

    def test_equal_goes_for_a_line_stays_for_an_arc(self):
        cons = [con("Equal", 0, N, 3, N), con("Equal", 3, N, 0, N)]
        self.assertEqual(self.plan(cons), {0: None, 1: None})
        self.assertEqual(self.plan(cons, kind="arc"), {})

    def test_arc_sweep_goes_radius_stays(self):
        cons = [
            con("Angle", 0),
            con("Radius", 0),
            con("Diameter", 0),
            con("Coincident", 0, M, -1, S),
        ]
        self.assertEqual(self.plan(cons, kind="arc"), {0: None})
        self.assertEqual(self.plan([con("Angle", 0)]), {})  # a line's direction stays

    def test_points_along_the_stretch_that_goes(self):
        cons = [
            con("PointOnObject", 5, S, 0, N),  # on the piece that goes
            con("PointOnObject", 6, S, 0, N),  # on what stays
            con("Distance", 5, S, 0, N),
            con("Tangent", 5, S, 0, N),
            con("Angle", 0, N, 3, N, 5, S),
            con("Symmetric", 5, S, 6, S, 0, N),  # mirrored about the line: stays
        ]
        self.assertEqual(self.plan(cons, removed={(5, S)}), {0: None, 2: None, 3: None, 4: None})

    def test_constraints_of_other_curves_stay(self):
        cons = [con("Horizontal", 3), con("DistanceX", 3), con("Coincident", 3, E, 4, S)]
        self.assertEqual(self.plan(cons, removed={(3, E)}), {})


class JoinFits(unittest.TestCase):
    def test_clean(self):
        self.assertTrue(core.join_fits(100, (0, set()), (0, set())))

    def test_the_new_tie_flagged(self):
        # the report: constraint 100 (from 0) is FreeCAD's 101
        self.assertFalse(core.join_fits(100, (0, set()), (-2, {101})))

    def test_an_older_one_flagged_instead(self):
        self.assertFalse(core.join_fits(100, (0, set()), (-2, {5})))

    def test_the_sketch_was_flagged_before(self):
        self.assertTrue(core.join_fits(9, (-2, {3}), (-2, {3})))
        self.assertFalse(core.join_fits(9, (-2, {3}), (-2, {3, 10})))

    def test_no_solution_any_more(self):
        self.assertFalse(core.join_fits(9, (0, set()), (-1, set())))


class TwinKeptOnItsEdge(unittest.TestCase):
    """0.1.0-beta.4.4.2's check: a twin held on the edge only by its new end on the line
    across could swing off the edge after a trim."""

    def test_a_line_is_kept_on_the_other_by_both_ends(self):
        self.assertEqual(
            core.hold_ties("line", 4, 0),
            [con("PointOnObject", 4, S, 0, N), con("PointOnObject", 4, E, 0, N)],
        )

    def test_an_arc_by_its_centre_ends_and_radius(self):
        self.assertEqual(
            [t[0] for t in core.hold_ties("arc", 4, 0)],
            ["Coincident", "PointOnObject", "PointOnObject", "Equal"],
        )
        self.assertEqual(core.hold_ties("arc", 4, 0)[0], con("Coincident", 4, M, 0, M))
        self.assertEqual(core.hold_ties("circle", 4, 0), [])

    def test_the_fixed_one_is_the_anchor(self):
        # (key, fixed by the solver, ties to curves not along it)
        self.assertEqual(core.anchor_first([(4, False, 1), (0, True, 3)]), [0, 4])
        self.assertEqual(core.anchor_first([(0, False, 1), (4, True, 1)]), [4, 0])

    def test_else_the_one_tied_most_then_the_first(self):
        self.assertEqual(core.anchor_first([(4, False, 1), (0, False, 4)]), [0, 4])
        self.assertEqual(core.anchor_first([(4, False, 2), (0, False, 2)]), [0, 4])


if __name__ == "__main__":
    unittest.main()
