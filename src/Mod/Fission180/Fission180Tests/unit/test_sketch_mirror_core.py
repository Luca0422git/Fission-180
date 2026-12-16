# SPDX-License-Identifier: LGPL-2.1-or-later
"""The maths of the sketch Mirror panel (fission180/sketch_mirror_core.py)."""

import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import sketch_mirror_core as mc  # noqa: E402


def near(a, b):
    return abs(a[0] - b[0]) < 1e-9 and abs(a[1] - b[1]) < 1e-9


class Reflect(unittest.TestCase):
    def test_about_the_y_axis(self):
        self.assertTrue(near(mc.reflect((3, 4), (0, 0), (0, 1)), (-3, 4)))

    def test_about_a_slanted_line(self):
        self.assertTrue(near(mc.reflect((1, 0), (0, 0), (1, 1)), (0, 1)))

    def test_a_point_on_the_line_stays(self):
        self.assertTrue(near(mc.reflect((5, 5), (0, 0), (2, 2)), (5, 5)))

    def test_inverted(self):
        # a line (1,0)-(1,2) mirrored about Y: (-1,0)-(-1,2) keeps its order
        self.assertFalse(mc.inverted((1, 0), (-1, 0), (-1, 2), (0, 0), (0, 1)))
        # ...stored the other way round: swapped
        self.assertTrue(mc.inverted((1, 0), (-1, 2), (-1, 0), (0, 0), (0, 1)))


class Ties(unittest.TestCase):
    def test_a_line_by_both_ends(self):
        self.assertEqual(
            mc.ties(mc.LINE, 0, 5, False),
            [("Symmetric", 0, mc.START, 5, mc.START), ("Symmetric", 0, mc.END, 5, mc.END)],
        )

    def test_a_swapped_arc_and_equal(self):
        self.assertEqual(
            mc.ties("Part::GeomArcOfCircle", 1, 6, True),
            [
                ("Equal", 1, 0, 6, 0),
                ("Symmetric", 1, mc.START, 6, mc.END),
                ("Symmetric", 1, mc.END, 6, mc.START),
            ],
        )

    def test_a_circle_by_its_centre(self):
        self.assertEqual(
            mc.ties(mc.CIRCLE, 2, 7, False),
            [("Equal", 2, 0, 7, 0), ("Symmetric", 2, mc.MID, 7, mc.MID)],
        )

    def test_helpers_of_a_curve_are_not_tied_twice(self):
        self.assertEqual(mc.ties(mc.LINE, 3, 8, False, aligned=True), [])
        self.assertEqual(mc.ties(mc.POINT, 3, 8, False, aligned=True), [])
        self.assertEqual(mc.ties("Part::GeomBSplineCurve", 3, 8, False), [])


class Copied(unittest.TestCase):
    def test_only_corner_joins_and_helpers_stay(self):
        after = [
            ("Horizontal", 0, -2000),  # the user's own, before the mirror
            ("Coincident", 5, 6),  # copied: the copies' corner
            ("Horizontal", 5, -2000),  # copied: the symmetry holds the copy instead
            ("Distance", 6, -2000),
            ("InternalAlignment", 7, 8),
        ]
        self.assertEqual(mc.copied_constraints(1, after, [5, 6, 7, 8]), [2, 3])


class Box(unittest.TestCase):
    LINES = {
        0: [(10, 10), (30, 10)],  # inside the box below
        1: [(25, 15), (60, 15)],  # half in
        2: [(70, 70), (90, 90)],  # out
        3: [(0, 25), (60, 25)],  # passes through the box, no point inside
    }

    def test_left_to_right_takes_what_is_fully_inside(self):
        self.assertEqual(mc.boxed(self.LINES, (5, 5), (40, 30)), [0])

    def test_right_to_left_takes_what_it_touches(self):
        self.assertEqual(sorted(mc.boxed(self.LINES, (40, 30), (5, 5))), [0, 1, 3])

    def test_a_curve_partly_off_the_view_is_not_fully_inside(self):
        self.assertEqual(mc.boxed({0: [(10, 10), None]}, (5, 5), (40, 30)), [])


