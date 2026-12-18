# SPDX-License-Identifier: LGPL-2.1-or-later
"""The values of Extrude's live picture (fission180/live_shapes.extrude_values,
ExtrudePicture.coefficients / fits) without FreeCAD: which way a taper moves the outline at
each end, where the profile's plane is, and when the picture says it cannot be exact.

Luca, 2026-12-17: "The live view of dragging the angle on an extrude is reversed to the actual
end product": the picture moved the outline inward for a positive taper, which widens the
extrusion. Against the extrusion itself: test_extrude_taper_picture_freecad.py."""

import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import live_shapes as ls  # noqa: E402


def options(**kw):
    o = {"direction": "one_side", "distance": 10.0, "taper": 0.0, "taper2": 0.0}
    o.update(kw)
    return o


def bare_picture(exact=True, reach=(-math.inf, math.inf)):
    """An ExtrudePicture with nothing drawn (its arithmetic only: no FreeCAD)."""
    pic = ls.ExtrudePicture.__new__(ls.ExtrudePicture)
    pic.taper_exact = exact
    pic.reach = reach
    return pic


class Values(unittest.TestCase):
    def test_lucas_extrude_widens(self):
        v = ls.extrude_values(options(distance=19.41, taper=15.7))
        (a0, o0), (a1, o1) = v["ends"]
        self.assertEqual((a0, o0), (0.0, 0.0))
        self.assertAlmostEqual(a1, 19.41)
        self.assertAlmostEqual(o1, 19.41 * math.tan(math.radians(15.7)))
        self.assertGreater(o1, 0.0)  # out, as the extrusion that is built
        self.assertEqual(v["start"], 0.0)

    def test_a_negative_taper_narrows(self):
        _e0, (_a1, o1) = ls.extrude_values(options(taper=-10.0))["ends"]
        self.assertLess(o1, 0.0)

    def test_downward_the_same_way(self):
        # the side is measured from the profile (the picture's normal carries the sign)
        (a0, o0), (a1, o1) = ls.extrude_values(options(distance=-12.0, taper=10.0))["ends"]
        self.assertEqual((a0, o0), (0.0, 0.0))
        self.assertAlmostEqual(a1, 12.0)
        self.assertGreater(o1, 0.0)

    def test_symmetric(self):
        v = ls.extrude_values(
            options(direction="symmetric", distance=12.0, taper=-6.0, measurement="whole")
        )
        (a0, o0), (a1, o1) = v["ends"]
        self.assertEqual((a0, a1), (-6.0, 6.0))
        self.assertAlmostEqual(o0, 6.0 * math.tan(math.radians(-6.0)))
        self.assertAlmostEqual(o0, o1)

    def test_two_sides_each_with_its_own_taper(self):
        v = ls.extrude_values(
            options(direction="two_sides", distance=8.0, distance2=5.0, taper=6.0, taper2=-9.0),
            start=2.0,
        )
        (a0, o0), (a1, o1) = v["ends"]
        self.assertEqual((a0, a1), (-3.0, 10.0))
        self.assertAlmostEqual(o0, 5.0 * math.tan(math.radians(-9.0)))  # side two: taper2
        self.assertAlmostEqual(o1, 8.0 * math.tan(math.radians(6.0)))
        self.assertEqual(v["start"], 2.0)


class Coefficients(unittest.TestCase):
    def test_the_outline_moves_out_by_the_offset(self):
        pic = bare_picture()
        c = pic.coefficients(ls.extrude_values(options(distance=10.0, taper=45.0)))
        self.assertEqual(c[pic.END0], (0.0, 0.0))
        self.assertAlmostEqual(c[pic.END1][0], 10.0)
        self.assertAlmostEqual(c[pic.END1][1], 10.0)  # + : away from what each loop encloses
        self.assertEqual(c[pic.MID], (0.0, 0.0))

    def test_the_profiles_plane_shows_a_line_only_where_the_sides_turn(self):
        pic = bare_picture()
        sym = pic.coefficients(ls.extrude_values(options(direction="symmetric", taper=5.0)))
        self.assertEqual(sym[pic.MIDLINE], (0.0, 0.0))  # the kink, at the profile
        one = pic.coefficients(ls.extrude_values(options(taper=5.0)))
        self.assertEqual(one[pic.MIDLINE], one[pic.END0])  # on the first end's line
        plain = pic.coefficients(ls.extrude_values(options(direction="symmetric")))
        self.assertEqual(plain[pic.MIDLINE], plain[pic.END0])


class Fits(unittest.TestCase):
    def test_untapered_always(self):
        self.assertTrue(bare_picture(False, (0.0, 0.0)).fits(ls.extrude_values(options())))

    def test_no_taper_where_it_cannot_be_exact(self):
        v = ls.extrude_values(options(taper=5.0))
        self.assertTrue(bare_picture(True).fits(v))
        self.assertFalse(bare_picture(False).fits(v))

    def test_not_past_where_a_piece_of_the_outline_shrinks_to_nothing(self):
        # a 30 x 20 rectangle: its 20 mm sides meet at an offset of -10
        pic = bare_picture(True, (-10.0, math.inf))
        self.assertTrue(pic.fits(ls.extrude_values(options(taper=-40.0))))  # -8.4
        self.assertFalse(pic.fits(ls.extrude_values(options(taper=-60.0))))  # -17.3
        self.assertTrue(pic.fits(ls.extrude_values(options(taper=80.0))))

    def test_no_picture_where_two_walls_lean_into_each_other(self):
        """Two touching areas' thin walls that a taper of one sign leans into each other
        (crossing): no picture of that sign, the other sign as before, no taper always."""
        pic = bare_picture(True)
        pic.crossing = {1: True, -1: False}
        out, back = ls.extrude_values(options(taper=5.0)), ls.extrude_values(options(taper=-5.0))
        self.assertFalse(pic.shows(out))
        self.assertFalse(pic.fits(out))
        self.assertTrue(pic.shows(back))
        self.assertTrue(pic.fits(back))
        self.assertTrue(pic.shows(ls.extrude_values(options())))


if __name__ == "__main__":
    unittest.main()
