# SPDX-License-Identifier: LGPL-2.1-or-later
"""Where a live picture stops when its value goes past what the part can take
(fission180/live_stop.py): the values as numbers and back, the bisection over the picture alone
(once; a move further the same way is held without looking again), a start when nothing was
drawn yet, and the checks of what no solid can have (an outline that turns back, a point
outside the part, parts of one outline grown into each other). Runs without FreeCAD; against FreeCAD's exact solids:
test_live_stop_freecad.py."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import live_stop  # noqa: E402

try:
    import numpy  # noqa: F401

    HAVE_NUMPY = True
except Exception:  # pragma: no cover
    HAVE_NUMPY = False


class Numbers(unittest.TestCase):
    def test_round_trip(self):
        for values in (
            {"distance": -3.5},
            {"inside": 1.0, "outside": 0.0},
            {"ends": [(0.0, 0.0), (20.0, 4.5)]},
            (12.5, None),
            {"kind": "fillet", "sets": [{"radius": 2, "flip": True, "points": [[0.5, 3.0]]}]},
        ):
            shape, numbers = live_stop.flatten(values)
            self.assertEqual(live_stop.rebuild(shape, numbers), values)

    def test_names_and_flags_are_not_numbers(self):
        shape, numbers = live_stop.flatten({"flip": True, "type": "two", "d": 2.0, "n": None})
        self.assertEqual(numbers, [2.0])
        other, _ = live_stop.flatten({"flip": False, "type": "two", "d": 2.0, "n": None})
        self.assertNotEqual(shape, other)  # another flag: other inputs


def _radius_fits(limit):
    """A picture that is possible up to `limit` (a fillet's radius), counting its looks."""
    seen = []

    def fits(values):
        seen.append(values["radius"])
        return values["radius"] <= limit

    return fits, seen


class Stopping(unittest.TestCase):
    def test_a_value_that_fits_is_drawn_as_it_is(self):
        stop = live_stop.Stop()
        fits, _ = _radius_fits(10.0)
        values = {"radius": 4.0}
        self.assertIs(stop.at(values, fits), values)

    def test_past_it_the_picture_stops_at_the_furthest_value_that_fits(self):
        """Luca's prism: dragged from 5 to 19.64 mm, the picture stops at 10 mm."""
        stop = live_stop.Stop()
        fits, _ = _radius_fits(10.0)
        stop.at({"radius": 5.0}, fits)
        drawn = stop.at({"radius": 19.64}, fits)
        self.assertLessEqual(drawn["radius"], 10.0)
        self.assertGreater(drawn["radius"], 10.0 - live_stop.STEP)

    def test_further_the_same_way_is_held_without_looking_again(self):
        """Every mouse move past the stop costs nothing: no bisection per move."""
        stop = live_stop.Stop()
        fits, seen = _radius_fits(10.0)
        stop.at({"radius": 5.0}, fits)
        first = stop.at({"radius": 12.0}, fits)
        looked = len(seen)
        self.assertLessEqual(looked, 12)  # once: about log2(7 mm / 0.01 mm) pictures
        for r in (12.5, 14.0, 19.64, 30.0):
            self.assertEqual(stop.at({"radius": r}, fits), first)
        self.assertEqual(len(seen), looked)

    def test_back_below_it_the_picture_follows_again(self):
        stop = live_stop.Stop()
        fits, seen = _radius_fits(10.0)
        stop.at({"radius": 5.0}, fits)
        stop.at({"radius": 15.0}, fits)
        self.assertEqual(stop.at({"radius": 7.0}, fits), {"radius": 7.0})
        looked = len(seen)
        held = stop.at({"radius": 15.0}, fits)  # past it again: still known
        self.assertLessEqual(held["radius"], 10.0)
        self.assertEqual(len(seen), looked)

    def test_another_value_changed_looks_again(self):
        """Inside wall held: the outside wall (another way) is looked at, not held."""
        stop = live_stop.Stop()

        def fits(v):
            return v["inside"] <= 5.0 and v["outside"] <= 3.0

        stop.at({"inside": 1.0, "outside": 1.0}, fits)
        stop.at({"inside": 8.0, "outside": 1.0}, fits)
        drawn = stop.at({"inside": 5.0, "outside": 2.0}, fits)
        self.assertEqual(drawn, {"inside": 5.0, "outside": 2.0})

    def test_other_inputs_start_over(self):
        stop = live_stop.Stop()
        fits, _ = _radius_fits(10.0)
        stop.at({"radius": 5.0, "type": "a"}, fits)
        stop.at({"radius": 15.0, "type": "a"}, fits)
        values = {"radius": 9.0, "type": "b"}
        self.assertIs(stop.at(values, fits), values)

    def test_nothing_drawn_yet_starts_from_start(self):
        """A size typed first, far past the limit: from the sizes of the last preview that
        worked (Fillet) or no change (the others)."""
        stop = live_stop.Stop()
        fits, _ = _radius_fits(10.0)
        drawn = stop.at({"radius": 50.0}, fits, start={"radius": 1.0})
        self.assertLessEqual(drawn["radius"], 10.0)
        self.assertGreater(drawn["radius"], 10.0 - live_stop.STEP)

    def test_nothing_possible_on_the_way(self):
        stop = live_stop.Stop()
        fits, _ = _radius_fits(0.5)
        self.assertIsNone(stop.at({"radius": 50.0}, fits))
        self.assertIsNone(stop.at({"radius": 50.0}, fits, start={"radius": 1.0}))
        self.assertIsNone(stop.at({"radius": 50.0}, fits, start={"other": 1.0}))

    def test_a_value_that_cannot_be_drawn_at_all_is_passed_on(self):
        """ValueError for the value itself (a size of 0, a band past a rim): the caller hides
        the picture, as before."""
        stop = live_stop.Stop()

        def fits(values):
            if values["radius"] > 20.0:
                raise ValueError("past a rim")
            return values["radius"] <= 10.0

        stop.at({"radius": 5.0}, fits)
        with self.assertRaises(ValueError):
            stop.at({"radius": 25.0}, fits)
        # (inside the bisection it is one more value that is not possible)
        self.assertLessEqual(stop.at({"radius": 15.0}, fits)["radius"], 10.0)

    def test_two_numbers_that_change_together(self):
        """Extrude's distance dragged with a taper: both ends' numbers move together."""
        stop = live_stop.Stop()

        def fits(v):
            return v["ends"][1][1] <= 5.0  # the inset closes the profile at 5

        def ends(d):
            return {"ends": [(0.0, 0.0), (d, d * 0.364)]}

        stop.at(ends(5.0), fits)
        drawn = stop.at(ends(40.0), fits)
        self.assertAlmostEqual(drawn["ends"][1][1], 5.0, delta=0.01)
        self.assertAlmostEqual(drawn["ends"][1][0] * 0.364, drawn["ends"][1][1], places=9)
        looks = stop.looks
        stop.at(ends(45.0), fits)
        self.assertEqual(stop.looks, looks)  # (the same way: held)


@unittest.skipUnless(HAVE_NUMPY, "numpy")
class Checks(unittest.TestCase):
    def test_an_outline_that_turns_back(self):
        """A square's outline drawn in by more than half its width: its sides point the other
        way (a taper wider than the profile)."""
        square = [(0, 0, 0), (10, 0, 0), (10, 10, 0), (0, 10, 0), (0, 0, 0)]
        outline = live_stop.Outline(square, live_stop.pairs_of([5]), 1e-6)

        def drawn_in(by):
            return [
                (x + (by if x == 0 else -by), y + (by if y == 0 else -by), z) for x, y, z in square
            ]

        self.assertFalse(outline.turned(drawn_in(4.9)))
        self.assertFalse(outline.turned(drawn_in(5.0)))  # (a point: not past it)
        self.assertTrue(outline.turned(drawn_in(5.1)))

    def test_pieces_of_no_length_are_left_out(self):
        """An extrusion's sides at length 0 (no direction to keep)."""
        outline = live_stop.Outline([(0, 0, 0), (0, 0, 0), (1, 0, 0)], [(0, 1), (1, 2)], 1e-6)
        self.assertFalse(outline.turned([(0, 0, 5), (0, 0, -5), (2, 0, 0)]))
        self.assertTrue(outline.turned([(0, 0, 0), (3, 0, 0), (1, 0, 0)]))

    def test_skipped_ends(self):
        import numpy as np

        outline = live_stop.Outline([(0, 0, 0), (1, 0, 0)], [(0, 1)], 1e-6)
        points = [(1, 0, 0), (0, 0, 0)]
        self.assertTrue(outline.turned(points))
        self.assertFalse(outline.turned(points, skip=np.array([True, True])))
        self.assertTrue(outline.turned(points, skip=np.array([True, False])))

    def test_outside_the_part(self):
        box = ((0, 0, 0), (20, 10, 5))
        self.assertFalse(live_stop.outside_box([(0, 0, 0), (20, 10, 5)], box, 0.0))
        self.assertFalse(live_stop.outside_box([(0, 0, -0.005)], box, 0.01))
        self.assertTrue(live_stop.outside_box([(5, 5, -4.0)], box, 0.01))
        self.assertFalse(live_stop.outside_box([(5, 5, -4.0)], None, 0.01))  # (no box)
        self.assertFalse(live_stop.outside_box([], box, 0.01))

    def test_pairs_of_polylines(self):
        self.assertEqual(live_stop.pairs_of([3, 2]), [(0, 1), (1, 2), (3, 4)])


@unittest.skipUnless(HAVE_NUMPY, "numpy")
class Meeting(unittest.TestCase):
    """Far-apart parts of one outline grown into each other (live_stop.meeting): a tapered
    profile's mouth that shuts, two holes widening into each other."""

    # a square with a 20 x 20 room open to the left through an 8 mm mouth (y 16 .. 24)
    MOUTH = [(0, 0), (40, 0), (40, 40), (0, 40), (0, 24), (10, 24), (10, 30), (30, 30)]
    MOUTH += [(30, 10), (10, 10), (10, 16), (0, 16)]

    def loop(self, pts):
        pairs = [(k, (k + 1) % len(pts)) for k in range(len(pts))]
        return pairs, [0] * len(pairs)

    def widened(self, by):
        """The mouth's outline moved out by `by` (each corner along its bisector)."""
        import numpy as np

        pts = np.array(self.MOUTH, dtype=float)
        n = len(pts)
        out = []
        for k in range(n):
            a, p, b = pts[k - 1], pts[k], pts[(k + 1) % n]
            normals = []
            for u, v in ((a, p), (p, b)):
                d = (v - u) / np.linalg.norm(v - u)
                normals.append(np.array([d[1], -d[0]]))  # (the loop runs anticlockwise)
            m1, m2 = normals
            w = np.linalg.solve(np.array([m1, m2]), np.array([1.0, 1.0]))
            out.append(p + by * w)
        return np.array(out)

    def test_a_mouth_that_shuts(self):
        """Its walls are parallel: they pass each other without a proper crossing; the pieces
        beside them touch at the moment they meet (offset 4)."""
        pairs, groups = self.loop(self.MOUTH)
        ref = self.MOUTH
        self.assertFalse(live_stop.meeting(self.widened(0.0), ref, pairs, groups, 1e-6))
        self.assertFalse(live_stop.meeting(self.widened(3.9), ref, pairs, groups, 1e-6))
        self.assertTrue(live_stop.meeting(self.widened(4.1), ref, pairs, groups, 1e-6))
        self.assertTrue(live_stop.meeting(self.widened(6.0), ref, pairs, groups, 1e-6))

    def test_pieces_that_cross(self):
        ref = [(0, 0), (10, 0), (0, 5), (10, 5)]
        moved = [(0, 0), (10, 6), (0, 5), (10, -1)]
        pairs, groups = [(0, 1), (2, 3)], [0, 0]
        self.assertTrue(live_stop.meeting(moved, ref, pairs, groups, 1e-6))
        self.assertFalse(live_stop.meeting(ref, ref, pairs, groups, 1e-6))

    def test_other_outlines_may_meet(self):
        """Two profiles that do not touch growing into each other: the solid is both of them
        (a union), which the picture shows as it is."""
        ref = [(0, 0), (10, 0), (0, 5), (10, 5)]
        moved = [(0, 0), (10, 6), (0, 5), (10, -1)]
        self.assertFalse(live_stop.meeting(moved, ref, [(0, 1), (2, 3)], [0, 1], 1e-6))

    def test_neighbours_that_touch_as_drawn_are_left_out(self):
        """The next piece of a polyline, a corner where two edges' polylines meet (the same
        point twice): they touch at rest and go on touching."""
        ref = [(0, 0), (5, 0), (5, 0), (5, 5)]
        moved = [(0, -1), (6, -1), (6, -1), (6, 5)]
        self.assertFalse(live_stop.meeting(moved, ref, [(0, 1), (2, 3)], [0, 0], 1e-6))

    def test_many_pieces(self):
        """Two circles of 2000 pieces each, in one face: apart, then overlapping."""
        import math

        def circle(cx, r, n=2000):
            return [
                (cx + r * math.cos(2 * math.pi * k / n), r * math.sin(2 * math.pi * k / n))
                for k in range(n)
            ]

        ref = circle(0.0, 4.0) + circle(12.0, 4.0)
        pairs = [(k, (k + 1) % 2000) for k in range(2000)]
        pairs += [(2000 + k, 2000 + (k + 1) % 2000) for k in range(2000)]
        groups = [0] * len(pairs)
        apart = circle(0.0, 5.5) + circle(12.0, 5.5)
        into = circle(0.0, 6.5) + circle(12.0, 6.5)
        self.assertFalse(live_stop.meeting(apart, ref, pairs, groups, 1e-6))
        self.assertTrue(live_stop.meeting(into, ref, pairs, groups, 1e-6))


if __name__ == "__main__":
    unittest.main()