class TiesToCurvesThereAlready(unittest.TestCase):
    """0.1.0-beta.4.4.2's check: the left side of a rectangle mirrored onto its right side
    made no copy and tied nothing (a Symmetric of two corners on a level line is redundant
    beside its Horizontal and was dropped). sketch_mirror_link tries these in its place."""

    def test_an_equal_stands_in_for_a_line(self):
        self.assertEqual(mc.alternatives(mc.LINE, 4, 2), [("Equal", 4, 0, 2, 0)])

    def test_no_equal_for_a_line_along_the_mirror_line(self):
        # a line twice as far off is as long: an Equal holds nothing across the mirror line
        along = mc.slant((-30.0, 20.0), (-30.0, 0.0), (0.0, 0.0), (0.0, 1.0))
        self.assertLess(along, mc.MIN_SLANT)
        self.assertEqual(mc.alternatives(mc.LINE, 5, 1, slanted=along), [])
        slanted = mc.slant((-10.0, 40.0), (-30.0, 20.0), (0.0, 0.0), (0.0, 1.0))
        self.assertAlmostEqual(slanted, math.sqrt(0.5))
        self.assertEqual(mc.alternatives(mc.LINE, 4, 2, slanted=slanted), [("Equal", 4, 0, 2, 0)])

    def test_none_for_itself_arcs_or_helpers(self):
        self.assertEqual(mc.alternatives(mc.LINE, 4, 4), [])
        self.assertEqual(mc.alternatives("Part::GeomArcOfCircle", 4, 2), [])
        self.assertEqual(mc.alternatives(mc.LINE, 4, 2, aligned=True), [])

    def test_what_a_symmetric_may_take_the_place_of(self):
        # (index, kind, runs between the two points, on the mirror line)
        candidates = [
            (3, "Vertical", False, False),
            (9, "Vertical", False, True),  # the mirror line's own: never
            (5, "Horizontal", True, False),  # the line between the two corners: first
            (7, "DistanceX", True, False),  # a dimension: never
            (2, "Perpendicular", False, False),
        ]
        self.assertEqual(mc.substitution_order(candidates), [5, 2, 3])

    def test_words(self):
        self.assertIn("nothing to tie", mc.link_words(6, 6, 6, [], []))
        self.assertIn("already held symmetric", mc.link_words(6, 6, 6, [], []))
        self.assertIn("could not be tied", mc.link_words(6, 5, 6, [], []))
        text = mc.link_words(6, 5, 5, ["Symmetric"], ["Horizontal"])
        self.assertTrue(text.startswith("tied symmetric (Symmetric)"), text)
        self.assertIn("a Horizontal that would now say the same twice was taken out", text)
        text = mc.link_words(12, 8, 8, ["Symmetric", "Equal", "Symmetric"], [])
        self.assertEqual(text, "tied symmetric (Symmetric x2, Equal)")
        self.assertIn("1 degree(s) of freedom", mc.link_words(12, 8, 9, ["Symmetric"], []))
        self.assertEqual(mc.link_words(None, None, None, [], []), "nothing to tie")

    def test_the_note(self):
        words = "tied symmetric (Symmetric)"
        self.assertEqual(
            mc.landed_text({3: 1}, words, numbers=True),
            "Curve 1 was already there (the mirror image of curve 3), so no copy was made: "
            "tied symmetric (Symmetric).",
        )
        self.assertEqual(
            mc.landed_text({4: 2, 5: 1}, words, numbers=True),
            "Curves 1, 2 were already there (the mirror images of curves 4, 5), so no copy "
            "was made: tied symmetric (Symmetric).",
        )
        self.assertEqual(
            mc.landed_text({3: 1, 0: 0}, words),
            "The mirror image of 1 curve was already there and 1 curve is its own mirror "
            "image, so no copy was made: tied symmetric (Symmetric).",
        )
        self.assertIn(
            "Curves 0, 2 are their own mirror images,", mc.landed_text({0: 0, 2: 2}, words, True)
        )


