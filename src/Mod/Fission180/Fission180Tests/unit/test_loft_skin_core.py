# SPDX-License-Identifier: LGPL-2.1-or-later
"""The rules of Fission 180's own loft skin (fission180/loft_skin_core.py), without FreeCAD."""

import math
import unittest

from fission180 import loft_skin_core as core


class Splines(unittest.TestCase):
    def test_a_cubic_is_itself(self):
        def f(x):
            return (x**3 - 2 * x, 5 * x**2)

        xs = [0.0, 0.4, 1.0, 1.7, 2.0]
        s = core.Spline(xs, [f(x) for x in xs], ((-2.0, 0.0), (10.0, 20.0)))
        for x in (0.1, 0.9, 1.33, 1.99):
            for got, want in zip(s.at(x), f(x)):
                self.assertAlmostEqual(got, want, 12)

    def test_periodic_is_smooth_where_it_closes(self):
        for n in (2, 3, 5, 8):
            xs = [i + 0.3 * math.sin(i) for i in range(n)] + [float(n)]
            values = [(math.sin(2 * math.pi * x / n), math.cos(3 * x)) for x in xs[:-1]]
            s = core.Spline(xs, values + values[:1], "periodic")
            for k in range(2):  # the second derivative on both sides of the seam
                after = (s.at(1e-5, 1)[k] - s.at(0.0, 1)[k]) / 1e-5
                before = (s.at(n, 1)[k] - s.at(n - 1e-5, 1)[k]) / 1e-5
                self.assertAlmostEqual(before, after, 2)

    def test_end_slope_of_a_quartic_is_exact(self):
        rows = [(x**4 + 2 * x,) for x in range(5)]
        self.assertAlmostEqual(core.end_slope([0, 1, 2, 3, 4], rows)[0], 2.0, 12)

    def test_control_points_make_the_same_curve(self):
        xs = [0.0, 0.2, 0.7, 1.0]
        s = core.Spline(xs, [(0.0,), (1.0,), (-1.0,), (2.0,)])
        from fission180 import loft_ends_core as ends

        knots = [0.0] * 3 + xs + [1.0] * 3
        poles = core.poles_of(s)
        self.assertEqual(len(poles), len(xs) + 2)
        for x in (0.05, 0.2, 0.5, 0.95):
            self.assertAlmostEqual(ends.evaluate(knots, poles, x)[0], s.at(x)[0], 12)


class Matching(unittest.TestCase):
    def shares(self, pieces):
        return [[round(v, 6) for v in row] for p in pieces for _x, row in p.nodes[:1]]

    def test_corners_pair_from_the_start_point(self):
        square = [0.0, 0.25, 0.5, 0.75]
        a, b = core.Outline(square, [0.0], True), core.Outline(square, [0.25], True)
        pieces = core.match_pieces([a, b])
        self.assertEqual(self.shares(pieces), [[0.0, 0.25], [0.25, 0.5], [0.5, 0.75], [0.75, 1.0]])

    def test_a_circle_is_divided_like_the_square(self):
        square = core.Outline([0.0, 0.25, 0.5, 0.75], [0.25], True)
        pieces = core.match_pieces([square, core.Outline([], [0.1], True)])
        self.assertEqual(self.shares(pieces), [[0.25, 0.1], [0.5, 0.35], [0.75, 0.6], [1.0, 0.85]])

    def test_circles_with_rails_stay_one_face(self):
        a = core.Outline([], [0.0, 0.25, 0.5, 0.75], True)
        b = core.Outline([], [0.1, 0.4, 0.6, 0.9], True)
        pieces = core.match_pieces([a, b])
        self.assertEqual(len(pieces), 1)
        self.assertTrue(pieces[0].ring)
        self.assertEqual(sorted(pieces[0].rails), [0, 1, 2, 3])

    def test_rails_that_cross_are_refused(self):
        a = core.Outline([], [0.0, 0.3, 0.6], True)
        b = core.Outline([], [0.0, 0.6, 0.3], True)
        with self.assertRaisesRegex(core.SkinError, "cross each other"):
            core.match_pieces([a, b])

    def test_two_rails_in_one_place_are_refused(self):
        a = core.Outline([], [0.0, 0.3, 0.3], True)
        with self.assertRaisesRegex(core.SkinError, "same place"):
            core.match_pieces([a, core.Outline([], [0.0, 0.3, 0.6], True)])

    def test_the_way_along_never_turns_back(self):
        nodes = [(0.0, [0.0]), (0.1, [0.6]), (0.2, [0.62]), (1.0, [1.0])]
        way = core.share_map(nodes, 0)
        last = -1.0
        for k in range(101):
            here = way.at(k / 100.0)[0]
            self.assertGreaterEqual(here, last)
            last = here


