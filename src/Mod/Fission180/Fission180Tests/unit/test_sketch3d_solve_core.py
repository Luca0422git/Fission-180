# SPDX-License-Identifier: LGPL-2.1-or-later
"""The solver of the 3D sketch curves (sketch3d_solve_core): numbers worked out by hand."""

import math
import os
import random
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import sketch3d_solve_core as core  # noqa: E402

dot, sub, length = core.dot, core.sub, core.length


def C(text):
    return core.parse(text)


class Base(unittest.TestCase):
    def near(self, p, q, tol=1e-7):
        self.assertLess(length(sub(p, q)), tol, "%s is not %s" % (p, q))


class Texts(Base):
    def test_round_trip(self):
        for text in ("length|p0,p1|D1", "parallel|l0,X", "distance|p0,p1,Z,-|D2|1;2;3.5|driven"):
            self.assertEqual(C(text).text(), text)
        self.assertIsNone(C("nonsense|p0"))
        self.assertIsNone(C(""))

    def test_renumber(self):
        texts = ["length|p0,p2|D1", "parallel|l0,X", "tangent|l1,t0s", "coincident|p1,m1"]
        out, gone = core.renumber(
            texts, {"p": {0: 0, 2: 1}, "l": {1: 0}, "a": {0: 0}, "m": {1: 0}}
        )
        self.assertEqual(out, ["length|p0,p1|D1", "tangent|l0,t0s"])
        self.assertEqual(gone, [1, 3])


