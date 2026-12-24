# SPDX-License-Identifier: LGPL-2.1-or-later
"""The geometry of planned sketches: splines by their defining conditions, areas against formulas
that are worked out here on their own, points inside and outside (fission180.partdown.shapes)."""

import math
import random
import unittest

from fission180.partdown import gears, plan, shapes, strokes, values


def sketch(body):
    result = plan.make({"a.part": 'partdown 2\npart "A" {\nparam w: length = 10\nsketch s on xy {\n%s\n}\n}\n' % body})
    stops = [f["reason"] for f in result["findings"] if f["level"] != "note"]
    if stops:
        raise AssertionError(stops[0])
    return result["parts"][0]["steps"][0]


def area(body):
    return shapes.area(sketch(body))


class Splines(unittest.TestCase):
    """The conditions that define the curve; together they leave exactly one."""

    OPEN = [[0, 0], [3, 7], [11, 9], [12, 4], [20, 1], [23, 6]]
    RING = [[9, 0], [6, 7], [-2, 8], [-10, 1], [-4, -6], [5, -7]]

    def stretches(self, points, closed):
        """[(derivatives 0 to 3 at the start, the same at the end)] by the curve's own parameter."""
        ring = points + points[:1] if closed else points
        steps = [math.sqrt(math.dist(a, b)) for a, b in zip(ring, ring[1:])]
        out = []
        for piece, h in zip(shapes.cubics(points, closed), steps):
            a, b, c, d = piece.poles
            for k in (0, 1):
                self.assertTrue(math.isfinite(a[k] + d[k]))
            third = [6 * (d[k] - 3 * c[k] + 3 * b[k] - a[k]) / h**3 for k in (0, 1)]
            start = [a, [3 * (b[k] - a[k]) / h for k in (0, 1)], [6 * (c[k] - 2 * b[k] + a[k]) / h**2 for k in (0, 1)]]
            end = [d, [3 * (d[k] - c[k]) / h for k in (0, 1)], [6 * (d[k] - 2 * c[k] + b[k]) / h**2 for k in (0, 1)]]
            out.append((start + [third], end + [third]))
        return out

    def same(self, a, b, what):
        for k in (0, 1):
            self.assertAlmostEqual(a[k], b[k], 9, what)

    def test_open_goes_through_its_points_and_is_smooth(self):
        found = self.stretches(self.OPEN, False)
        self.assertEqual(len(found), len(self.OPEN) - 1)
        for i, (start, end) in enumerate(found):
            self.same(start[0], self.OPEN[i], "start of %d" % i)
            self.same(end[0], self.OPEN[i + 1], "end of %d" % i)
        for i, ((_s, end), (start, _e)) in enumerate(zip(found, found[1:])):
            self.same(end[1], start[1], "slope at %d" % (i + 1))
            self.same(end[2], start[2], "bend at %d" % (i + 1))

    def test_open_has_not_a_knot_ends(self):
        found = self.stretches(self.OPEN, False)
        self.same(found[0][1][3], found[1][0][3], "third derivative at the second point")
        self.same(found[-2][1][3], found[-1][0][3], "third derivative at the last but one")
        self.assertGreater(math.dist(found[1][1][3], found[2][0][3]), 1e-3)  # (a real knot between)

    def test_closed_is_as_smooth_at_its_first_point_as_elsewhere(self):
        found = self.stretches(self.RING, True)
        self.assertEqual(len(found), len(self.RING))
        for i, (_start, end) in enumerate(found):
            following = found[(i + 1) % len(found)][0]
            for order in (0, 1, 2):
                self.same(end[order], following[order], "derivative %d after stretch %d" % (order, i))

    def test_three_points_are_one_parabola_and_two_a_line(self):
        first, second = self.stretches([[0, 0], [4, 5], [13, 2]], False)
        self.same(first[0][3], [0, 0], "no third derivative")
        self.same(first[1][2], second[0][2], "one bend all along")
        self.assertEqual(area("a = path([0, 0], line([8, 0]), spline([[8, 6]]), line([0, 6]))"), 48)

    def test_the_way_round_does_not_matter(self):
        there = shapes.cubics(self.OPEN, False)
        back = shapes.cubics(self.OPEN[::-1], False)[::-1]
        for a, b in zip(there, back):
            for t in (0.2, 0.7):
                self.same(a.at(t), b.at(1 - t), "point")

    def test_parameters_for_the_builder(self):
        found = shapes.spline([[0, 0], [4, 0], [4, 9]])
        self.assertEqual(found["parameters"], [0, 2, 5])

    def test_two_points_in_one_place(self):
        with self.assertRaises(Exception):
            shapes.area(sketch("a = spline([[0, 0], [0, 0], [5, 5], [0, 8]])"))


