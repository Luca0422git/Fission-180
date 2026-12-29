# SPDX-License-Identifier: LGPL-2.1-or-later
"""The arithmetic of the live pictures of Press Pull, Shell and Extrude
(fission180/live_core.py): how a point of a moved face moves (alone, at an edge beside a face
that stays, at a corner of two moved faces), how an outline corner moves in its plane for a
taper, where the ends of an extrusion are, and the quads between two rows. Runs without
FreeCAD; the pictures against FreeCAD's exact solids: test_live_shapes_freecad.py."""

import math
import os
import sys
import random
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import live_core as core  # noqa: E402

X, Y, Z = (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)


def close(a, b, tol=1e-9):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


class OffsetMove(unittest.TestCase):
    def test_a_face_alone_moves_along_its_normal(self):
        self.assertTrue(close(core.offset_move([(Z, 1.0)]), Z))

    def test_beside_a_face_that_stays_it_slides_along_it(self):
        # a box's top pulled up: its edge with a side stays on the side's plane
        w = core.offset_move([(Z, 1.0), (X, 0.0)])
        self.assertTrue(close(w, Z))
        # a corner: on two sides
        self.assertTrue(close(core.offset_move([(Z, 1.0), (X, 0.0), (Y, 0.0)]), Z))

    def test_beside_a_sloping_face_it_keeps_the_slope(self):
        s = core.unit((1.0, 0.0, 1.0))  # a 45 deg slope beside the top
        w = core.offset_move([(Z, 1.0), (s, 0.0)])
        self.assertAlmostEqual(core.dot(w, Z), 1.0)
        self.assertAlmostEqual(core.dot(w, s), 0.0)

    def test_two_moved_faces_meet_in_a_sharp_corner(self):
        w = core.offset_move([(Z, 1.0), (X, 1.0)])
        self.assertTrue(close(w, (1.0, 0.0, 1.0)))
        w = core.offset_move([(Z, 1.0), (X, 1.0), (Y, 1.0)])
        self.assertTrue(close(w, (1.0, 1.0, 1.0)))

    def test_tangent_faces_count_once(self):
        # a flat face continued smoothly by a round one: one direction
        self.assertTrue(close(core.offset_move([(Z, 1.0), (Z, 1.0)]), Z))
        # the moved one decides over a tangent face that stays
        self.assertTrue(close(core.offset_move([(Z, 0.0), (Z, 1.0)]), Z))

    def test_nothing_moves(self):
        self.assertTrue(close(core.offset_move([(X, 0.0), (Y, 0.0)]), (0.0, 0.0, 0.0)))
        self.assertTrue(close(core.offset_move([]), (0.0, 0.0, 0.0)))

    def test_shell_rim_point(self):
        # Shell: a side wall moved inward (its outward normal X, by -t) at the opened top
        w = core.offset_move([(X, 1.0), (Z, 0.0)])
        self.assertTrue(close(core.scale(w, -2.0), (-2.0, 0.0, 0.0)))

    def test_four_directions_keep_the_moved_ones(self):
        tilted = core.unit((1.0, 1.0, 1.0))
        w = core.offset_move([(Z, 1.0), (X, 0.0), (Y, 0.0), (tilted, 0.0)])
        self.assertAlmostEqual(core.dot(w, Z), 1.0)


class InPlane(unittest.TestCase):
    def test_a_straight_side_moves_square_to_itself(self):
        self.assertTrue(close(core.in_plane_move([X], Z), X))

    def test_a_corner_moves_along_its_bisector(self):
        w = core.in_plane_move([X, Y], Z)
        self.assertTrue(close(w, (1.0, 1.0, 0.0)))  # both sides move by 1

    def test_stays_in_the_plane(self):
        w = core.in_plane_move([core.unit((1.0, 0.0, 0.3))], Z)
        self.assertAlmostEqual(w[2], 0.0)


class ExtrudeEnds(unittest.TestCase):
    def test_one_side(self):
        self.assertEqual(core.extrude_ends("one_side", 10.0), [(0.0, 0.0), (10.0, 10.0)])
        self.assertEqual(core.extrude_ends("one_side", 5.0, start=2.0), [(2.0, 0.0), (7.0, 5.0)])

    def test_symmetric(self):
        self.assertEqual(core.extrude_ends("symmetric", 10.0), [(-5.0, 5.0), (5.0, 5.0)])
        self.assertEqual(
            core.extrude_ends("symmetric", 10.0, measurement="half"), [(-10.0, 10.0), (10.0, 10.0)]
        )

    def test_two_sides(self):
        self.assertEqual(core.extrude_ends("two_sides", 8.0, 3.0), [(-3.0, 3.0), (8.0, 8.0)])

    def test_taper_offset(self):
        self.assertAlmostEqual(core.taper_offset(10.0, 45.0), 10.0)
        self.assertAlmostEqual(core.taper_offset(10.0, 0.0), 0.0)
        self.assertAlmostEqual(core.taper_offset(4.0, 10.0), 4.0 * math.tan(math.radians(10.0)))

    def test_a_positive_taper_widens(self):
        """Luca, 2026-12-17: +15.7 degrees over 19.41 mm widened the extrusion, the picture
        narrowed. The outline moves away from what it encloses for a positive taper."""
        self.assertAlmostEqual(core.taper_offset(19.41, 15.7), 5.4559049414, places=8)
        self.assertLess(core.taper_offset(19.41, -15.7), 0.0)
        # a square's corner moves out along its bisector: both sides move by the offset
        w = core.scale(core.in_plane_move([X, Y], Z), core.taper_offset(10.0, 45.0))
        self.assertTrue(close(w, (10.0, 10.0, 0.0)))