class Solving(Base):
    def test_length_grows_at_its_end(self):
        m = core.Model([(0, 0, 0), (3, 4, 12)], [(0, 1)], constraints=["length|p0,p1|D1"])
        m.values["D1"] = 26.0  # 3-4-12 is 13 long: twice as far
        got = core.solve(m)
        self.assertEqual(got[0], (0, 0, 0))
        self.near(got[1], (6, 8, 24))

    def test_chain_follows_and_its_start_stays(self):
        # along X 10, up 20, along Y 5; the first made 15: the rest moves 5 along X
        m = core.Model(
            [(1, 2, 3), (11, 2, 3), (11, 2, 23), (11, 7, 23)],
            [(0, 1), (1, 2), (2, 3)],
            constraints=[
                "parallel|l0,X",
                "parallel|l1,Z",
                "parallel|l2,Y",
                "length|p0,p1|A",
                "length|p1,p2|B",
                "length|p2,p3|C",
            ],
            values={"A": 15, "B": 20, "C": 5},
        )
        got = core.solve(m)
        self.near(got[0], (1, 2, 3))
        self.near(got[1], (16, 2, 3))
        self.near(got[2], (16, 2, 23))
        self.near(got[3], (16, 7, 23))
        self.assertEqual(core.freedom(m, got), 3)  # (the whole chain can still be moved)
        m.constraints.append(C("fix|p0"))
        self.assertEqual(core.freedom(m, got), 0)

    def test_far_jump(self):
        m = core.Model(
            [(0, 0, 0), (10, 0, 0), (10, 10, 0)],
            [(0, 1), (1, 2)],
            constraints=["length|p0,p1|A", "length|p1,p2|B", "angle|l0,l1,-,+|W"],
            values={"A": 500.0, "B": 2.0, "W": math.radians(30)},
            tied=[0],
        )
        got = core.solve(m)
        self.assertAlmostEqual(length(sub(got[1], got[0])), 500, 6)
        self.assertAlmostEqual(length(sub(got[2], got[1])), 2, 6)
        d = dot(sub(got[0], got[1]), sub(got[2], got[1])) / 1000
        self.assertAlmostEqual(math.degrees(math.acos(d)), 30, 6)

    def test_perpendicular_from_a_straight_line(self):
        # no way to turn is nearer than another: the solver has to be pushed off it
        m = core.Model([(0, 0, 0), (10, 0, 0), (20, 0, 0)], [(0, 1), (1, 2)], tied=[0, 1])
        v = core.judge(m, C("perpendicular|l0,l1"))
        self.assertEqual(v.what, core.OK)
        self.assertAlmostEqual(dot((1, 0, 0), sub(v.points[2], v.points[1])), 0, 7)

    def test_angle_to_a_plane_and_an_axis(self):
        m = core.Model([(0, 0, 0), (10, 0, 5)], [(0, 1)], tied=[0])
        m.constraints = [C("length|p0,p1|L"), C("angle|l0,XY,+|W")]
        m.values = {"L": 20.0, "W": math.radians(30)}
        got = core.solve(m)
        self.near(got[1], (20 * math.cos(math.pi / 6), 0, 10))
        m.constraints[1] = C("angle|l0,Z|W")  # 30 from Z: 60 over the plane
        got = core.solve(m)
        self.near(got[1], (10, 0, 20 * math.cos(math.pi / 6)))

    def test_distances_keep_their_side(self):
        m = core.Model([(0, 0, -4), (7, 0, 0)], constraints=[])
        self.assertEqual(core.side(m, ["p0", "XY"]), "-")
        self.assertEqual(core.side(m, ["p0", "p1", "Z"]), "+")
        m.constraints = [C("distance|p0,XY,-|A")]
        m.values = {"A": 9.0}
        self.near(core.solve(m)[0], (0, 0, -9))

    def test_point_line_distance(self):
        m = core.Model([(0, 0, 0), (10, 0, 0), (5, 3, 4)], [(0, 1)], tied=[0, 1])
        c = C("distance|p2,l0|A")
        self.assertAlmostEqual(core.measure(m, c), 5)
        m.constraints, m.values = [c], {"A": 10.0}
        self.near(core.solve(m)[2], (5, 6, 8))

    def test_on_things(self):
        ball = lambda p: (length(p) - 5.0, core.unit(p))  # noqa: E731
        m = core.Model(
            [(3, 0, 6), (1, 1, 1), (0, 0, 9), (4, 2, 8)],
            [(2, 3)],
            constraints=["coincident|p0,m0", "coincident|l0,m1"],
            outside={"m0": ("surface", ball), "m1": ("plane", (0, 0, 2), (0, 0, 7))},
        )
        got = core.solve(m)
        self.near(got[0], core.mul((3, 0, 6), 5 / math.sqrt(45)))
        self.near(got[1], (1, 1, 1))
        self.near(got[2], (0, 0, 2))
        self.near(got[3], (4, 2, 2))

    def test_outside_line(self):
        m = core.Model(
            [(0, 0, 0), (1, 5, 1)],
            [(0, 1)],
            constraints=["parallel|l0,g7", "length|p0,p1|L"],
            values={"L": 10},
            tied=[0],
            outside={"g7": ("line", (3, 3, 0), (0, 2, 0))},
        )
        self.near(core.solve(m)[1], (0, 10, 0))

    def test_conflict_and_redundant(self):
        m = core.Model(
            [(0, 0, 0), (10, 0, 0)],
            [(0, 1)],
            constraints=["length|p0,p1|L", "parallel|l0,X"],
            values={"L": 10.0, "D": 25.0},
            tied=[0],
        )
        v = core.judge(m, C("length|p0,p1|D"))
        self.assertEqual((v.what, v.culprits), (core.CONFLICT, [0]))
        v = core.judge(m, C("parallel|l0,Y"))
        self.assertEqual((v.what, v.culprits), (core.CONFLICT, [1]))
        v = core.judge(m, C("perpendicular|l0,Y"))  # along X already
        self.assertEqual((v.what, v.culprits), (core.REDUNDANT, [1]))
        self.assertEqual(len(m.constraints), 2)

    def test_nothing_shrinks_to_nothing(self):
        # parallel to X and to Z at once: only a line of no length is both
        m = core.Model([(0, 0, 0), (10, 0, 1)], [(0, 1)], constraints=["parallel|l0,X"])
        self.assertEqual(core.judge(m, C("parallel|l0,Z")).what, core.CONFLICT)

    def test_equal_collinear_midpoint(self):
        m = core.Model(
            [(0, 0, 0), (10, 0, 0), (0, 5, 0), (3, 9, 0), (4, 4, 4)],
            [(0, 1), (2, 3)],
            constraints=["equal|l0,l1", "midpoint|p4,l0"],
            tied=[0, 1],
        )
        got = core.solve(m)
        self.near(got[3], (6, 13, 0))
        self.near(got[4], (5, 0, 0))
        m.constraints = [C("collinear|l0,l1")]
        got = core.solve(m)
        for i in (2, 3):
            self.assertAlmostEqual(math.hypot(got[i][1], got[i][2]), 0, 7)