class Areas(unittest.TestCase):
    def near(self, body, wanted, within=2e-5):
        self.assertLess(abs(area(body) - wanted), within * max(1.0, abs(wanted)), body)

    def test_drawn_shapes(self):
        self.near("a = rect(9, 4, center: [3, 3])", 36)
        self.near("a = rect(9, 4, corner: 1.5, turn: 20 deg)", 36 - (4 - math.pi) * 1.5**2)
        self.near("a = circle(d: 7)", math.pi * 3.5**2)
        self.near("a = slot(from: [2, 1], to: [8, 9], width: 3)", 30 + math.pi * 1.5**2)
        self.near("a = polygon([[0, 0], [9, 0], [9, 5], [4, 8]])", 0.5 * (9 * 5 + 9 * 8 - 4 * 5))
        self.near("a = ellipse(9, 5)", math.pi * 4.5 * 2.5, 1e-3)
        self.near("a = ngon(6, across: 10)", 2 * math.sqrt(3) * 25)

    def test_rounded_corners_of_a_polygon(self):
        # each corner of a square loses r2 (1 - pi/4); a corner of 60 degrees r2 (cot 30 - pi/3)
        self.near("a = polygon([[0, 0], [8, 0], [8, 8], [0, 8]], corner: 2)", 64 - 4 * 4 * (1 - math.pi / 4))
        tall = 6 * math.sqrt(3)
        body = "a = polygon([[0, 0], [12, 0], [6, %.15g]], corner: 1)" % tall
        self.near(body, 6 * tall - 3 * (math.sqrt(3) - math.pi / 3))

    def test_a_path_with_an_arc(self):
        self.near("a = path([0, 0], line([9, 0]), arc([9, 6], through: [12, 3]), line([0, 6]))", 54 + math.pi * 4.5)
        self.near("a = path([0, 0], line([9, 0]), arc([9, 6], center: [9, 3], way: cw), line([0, 6]))", 54 - math.pi * 4.5)

    def test_sums(self):
        self.near("a = rect(8, 8) - circle(d: 3)", 64 - math.pi * 2.25)
        self.near("a = rect(8, 2) + rect(2, 8)", 28)
        self.near("a = rect(8, 2) & rect(2, 8)", 4)
        lens = 2 * 25 * math.acos(0.6) - 6 * 4
        self.near("a = circle(d: 10) & circle(d: 10, center: [6, 0])", lens)

    def test_copies(self):
        self.near("a = repeat(circle(d: 2), at: row(from: [0, 0], to: [9, 0], count: 4))", 4 * math.pi)
        self.near("a = spin(circle(d: 2, center: [6, 0]), count: 5)", 5 * math.pi)
        self.near("b = polygon([[0, 0], [5, 0], [0, 4]])\na = b + mirror(b, across: y)", 20)
        self.near("a = turn(move(rect(4, 2), by: [9, 1]), 30 deg)", 8)

    def test_offsets(self):
        self.near("a = offset(rect(10, 6), -1)", 32)
        self.near("a = offset(rect(10, 6), 1)", 60 + 32 + math.pi)
        self.near("a = offset(circle(d: 10), -1)", math.pi * 16)
        # an L: inwards, five corners stay sharp and the inside one becomes an arc
        ell = "polygon([[0, 0], [10, 0], [10, 4], [4, 4], [4, 10], [0, 10]])"
        self.near("a = offset(%s, -1)" % ell, 64 - 40 + 5 - math.pi / 4)
        # the line where two halves meet is no edge
        self.near("h = rect(5, 6, center: [2.5, 0])\na = offset(h + mirror(h, across: y), -1)", 32)

    def test_an_offset_that_eats_a_narrow_place(self):
        # the bar between the two squares is gone; at its two mouths, 1.5 wide, the corners are only
        # points, so the area bulges there as far as the distance 1 from both of them allows
        half = 0.75
        bulge = 2 * (half - (half * math.sqrt(1 - half**2) + math.asin(half)) / 2)
        body = "a = offset(rect(10, 10, center: [-8, 0]) + rect(10, 1.5) + rect(10, 10, center: [8, 0]), -1)"
        self.near(body, 128 + 2 * bulge)


