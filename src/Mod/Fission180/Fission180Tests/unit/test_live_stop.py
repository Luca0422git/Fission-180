# SPDX-License-Identifier: LGPL-2.1-or-later
"""Where a live picture stops when its value goes past what the part can take
(fission180/live_stop.py): the values as numbers and back, the bisection over the picture alone
(once; a move further the same way is held without looking again), a start when nothing was
drawn yet, and the two checks of what no solid can have (an outline that turns back, a point
outside the part). Runs without FreeCAD; against FreeCAD's exact solids:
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


if __name__ == "__main__":
    unittest.main()
