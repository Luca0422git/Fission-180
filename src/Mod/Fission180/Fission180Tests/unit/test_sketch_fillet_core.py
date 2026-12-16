# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's sketch Fillet between lines, arcs and circles: the arc, the fit, the pointer's
radius (no FreeCAD)."""

import math
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from fission180 import sketch_fillet_core as core  # noqa: E402

BOTTOM = ("line", (0.0, 0.0), (40.0, 0.0))
RIGHT = ("line", (40.0, 0.0), (40.0, 30.0))
# a quarter arc from (55, 15) to (40, 0) about (55, 0): it leaves (40, 0) straight up
ARC = ("arc", (55.0, 0.0), 15.0, math.pi / 2, math.pi)


def near(a, b, tol=1e-7):
    return abs(a[0] - b[0]) <= tol and abs(a[1] - b[1]) <= tol


class TwoLines(unittest.TestCase):
    def test_square_corner(self):
        centre, t1, t2 = core.fillet(BOTTOM, RIGHT, 5.0, (20.0, 0.0), (40.0, 15.0))
        self.assertTrue(near(centre, (35.0, 5.0)))
        self.assertTrue(near(t1, (35.0, 0.0)))
        self.assertTrue(near(t2, (40.0, 5.0)))

    def test_too_big_is_refused(self):
        with self.assertRaises(core.FilletError):
            core.check(BOTTOM, RIGHT, 45.0, (20.0, 0.0), (40.0, 15.0))

    def test_parallel_lines_make_none(self):
        top = ("line", (0.0, 10.0), (40.0, 10.0))
        with self.assertRaises(core.FilletError):
            core.fillet(BOTTOM, top, 5.0, (20.0, 0.0), (20.0, 10.0))

    def test_pointer_radius(self):
        # the arc passes as far from the corner as the pointer is: r (sqrt 2 - 1) = d
        r = core.radius_through(BOTTOM, RIGHT, (20.0, 0.0), (40.0, 15.0), (37.0, 3.0), 30.0)
        d = math.hypot(3.0, 3.0)
        self.assertAlmostEqual(r * (math.sqrt(2.0) - 1.0), d, places=6)

    def test_lines_that_do_not_touch(self):
        right = ("line", (40.0, 5.0), (40.0, 30.0))
        centre, t1, t2 = core.check(BOTTOM, right, 4.0, (20.0, 0.0), (40.0, 15.0))
        self.assertTrue(near(centre, (36.0, 4.0)))
        self.assertTrue(near(t2, (40.0, 4.0)))  # past the line's end: FreeCAD extends it


class LineAndArc(unittest.TestCase):
    def test_arc_touches_both(self):
        centre, t1, t2 = core.check(BOTTOM, ARC, 4.0, (20.0, 0.0), (44.4, 10.6))
        # 4 from the line and 15 + 4 from the arc's centre
        self.assertAlmostEqual(centre[1], 4.0)
        self.assertAlmostEqual(math.hypot(centre[0] - 55.0, centre[1]), 19.0)
        self.assertAlmostEqual(math.hypot(t2[0] - 55.0, t2[1]), 15.0)
        self.assertAlmostEqual(math.hypot(t2[0] - centre[0], t2[1] - centre[1]), 4.0)
        self.assertTrue(near(t1, (centre[0], 0.0)))

    def test_order_of_the_picks_does_not_matter(self):
        a = core.fillet(BOTTOM, ARC, 4.0, (20.0, 0.0), (44.4, 10.6))
        b = core.fillet(ARC, BOTTOM, 4.0, (44.4, 10.6), (20.0, 0.0))
        self.assertTrue(near(a[0], b[0]))

    def test_corner(self):
        self.assertTrue(near(core.corner_of(BOTTOM, ARC, (20.0, 0.0), (44.4, 10.6)), (40.0, 0.0)))

    def test_bigger_than_the_line(self):
        with self.assertRaises(core.FilletError):
            core.check(BOTTOM, ARC, 100.0, (20.0, 0.0), (44.4, 10.6))  # past (0, 0)

    def test_preview_arc_ends_on_the_touch_points(self):
        centre, t1, t2 = core.fillet(BOTTOM, ARC, 4.0, (20.0, 0.0), (44.4, 10.6))
        points = core.arc_points(centre, t1, t2)
        self.assertTrue(near(points[0], t1, 1e-9))
        self.assertTrue(near(points[-1], t2, 1e-9))


class WhichCorner(unittest.TestCase):
    """2026-12-15: the AI's fillet of a line and an arc took the curves' middles as the pick
    points; the line (0,0)-(40,0) meets the arc's circle (about (31, 6)) again at x = 22, nearer
    its middle than the corner (40, 0) where the two are joined, and the fillet was sized there
    ("larger than the second curve", refused)."""

    CENTRE = (31.0, 6.0)
    RADIUS = math.hypot(9.0, 6.0)
    # from the corner (40, 0) anticlockwise up to the top of its circle
    TWICE = ("arc", CENTRE, RADIUS, math.atan2(-6.0, 9.0), math.pi / 2)
    MIDDLES = ((20.0, 0.0), (31.0 + RADIUS * math.cos(0.4), 6.0 + RADIUS * math.sin(0.4)))

    def test_the_middles_are_nearer_the_other_crossing(self):
        crossings = sorted(core.crossings(BOTTOM, self.TWICE))
        self.assertTrue(near(crossings[0], (22.0, 0.0)) and near(crossings[1], (40.0, 0.0)))
        nearest = min(
            crossings,
            key=lambda p: sum(math.hypot(p[0] - q[0], p[1] - q[1]) for q in self.MIDDLES),
        )
        self.assertTrue(near(nearest, (22.0, 0.0)))

    def test_joined_curves_meet_where_they_are_joined(self):
        self.assertEqual(len(core.joined_at(BOTTOM, self.TWICE)), 1)
        self.assertTrue(near(core.corner_of(BOTTOM, self.TWICE, *self.MIDDLES), (40.0, 0.0)))
        self.assertTrue(near(core.corner_at(BOTTOM, self.TWICE, [(0.0, 0.0)]), (40.0, 0.0)))

    def test_points_next_to_the_corner_round_it(self):
        refs = core.refs_at(BOTTOM, self.TWICE, (40.0, 0.0))
        for order in ((BOTTOM, self.TWICE, refs), (self.TWICE, BOTTOM, refs[::-1])):
            c1, c2, (r1, r2) = order
            centre, t1, t2 = core.check(c1, c2, 1.0, r1, r2)
            self.assertLess(math.hypot(centre[0] - 40.0, centre[1]), 2.0)  # at (40, 0)
            self.assertAlmostEqual(centre[1], 1.0)  # 1 above the line, inside the circle
            self.assertAlmostEqual(
                math.hypot(centre[0] - 31.0, centre[1] - 6.0), self.RADIUS - 1.0
            )
        self.assertEqual(core.takes_whole(BOTTOM, self.TWICE, 1.0, *refs), (False, False))

    def test_the_plain_corner_is_the_same_as_with_the_middles(self):
        refs = core.refs_at(BOTTOM, ARC, (40.0, 0.0))
        a = core.check(BOTTOM, ARC, 4.0, *refs)
        b = core.check(BOTTOM, ARC, 4.0, (20.0, 0.0), (44.4, 10.6))
        for p, q in zip(a, b):
            self.assertTrue(near(p, q, 1e-9))
        self.assertAlmostEqual(
            core.largest_radius(BOTTOM, ARC, refs[0], refs[1], 4.0),
            core.largest_radius(BOTTOM, ARC, (20.0, 0.0), (44.4, 10.6), 4.0),
        )

    def test_a_d_shape_each_corner(self):
        line = ("line", (-10.0, 0.0), (10.0, 0.0))
        arc = ("arc", (0.0, 0.0), 10.0, 0.0, math.pi)  # over it, from (10, 0) to (-10, 0)
        self.assertEqual(len(core.joined_at(line, arc)), 2)
        for x in (10.0, -10.0):
            corner = core.corner_at(line, arc, [(x, 0.0)])
            self.assertTrue(near(corner, (x, 0.0)))
            centre, _t1, _t2 = core.check(line, arc, 2.0, *core.refs_at(line, arc, corner))
            self.assertAlmostEqual(centre[0], math.copysign(math.sqrt(60.0), x))
            self.assertAlmostEqual(centre[1], 2.0)

    def test_curves_not_joined_the_crossing_nearest_the_point(self):
        line = ("line", (0.0, 0.0), (50.0, 0.0))  # through the circle, ends at neither crossing
        circle = ("circle", (30.0, 0.0), 10.0)
        self.assertEqual(core.joined_at(line, circle), [])
        self.assertTrue(near(core.corner_at(line, circle, [(18.0, 1.0)]), (20.0, 0.0)))
        self.assertTrue(near(core.corner_at(line, circle, [(41.0, 1.0)]), (40.0, 0.0)))
        self.assertIsNone(core.refs_at(line, circle, (20.0, 0.0)))  # (not joined)


class Largest(unittest.TestCase):
    """Luca's limits (2026-10-21): the largest fillet runs to the far end of a curve and
    takes it whole: found exactly, so no sliver of the curve is left."""

    def test_square_corner_the_shorter_line(self):
        refs = ((20.0, 0.0), (40.0, 15.0))
        r = core.largest_radius(BOTTOM, RIGHT, refs[0], refs[1], 5.0)
        self.assertAlmostEqual(r, 30.0, places=9)  # the 30 mm line runs out
        self.assertEqual(core.takes_whole(BOTTOM, RIGHT, r, *refs), (False, True))
        rest1, rest2 = core.leftovers(BOTTOM, RIGHT, r, *refs)
        self.assertAlmostEqual(rest1, 10.0, places=6)
        self.assertGreaterEqual(rest2, 0.0)
        self.assertLess(rest2, 1e-9)
        # from a radius too big, the same limit
        self.assertAlmostEqual(core.largest_radius(BOTTOM, RIGHT, refs[0], refs[1], 80.0), r)

    def test_reaching_the_end_fits(self):
        refs = ((20.0, 0.0), (40.0, 15.0))
        core.check(BOTTOM, RIGHT, 30.0, *refs)  # the whole 30 mm line
        with self.assertRaises(core.FilletError):
            core.check(BOTTOM, RIGHT, 30.01, *refs)
        self.assertEqual(core.takes_whole(BOTTOM, RIGHT, 29.0, *refs), (False, False))

    def test_line_and_arc(self):
        refs = ((20.0, 0.0), (44.4, 10.6))
        r = core.largest_radius(BOTTOM, ARC, refs[0], refs[1], 4.0)
        self.assertIsNotNone(r)
        self.assertEqual(core.takes_whole(BOTTOM, ARC, r, *refs), (True, False))
        core.check(BOTTOM, ARC, r, *refs)
        with self.assertRaises(core.FilletError):
            core.check(BOTTOM, ARC, r * 1.001, *refs)

    def test_a_short_arc_runs_out(self):
        short = ("arc", (55.0, 0.0), 15.0, math.pi * 0.8, math.pi)
        refs = (
            (20.0, 0.0),
            (55.0 + 15.0 * math.cos(math.pi * 0.9), 15.0 * math.sin(math.pi * 0.9)),
        )
        r = core.largest_radius(BOTTOM, short, refs[0], refs[1], 4.0)
        self.assertEqual(core.takes_whole(BOTTOM, short, r, *refs), (False, True))
        self.assertAlmostEqual(core.leftovers(BOTTOM, short, r, *refs)[1], 0.0, places=9)

    def test_circles_have_no_limit_from_their_length(self):
        a = ("circle", (0.0, 0.0), 10.0)
        self.assertEqual(core.leftover(a, (10.0, 0.0), (10.0, 0.0)), None)


class Circles(unittest.TestCase):
    def test_two_circles(self):
        a = ("circle", (0.0, 0.0), 10.0)
        b = ("circle", (30.0, 0.0), 10.0)
        centre, t1, t2 = core.fillet(a, b, 8.0, (8.0, 6.0), (22.0, 6.0))
        self.assertAlmostEqual(math.hypot(*centre), 18.0)
        self.assertAlmostEqual(math.hypot(centre[0] - 30.0, centre[1]), 18.0)
        self.assertGreater(centre[1], 0.0)  # on the side of the picks

    def test_suggested_radius(self):
        self.assertAlmostEqual(core.suggested(BOTTOM, RIGHT), 6.0)


class SeveralCorners(unittest.TestCase):
    """Several corners filleted at once (Luca, 2026-11-02). Two fillets on one line may use it
    up between them, never more (2026-12-15: the 1 % kept back made R2 on a 4 mm side
    R1.980075 with 0.04 mm stubs; Fusion's arcs then meet in one point)."""

    B = ("line", (0.0, 0.0), (40.0, 0.0))  # a 40 x 30 rectangle's bottom
    R = ("line", (40.0, 0.0), (40.0, 30.0))
    L = ("line", (0.0, 30.0), (0.0, 0.0))
    T = ("line", (40.0, 30.0), (0.0, 30.0))

    @staticmethod
    def mid(line):
        return ((line[1][0] + line[2][0]) / 2.0, (line[1][1] + line[2][1]) / 2.0)

    def corners(self, *pairs):
        sides = {"b": self.B, "r": self.R, "l": self.L, "t": self.T}
        return [
            (sides[a], sides[b], self.mid(sides[a]), self.mid(sides[b]), (a, b)) for a, b in pairs
        ]

    def test_two_corners_on_the_bottom_share_it(self):
        both = self.corners(("b", "l"), ("b", "r"))
        self.assertTrue(core.shared_fit(both, 10.0))
        self.assertTrue(core.shared_fit(both, 20.0))  # 20 + 20 use the bottom up: they meet
        self.assertFalse(core.shared_fit(both, 20.001))  # more would overrun it
        self.assertEqual(core.largest_shared(both, 25.0), 20.0)  # exact, not 19.8 or 19.99999

    def test_the_limit_is_the_round_number_it_is(self):
        """R2 at both ends of a 4 mm side (Luca's sketch, 2026-12-15): the limit is 2 itself,
        so a radius typed as 2 fits as it is."""
        side = ("line", (60.0, 220.0), (60.0, 224.0))
        below = ("line", (100.0, 220.0), (60.0, 220.0))
        above = ("line", (60.0, 224.0), (40.0, 224.0))
        mid = self.mid
        both = [
            (below, side, mid(below), mid(side), ("below", "side")),
            (side, above, mid(side), mid(above), ("side", "above")),
        ]
        self.assertEqual(core.largest_shared(both, 4.0), 2.0)
        self.assertTrue(core.shared_fit(both, 2.0))
        self.assertTrue(core.shared_fit(both, 2.0 + 1e-10))  # rounding: still 2
        self.assertFalse(core.shared_fit(both, 2.01))
        length, used = core.shared_use(both, 2.0)["side"]
        self.assertAlmostEqual(used, length, places=12)

    def test_a_limit_that_is_no_round_number_stays_exact(self):
        both = self.corners(("b", "l"), ("b", "r"))
        sides = {"b": ("line", (0.0, 0.0), (40.0 / 3.0, 0.0))}
        odd = [
            (sides["b"], self.L, self.mid(sides["b"]), self.mid(self.L), ("b", "l")),
            (sides["b"], ("line", (40.0 / 3.0, 0.0), (40.0 / 3.0, 30.0)), self.mid(sides["b"]),
             (40.0 / 3.0, 15.0), ("b", "r")),
        ]
        r = core.largest_shared(odd, 25.0)
        self.assertAlmostEqual(r, 20.0 / 3.0, places=11)
        self.assertLessEqual(r, 20.0 / 3.0 + 1e-12)  # never past the meeting point
        self.assertTrue(core.shared_fit(both, 10.0))

    def test_corners_with_nothing_shared_keep_their_own_limit(self):
        apart = self.corners(("b", "l"), ("t", "r"))
        self.assertEqual(core.largest_shared(apart, 25.0), 25.0)

    def test_a_single_corner_is_not_limited_here(self):
        self.assertEqual(core.largest_shared(self.corners(("b", "l")), 28.0), 28.0)

    def test_three_corners_the_shorter_shared_side_rules(self):
        three = self.corners(("b", "l"), ("b", "r"), ("r", "t"))  # right side (30) shared too
        self.assertEqual(core.largest_shared(three, 25.0), 15.0)


class RadiusHandle(unittest.TestCase):
    """The arrow that drags the radius (Luca, 2026-11-10: the pointer no longer sizes it)."""

    REFS = ((20.0, 0.0), (40.0, 15.0))

    def test_it_stands_on_the_arc_middle(self):
        foot, d = core.handle(BOTTOM, RIGHT, 6.0, *self.REFS)
        # the arc about (34, 6): its middle 6 from the centre towards the corner (40, 0)
        k = 6.0 / math.sqrt(2.0)
        self.assertTrue(near(foot, (34.0 + k, 6.0 - k)))
        self.assertTrue(near(foot, core.arc_middle(BOTTOM, RIGHT, 6.0, *self.REFS)))

    def test_it_points_the_way_the_radius_grows(self):
        _foot, d = core.handle(BOTTOM, RIGHT, 6.0, *self.REFS)
        self.assertTrue(near(d, (-1.0 / math.sqrt(2.0), 1.0 / math.sqrt(2.0)), 1e-9))

    def test_dragged_along_it(self):
        foot, d = core.handle(BOTTOM, RIGHT, 6.0, *self.REFS)
        # the middle moves sqrt 2 - 1 per mm of radius in a square corner: 4 more of radius
        r = core.radius_along(
            BOTTOM, RIGHT, *self.REFS, foot, d, 4.0 * (math.sqrt(2.0) - 1.0), 1e-3, 30.0
        )
        self.assertAlmostEqual(r, 10.0, places=9)

    def test_not_dragged_stays(self):
        foot, d = core.handle(BOTTOM, RIGHT, 6.0, *self.REFS)
        r = core.radius_along(BOTTOM, RIGHT, *self.REFS, foot, d, 0.0, 1e-3, 30.0)
        self.assertAlmostEqual(r, 6.0, places=9)

    def test_past_the_ends_it_stops_there(self):
        foot, d = core.handle(BOTTOM, RIGHT, 6.0, *self.REFS)
        self.assertEqual(core.radius_along(BOTTOM, RIGHT, *self.REFS, foot, d, 500.0, 1e-3, 30.0), 30.0)
        self.assertEqual(core.radius_along(BOTTOM, RIGHT, *self.REFS, foot, d, -500.0, 0.5, 30.0), 0.5)

    def test_line_and_arc(self):
        refs = ((20.0, 0.0), (44.4, 10.6))
        foot, d = core.handle(BOTTOM, ARC, 4.0, *refs)
        r = core.radius_along(BOTTOM, ARC, *refs, foot, d, 0.0, 1e-3, 10.0)
        self.assertAlmostEqual(r, 4.0, places=7)
        # a little further along the arrow: a bigger radius, its middle where the arrow went
        r2 = core.radius_along(BOTTOM, ARC, *refs, foot, d, 0.5, 1e-3, 10.0)
        self.assertGreater(r2, 4.0)
        m = core.arc_middle(BOTTOM, ARC, r2, *refs)
        self.assertAlmostEqual((m[0] - foot[0]) * d[0] + (m[1] - foot[1]) * d[1], 0.5, places=7)

    def test_no_range_no_radius(self):
        foot, d = core.handle(BOTTOM, RIGHT, 6.0, *self.REFS)
        self.assertIsNone(core.radius_along(BOTTOM, RIGHT, *self.REFS, foot, d, 0.0, 5.0, 5.0))


if __name__ == "__main__":
    unittest.main()