class Hard(unittest.TestCase):
    """What once gave a wrong size, or took minutes."""

    def test_shapes_almost_on_each_other(self):
        self.assertAlmostEqual(area("a = circle(d: 100) + ellipse(100.00002, 100)"), math.pi * 2500, 2)
        self.assertAlmostEqual(area("b = circle(d: 40)\na = b + b"), math.pi * 400, 2)

    def test_two_outlines_that_cross_at_a_very_small_angle(self):
        # a circle less the polygon of 360 corners on it: 360 slivers, 0.002 mm wide
        body = "a = circle(d: 100) - polygon(ring(center: [0, 0], d: 100, count: 360))"
        self.assertAlmostEqual(area(body), math.pi * 2500 - 180 * 2500 * math.sin(math.radians(1)), 2)

    def test_far_from_the_origin(self):
        wanted = 2 * math.pi * 0.25
        self.assertAlmostEqual(area("a = circle(d: 1) + circle(d: 1, center: [1e6, 1e6])"), wanted, 4)

    def test_a_plate_with_very_many_holes(self):
        holes = "repeat(circle(d: 3), at: grid(center: [0, 0], count: [30, 30], step: [5, 5]))"
        step = sketch("a = rect(150, 150) - %s" % holes)
        wanted = 150**2 - 900 * math.pi * 1.5**2
        self.assertLess(abs(shapes.area(step) - wanted) / wanted, 2e-4)
        self.assertFalse(shapes.inside(step, 2.5 + 1.499, 2.5))
        self.assertTrue(shapes.inside(step, 2.5 + 1.501, 2.5))

    def test_an_offset_of_an_offset(self):
        self.assertAlmostEqual(area("a = offset(offset(offset(circle(d: 50), 0.1), 0.1), -0.7)"), math.pi * 24.5**2, 2)

    def test_what_is_too_large_or_has_too_many_pieces_is_refused(self):
        many = "\n".join("a%d = a%d + a%d" % (k + 1, k, k) for k in range(40))
        for body in ("a0 = circle(d: 4)\n" + many, "a = " + "spin(" * 4 + "rect(3, 1)" + ", count: 60)" * 4):
            with self.assertRaisesRegex(AssertionError, "every copy counted"):
                sketch(body)
        with self.assertRaises(shapes.Trouble):
            area("a = circle(d: 2e9)")


