# SPDX-License-Identifier: LGPL-2.1-or-later
"""What AutoConstrain reads in a drawing and in which order it tries it (no FreeCAD). Every
expected value is worked out by hand from the drawing in the test."""

import math
import unittest

from fission180 import sketch_autoconstrain_core as core


def line(i, a, b, **more):
    size = math.hypot(b[0] - a[0], b[1] - a[1])
    u = ((b[0] - a[0]) / size, (b[1] - a[1]) / size)
    c = {"id": i, "kind": "line", "pts": {1: a, 2: b}, "out": {1: u, 2: (-u[0], -u[1])}}
    c.update(more)
    return c


def circle(i, centre, r, **more):
    c = {"id": i, "kind": "circle", "pts": {3: centre}, "r": r, "out": {}}
    c.update(more)
    return c


def box(x0, y0, x1, y1, first=0):
    p = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    return [line(first + k, p[k], p[(k + 1) % 4]) for k in range(4)]


def told(curves, style=core.SIZES, existing=(), **kw):
    d = core.Drawing(curves, existing, **kw)
    return [c.args for c in core.relations(d, style)], d


class Relations(unittest.TestCase):
    def test_a_loose_rectangle(self):
        found, _d = told(box(5, 5, 45, 25))
        kinds = [a[0] for a in found]
        self.assertEqual(kinds, ["Coincident"] * 4 + ["Horizontal", "Vertical"] * 2)

    def test_what_is_there_is_not_proposed(self):
        existing = [("Coincident", 0, 2, 1, 1), ("Horizontal", 0)]
        found, _d = told(box(5, 5, 45, 25), existing=existing)
        self.assertEqual(len(found), 6)
        self.assertNotIn(("Horizontal", 0), found)

    def test_a_corner_on_the_origin_and_points_on_an_axis(self):
        found, _d = told(box(0, 0, 40, 20))
        self.assertIn(("Coincident", -1, 1, 0, 1), found)
        # (the bottom starts on the origin and is level: it lies on the axis already)
        self.assertFalse([a for a in found if a[0] == "PointOnObject"], found)
        found, _d = told([circle(0, (12, 0), 3)])
        self.assertEqual(found, [("PointOnObject", 0, 3, -1)])

    def test_lines_that_are_not_quite_level_are_left_alone(self):
        found, d = told([line(0, (1, 1), (31, 1.05))])
        self.assertEqual(found, [])
        self.assertEqual(core.near_misses(d, 0.1), (1, 0))
        found, _d = told([line(0, (1, 1), (31, 1.05))], tol=0.1)
        self.assertEqual(found, [("Horizontal", 0)])

    def test_ends_that_nearly_meet_are_counted(self):
        d = core.Drawing([line(0, (1, 1), (31, 7)), line(1, (31.04, 7), (40, 30))])
        self.assertEqual(core.near_misses(d, 0.1), (0, 1))
        self.assertEqual(core.near_misses(d, 0.02), (0, 0))

    def test_a_smooth_joint_is_tangent_and_takes_the_place_of_the_join(self):
        # a level line into a quarter arc about (10, 5), radius 5: from (10, 0) up to (15, 5)
        arc = {
            "id": 1,
            "kind": "arc",
            "pts": {1: (10, 0), 2: (15, 5), 3: (10, 5)},
            "r": 5.0,
            "out": {1: (1.0, 0.0), 2: (0.0, -1.0)},
        }
        d = core.Drawing([line(0, (1, 0), (10, 0)), arc], [("Coincident", 0, 2, 1, 1)])
        found = core.relations(d, core.SIZES)
        self.assertEqual(found[0].args, ("Tangent", 0, 2, 1, 1))
        self.assertIn(("Coincident", 0, 2, 1, 1), found[0].drops)
        self.assertEqual(found[0].instead, [("Coincident", 0, 2, 1, 1)])

    def test_a_corner_is_not_tangent(self):
        found, _d = told([line(0, (1, 1), (9, 3)), line(1, (9, 3), (2, 12))])
        self.assertEqual(found, [("Coincident", 0, 2, 1, 1)])

    def test_a_square_corner_that_is_turned(self):
        found, _d = told([line(0, (1, 1), (5, 4)), line(1, (5, 4), (-1, 12))])
        self.assertIn(("Perpendicular", 0, 1), found)

    def test_holes_in_a_row(self):
        holes = [circle(0, (10, 7), 2), circle(1, (30, 7), 2), circle(2, (30, 19), 2)]
        found, _d = told(holes)
        self.assertEqual(
            found,
            [
                ("Equal", 0, 1),
                ("Equal", 0, 2),
                ("Horizontal", 0, 3, 1, 3),
                ("Vertical", 1, 3, 2, 3),
            ],
        )

    def test_sides_of_one_length_only_where_they_meet(self):
        apart = [line(0, (1, 1), (11, 1)), line(1, (30, 5), (30, 15))]
        self.assertFalse([a for a in told(apart)[0] if a[0] == "Equal"])
        self.assertIn(("Equal", 0, 1), told(box(3, 3, 13, 13))[0])

    def test_a_line_that_touches_a_circle(self):
        found, _d = told([line(0, (1, 2), (30, 2)), circle(1, (15, 9), 7)])
        self.assertIn(("Tangent", 0, 1), found)

    def test_an_end_on_a_line(self):
        found, _d = told([line(0, (1, 2), (30, 2)), line(1, (10, 2), (12, 9))])
        self.assertIn(("PointOnObject", 1, 1, 0), found)

    def test_symmetry_about_the_origin(self):
        found, _d = told(box(-20, -10, 20, 10), core.SYMMETRIC)
        held = [a for a in found if a[0] == "Symmetric"]
        self.assertEqual(held, [("Symmetric", 0, 1, 1, 2, -1, 1)])  # two opposite corners
        found, _d = told(box(-20, -10, 20, 10), core.SIZES)
        self.assertFalse([a for a in found if a[0] == "Symmetric"])

    def test_symmetry_about_one_axis_says_the_level_side_too(self):
        d = core.Drawing(box(-20, 5, 20, 25))
        held = [c for c in core.relations(d, core.SYMMETRIC) if c.args[0] == "Symmetric"]
        self.assertEqual([c.args for c in held], [("Symmetric", 0, 1, 0, 2, -2)])
        self.assertEqual(held[0].drops, [("Horizontal", 0)])