class Kink(unittest.TestCase):
    def test_one_side_is_straight(self):
        self.assertFalse(core.kinked([(0.0, 0.0), (10.0, 3.0)], 0.0))

    def test_a_taper_on_both_sides_turns_at_the_profile(self):
        # Symmetric: both ends widen; Two Sides with tapers of the same sign
        self.assertTrue(core.kinked([(-5.0, 0.4), (5.0, 0.4)], 0.0))
        self.assertTrue(core.kinked([(-3.0, 0.5), (8.0, 0.8)], 0.0))

    def test_opposite_tapers_go_straight_through(self):
        # Two Sides: +t over 8 and -t over 3 lie on one line through the profile's plane
        t = math.tan(math.radians(6.0))
        self.assertFalse(core.kinked([(-3.0, -3.0 * t), (8.0, 8.0 * t)], 0.0))
        self.assertFalse(core.kinked([(2.0, 0.0), (12.0, 0.0)], 2.0))  # no taper, offset start

    def test_no_length(self):
        self.assertFalse(core.kinked([(1.0, 0.0), (1.0, 0.0)], 1.0))


class TurnOver(unittest.TestCase):
    def test_a_rectangles_short_side_shrinks_to_nothing(self):
        # a 30 x 20 rectangle: the 20 mm side's corners move out along their bisectors,
        # (-1, -1) and (-1, +1) per unit of offset, so narrowing (a negative offset) takes 2
        # off it per unit and it is gone at -10; widening never turns it over
        side = ((0.0, 20.0, 0.0), (0.0, 2.0, 0.0))
        lo, hi = core.turn_over_range([side, ((30.0, 0.0, 0.0), (2.0, 0.0, 0.0))])
        self.assertAlmostEqual(lo, -10.0)
        self.assertEqual(hi, math.inf)

    def test_a_circle_at_its_radius(self):
        # a piece of a circle of radius 5 grows with it: (r + b) / r
        s = (1.0, 0.0, 0.0)
        self.assertAlmostEqual(core.turn_over_range([(s, core.scale(s, 1.0 / 5.0))])[0], -5.0)

    def test_an_inward_corner_shrinks_when_widening(self):
        # the side between an inward and an outward corner gets shorter as the outline widens
        lo, hi = core.turn_over_range([((8.0, 0.0, 0.0), (-1.0, 0.0, 0.0))])
        self.assertAlmostEqual(hi, 8.0)
        self.assertEqual(lo, -math.inf)

    def test_nothing_moves(self):
        self.assertEqual(core.turn_over_range([]), (-math.inf, math.inf))
        self.assertEqual(
            core.turn_over_range([((1.0, 0.0, 0.0), (0.0, 0.0, 0.0))]), (-math.inf, math.inf)
        )


class Quads(unittest.TestCase):
    def test_strip(self):
        tris = core.strip(3, 0, 10)
        self.assertEqual(len(tris), 4)
        self.assertEqual(tris[0], (0, 1, 11))
        self.assertEqual(tris[1], (0, 11, 10))

    def test_near_polyline(self):
        line = [(0.0, 0.0, 0.0), (10.0, 0.0, 0.0), (10.0, 10.0, 0.0)]
        self.assertTrue(core.near_polyline((5.0, 0.001, 0.0), line, 0.01))
        self.assertTrue(core.near_polyline((10.0, 5.0, 0.0), line, 0.01))
        self.assertFalse(core.near_polyline((5.0, 5.0, 0.0), line, 0.01))
        self.assertFalse(core.near_polyline((0.0, 0.0, 0.0), [], 0.01))
        self.assertFalse(core.near_polyline((0.0, 0.0, 0.0), [(0.0, 0.0, 0.0)], 0.01))

    def test_near_polyline_says_what_its_plain_wording_says(self):
        def plain(p, line, tol):
            for a, b in zip(line, line[1:]):
                lo = [min(a[i], b[i]) - tol for i in range(3)]
                hi = [max(a[i], b[i]) + tol for i in range(3)]
                if any(p[i] < lo[i] or p[i] > hi[i] for i in range(3)):
                    continue
                if core.point_segment_distance(p, a, b) <= tol:
                    return True
            return False

        rng = random.Random(7)
        said = []
        for _ in range(3000):
            line = [tuple(rng.choice((0.0, 1.0, 2.0, rng.uniform(0, 2))) for _k in range(3)) for _n in range(rng.randint(2, 6))]
            p = tuple(rng.choice((0.0, 1.0, 2.0, rng.uniform(-0.3, 2.3))) for _k in range(3))
            tol = rng.choice((0.0, 0.05, 0.3))
            if rng.random() < 0.5:  # (close to a piece of the line)
                k, t = rng.randrange(len(line) - 1), rng.choice((0.0, 0.5, 1.0, rng.random()))
                p = tuple(line[k][i] + t * (line[k + 1][i] - line[k][i]) + rng.uniform(-1.5, 1.5) * tol for i in range(3))
            said.append(plain(p, line, tol))
            self.assertEqual(core.near_polyline(p, line, tol), said[-1], (p, line, tol))
        self.assertGreater(min(said.count(True), said.count(False)), 300)


if __name__ == "__main__":
    unittest.main()