class Points(unittest.TestCase):
    def test_close_to_an_edge(self):
        step = sketch("a = offset(circle(d: 20) - rect(6, 6), -2)")
        for angle in range(0, 360, 7):
            x, y = math.cos(math.radians(angle)), math.sin(math.radians(angle))
            self.assertTrue(shapes.inside(step, 7.99 * x, 7.99 * y), angle)
            self.assertFalse(shapes.inside(step, 8.01 * x, 8.01 * y), angle)
        for x, inside in ((4.99, False), (5.01, True)):
            self.assertEqual(shapes.inside(step, x, 0.3), inside)

    def test_as_high_as_a_corner(self):
        pick, wrong = random.Random(4), []
        for _i in range(1000):
            low, side, high = [(pick.randint(0, 9), y) for y in sorted(pick.sample([n / 100 for n in range(900)], 3))]
            across = low[0] + (high[0] - low[0]) * (side[1] - low[1]) / (high[1] - low[1])
            if abs(across - side[0]) > 0.1:
                body = shapes._Shape([shapes.Line(*ends) for ends in ((low, side), (side, high), (high, low))])
                if not body.inside(0.5 * (across + side[0]), side[1]):
                    wrong.append((low, side, high))
        self.assertEqual(wrong, [])

    def test_against_a_count_of_random_points(self):
        body = (
            "h = path([0, -7], spline([[6, -6], [9, 1], [5, 6], [0, 5]]))\nd = circle(d: 3, center: [4, 1])\n"
            "a = h + mirror(h, across: y) - d - mirror(d, across: y)"
        )
        step, pick = sketch(body), random.Random(5)
        many = 20000
        hits = sum(shapes.inside(step, pick.uniform(-12, 12), pick.uniform(-9, 9)) for _i in range(many))
        self.assertLess(abs(hits / many * 24 * 18 - shapes.area(step)), 5.0)

    def test_box_and_loops(self):
        step = sketch("a = rect(w, 4, center: [1, 2])")
        self.assertEqual([round(v, 9) for v in shapes.area_of(step).box()], [-4, 0, 6, 4])
        self.assertEqual(len(shapes.loops(step)), 1)

    def test_rounded_corners(self):
        off = 1 - math.pi / 4  # (what a corner of 90 degrees loses or gains, by the radius squared)
        for text, wanted in (
            ("round(rect(20, 10) + rect(10, 20), 2)", 300 - 32 * off + 16 * off),
            ("round(rect(20, 10) - circle(d: 4), 1)", 200 - 4 * off - 4 * math.pi),
            ("round(circle(d: 9), 2)", math.pi * 4.5**2),
        ):
            self.assertAlmostEqual(area("a = " + text), wanted, 2, text)
        body = "b = rect(%g, 12)\nc = circle(d: 18, center: [%g / 2, 0])\na = round(b + c, 2)"
        self.assertAlmostEqual(area(body % (26, 26)) - area(body % (22, 22)), 48, 3)  # (corners that are not square)

    def test_corners_that_cannot_be_rounded_are_refused(self):
        for text, why in (
            ("rect(20, 10) - circle(d: 4), 2", "narrow place"), ("polygon([[0, 0], [20, 0], [20, 10], [9, 10], [9, 13], [6, 13], [6, 10], [0, 10]]), 2", "the side from"),
            ("circle(d: 3), 2", "nothing"), ("circle(d: 3), 0", "larger than 0"),
        ):  # fmt: skip
            with self.assertRaisesRegex(shapes.Trouble, why, msg=text):
                area("a = round(%s)" % text)

    def test_what_has_no_geometry_yet_says_so(self):
        for text in ('import("a.svg", width: 20)', "outline()"):  # (no a.svg came along)
            with self.assertRaises((shapes.Trouble, AssertionError), msg=text):
                shapes.area(sketch("a = " + text))

    def test_what_a_text_cannot_be(self):
        for text, why in (
            ('"", height: 5, font: sans', "no letters"), ('"AB", font: sans', "height"), ('"AB", height: 0, font: sans', "height"),
            ('"AB", height: 5', "stroke"), ('"AB", height: 5, stroke: 0', "stroke"), ('"AB", height: 5, font: comic', "font"),
            ('"AB", height: 5, font: sans, stroke: 1', "stroke"), ('"AB", height: 5, stroke: 1, italic: true', "italic"),
            ('"AB", height: 5, font: sans, align: middle', "align"), ('"Ab", height: 5, stroke: 1', "small letters"),
            ('"\u00c4", height: 5, stroke: 1', "no line letters"), ('"%s", height: 5, font: sans' % ("A" * 201), "one line"),
        ):  # fmt: skip
            with self.assertRaisesRegex(AssertionError, why, msg=text):
                sketch("a = text(%s)" % text)

    def test_the_flanks_of_a_gear_are_involutes(self):
        """Every point of a drawn flank against the exact curve, whose normal touches the base circle."""
        for text, limit in (
            ("20, module: 2", 0.016), ("12, module: 1, arcs: true", 0.001), ("60, module: 2, inside: true", 0.016),
            ("24, module: 1.5, pressure_angle: 25 deg, shift: 0.3", 0.016), ("90, module: 1, arcs: true", 0.001),
        ):  # fmt: skip
            (gear,) = sketch("a = gear(%s)" % text)["shapes"]
            m, z = values.number(gear["module"]), values.number(gear["count"])
            alpha = math.radians(values.number(gear.get("pressure_angle") or 20.0))
            base, root = m * z / 2 * math.cos(alpha), gears.radii(gear)[0]
            space = math.pi / 2 + 2 * values.number(gear.get("shift") or 0) * math.tan(alpha)
            begin = space / z + math.tan(alpha) - alpha  # where the flank would leave the base circle
            points, foot = gears.flank(gear)
            worst = 0.0
            for a, middle, b in zip(points[::2], points[1::2], points[2::2]):
                (piece,) = gears._pieces([a, middle, b], gear.get("arcs"))
                for k in range(21):
                    x, y = piece.at(k / 20.0)
                    r = max(math.hypot(x, y), base)
                    turned = math.sqrt((r / base) ** 2 - 1)
                    meant = begin - (turned - math.atan(turned))
                    # beside the curve: the angle between them times the lever of its normal, the base circle
                    worst = max(worst, abs(math.atan2(y, x) - meant) * base / m)
            self.assertLess(worst, limit, text)
            self.assertEqual(foot is None, root >= base - 1e-9, text)

    def test_a_gear_is_whole(self):
        for text in ("20, module: 2", "9, module: 1, turn: 7 deg", "31, module: 2, backlash: 0.2, arcs: true",
                     "60, module: 2, inside: true"):  # fmt: skip
            (gear,) = sketch("a = gear(%s)" % text)["shapes"]
            chain = gears.chain(gear)
            for a, b in zip(chain, chain[1:] + chain[:1]):
                self.assertLess(math.dist(a.b, b.a), 1e-9)
            self.assertFalse(strokes.crosses(chain), text)
            root, _base, _pitch, tip = gears.radii(gear)
            far = [math.hypot(*piece.at(k / 4)) for piece in chain for k in range(4)]
            self.assertAlmostEqual(min(far), root, 6)
            self.assertAlmostEqual(max(far), tip, 6)

    def test_what_a_gear_cannot_be(self):
        for text in ("20, module: 2, cone: 30 deg", "60, module: 2, inside: true, shift: 0.2", "12, module: 1, shift: 1.2",
                     "2, module: 1", "0, module: 1", "20, module: 0", "20"):  # fmt: skip
            with self.assertRaises(AssertionError, msg=text):
                sketch("a = gear(%s)" % text)

    def test_the_sides_of_a_stroke(self):
        """As far from its line as half the width says, everywhere."""
        for text, half in (
            ("stroke([[0, 0], [30, 0], [40, 25], [10, 30]], width: 3)", 1.5),
            ("stroke([0, 0], spline([[15, 9], [30, 0], [45, 12]]), width: 2)", 1.0),
            ("stroke([0, 0], line([20, 0]), arc([20, 14], center: [20, 7], way: ccw), line([0, 14]), width: 5)", 2.5),
        ):
            (shape,) = sketch("a = " + text)["shapes"]
            line = [p.at(k / 1500.0) for row in strokes.middle(shape) for p in row for k in range(1501)]
            for side in strokes.sides(shape):
                for row in side:
                    for piece in row:
                        for k in range(1, 8):
                            x, y = piece.at(k / 8.0)
                            self.assertAlmostEqual(min(math.hypot(x - a, y - b) for a, b in line), half, 3, text)
            self.assertFalse(strokes.crosses(strokes.chain(shape)))

    def test_what_a_stroke_cannot_be(self):
        for text in ("[[0, 0], [20, 0], [20, 10], [0, 0]], width: 2", "[[0, 0], [20, 0], [5, 0]], width: 2", "[[0, 0]], width: 1",
                     "[[0, 0], [20, 0], [20, 0]], width: 2", "[[0, 0], [20, 0], [20, 1], [0, 1]], width: 6",
                     "[0, 0], line([20, 0]), arc([20, 4], center: [20, 2], way: ccw), width: 5",
                     "[0, 0], line([20, 0]), arc([30, 10], center: [20, 10], way: cw), width: 2",
                     "[0, 0], spline([[5, 5], [10, 0]]), width: 14"):  # fmt: skip
            with self.assertRaises(AssertionError, msg=text):
                sketch("a = stroke(%s)" % text)


if __name__ == "__main__":
    unittest.main()
