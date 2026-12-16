# SPDX-License-Identifier: LGPL-2.1-or-later
"""No construction legs and no twin lines (Luca's sketch, 2026-12-15): what a used-up line or
a rectangle side drawn on an existing edge held, said without it (sketch_used_up.plan, no
FreeCAD; the whole of it in real FreeCAD: test_sketch_twins_freecad.py)."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from fission180 import sketch_used_up as uu  # noqa: E402

U = uu.UNDEF


def con(kind, f, fp=0, s=U, sp=0, t=U, tp=0, value=0.0):
    return (kind, f, fp, s, sp, t, tp, value)


class SharedSide(unittest.TestCase):
    """R2 at both ends of a 4 mm upright side (line 3): fillet arcs 8 and 10 meet at its
    middle, corner points 9 (below) and 11 (above). give_back left line 3 as a 2 mm
    construction leg from the meeting point up to corner 11."""

    KINDS = {i: "line" for i in range(8)}
    KINDS.update({8: "arc", 9: "point", 10: "arc", 11: "point"})
    CONS = [
        con("Horizontal", 2),
        con("Vertical", 3),  # 1
        con("Horizontal", 4),
        con("PointOnObject", 9, 1, 2),
        con("PointOnObject", 9, 1, 3),  # 4: the lower corner on the side
        con("Tangent", 2, 2, 8, 2),
        con("Tangent", 3, 1, 8, 1),  # 6: the lower arc at the meeting point
        con("PointOnObject", 11, 1, 4),
        con("Tangent", 4, 1, 10, 2),
        con("Coincident", 11, 1, 3, 2),  # 9: the upper corner at the leg's top
        con("Tangent", 3, 1, 10, 1),  # 10: the upper arc at the meeting point
    ]

    def test_the_leg_goes_and_its_ties_stay(self):
        p = uu.plan(3, self.CONS, self.KINDS)
        self.assertIsNotNone(p)
        self.assertEqual(p["stand_in"], {1: (8, 1), 2: (11, 1)})  # an arc's end first
        self.assertEqual(p["drop"], [1, 4, 6, 9, 10])
        self.assertEqual(p["change"], {})
        added = set(p["add"])
        self.assertIn(con("Vertical", 8, 1, 11, 1), added)  # the side's direction
        self.assertIn(con("Vertical", 9, 1, 8, 1), added)  # the lower corner stays on it
        self.assertIn(con("Horizontal", 8, 3, 8, 1), added)  # the arc still leaves upright
        self.assertIn(con("Tangent", 8, 1, 10, 1), added)  # the two arcs meet tangent
        self.assertEqual(len(p["add"]), 4)

    def test_no_constraint_left_on_the_leg(self):
        p = uu.plan(3, self.CONS, self.KINDS)
        for spec in p["add"] + list(p["change"].values()):
            self.assertNotIn(3, (spec[1], spec[3], spec[5]))


class TakenWhole(unittest.TestCase):
    """A single fillet runs to the far end of a 2 mm upright side (line 3, from (60, 220) up
    to the corner (60, 222)): arc 8 ends where line 2 joined the side; corner point 9."""

    KINDS = {0: "line", 1: "line", 2: "line", 3: "line", 4: "line", 8: "arc", 9: "point"}
    CONS = [
        con("Coincident", 2, 2, 3, 1),  # 0: line 2 joined the side's far end
        con("Vertical", 3),
        con("Tangent", 3, 1, 8, 1),  # 2
        con("Coincident", 9, 1, 3, 2),  # 3: the corner at the cut end
        con("PointOnObject", 9, 1, 4),
        con("DistanceY", 3, 0, U, 0, U, 0, 2.0),  # 5: a dimension of the side's height
    ]

    def test_stand_ins_and_ties(self):
        p = uu.plan(3, self.CONS, self.KINDS)
        self.assertEqual(p["stand_in"], {1: (8, 1), 2: (9, 1)})
        added = set(p["add"])
        self.assertIn(con("Coincident", 2, 2, 8, 1), added)  # line 2 now meets the arc
        self.assertIn(con("Vertical", 8, 1, 9, 1), added)
        self.assertIn(con("Horizontal", 8, 3, 8, 1), added)
        # the dimension now measures between the stand-ins, in place (its name and formula)
        self.assertEqual(p["change"], {5: con("DistanceY", 8, 1, 9, 1, U, 0, 2.0)})
        self.assertNotIn(5, p["drop"])
        self.assertIn(3, p["drop"])

    def test_a_slanted_or_otherwise_held_leg_stays(self):
        no_direction = [c for c in self.CONS if c[0] != "Vertical"]
        self.assertIsNone(uu.plan(3, no_direction, self.KINDS))
        for extra in (con("Parallel", 3, 0, 1), con("Equal", 3, 0, 1), con("Block", 3)):
            self.assertIsNone(uu.plan(3, self.CONS + [extra], self.KINDS))

    def test_another_used_up_line_never_stands_in(self):
        kinds = dict(self.KINDS)
        p = uu.plan(3, self.CONS, kinds, avoid={8})
        self.assertEqual(p["stand_in"][1], (2, 2))


class FreeLeg(unittest.TestCase):
    """2026-12-16: the tab drawn as an AI polyline (no Horizontal / Vertical): R2 at both ends
    of its upright side (line 3). Arcs 8 (lower) and 10 (upper) meet at the side's middle;
    corner point 9 (below, on line 2) and 11 (above, on line 4). give_back left line 3 as a
    construction leg from the meeting point up to corner 11."""

    KINDS = {i: "line" for i in range(8)}
    KINDS.update({8: "arc", 9: "point", 10: "arc", 11: "point"})
    CONS = [
        con("PointOnObject", 9, 1, 2),
        con("PointOnObject", 9, 1, 3),  # 1: the lower corner on the side
        con("Tangent", 2, 2, 8, 2),
        con("Tangent", 3, 1, 8, 1),  # 3: the lower arc at the meeting point
        con("PointOnObject", 11, 1, 4),
        con("Tangent", 4, 1, 10, 2),
        con("Coincident", 11, 1, 3, 2),  # 6: the upper corner at the leg's top
        con("Tangent", 3, 1, 10, 1),  # 7: the upper arc at the meeting point
    ]

    def test_it_goes_with_the_corners_it_alone_held(self):
        p, why = uu.plan_why(3, self.CONS, self.KINDS)
        self.assertEqual(why, "")
        self.assertEqual(p["points"], [9, 11])  # only where the side crossed lines 2 and 4
        self.assertEqual(p["drop"], [1, 3, 6, 7])
        self.assertEqual(p["add"], [con("Tangent", 8, 1, 10, 1)])  # the arcs still meet tangent
        self.assertEqual(p["change"], {})

    def test_a_corner_a_dimension_measures_from_keeps_it(self):
        cons = self.CONS + [con("DistanceX", -1, 1, 11, 1, value=24.0)]
        p, why = uu.plan_why(3, cons, self.KINDS)
        self.assertIsNone(p)
        self.assertIn("old corner point 11", why)
        self.assertIn("a dimension measures from it", why)

    def test_a_parallel_keeps_it_and_says_so(self):
        p, why = uu.plan_why(3, self.CONS + [con("Parallel", 3, 0, 5)], self.KINDS)
        self.assertIsNone(p)
        self.assertEqual(why, "it is parallel to curve 5")

    def test_a_point_the_user_drew_never_goes(self):
        p, why = uu.plan_why(3, self.CONS, self.KINDS, construction={3, 9})
        self.assertIsNone(p)  # point 11 is no construction point: the user's own
        self.assertIn("point 11", why)
        p, _why = uu.plan_why(3, self.CONS, self.KINDS, keep={11})
        self.assertIsNone(p)  # (the chamfer's corner: its distances are measured from it)

    def test_arcs_at_both_ends_keep_it(self):
        cons = [c for c in self.CONS if c != con("Coincident", 11, 1, 3, 2)]
        cons.append(con("Tangent", 3, 2, 12, 1))
        kinds = dict(self.KINDS)
        kinds[12] = "arc"
        p, why = uu.plan_why(3, cons, kinds)
        self.assertIsNone(p)
        self.assertIn("both its ends", why)

    def test_the_corner_shared_with_the_next_used_up_side(self):
        # the last corner of a shape rounded all round: corner 11 is the end of line 4, which
        # is used up too (avoid) and holds nothing else: it goes with line 3
        cons = [c for c in self.CONS if c != con("PointOnObject", 11, 1, 4)]
        cons.append(con("Coincident", 11, 1, 4, 1))
        p, why = uu.plan_why(3, cons, self.KINDS, avoid={4})
        self.assertEqual(why, "")
        self.assertIn(11, p["points"])
        p, why = uu.plan_why(3, cons + [con("Parallel", 4, 0, 6)], self.KINDS, avoid={4})
        self.assertIsNone(p)  # line 4 stays: its end must keep its corner

    def test_renumbered_past_several(self):
        self.assertEqual(
            uu._renumbered(con("Tangent", 8, 1, 10, 1), [3, 9, 11]), con("Tangent", 7, 1, 8, 1)
        )
        self.assertEqual(uu._renumbered(con("Horizontal", -1), [3]), con("Horizontal", -1))


class Absorb(unittest.TestCase):
    """A rectangle (lines 4-7) drawn with its bottom side (4) on the top edge (2) of an
    outline: the edge is the side now."""

    KINDS = {i: "line" for i in range(8)}
    CONS = [
        con("Horizontal", 2),
        con("Coincident", 4, 2, 5, 1),  # 1
        con("Coincident", 5, 2, 6, 1),
        con("Coincident", 6, 2, 7, 1),
        con("Coincident", 7, 2, 4, 1),  # 4
        con("Horizontal", 4),  # 5
        con("Vertical", 5),
        con("PointOnObject", 4, 1, 2),  # 7: FreeCAD's snap of the first corner
        con("Distance", 4, 0, U, 0, U, 0, 20.0),  # 8: the side's length
    ]

    def test_the_side_goes_onto_the_edge(self):
        p = uu.plan(4, self.CONS, self.KINDS, onto=2, onto_ends={1: None, 2: None})
        self.assertEqual(p["stand_in"], {1: (7, 2), 2: (5, 1)})
        self.assertEqual(sorted(p["drop"]), [1, 4, 5, 7])
        added = set(p["add"])
        self.assertIn(con("Horizontal", 2), added)  # (left out by the solver: said already)
        self.assertIn(con("PointOnObject", 7, 2, 2), added)
        self.assertIn(con("PointOnObject", 5, 1, 2), added)
        self.assertEqual(p["change"], {8: con("Distance", 7, 2, 5, 1, U, 0, 20.0)})

    def test_corners_on_the_edge_ends_are_joined_to_them(self):
        p = uu.plan(4, self.CONS, self.KINDS, onto=2, onto_ends={1: 2, 2: None})
        self.assertIn(con("Coincident", 7, 2, 2, 2), set(p["add"]))

    def test_parallel_and_perpendicular_follow_the_edge(self):
        cons = self.CONS + [con("Perpendicular", 4, 0, 5), con("Parallel", 4, 0, 6)]
        p = uu.plan(4, cons, self.KINDS, onto=2, onto_ends={1: None, 2: None})
        added = set(p["add"])
        self.assertIn(con("Perpendicular", 2, 0, 5), added)
        self.assertIn(con("Parallel", 2, 0, 6), added)

    def test_an_equal_side_stays(self):
        cons = self.CONS + [con("Equal", 4, 0, 6)]
        self.assertIsNone(uu.plan(4, cons, self.KINDS, onto=2, onto_ends={}))


class AbsorbTwin(unittest.TestCase):
    """2026-12-15, the loose ends: a line drawn from corner to corner of an edge (line 4 on
    edge 0, its ends only snapped onto the edge's ends): the edge's ends stand in for its own;
    an Edge Polygon's side on the edge keeps its Equal (the edge is as long)."""

    KINDS = {i: "line" for i in range(6)}
    CONS = [
        con("Horizontal", 0),
        con("Coincident", 4, 1, 0, 1),  # 1: FreeCAD's snaps on the edge's ends
        con("Coincident", 4, 2, 0, 2),
        con("Horizontal", 4),  # 3
        con("Distance", 4, 0, U, 0, U, 0, 100.0),  # 4: its length
        con("Equal", 4, 0, 5),  # 5: an Edge Polygon's sides
    ]

    def test_the_edge_ends_stand_in(self):
        p = uu.plan(4, self.CONS[:5], self.KINDS, onto=0, onto_ends={1: 1, 2: 2})
        self.assertIsNotNone(p)
        self.assertEqual(p["stand_in"], {1: (0, 1), 2: (0, 2)})
        self.assertEqual(p["change"], {4: con("Distance", 0, 1, 0, 2, U, 0, 100.0)})
        self.assertNotIn(con("Coincident", 0, 1, 0, 1), set(p["add"]))  # (no point on itself)

    def test_an_equal_side_on_the_whole_edge_moves_to_it(self):
        p = uu.plan(4, self.CONS, self.KINDS, onto=0, onto_ends={1: 1, 2: 2})
        self.assertIsNotNone(p)
        self.assertIn(con("Equal", 0, 0, 5), set(p["add"]))
        self.assertIn(5, p["drop"])

    def test_an_equal_side_on_part_of_the_edge_stays(self):
        self.assertIsNone(uu.plan(4, self.CONS, self.KINDS, onto=0, onto_ends={1: 1, 2: None}))

    def test_from_the_edge_middle(self):
        """Drawn from the edge's middle (its start symmetric to the edge's ends) to its end:
        that tie only placed the start, which goes with the line."""
        cons = [
            con("Horizontal", 0),
            con("Symmetric", 0, 1, 0, 2, 4, 1),  # 1: the start at the edge's middle
            con("Coincident", 4, 2, 0, 2),  # 2
            con("Horizontal", 4),  # 3
        ]
        p = uu.plan(4, cons, self.KINDS, onto=0, onto_ends={1: None, 2: 2})
        self.assertIsNotNone(p)
        self.assertIn(1, p["drop"])
        self.assertEqual(p["stand_in"], {1: None, 2: (0, 2)})

    def test_set_along_the_edge(self):
        """A Parallel or collinear (Tangent) tie to the edge itself goes with the line (never
        a tie of the edge to itself)."""
        cons = self.CONS[:4] + [con("Parallel", 4, 0, 0), con("Tangent", 0, 0, 4)]
        p = uu.plan(4, cons, self.KINDS, onto=0, onto_ends={1: 1, 2: 2})
        self.assertIsNotNone(p)
        self.assertTrue({4, 5} <= set(p["drop"]))
        self.assertFalse([a for a in p["add"] if a[1] == a[3] == 0 and a[0] != "Distance"])


class SharedStretch(unittest.TestCase):
    """merge (2026-12-15): which stretch of a new line an older line holds, and what the new
    line gives up."""

    EDGE = ((0.0, 0.0), (100.0, 0.0))

    def test_stretch(self):
        self.assertEqual(uu.shared_stretch(((0.0, 0.0), (130.0, 0.0)), self.EDGE), (0.0, 100.0))
        self.assertEqual(uu.shared_stretch(((130.0, 0.0), (0.0, 0.0)), self.EDGE), (30.0, 130.0))
        self.assertEqual(uu.shared_stretch(((-10.0, 0.0), (50.0, 0.0)), self.EDGE), (10.0, 60.0))

    def test_no_stretch(self):
        self.assertIsNone(uu.shared_stretch(((100.0, 0.0), (130.0, 0.0)), self.EDGE))  # touching
        self.assertIsNone(uu.shared_stretch(((50.0, -5.0), (50.0, 5.0)), self.EDGE))  # crossing
        self.assertIsNone(uu.shared_stretch(((0.0, 0.001), (50.0, 0.001)), self.EDGE))  # beside

    def test_what_it_gives_up(self):
        self.assertEqual(uu.cut_kind(40.0, 0.0, 40.0), ("whole",))
        self.assertEqual(uu.cut_kind(130.0, 0.0, 100.0), ("start", 100.0))
        self.assertEqual(uu.cut_kind(60.0, 10.0, 60.0), ("end", 10.0))
        self.assertEqual(uu.cut_kind(45.0, 10.0, 30.0), ("middle", 10.0, 30.0))


class Covers(unittest.TestCase):
    EDGE = ((100.0, 220.0), (0.0, 220.0))

    def test_inside(self):
        self.assertEqual(uu.covers(self.EDGE, ((40.0, 220.0), (60.0, 220.0))), (None, None))

    def test_the_same_line_either_way(self):
        self.assertEqual(uu.covers(self.EDGE, ((0.0, 220.0), (100.0, 220.0))), (2, 1))
        self.assertEqual(uu.covers(self.EDGE, self.EDGE), (1, 2))

    def test_not_covered(self):
        self.assertIsNone(uu.covers(self.EDGE, ((90.0, 220.0), (110.0, 220.0))))  # past its end
        self.assertIsNone(uu.covers(self.EDGE, ((40.0, 220.0), (60.0, 220.01))))  # not on it
        self.assertIsNone(uu.covers(self.EDGE, ((40.0, 220.0), (40.0, 220.0))))  # no length


if __name__ == "__main__":
    unittest.main()