class Fitting(unittest.TestCase):
    CORNERS = [(1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (-1.0, 0.0, 0.0), (0.0, -1.0, 0.0)]

    def test_one_rail_moves(self):
        fit = core.Fit([(1, 0, 0)], [(3, 1, 5)], (0, 0, 1))
        self.assertEqual(fit.apply((0.0, 0.0, 0.0)), (2, 1, 5))

    def test_three_rails_are_met_exactly(self):
        there = [(2.0, 0.0, 1.0), (0.0, 3.0, 1.0), (-1.0, 0.0, 1.0)]
        fit = core.Fit(self.CORNERS[:3], there, (0, 0, 1))
        for h, t in zip(self.CORNERS, there):
            for got, want in zip(fit.apply(h), t):
                self.assertAlmostEqual(got, want, 12)

    def test_four_rails_even_growth_leaves_nothing(self):
        there = [core.mul(c, 1.5) for c in self.CORNERS]
        fit = core.Fit(self.CORNERS, there, (0, 0, 1))
        self.assertLess(max(core.norm(d) for d in fit.left), 1e-12)

    def test_one_rail_out_of_four(self):
        there = [(2.0, 0.0, 0.0)] + self.CORNERS[1:]
        fit = core.Fit(self.CORNERS, there, (0, 0, 1))
        left = core.Leftover([0.0, 0.25, 0.5, 0.75], [False] * 4, fit.left, True)
        for place, h, t in zip((0.0, 0.25, 0.5, 0.75), self.CORNERS, there):
            got = core.add(fit.apply(h), left.at(place))
            for x, y in zip(got, t):
                self.assertAlmostEqual(x, y, 12)

    def test_between_rails_on_corners_a_side_stays_straight(self):
        left = core.Leftover(
            [0.0, 0.25, 0.5, 0.75], [True] * 4, [(1, 0, 0), (0, 0, 0), (0, 0, 0), (0, 0, 0)], True
        )
        self.assertAlmostEqual(left.at(0.125)[0], 0.5, 12)
        self.assertAlmostEqual(left.at(0.0625)[0], 0.75, 12)
        self.assertAlmostEqual(left.at(0.875)[0], 0.5, 12)

    def test_rails_on_one_line_are_seen(self):
        line = [(0, 0, 0), (1, 0.001, 0), (2, 0, 0)]
        self.assertTrue(core.on_one_line(line, (0, 0, 1)))
        self.assertFalse(core.on_one_line(self.CORNERS[:3], (0, 0, 1)))


class Turning(unittest.TestCase):
    def test_a_quarter_turn_goes_round_the_shared_line(self):
        turn = core.Turn((0, 1, 0), (-1, 0, 0), (30, 0, 0), (0, 30, 0))
        half = turn.middle(0.5)
        self.assertAlmostEqual(core.norm(half), 30.0, 12)
        self.assertAlmostEqual(half[0], half[1], 12)

    def test_there_and_back(self):
        turn = core.Turn((0, 1, 0), (0, -1, 0), (30, 0, 0), (-30, 0, 0))
        for got, want in zip(turn.middle(0.5), (0, 30, 0)):
            self.assertAlmostEqual(got, want, 12)

    def test_parallel_profiles_move_straight(self):
        turn = core.Turn((0, 0, 1), (0, 0, 1), (0, 0, 0), (4, 0, 10))
        self.assertEqual(turn.middle(0.5), (2.0, 0.0, 5.0))
        self.assertEqual(turn.normal(0.5), (0, 0, 1))


class Weight(unittest.TestCase):
    def test_the_lift_of_the_patch_weight(self):
        from importlib.util import find_spec

        if find_spec("FreeCAD") is None:
            self.skipTest("surface_patch_weight imports FreeCAD")
        from fission180.surface_patch_weight import lift

        for w in (0.1, 0.5, 2.0):
            c = 2 * w
            self.assertAlmostEqual(lift(1.0, w), 2 * c / (c + 1), 12)
            self.assertAlmostEqual(lift(0.0, w), 0.0, 12)
            self.assertAlmostEqual((lift(1e-7, w) - lift(-1e-7, w)) / 2e-7, 1.0, 5)


if __name__ == "__main__":
    unittest.main()