class Arcs(Base):
    def test_circle(self):
        centre, n = core.circle((5, 0, 0), (0, 5, 0), (-5, 0, 0))
        self.near(centre, (0, 0, 0))
        self.assertGreater(n[2], 0)
        self.assertIsNone(core.circle((0, 0, 0), (1, 1, 1), (2, 2, 2)))

    def test_fillet(self):
        # a right angle: 5 back along each line; the middle 5 (sqrt 2 - 1) from the corner
        a, m, b, c = core.fillet((0, 0, 0), (20, 0, 0), (0, 0, 20), 5)
        self.near(a, (5, 0, 0))
        self.near(b, (0, 0, 5))
        self.near(c, (5, 0, 5))
        self.near(m, (5 - 5 / math.sqrt(2), 0, 5 - 5 / math.sqrt(2)))
        with self.assertRaisesRegex(ValueError, "less than 20 mm"):
            core.fillet((0, 0, 0), (20, 0, 0), (0, 0, 20), 20)
        with self.assertRaises(ValueError):
            core.fillet((0, 0, 0), (20, 0, 0), (-20, 0, 0), 2)

    def filleted(self, radius=5.0):
        a, m, b, _c = core.fillet((0, 0, 0), (20, 0, 0), (0, 0, 20), 5)
        return core.Model(
            [(20, 0, 0), a, m, b, (0, 0, 20), (0, 0, 0)],
            [(0, 1), (3, 4)],
            [(1, 2, 3, False)],
            constraints=[
                "tangent|l0,t0s",
                "tangent|l1,t0e",
                "radius|a0|R",
                "coincident|p5,l0",
                "coincident|p5,l1",
                "fix|p0,p4,p5",
            ],
            values={"R": radius},
        )

    def test_fillet_radius_drives(self):
        m = self.filleted(8.0)
        got = core.solve(m)
        self.near(got[1], (8, 0, 0))
        self.near(got[3], (0, 0, 8))
        self.near(got[2], (8 - 8 / math.sqrt(2), 0, 8 - 8 / math.sqrt(2)))
        self.assertEqual(core.freedom(m, got), 0)

    def test_fillet_larger_than_its_line(self):
        # 21 back along a line of 20: the line would run back over the arc
        with self.assertRaises(core.SolveError):
            core.solve(self.filleted(21.0))

    def test_arc_freedom(self):
        # an arc: two ends and how far it bulges and which way: 3 + 3 + 2
        m = core.Model([(5, 0, 0), (0, 5, 0), (-5, 0, 0)], arcs=[(0, 1, 2, False)])
        self.assertEqual(core.freedom(m), 8)

    def test_line_touches_a_circle(self):
        m = core.Model(
            [(5, 0, 0), (0, 5, 0), (-5, 0, 0), (-9, 7, 0), (9, 7, 0)],
            [(3, 4)],
            [(0, 1, 2, True)],
            constraints=["tangent|l0,a0", "parallel|l0,X"],
            tied=[0, 1, 2],
        )
        got = core.solve(m)
        self.assertAlmostEqual(got[3][1], 5, 6)
        self.assertAlmostEqual(got[4][1], 5, 6)

    def test_centre_and_diameter(self):
        m = core.Model(
            [(6, 0, 0), (1, 5, 0), (-4, 0, 0)],
            arcs=[(0, 1, 2, True)],
            constraints=["concentric|c0,O", "diameter|a0|D"],
            values={"D": 24},
        )
        got = core.solve(m)
        for p in got:
            self.assertAlmostEqual(length(p), 12, 6)