if __name__ == "__main__":
    unittest.main()


class OnTheMirrorLine(unittest.TestCase):
    def test_distance_from_the_line(self):
        self.assertAlmostEqual(mc.line_distance((3, 4), (0, 0), (0, 10)), 3.0)
        self.assertAlmostEqual(mc.line_distance((5, 5), (0, 0), (2, 2)), 0.0)

    def test_tolerance_for_an_ordinary_curve(self):
        # the report: ends two thousandths of an inch apart (0.025 mm from the line each)
        self.assertGreaterEqual(mc.on_line_tolerance(35.0), 0.025)
        self.assertLessEqual(mc.on_line_tolerance(35.0), 0.1)

    def test_tolerance_shrinks_with_a_tiny_curve(self):
        self.assertAlmostEqual(mc.on_line_tolerance(1.0), 0.05)
        self.assertGreater(mc.on_line_tolerance(0.0), 0.0)


class Twins(unittest.TestCase):
    """A copy that would land on a curve already there is not made (Luca's sketch,
    2026-12-15: the bottom (50,0)-(100,0) mirrored about x = 75 came back as its own twin;
    curves already mirrored came back as twins of their counterparts)."""

    A, B = (75.0, -10.0), (75.0, 230.0)  # the centreline

    def line(self, p, q):
        return mc.shape_of(mc.LINE, [p, q])

    def test_a_line_across_the_mirror_line_is_its_own_image(self):
        bottom = self.line((50.0, 0.0), (100.0, 0.0))
        self.assertEqual(mc.twin_of(bottom, self.A, self.B, {0: bottom}), 0)

    def test_a_counterpart_already_there(self):
        right = self.line((100.0, 0.0), (100.0, 220.0))
        left = self.line((50.0, 220.0), (50.0, 0.0))  # the other way round: still the one
        self.assertEqual(mc.twin_of(right, self.A, self.B, {3: left}), 3)
        shorter = self.line((50.0, 0.0), (50.0, 210.0))
        self.assertIsNone(mc.twin_of(right, self.A, self.B, {3: shorter}))

    def test_an_arc_and_the_rest_of_its_circle_differ(self):
        # the arc over the top of a circle centred on the line is its own image...
        arc = "Part::GeomArcOfCircle"
        top = mc.shape_of(arc, [(80.0, 200.0), (70.0, 200.0)], (75.0, 200.0), 5.0, (75.0, 205.0))
        self.assertEqual(mc.twin_of(top, self.A, self.B, {1: top}), 1)
        # ...an arc with the same ends round the bottom is not
        bottom = mc.shape_of(arc, [(70.0, 200.0), (80.0, 200.0)], (75.0, 200.0), 5.0, (75.0, 195.0))
        self.assertIsNone(mc.twin_of(top, self.A, self.B, {1: bottom}))

    def test_a_hair_off_is_the_same_curve(self):
        right = self.line((100.0, 0.0), (100.0, 220.0))
        left = self.line((50.0002, 0.0), (50.0, 220.0001))
        self.assertEqual(mc.twin_of(right, self.A, self.B, {3: left}), 3)

    def test_ties_of_a_curve_that_is_its_own_image(self):
        self.assertEqual(mc.self_ties(mc.LINE, 4), [("Symmetric", 4, mc.START, 4, mc.END)])
        self.assertEqual(
            mc.self_ties(mc.LINE, 4, along=True),
            [(mc.ON_LINE, 4, mc.START, None, None), (mc.ON_LINE, 4, mc.END, None, None)],
        )
        self.assertEqual(mc.self_ties(mc.CIRCLE, 2), [(mc.ON_LINE, 2, mc.MID, None, None)])
        self.assertEqual(mc.self_ties(mc.POINT, 7), [(mc.ON_LINE, 7, mc.START, None, None)])