class Dimensions(unittest.TestCase):
    def sizes(self, curves, style, datum=core.ORIGIN):
        d = core.Drawing(curves, datum=datum)
        core.relations(d, style)
        return [c.args for c in core.dimensions(d, style)]

    def test_sizes_come_before_places(self):
        found = self.sizes(box(5, 5, 45, 25), core.SIZES)
        self.assertEqual(found[0], ("DistanceX", 0, 1, 0, 2, 40))
        self.assertIn(("DistanceX", -1, 1, 0, 1, 5), found)

    def test_from_the_datum(self):
        found = self.sizes(box(5, 5, 45, 25), core.DATUM)
        self.assertEqual([a[0] for a in found], ["DistanceX"] * 2 + ["DistanceY"] * 2)
        self.assertEqual([a[-1] for a in found], [5, 45, 5, 25])

    def test_never_a_negative_or_a_zero_size(self):
        curves = box(-45, -25, -5, -5) + [circle(4, (0, -9), 2)]
        for style in core.STYLES:
            for a in self.sizes(curves, style):
                if a[0] in core.DIMENSIONS:
                    self.assertGreater(a[-1], 0, a)

    def test_a_circle_has_its_diameter_an_equal_one_none(self):
        found = self.sizes([circle(0, (10, 7), 2), circle(1, (30, 9), 2)], core.SIZES)
        self.assertEqual([a for a in found if a[0] == "Diameter"], [("Diameter", 0, 4)])

    def test_a_picked_datum_gets_its_own_place(self):
        found = self.sizes([circle(0, (10, 7), 2), circle(1, (30, 9), 3)], core.DATUM, (0, 3))
        self.assertIn(("DistanceX", 0, 3, 1, 3, 20), found)
        self.assertIn(("DistanceX", -1, 1, 0, 3, 10), found)


class Trying(unittest.TestCase):
    def test_the_same_answer_as_one_by_one(self):
        # items clash when an earlier kept one has the same remainder by 5
        items = [1, 6, 2, 11, 3, 8, 4, 21, 5]
        kept = []
        tries = []

        def fits(part):
            tries.append(part)
            seen = {k % 5 for k in kept}
            for item in part:
                if item % 5 in seen:
                    return False
                seen.add(item % 5)
            kept.extend(part)
            return True

        out = core.keep_all_that_fit(items, fits)
        self.assertEqual(out, [1, 2, 3, 4, 5])
        self.assertEqual(kept, out)

    def test_curve_numbers_are_found_and_changed(self):
        new = {4: 0, 7: 1}
        cases = {
            ("Horizontal", 4): ("Horizontal", 0),
            ("Distance", 4, 12.0): ("Distance", 0, 12.0),
            ("DistanceX", -1, 1, 7, 2, 4.0): ("DistanceX", -1, 1, 1, 2, 4.0),
            ("Symmetric", 4, 1, 7, 2, -2): ("Symmetric", 0, 1, 1, 2, -2),
            ("PointOnObject", 4, 1, 7): ("PointOnObject", 0, 1, 1),
            ("Equal", 4, 7): ("Equal", 0, 1),
            ("Diameter", 7, 7.0): ("Diameter", 1, 7.0),
        }
        for args, wanted in cases.items():
            self.assertEqual(core.renumbered(args, new), wanted)

    def test_the_tile_text(self):
        accepted = [("Horizontal", 0), ("DistanceX", 0, 1, 0, 2, 4.0), ("Radius", 1, 3.0)]
        self.assertEqual(core.said(accepted, 0), "1 constraint, 2 dimensions. Fully constrained.")
        self.assertEqual(core.said(accepted, 1), "1 constraint, 2 dimensions. 1 way to move left.")


if __name__ == "__main__":
    unittest.main()