class Dragging(Base):
    def test_free_point_goes_there(self):
        m = core.Model([(0, 0, 0), (10, 0, 0)], [(0, 1)])
        self.near(core.drag(m, {1: (3, 4, 5)})[1], (3, 4, 5))

    def test_corner_of_a_chain_carries_its_neighbours(self):
        m = core.Model(
            [(0, 0, 0), (10, 0, 0), (10, 0, 10)],
            [(0, 1), (1, 2)],
            constraints=["parallel|l0,X", "parallel|l1,Z"],
        )
        got = core.drag(m, {1: (12, 3, 0)})
        self.near(got[1], (12, 3, 0))
        self.assertAlmostEqual(got[0][1], 3, 7)
        self.near(got[2], (12, 3, 10))

    def test_a_held_line_swings(self):
        m = core.Model(
            [(0, 0, 0), (10, 0, 0)],
            [(0, 1)],
            constraints=["length|p0,p1|L"],
            values={"L": 10},
            tied=[0],
        )
        self.near(core.drag(m, {1: (0, 0, 30)})[1], (0, 0, 10))
        self.assertIsNone(core.drag(m, {0: (1, 1, 1)}))
        self.assertEqual(m.tied, {0})


class Typed(Base):
    def test_directions(self):
        self.near(core.direction("XY", math.radians(90)), (0, 1, 0))
        self.near(core.direction("ZX", 0.0), (0, 0, 1))
        self.near(core.direction("XY", 0.0, math.radians(90)), (0, 0, 1))
        for plane in ("XY", "YZ", "ZX"):
            d = core.unit((1, -2, 3))
            self.near(core.direction(plane, *core.angles(plane, d)), d)

    def test_spline_tangents(self):
        u, t, flags = core.spline_tangents(
            [(0, 0, 0), (9, 0, 0), (18, 0, 0)], False, {0: (0, 0, 3), 1: (9, 3, 0)}
        )
        self.assertEqual(u, [0, 9, 18])
        self.near(t[0], (0, 0, 1))
        self.near(t[1], (0, 1, 0))
        self.assertEqual(flags, [True, True, False])


class Drawn(Base):
    def test_a_length_and_its_text(self):
        m = core.Model([(0, 0, 0), (10, 0, 0)], [(0, 1)])
        c = core.Constraint("length", ["p0", "p1"], label=(2, 0, 4))
        lines, text, middle = core.layout(m, c)
        self.near(middle, (5, 0, 0))
        self.near(text, (7, 0, 4))
        self.near(lines[0][0], (0, 0, 4))  # (the line stays square to its ends)
        self.near(lines[0][1], (10, 0, 4))

    def test_an_angle(self):
        m = core.Model([(0, 0, 0), (10, 0, 0), (0, 0, 8)], [(0, 1), (0, 2)])
        lines, text, _m = core.layout(m, core.Constraint("angle", ["l0", "l1"], label=(0, 3, 4)))
        self.near(text, (5 / math.sqrt(2), 0, 5 / math.sqrt(2)))
        self.near(lines[0][0], (5, 0, 0))
        self.near(lines[0][-1], (0, 0, 5))

    def test_every_kind_can_be_drawn(self):
        m = core.Model(
            [(0, 0, 0), (10, 0, 5), (20, 5, 0), (3, 3, 3)], [(0, 1), (1, 2)], [(0, 1, 2, False)]
        )
        for text in (
            "distance|p0,p1,Z,+",
            "distance|p3,l0",
            "distance|p3,XY,+",
            "angle|l0,XY,+",
            "angle|l0,Z",
            "radius|a0",
            "diameter|a0",
        ):
            lines, at, _m = core.layout(m, C(text))
            self.assertTrue(lines and len(at) == 3, text)
        self.assertEqual(set(core.SIGNS), set(core.GEOMETRIC))

    def test_a_point_goes_to_the_line(self):
        m = core.Model([(0, 0, 0), (10, 0, 0), (5, 3, 0)], [(0, 1)], constraints=["coincident|p2,l0"])
        got = core.solve(m)
        self.near(got[2], (5, 0, 0))
        self.assertEqual(got[1], (10, 0, 0))


class Many(Base):
    def test_chains_of_any_shape(self):
        """100 pipes of 6 lines, each measured, one length changed: every size is right."""
        rnd = random.Random(7)
        for _case in range(100):
            pts = [(0.0, 0.0, 0.0)]
            for _k in range(6):
                d = core.unit([rnd.uniform(-1, 1) for _ in range(3)])
                pts.append(core.add(pts[-1], core.mul(d, rnd.uniform(5, 50))))
            lines = [(k, k + 1) for k in range(6)]
            cons, values = [], {}
            for k in range(6):
                cons.append("length|p%d,p%d|L%d" % (k, k + 1, k))
                values["L%d" % k] = length(sub(pts[k + 1], pts[k]))
            for k in range(5):
                c = C("angle|l%d,l%d|W%d" % (k, k + 1, k))
                cons.append(c)
                values["W%d" % k] = core.measure(core.Model(pts, lines), c)
            values["L%d" % rnd.randrange(6)] *= rnd.uniform(0.3, 4)
            m = core.Model(pts, lines, constraints=cons, values=values, tied=[0])
            got = core.solve(m)
            m.points = got
            for c in m.constraints:
                self.assertAlmostEqual(core.measure(m, c), values[c.name], 6)

    def test_quick_enough_to_drag(self):
        n = 25
        pts = [(10.0 * k, 5.0 * (k % 2), 3.0 * (k % 3)) for k in range(n)]
        cons = ["length|p%d,p%d|L%d" % (k, k + 1, k) for k in range(n - 1)]
        m = core.Model(pts, [(k, k + 1) for k in range(n - 1)], constraints=cons, tied=[0])
        m.values = {"L%d" % k: length(sub(pts[k + 1], pts[k])) for k in range(n - 1)}
        began = time.perf_counter()
        self.assertIsNotNone(core.drag(m, {n - 1: core.add(pts[-1], (-2, 1, 1))}))
        self.assertLess(time.perf_counter() - began, 1.0)


    def test_a_drag_against_the_constraints_is_quick(self):
        # a staircase of 20 lines, each along an axis with a length, but the last without one:
        # its end can go along Y only
        pts = [(0.0, 0.0, 0.0)]
        for k in range(20):
            pts.append(tuple(v + (10.0 if a == k % 3 else 0.0) for a, v in enumerate(pts[-1])))
        cons, values = [], {}
        for k in range(20):
            cons.append("parallel|l%d,%s" % (k, "XYZ"[k % 3]))
            if k < 19:
                cons.append("length|p%d,p%d|L%d" % (k, k + 1, k))
                values["L%d" % k] = 10.0
        m = core.Model(
            pts, [(k, k + 1) for k in range(20)], constraints=cons, values=values, tied=[0]
        )
        began = time.perf_counter()
        got = core.drag(m, {20: core.add(pts[20], (3, 4, -2))})
        self.assertLess(time.perf_counter() - began, 1.0)
        self.near(got[19], pts[19], 1e-6)
        self.near(got[20], core.add(pts[20], (0, 4, 0)), 1e-5)


if __name__ == "__main__":
    unittest.main()
