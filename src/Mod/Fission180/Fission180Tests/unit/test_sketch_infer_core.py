# SPDX-License-Identifier: LGPL-2.1-or-later
"""The maths of Fission 180's sketch inference (fission180/sketch_infer_core.py): guides,
level/upright, perpendicular, parallel. Runs without FreeCAD."""

import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import sketch_infer_core as core  # noqa: E402

PX = 0.2  # mm per pixel in these tests: 6 px = 1.2 mm


def rot(v, deg):
    r = math.radians(deg)
    return (v[0] * math.cos(r) - v[1] * math.sin(r), v[0] * math.sin(r) + v[1] * math.cos(r))


def run(
    raw, start=None, acquired=(), lines=(), vertices=(), curves=(), par_lines=(), anchors=(), **opts
):
    opt = core.Options(**opts)
    return core.infer(
        raw,
        start,
        list(acquired),
        list(lines),
        list(vertices),
        list(curves),
        PX,
        opt,
        list(par_lines),
        list(anchors),
    )


class UnderThePointer(unittest.TestCase):
    def test_a_point_under_the_pointer_is_freecads_snap(self):
        a = ((3, 1), (10.0, 5.0))
        self.assertIsNone(run((10.5, 5.3), acquired=[a], vertices=[a]))

    def test_a_curve_under_the_pointer_is_freecads_snap(self):
        curve = ("seg", (0.0, 0.0), (50.0, 0.0))
        a = ((3, 1), (20.3, 30.0))
        self.assertIsNone(run((20.0, 0.4), acquired=[a], curves=[curve]))

    def test_the_axes_count_as_curves(self):
        axis = ("line", (0.0, 0.0), (0.0, 1.0))
        self.assertAlmostEqual(core.curve_distance((0.5, 70.0), axis), 0.5)


class TangentPoint(unittest.TestCase):
    def test_from_five_away_to_a_circle_of_three(self):
        # 3-4-5: the touching points are 4 from (5, 0), at (9/5, +-12/5)
        up = core.tangent_point((5.0, 0.0), (0.0, 0.0), 3.0, (1.0, 3.0))
        self.assertAlmostEqual(up[0], 1.8)
        self.assertAlmostEqual(up[1], 2.4)
        down = core.tangent_point((5.0, 0.0), (0.0, 0.0), 3.0, (1.0, -3.0))
        self.assertAlmostEqual(down[1], -2.4)

    def test_none_from_inside(self):
        self.assertIsNone(core.tangent_point((1.0, 0.0), (0.0, 0.0), 3.0, (0.0, 3.0)))


class CurveBeforeGrid(unittest.TestCase):
    """Free points just beside a curve, on a grid of 10 with a reach of 1 for curves."""

    CIRCLE = (1, ("circle", (0.0, 30.0), 8.0))
    X_AXIS = (-1, ("line", (0.0, 0.0), (1.0, 0.0)))

    def test_the_curve_when_it_is_nearer_than_the_crossing(self):
        # 1.5 outside the rim on the left; the crossing (-10, 30) is 0.5 away: the grid's
        self.assertIsNone(core.curve_before_grid((-9.5, 30.0), [self.CIRCLE], 10.0, 1.0))
        # straight above it, 1.5 off: the crossing (0, 40) is 0.5 away; to the lower right
        # (6, 23.8) is 0.627 off the rim, 5.5 from the crossing (10, 20)
        geo, point = core.curve_before_grid((6.0, 23.8), [self.CIRCLE], 10.0, 1.0)
        self.assertEqual(geo, 1)
        self.assertAlmostEqual(core.dist(point, (0.0, 30.0)), 8.0)

    def test_not_out_of_twice_the_reach_nor_an_axis(self):
        self.assertIsNone(core.curve_before_grid((8.0, 23.0), [self.CIRCLE], 10.0, 1.0))
        self.assertIsNone(core.curve_before_grid((4.0, 1.5), [self.X_AXIS], 10.0, 1.0))

    def test_not_the_curve_the_line_starts_on(self):
        start = (0.0, 22.0)
        self.assertIsNone(core.curve_before_grid((6.0, 23.8), [self.CIRCLE], 10.0, 1.0, start))


class CurvesUnder(unittest.TestCase):
    """What a pick tool (D, the constraints) takes under the pointer: the sketch's curve
    through the origin's axes (fix-3, wave 7: the Tensegrity arm's bottom line clicked where
    the YZ plane lies edge-on over the Y axis). The X axis is geo -1, the Y axis -2."""

    X_AXIS = (-1, ("line", (0.0, 0.0), (1.0, 0.0)))
    Y_AXIS = (-2, ("line", (0.0, 0.0), (0.0, 1.0)))
    BASE = (4, ("seg", (-4.0, 6.0), (4.0, 6.0)))  # the arm's bottom line, y = 6
    PROJECTED = (-3, ("seg", (-25.0, 6.0), (25.0, 6.0)))  # the frame's edge under it

    def hits(self):
        return [self.X_AXIS, self.Y_AXIS, self.BASE, self.PROJECTED]

    def test_a_line_crossing_the_y_axis_comes_before_the_nearer_axis(self):
        # the pointer at (0.05, 6.3): 0.05 from the Y axis, 0.3 from the line and the edge
        found = core.curves_under((0.05, 6.3), self.hits(), 1.0)
        self.assertEqual(found, [4, -3, -2])

    def test_the_sketchs_own_line_before_a_projected_edge_equally_near(self):
        found = core.curves_under((2.0, 6.0), self.hits(), 1.0)
        self.assertEqual(found, [4, -3])

    def test_the_nearer_of_two_sketch_curves_first(self):
        other = (5, ("seg", (-4.0, 6.5), (4.0, 6.5)))  # 0.5 above the bottom line
        found = core.curves_under((1.0, 6.4), [self.BASE, other, self.Y_AXIS], 1.5)
        self.assertEqual(found, [5, 4, -2])  # 0.1 from 5, 0.4 from 4; the axis last

    def test_an_axis_alone_is_taken(self):
        self.assertEqual(core.curves_under((-20.0, 0.2), self.hits(), 1.0), [-1])

    def test_a_line_that_crosses_the_axis_just_out_of_reach_before_the_axis(self):
        # 0.1 from the Y axis, 1.1 above the line, reach 1: the axis alone was there, and D
        # measured the axis instead of the plate's edge (the stranger's gasket, 2026-12-22)
        self.assertEqual(core.curves_under((0.1, 7.1), self.hits(), 1.0), [4, -3, -2])
        # twice the reach is the end of it
        self.assertEqual(core.curves_under((0.1, 8.1), self.hits(), 1.0), [-2])

    def test_a_line_beside_the_axis_leaves_the_axis_its_clicks(self):
        beside = (6, ("seg", (1.6, -20.0), (1.6, 20.0)))  # along the Y axis, 1.6 from it
        self.assertEqual(core.curves_under((0.0, 3.0), [self.Y_AXIS, beside], 1.0), [-2])

    def test_nothing_out_of_reach(self):
        self.assertEqual(core.curves_under((-20.0, 3.0), self.hits(), 1.0), [])

    def test_each_curve_once(self):
        # a curve given as two pieces (FreeCAD's polyline of an arc) is listed once
        twice = [(7, ("seg", (0.0, 1.0), (5.0, 1.0))), (7, ("seg", (5.0, 1.0), (9.0, 1.0)))]
        self.assertEqual(core.curves_under((5.0, 1.2), twice, 1.0), [7])


class Guides(unittest.TestCase):
    def test_straight_below_an_acquired_point_snaps_onto_its_x(self):
        a = ((3, 2), (10.0, 5.0))
        r = run((10.5, 20.0), acquired=[a])
        self.assertEqual(r.point, (10.0, 20.0))
        self.assertEqual([(g.key, g.axis) for g in r.guides], [((3, 2), core.SAME_X)])

    def test_too_far_from_the_guide_nothing_happens(self):
        a = ((3, 2), (10.0, 5.0))
        self.assertIsNone(run((11.5, 20.0), acquired=[a]))  # 7.5 px

    def test_two_guides_meet(self):
        a = ((1, 1), (10.0, 5.0))
        b = ((2, 1), (40.0, 30.0))
        r = run((10.4, 29.3), acquired=[a, b])
        self.assertEqual(r.point, (10.0, 30.0))
        self.assertEqual(sorted(g.axis for g in r.guides), [core.SAME_X, core.SAME_Y])

    def test_the_free_coordinate_keeps_the_grid_snap(self):
        a = ((3, 2), (10.3, 5.0))
        r = run((10.6, 21.1), acquired=[a], grid=10.0)
        self.assertEqual(r.point, (10.3, 20.0))
        r = run((10.6, 24.0), acquired=[a], grid=10.0)
        self.assertEqual(r.point, (10.3, 24.0))  # 4 mm off the grid: not snapped

    def test_the_lines_own_start_makes_no_guide(self):
        start = (0.0, 0.0)
        a = ((1, 1), start)
        # 30 degrees: no level/upright; straight above the start would be a guide
        self.assertIsNone(run((0.5, 30.0), start=start, acquired=[a], hv_deg=0.1))

    def test_a_shapes_own_placed_points_make_no_guide(self):
        """A rectangle's first corner (an anchor, known to a pixel or so) gives no guide
        to its second corner; a far point still does."""
        corner = ((7, 1), (10.0, 5.0))
        other = ((3, 2), (40.0, 30.0))
        self.assertIsNone(run((10.5, 20.0), acquired=[corner], anchors=[(10.0, 5.0)]))
        self.assertIsNone(run((10.5, 20.0), acquired=[corner], anchors=[(10.4, 5.3)]))  # 2 px
        r = run((10.5, 29.4), acquired=[corner, other], anchors=[(10.0, 5.0)])
        self.assertEqual(r.point, (10.5, 30.0))
        self.assertEqual([g.key for g in r.guides], [(3, 2)])


class LevelUpright(unittest.TestCase):
    def test_within_4_degrees_becomes_level(self):
        r = run((30.0, 1.5), start=(0.0, 0.0))  # 2.9 degrees
        self.assertEqual(r.kind, core.HORIZONTAL)
        self.assertEqual(r.point, (30.0, 0.0))

    def test_upright_downwards(self):
        r = run((-1.0, -30.0), start=(0.0, 0.0))
        self.assertEqual(r.kind, core.VERTICAL)
        self.assertEqual(r.direction, (0.0, -1.0))
        self.assertAlmostEqual(r.point[0], 0.0)

    def test_beyond_the_tolerance_stays_free(self):
        self.assertIsNone(run((30.0, 3.0), start=(0.0, 0.0)))  # 5.7 degrees

    def test_freecads_own_2_degrees_when_set(self):
        self.assertIsNone(run((30.0, 1.5), start=(0.0, 0.0), hv_deg=2.0))

    def test_level_line_length_snaps_to_the_grid(self):
        r = run((31.0, 1.5), start=(0.0, 0.0), grid=10.0)
        self.assertEqual(r.point, (30.0, 0.0))

    def test_too_short_to_tell(self):
        self.assertIsNone(run((1.0, 0.05), start=(0.0, 0.0)))  # 5 px

    def test_level_meets_a_guide(self):
        a = ((4, 2), (20.3, 15.0))
        r = run((20.0, 0.8), start=(0.0, 0.0), acquired=[a])
        self.assertEqual(r.kind, core.HORIZONTAL)
        self.assertEqual(r.point, (20.3, 0.0))
        self.assertEqual([g.axis for g in r.guides], [core.SAME_X])


class Perpendicular(unittest.TestCase):
    SLANT = (5, (-20.0, -12.0), (0.0, 0.0))  # a line ending at the start, about 31 degrees

    def normal(self):
        u = core.unit((20.0, 12.0))
        return (-u[1], u[0])

    def test_starting_from_a_line_at_87_degrees_snaps_to_90(self):
        n = self.normal()
        raw = rot(n, -3.0)
        raw = (raw[0] * 25, raw[1] * 25)
        r = run(raw, start=(0.0, 0.0), lines=[self.SLANT])
        self.assertEqual(r.kind, core.PERPENDICULAR)
        self.assertEqual(r.other, 5)
        self.assertAlmostEqual(core.dot(r.direction, (20.0, 12.0)), 0.0)
        self.assertAlmostEqual(core.dot(r.point, (20.0, 12.0)), 0.0)  # on the perpendicular
        self.assertEqual(r.corner, (0.0, 0.0))

    def test_6_degrees_off_stays_free(self):
        n = self.normal()
        raw = rot(n, -6.0)
        self.assertIsNone(run((raw[0] * 25, raw[1] * 25), start=(0.0, 0.0), lines=[self.SLANT]))

    def test_level_or_upright_comes_first(self):
        flat = (6, (-20.0, 0.0), (0.0, 0.0))
        r = run((1.0, 30.0), start=(0.0, 0.0), lines=[flat])
        self.assertEqual(r.kind, core.VERTICAL)
        self.assertIsNone(r.other)

    def test_ending_on_a_line_at_88_degrees_goes_to_the_foot(self):
        line = (7, (10.0, -20.0), (50.0, 4.0))  # about 31 degrees
        u = core.unit((40.0, 24.0))
        n = (-u[1], u[0])
        foot = (10.0 + 40.0 * 0.3, -20.0 + 24.0 * 0.3)
        start = core.add(foot, core.mul(n, 18.0))
        gap = 18.0 * math.tan(math.radians(2.0))
        raw = core.add(core.add(foot, core.mul(u, gap)), core.mul(n, 1.5 * PX))
        curves = [("seg", line[1], line[2])]
        r = run(raw, start=start, lines=[line], curves=curves)
        self.assertEqual(r.kind, core.PERPENDICULAR)
        self.assertTrue(r.on_line)
        self.assertAlmostEqual(r.point[0], foot[0])
        self.assertAlmostEqual(r.point[1], foot[1])

    def test_the_middle_of_the_line_is_freecads_midpoint_snap(self):
        line = (7, (10.0, -20.0), (50.0, 4.0))
        u = core.unit((40.0, 24.0))
        n = (-u[1], u[0])
        mid = (30.0, -8.0)
        start = core.add(mid, core.mul(n, 18.0))
        curves = [("seg", line[1], line[2])]
        self.assertIsNone(run(mid, start=start, lines=[line], curves=curves))


class DirectionOntoACurve(unittest.TestCase):
    """A line drawn at 90 degrees from the line it starts on, ending on an arc or another
    curve, keeps its 90 degrees and ends where that direction meets the curve (Luca,
    2026-11-02: it went to the arc wherever the pointer touched it)."""

    SLANT = (5, (-20.0, -12.0), (0.0, 0.0))  # the line the new one starts from (31 degrees)

    def normal(self):
        u = core.unit((20.0, 12.0))
        return (-u[1], u[0])

    def arc_through(self, point, radius=30.0):
        """A quarter arc (as a polyline carrying its circle) whose middle is `point`, its
        centre further out along the normal."""
        n = self.normal()
        centre = core.add(point, core.mul(n, radius))
        mid = math.atan2(-n[1], -n[0])
        pts = [
            core.add(centre, (radius * math.cos(a), radius * math.sin(a)))
            for a in [mid - math.pi / 4 + i * (math.pi / 2) / 48 for i in range(49)]
        ]
        return core.poly(pts, ("circle", centre, radius)), centre

    def test_perpendicular_kept_up_to_an_arc(self):
        n = self.normal()
        target = core.mul(n, 25.0)
        arc, centre = self.arc_through(target)
        # the pointer on the arc, 2 degrees round from where the perpendicular meets it
        raw = rot(core.sub(target, centre), 2.0)
        raw = core.add(centre, raw)
        self.assertLess(core.curve_distance(raw, arc), 0.01)
        r = run(raw, start=(0.0, 0.0), lines=[self.SLANT], curves=[arc])
        self.assertIsNotNone(r)
        self.assertEqual(r.kind, core.PERPENDICULAR)
        self.assertEqual(r.other, 5)
        self.assertEqual(r.on_curve, 0)
        self.assertFalse(r.on_line)
        self.assertAlmostEqual(core.dot(r.point, (20.0, 12.0)), 0.0)  # on the perpendicular
        self.assertAlmostEqual(core.dist(r.point, centre), 30.0)  # exactly on the arc
        self.assertAlmostEqual(r.point[0], target[0])
        self.assertAlmostEqual(r.point[1], target[1])
        self.assertEqual(r.corner, (0.0, 0.0))  # the right-angle mark at the start

    def test_onto_a_circle(self):
        n = self.normal()
        centre = core.mul(n, 40.0)
        circle = ("circle", centre, 15.0)
        raw = core.add(centre, rot(core.mul(n, -15.0), 5.0))  # on the circle, off the normal
        r = run(raw, start=(0.0, 0.0), lines=[self.SLANT], curves=[circle])
        self.assertEqual(r.kind, core.PERPENDICULAR)
        self.assertAlmostEqual(core.dist(r.point, centre), 15.0)
        self.assertAlmostEqual(core.dot(r.point, (20.0, 12.0)), 0.0)
        self.assertAlmostEqual(core.dist(r.point, (0.0, 0.0)), 25.0)  # the near side

    def test_level_kept_up_to_a_slanted_line(self):
        other = ("seg", (40.0, -20.0), (60.0, 30.0))
        # level from (0, 5): meets the line at x = 40 + 20 * 25 / 50 = 50
        raw = (50.0 + 1.0, 5.0 + 2.5)  # on the line, 1.2 degrees above level
        self.assertLess(core.curve_distance(raw, other), 0.2)
        r = run(raw, start=(0.0, 5.0), curves=[other])
        self.assertEqual(r.kind, core.HORIZONTAL)
        self.assertAlmostEqual(r.point[1], 5.0)
        self.assertAlmostEqual(r.point[0], 50.0)
        self.assertEqual(r.on_curve, 0)

    def test_the_line_landed_on_at_90_degrees_still_wins_when_closer(self):
        # the old rule: a line ending on another line at about 90 degrees goes to the foot
        line = (7, (10.0, -20.0), (50.0, 4.0))
        u = core.unit((40.0, 24.0))
        n = (-u[1], u[0])
        foot = (10.0 + 40.0 * 0.3, -20.0 + 24.0 * 0.3)
        start = core.add(foot, core.mul(n, 18.0))
        gap = 18.0 * math.tan(math.radians(2.0))
        raw = core.add(core.add(foot, core.mul(u, gap)), core.mul(n, 1.5 * PX))
        r = run(raw, start=start, lines=[line], curves=[("seg", line[1], line[2])])
        self.assertTrue(r.on_line)
        self.assertIsNone(r.on_curve)

    def test_too_far_round_the_curve_is_freecads_snap(self):
        n = self.normal()
        target = core.mul(n, 25.0)
        arc, centre = self.arc_through(target)
        raw = core.add(centre, rot(core.sub(target, centre), 30.0))  # 30 degrees round
        self.assertLess(core.curve_distance(raw, arc), 0.01)
        self.assertIsNone(run(raw, start=(0.0, 0.0), lines=[self.SLANT], curves=[arc]))

    def test_after_the_click_the_point_goes_to_the_meeting_point(self):
        n = self.normal()
        target = core.mul(n, 25.0)
        arc, centre = self.arc_through(target)
        raw = core.add(centre, rot(core.sub(target, centre), 2.0))
        r = run(raw, start=(0.0, 0.0), lines=[self.SLANT], curves=[arc])
        placed = core.add(r.point, (0.1 * PX, -0.2 * PX))  # where FreeCAD put it
        self.assertEqual(core.exact_point(r, placed, PX), r.point)
        self.assertIsNone(core.exact_point(r, core.add(r.point, (5.0, 0.0)), PX))

    def test_ray_hits(self):
        hits = core.ray_hits((0.0, 0.0), (1.0, 0.0), ("seg", (10.0, -5.0), (10.0, 5.0)))
        self.assertEqual([round(t, 9) for t, _p in hits], [10.0])
        self.assertEqual(
            core.ray_hits((0.0, 0.0), (-1.0, 0.0), ("seg", (10.0, -5.0), (10.0, 5.0))), []
        )
        hits = core.ray_hits((0.0, 0.0), (1.0, 0.0), ("circle", (20.0, 0.0), 5.0))
        self.assertEqual([round(t, 9) for t, _p in hits], [15.0, 25.0])
        hits = core.ray_hits((0.0, 0.0), (0.0, 1.0), ("line", (0.0, 7.0), (1.0, 0.0)))
        self.assertEqual([round(p[1], 9) for _t, p in hits], [7.0])


class Parallel(unittest.TestCase):
    LINE = (8, (95.0, 2.0), (115.0, 14.0))

    def raw(self, start):
        d = core.unit(rot((20.0, 12.0), 1.5))
        return core.add(start, core.mul(d, 22.0))

    def test_off_by_default(self):
        start = (92.0, 23.0)
        self.assertIsNone(run(self.raw(start), start=start, par_lines=[self.LINE]))

    def test_switched_on_a_hovered_line_makes_it_parallel(self):
        start = (92.0, 23.0)
        r = run(self.raw(start), start=start, par_lines=[self.LINE], parallel=True)
        self.assertEqual(r.kind, core.PARALLEL)
        self.assertEqual(r.other, 8)
        self.assertAlmostEqual(core.angle_between(r.direction, (20.0, 12.0)), 0.0)


class AfterTheClick(unittest.TestCase):
    """exact_point: where the point FreeCAD placed goes exactly; grid_off: when FreeCAD's
    own grid snap must be off while it takes the point."""

    def test_level_line_keeps_freecads_grid_snapped_length(self):
        start = (-20.0, 25.03)
        r = run((19.98, 25.2), start=start, grid=10.0)
        self.assertEqual(r.kind, core.HORIZONTAL)
        # FreeCAD snapped the end's x to the grid, its y is a pixel off the start's
        self.assertEqual(core.exact_point(r, (20.0, 25.05), PX), (20.0, 25.03))

    def test_a_typed_length_along_the_level_is_kept(self):
        r = run((30.0, 1.5), start=(0.0, 0.0))
        self.assertEqual(core.exact_point(r, (25.0, 0.02), PX), (25.0, 0.0))

    def test_guide_point_placed_elsewhere_adds_nothing(self):
        a = ((3, 2), (10.0, 5.0))
        r = run((10.5, 20.0), acquired=[a])
        self.assertEqual(core.exact_point(r, (10.05, 21.3), PX), (10.0, 21.3))
        self.assertIsNone(core.exact_point(r, (12.0, 20.0), PX))  # 10 px off the guide

    def test_guide_with_freecads_grid_off_gets_the_grid_value_after_the_click(self):
        a = ((3, 2), (61.7, 8.6))
        r = run((62.0, 20.6), acquired=[a], grid=10.0)
        self.assertEqual(r.point, (61.7, 20.0))
        self.assertTrue(core.grid_off(r, 10.0, PX))  # 61.7 is 1.7 from a grid line
        self.assertEqual(core.exact_point(r, (61.66, 19.934), PX), (61.7, 20.0))

    def test_perpendicular_onto_a_line_needs_the_foot(self):
        line = (7, (10.0, -20.0), (50.0, 4.0))
        u = core.unit((40.0, 24.0))
        n = (-u[1], u[0])
        foot = (22.0, -12.8)
        start = core.add(foot, core.mul(n, 18.0))
        raw = core.add(core.add(foot, core.mul(u, 0.6)), core.mul(n, 0.2))
        r = run(raw, start=start, lines=[line], curves=[("seg", line[1], line[2])])
        self.assertEqual(core.exact_point(r, core.add(foot, core.mul(u, 0.1)), PX), r.point)
        self.assertIsNone(core.exact_point(r, core.add(foot, core.mul(u, 2.0)), PX))

    def test_grid_stays_on_when_it_cannot_pull_the_guide(self):
        on_grid = run((20.4, 33.0), acquired=[((1, 1), (20.0, 5.0))], grid=10.0)
        far = run((25.4, 33.0), acquired=[((1, 1), (25.0, 5.0))], grid=10.0)
        near = run((21.4, 33.0), acquired=[((1, 1), (21.0, 5.0))], grid=10.0)
        self.assertFalse(core.grid_off(on_grid, 10.0, PX))
        self.assertFalse(core.grid_off(far, 10.0, PX))
        self.assertTrue(core.grid_off(near, 10.0, PX))  # FreeCAD would pull x to 20
        self.assertFalse(core.grid_off(near, None, PX))  # grid snap off anyway

    def test_grid_off_for_slanted_directions(self):
        slant = (5, (-20.0, -12.0), (0.0, 0.0))
        u = core.unit((20.0, 12.0))
        raw = core.mul(rot((-u[1], u[0]), -3.0), 25.0)
        r = run(raw, start=(0.0, 0.0), lines=[slant], grid=10.0)
        self.assertTrue(core.grid_off(r, 10.0, PX))


class Helpers(unittest.TestCase):
    def test_grid_snap_like_freecad(self):
        self.assertEqual(core.grid_snap(21.9, 10.0), 20.0)
        self.assertEqual(core.grid_snap(22.0, 10.0), 22.0)  # a fifth of the spacing: not closer
        self.assertEqual(core.grid_snap(-18.5, 10.0), -20.0)
        self.assertEqual(core.grid_snap(7.0, None), 7.0)

    def test_three_hovered_points_remembered(self):
        items = []
        for k in "abcd":
            items = core.remember(items, k, 3)
        self.assertEqual(items, ["b", "c", "d"])
        self.assertEqual(core.remember(items, "b", 3), ["c", "d", "b"])

    def test_right_angle_mark(self):
        pts = core.right_angle_mark((0.0, 0.0), (1.0, 0.0), (0.0, 1.0), 2.0)
        self.assertEqual(pts, [(2.0, 0.0), (2.0, 2.0), (0.0, 2.0)])

    def test_options_refuse_unknown_names(self):
        with self.assertRaises(AttributeError):
            core.Options(guide_pixels=3)

    def test_level_and_upright_marks_sit_beside_the_line_near_its_end(self):
        level = core.level_mark((0.0, 0.0), (20.0, 0.0), 2.0)
        self.assertEqual(
            [tuple(round(v, 9) for v in p) for p in level[0]], [(16.8, -2.4), (20.0, -2.4)]
        )
        upright = core.upright_mark((5.0, 0.0), (5.0, 10.0), 2.0)
        self.assertEqual(
            [tuple(round(v, 9) for v in p) for p in upright[0]], [(7.4, 7.6), (7.4, 10.8)]
        )

    def test_tangent_mark_lies_outside_the_joint(self):
        strokes = core.tangent_mark((0.0, 0.0), (1.0, 0.0), (0.0, -1.0), 2.0)
        self.assertEqual(strokes, [[(-1.6, -2.4), (1.6, -2.4)]])


class OtherTools(unittest.TestCase):
    """The previews of the other drawing tools: where the direction starts and which
    preview point follows the pointer."""

    RECT = [[(5.0, 7.0), (25.0, 7.0)], [(25.0, 7.0), (25.0, 20.0)],
            [(25.0, 20.0), (5.0, 20.0)], [(5.0, 20.0), (5.0, 7.0)]]  # fmt: skip

    def slot(self):
        # two half circles (arc ends opposite each other) and two lines
        arc1 = [(2.7, 10.9), (0.0, 7.0), (7.9, 2.9)]
        arc2 = [(27.9, 16.0), (30.0, 20.0), (22.6, 24.0)]
        return [arc1, arc2, [(2.7, 10.9), (22.6, 24.0)], [(7.9, 2.9), (27.9, 16.0)]]

    def test_every_drawing_command_has_a_kind_and_a_point_count(self):
        for command, kind in core.TOOLS.items():
            self.assertIn(kind, core.POINTS, command)
        self.assertEqual(core.TOOLS["Fission180_SketchLine"], "line")
        self.assertEqual(core.POINTS["slot"], 2)  # the third click is the width

    def test_the_point_tool_is_a_shape_of_one_click(self):
        # CREATE > Point (hole centres in the book): snapped like any other first click
        self.assertEqual(core.TOOLS["Sketcher_CreatePoint"], "point")
        self.assertEqual(core.POINTS["point"], 1)
        self.assertEqual(core.tool_kind("point", []), "point")
        # whatever FreeCAD previews meanwhile, it stays the point tool
        self.assertEqual(core.tool_kind("point", [[(0.0, 0.0), (5.0, 0.0)]]), "point")
        self.assertNotIn("point", core.DIRECTION)

    def test_line_direction_starts_at_its_first_point(self):
        self.assertEqual(core.preview_anchor("line", [[(1.0, 2.0), (9.0, 2.0)]]), (1.0, 2.0))
        self.assertIsNone(core.preview_anchor("line", []))
        self.assertIsNone(core.preview_anchor("line", [[(1.0, 2.0)]]))

    def test_slot_direction_starts_at_its_first_centre(self):
        anchor = core.preview_anchor("slot", self.slot())
        self.assertAlmostEqual(anchor[0], 5.3)
        self.assertAlmostEqual(anchor[1], 6.9)
        self.assertIsNone(core.preview_anchor("slot", [[(0.0, 0.0), (1.0, 1.0)]]))

    def test_shapes_without_a_direction(self):
        self.assertIsNone(core.preview_anchor("rect", self.RECT))
        self.assertIsNone(core.preview_anchor("circle", [[(1.0, 0.0), (0.0, 1.0), (-1.0, 0.0)]]))

    def test_what_a_preview_shows(self):
        circle = [[(1.0, 0.0), (0.0, 1.0), (-1.0, 0.0), (0.0, -1.0), (1.0, 0.0)]]
        self.assertIsNone(core.preview_kind([]))
        self.assertEqual(core.preview_kind([[(1.0, 2.0), (9.0, 2.0)]]), "line")
        self.assertEqual(core.preview_kind(circle), "circle")
        self.assertEqual(core.preview_kind(self.RECT), "rect")
        self.assertEqual(core.preview_kind(self.RECT + [[(0.0, 0.0), (1.0, 1.0)]]), "polygon")
        self.assertEqual(core.preview_kind(self.slot()), "slot")
        self.assertEqual(core.preview_kind(circle + self.RECT[:2]), "arc")
        self.assertEqual(core.preview_kind(circle + self.RECT[:1]), "arc3")

    def test_a_tool_started_another_way_is_told_by_its_preview(self):
        # Fission 180 last ran the circle tool, but FreeCAD previews a rectangle
        self.assertEqual(core.tool_kind("circle", self.RECT), "rect")
        self.assertEqual(core.tool_kind("circle", []), "circle")  # nothing shown yet
        circle = [[(1.0, 0.0), (0.0, 1.0), (-1.0, 0.0), (1.0, 0.0)]]
        self.assertEqual(core.tool_kind("arc", circle), "arc")  # an arc starts as a circle
        self.assertEqual(core.tool_kind("polygon", self.RECT), "polygon")  # four sides
        self.assertIsNone(core.tool_kind(None, self.RECT))  # an unknown tool stays unknown
        # a spline's preview is a curve through its points: it can look like anything
        self.assertEqual(core.tool_kind("spline", self.RECT), "spline")
        self.assertEqual(core.tool_kind("spline", [[(0, 0), (1, 1)]]), "spline")

    def test_the_spline_tools_snap(self):
        # Luca, 2026-11-05: "spline just does not snap. all the other tools do"
        for name in ("Sketcher_CreateBSpline", "Sketcher_CreateBSplineByInterpolation"):
            self.assertEqual(core.TOOLS[name], "spline")
        self.assertGreater(core.POINTS["spline"], 100)  # every click is a point
        self.assertNotIn("spline", core.DIRECTION)  # no level / upright for a curve

    def test_the_preview_point_that_follows_the_pointer(self):
        self.assertEqual(
            core.preview_pointer("line", [[(1.0, 2.0), (9.0, 2.0)]], (9.0, 2.0)), (9.0, 2.0)
        )
        self.assertEqual(core.preview_pointer("rect", self.RECT, (24.8, 19.7)), (25.0, 20.0))
        pointer = core.preview_pointer("slot", self.slot(), (25.0, 20.0))
        self.assertAlmostEqual(pointer[0], 25.25)
        self.assertAlmostEqual(pointer[1], 20.0)
        self.assertIsNone(core.preview_pointer("circle", [], (0.0, 0.0)))


class TangentArc(unittest.TestCase):
    """Fusion's tangent arc from the end of a line: press, drag, release."""

    def test_arc_turning_left(self):
        arc = core.tangent_arc((0.0, 0.0), (1.0, 0.0), (10.0, 10.0), 2.0)
        self.assertAlmostEqual(arc.centre[0], 0.0)
        self.assertAlmostEqual(arc.centre[1], 10.0)
        self.assertAlmostEqual(arc.radius, 10.0)
        self.assertEqual(arc.joint_pos, 1)  # counterclockwise: the joint is the start
        self.assertEqual(arc.free_pos, 2)
        s, e = arc.point(arc.a1), arc.point(arc.a2)
        self.assertAlmostEqual(s[0], 0.0)
        self.assertAlmostEqual(s[1], 0.0)
        self.assertAlmostEqual(e[0], 10.0)
        self.assertAlmostEqual(e[1], 10.0)
        self.assertAlmostEqual(arc.a2 - arc.a1, math.pi / 2)

    def test_arc_turning_right_runs_the_other_way_round(self):
        arc = core.tangent_arc((0.0, 0.0), (1.0, 0.0), (10.0, -10.0), 2.0)
        self.assertAlmostEqual(arc.centre[1], -10.0)
        self.assertEqual(arc.joint_pos, 2)  # clockwise: as a ccw arc the joint is its end
        self.assertEqual(arc.free_pos, 1)
        p, s = arc.point(arc.a1), arc.point(arc.a2)
        self.assertAlmostEqual(p[0], 10.0)
        self.assertAlmostEqual(p[1], -10.0)
        self.assertAlmostEqual(s[0], 0.0)
        self.assertAlmostEqual(s[1], 0.0)

    def test_dragging_back_behind_the_start_makes_a_big_arc(self):
        arc = core.tangent_arc((0.0, 0.0), (1.0, 0.0), (-10.0, 10.0), 2.0)
        self.assertAlmostEqual(arc.radius, 10.0)
        self.assertAlmostEqual(arc.a2 - arc.a1, 1.5 * math.pi)

    def test_straight_ahead_or_too_close_is_no_arc(self):
        self.assertIsNone(core.tangent_arc((0.0, 0.0), (1.0, 0.0), (10.0, 0.05), 2.0))
        self.assertIsNone(core.tangent_arc((0.0, 0.0), (1.0, 0.0), (-10.0, 0.05), 2.0))
        self.assertIsNone(core.tangent_arc((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), 2.0))

    def test_a_slanted_tangent(self):
        t = core.unit((3.0, 4.0))
        arc = core.tangent_arc((1.0, 1.0), t, (-3.0, 4.0), 0.5)
        # the centre is on the normal through the start, both ends on the circle
        radial = core.sub((1.0, 1.0), arc.centre)
        self.assertAlmostEqual(core.dot(radial, t), 0.0)
        self.assertAlmostEqual(core.dist(arc.centre, (-3.0, 4.0)), arc.radius)
        pts = arc.points(10)
        self.assertEqual(len(pts), 11)
        self.assertAlmostEqual(core.dist(pts[0], arc.centre), arc.radius)

    def test_chain_tangent_from_the_newest_line_ending_here(self):
        curves = [("line", 4, (0.0, 0.0), (10.0, 0.0)), ("line", 2, (10.0, 0.0), (10.0, 5.0))]
        t, end = core.chain_tangent((10.0, 0.0), curves, 1e-6)
        self.assertEqual(end, (4, 2))
        self.assertEqual(t, (1.0, 0.0))

    def test_chain_tangent_from_a_line_starting_here_goes_backwards(self):
        curves = [("line", 2, (10.0, 0.0), (10.0, 5.0))]
        t, end = core.chain_tangent((10.0, 0.0), curves, 1e-6)
        self.assertEqual(end, (2, 1))
        self.assertEqual(t, (0.0, -1.0))

    def test_chain_tangent_follows_an_arc_round(self):
        # a quarter arc about (0, 10) from (0, 0) counterclockwise up to (10, 10)
        arc = ("arc", 5, (0.0, 10.0), (0.0, 0.0), (10.0, 10.0))
        t, end = core.chain_tangent((10.0, 10.0), [arc], 1e-6)
        self.assertEqual(end, (5, 2))
        self.assertAlmostEqual(t[0], 0.0)
        self.assertAlmostEqual(t[1], 1.0)
        # the chain leaving at the arc's start runs the arc backwards
        t, end = core.chain_tangent((0.0, 0.0), [arc], 1e-6)
        self.assertEqual(end, (5, 1))
        self.assertAlmostEqual(t[0], -1.0)
        self.assertAlmostEqual(t[1], 0.0)

    def test_no_curve_ends_here(self):
        self.assertIsNone(
            core.chain_tangent((3.0, 3.0), [("line", 1, (0.0, 0.0), (1.0, 0.0))], 1e-6)
        )


if __name__ == "__main__":
    unittest.main()


class SnapPoints(unittest.TestCase):
    """Fusion: ends, middles (the triangle), centres; Fission 180 adds circle quadrants and
    crossings. The sketch's own curves and the projected ones (geo -3, -4...) alike."""

    def kinds(self, points):
        return sorted((s.kind, tuple(round(c, 9) for c in s.point)) for s in points)

    def test_a_line_has_two_ends_and_a_middle(self):
        pts = core.snap_points([("line", 0, (0.0, 0.0), (10.0, 4.0))])
        self.assertEqual(
            self.kinds(pts),
            [(core.END, (0.0, 0.0)), (core.END, (10.0, 4.0)), (core.MIDDLE, (5.0, 2.0))],
        )
        ends = {s.key for s in pts if s.kind == core.END}
        self.assertEqual(ends, {(0, 1), (0, 2)})
        middle = [s for s in pts if s.kind == core.MIDDLE][0]
        self.assertEqual((middle.key, middle.geo), (None, 0))

    def test_a_projected_line_snaps_the_same(self):
        pts = core.snap_points([("line", -3, (0.0, 0.0), (40.0, 0.0))])
        self.assertIn((core.MIDDLE, (20.0, 0.0)), self.kinds(pts))
        self.assertEqual({s.key for s in pts if s.kind == core.END}, {(-3, 1), (-3, 2)})

    def test_a_circle_has_its_centre_and_four_quadrants(self):
        pts = core.snap_points([("circle", 2, (1.0, 1.0), 5.0)])
        self.assertEqual(
            self.kinds(pts),
            [
                (core.CENTRE, (1.0, 1.0)),
                (core.QUADRANT, (-4.0, 1.0)),
                (core.QUADRANT, (1.0, -4.0)),
                (core.QUADRANT, (1.0, 6.0)),
                (core.QUADRANT, (6.0, 1.0)),
            ],
        )
        self.assertEqual([s.key for s in pts if s.kind == core.CENTRE], [(2, 3)])

    def test_an_arc_has_ends_centre_middle_and_the_quadrants_on_it(self):
        # a quarter-and-a-bit from 30 to 150 degrees round (0, 0), r 10: 90 degrees is
        # its middle (not a second point), no other quadrant lies on it
        r = 10.0
        start = (r * math.cos(math.radians(30)), r * math.sin(math.radians(30)))
        end = (r * math.cos(math.radians(150)), r * math.sin(math.radians(150)))
        pts = core.snap_points([("arc", 1, (0.0, 0.0), r, start, end, (0.0, r))])
        kinds = sorted(s.kind for s in pts)
        self.assertEqual(kinds, sorted([core.END, core.END, core.CENTRE, core.MIDDLE]))

    def test_the_quadrants_of_a_long_arc(self):
        # from -60 to 240 degrees counterclockwise: 0, 90 and 180 lie on it, 270 not
        r = 4.0
        a0, a1 = math.radians(-60), math.radians(240)
        start = (r * math.cos(a0), r * math.sin(a0))
        end = (r * math.cos(a1), r * math.sin(a1))
        mid = (r * math.cos(math.radians(90)), r * math.sin(math.radians(90)))
        pts = core.snap_points([("arc", 1, (0.0, 0.0), r, start, end, mid)])
        quads = sorted(tuple(round(c, 9) for c in s.point) for s in pts if s.kind == core.QUADRANT)
        self.assertEqual(quads, [(-4.0, 0.0), (4.0, 0.0)])  # 90 is the middle already

    def test_an_arc_running_the_other_way_round(self):
        # the same ends, through 270 degrees (the long way): 0, 180 and 270 on it
        r = 4.0
        start = (r * math.cos(math.radians(240)), r * math.sin(math.radians(240)))
        end = (r * math.cos(math.radians(-60)), r * math.sin(math.radians(-60)))
        self.assertTrue(
            core.on_arc(math.radians(270), math.radians(240), math.radians(-60), math.radians(270))
        )
        self.assertFalse(
            core.on_arc(math.radians(90), math.radians(240), math.radians(-60), math.radians(270))
        )
        pts = core.snap_points([("arc", 1, (0.0, 0.0), r, start, end, (0.0, -r))])
        quads = [s for s in pts if s.kind == core.QUADRANT]
        self.assertEqual(quads, [])  # 270 is its middle; 0 and 180 are not on the short way

    def test_points_ellipses_conic_arcs_and_splines(self):
        pts = core.snap_points(
            [
                ("point", 0, (3.0, 3.0)),
                ("ellipse", 1, (0.0, 0.0)),
                ("conic_arc", 2, (5.0, 5.0), (6.0, 5.0), (5.0, 7.0)),
                ("spline", 3, (0.0, 9.0), (9.0, 9.0)),
            ]
        )
        keys = sorted(s.key for s in pts)
        self.assertEqual(keys, [(0, 1), (1, 3), (2, 1), (2, 2), (2, 3), (3, 1), (3, 2)])

    def test_the_nearest_within_the_radius(self):
        pts = core.snap_points([("line", 0, (0.0, 0.0), (10.0, 0.0))])
        self.assertEqual(core.nearest_snap((4.6, 0.3), pts, 1.0).kind, core.MIDDLE)
        self.assertEqual(core.nearest_snap((9.5, 0.2), pts, 1.0).key, (0, 2))
        self.assertIsNone(core.nearest_snap((7.5, 0.0), pts, 1.0))

    def test_a_sketch_corner_on_a_projected_corner_is_the_sketch_point(self):
        pts = core.snap_points(
            [("line", -3, (0.0, 0.0), (40.0, 0.0)), ("line", 4, (0.0, 0.0), (0.0, 10.0))]
        )
        hit = core.nearest_snap((0.2, 0.1), pts, 1.0)
        self.assertEqual(hit.key, (4, 1))

    def test_an_end_beats_a_middle_on_the_same_spot(self):
        pts = core.snap_points(
            [("line", 0, (0.0, 0.0), (10.0, 0.0)), ("line", 1, (5.0, 0.0), (5.0, 5.0))]
        )
        hit = core.nearest_snap((5.1, 0.1), pts, 1.0)
        self.assertEqual((hit.kind, hit.key), (core.END, (1, 1)))

    def test_snap_result(self):
        s = core.SnapPoint(core.QUADRANT, (5.0, 0.0), geo=2)
        r = core.snap_result(s, (1.0, 1.0))
        self.assertEqual((r.point, r.snap, r.start, r.kind), ((5.0, 0.0), s, (1.0, 1.0), None))


class Crossings(unittest.TestCase):
    def test_two_lines_crossing_near_the_pointer(self):
        items = [("line", 0, (0.0, 0.0), (10.0, 10.0)), ("line", -3, (0.0, 10.0), (10.0, 0.0))]
        found = core.crossings((5.2, 4.9), items, 1.0)
        self.assertEqual(len(found), 1)
        self.assertEqual((found[0].kind, found[0].geo, found[0].other), (core.CROSSING, 0, -3))
        self.assertAlmostEqual(found[0].point[0], 5.0)
        self.assertAlmostEqual(found[0].point[1], 5.0)

    def test_far_from_the_pointer_nothing(self):
        items = [("line", 0, (0.0, 0.0), (10.0, 10.0)), ("line", 1, (0.0, 10.0), (10.0, 0.0))]
        self.assertEqual(core.crossings((8.0, 8.0), items, 1.0), [])

    def test_lines_meeting_at_their_ends_are_end_points_not_crossings(self):
        items = [("line", 0, (0.0, 0.0), (10.0, 0.0)), ("line", 1, (10.0, 0.0), (10.0, 5.0))]
        self.assertEqual(core.crossings((10.0, 0.2), items, 1.0), [])

    def test_a_line_through_a_circle(self):
        items = [("line", 0, (-10.0, 0.0), (10.0, 0.0)), ("circle", 1, (0.0, 0.0), 5.0)]
        found = core.crossings((4.8, 0.3), items, 1.0)
        self.assertEqual(len(found), 1)
        self.assertAlmostEqual(found[0].point[0], 5.0)

    def test_two_circles(self):
        items = [("circle", 0, (0.0, 0.0), 5.0), ("circle", 1, (6.0, 0.0), 5.0)]
        found = core.crossings((3.0, 4.0), items, 0.5)
        self.assertEqual(len(found), 1)
        self.assertAlmostEqual(found[0].point[0], 3.0)
        self.assertAlmostEqual(found[0].point[1], 4.0)

    def test_an_arc_crossing_only_where_the_arc_is(self):
        r = 5.0
        arc = ("arc", 1, (0.0, 0.0), r, (r, 0.0), (-r, 0.0), (0.0, r))  # the upper half
        line = ("line", 0, (0.0, -10.0), (0.0, 10.0))
        self.assertEqual(len(core.crossings((0.2, 4.9), [line, arc], 1.0)), 1)
        self.assertEqual(core.crossings((0.2, -4.9), [line, arc], 1.0), [])


class SnapAfterTheClick(unittest.TestCase):
    def test_a_snap_point_is_placed_exactly(self):
        r = core.snap_result(core.SnapPoint(core.END, (10.0, 0.0), (-3, 2)))
        self.assertEqual(core.exact_point(r, (10.1, -0.1), PX), (10.0, 0.0))

    def test_placed_elsewhere_nothing(self):
        r = core.snap_result(core.SnapPoint(core.END, (10.0, 0.0), (-3, 2)))
        self.assertIsNone(core.exact_point(r, (11.0, 0.0), PX))

    def test_freecads_grid_is_off_for_a_snap(self):
        r = core.snap_result(core.SnapPoint(core.QUADRANT, (5.0, 0.0), geo=1))
        self.assertTrue(core.grid_off(r, 1.0, PX))


class Diagonal(unittest.TestCase):
    """45 / 135 / 225 / 315 degrees (beyond Fusion: Luca's wish; always on, Ctrl frees)."""

    def test_3_degrees_off_45_snaps_to_45(self):
        start = (0.0, 0.0)
        raw = rot((40.0, 0.0), 48.0)
        r = run(raw, start=start)
        self.assertEqual(r.kind, core.DIAGONAL)
        self.assertAlmostEqual(math.degrees(math.atan2(r.point[1], r.point[0])), 45.0)

    def test_all_four_diagonals(self):
        for deg in (135.0, 225.0, 315.0):
            r = run(rot((40.0, 0.0), deg + 2.5), start=(0.0, 0.0))
            self.assertEqual(r.kind, core.DIAGONAL, deg)
            ang = math.degrees(math.atan2(r.direction[1], r.direction[0])) % 360.0
            self.assertAlmostEqual(ang, deg)

    def test_beyond_the_tolerance_stays_free(self):
        self.assertIsNone(run(rot((40.0, 0.0), 51.0), start=(0.0, 0.0)))

    def test_its_own_tolerance_and_off(self):
        raw = rot((40.0, 0.0), 51.0)
        self.assertEqual(run(raw, start=(0.0, 0.0), diag_deg=7.0).kind, core.DIAGONAL)
        self.assertIsNone(run(rot((40.0, 0.0), 46.0), start=(0.0, 0.0), diag_deg=0.0))

    def test_level_and_upright_come_first(self):
        self.assertEqual(run(rot((40.0, 0.0), 3.0), start=(0.0, 0.0)).kind, core.HORIZONTAL)

    def test_the_grid_is_off_for_a_diagonal(self):
        r = run(rot((40.0, 0.0), 44.0), start=(0.0, 0.0), grid=1.0)
        self.assertTrue(core.grid_off(r, 1.0, PX))

    def test_placed_exactly_on_the_diagonal_after_the_click(self):
        r = run(rot((40.0, 0.0), 44.0), start=(0.0, 0.0))
        placed = (r.point[0] + 0.05, r.point[1] - 0.05)
        p = core.exact_point(r, placed, PX)
        self.assertAlmostEqual(p[0], p[1])

    def test_meets_a_guide(self):
        a = ((3, 2), (20.0, 50.0))
        r = run(rot((30.0, 0.0), 46.0), start=(0.0, 0.0), acquired=[a])
        self.assertEqual(r.kind, core.DIAGONAL)
        self.assertAlmostEqual(r.point[0], 20.0)
        self.assertAlmostEqual(r.point[1], 20.0)
        self.assertEqual([g.axis for g in r.guides], [core.SAME_X])

    def test_the_angle_constraint_value(self):
        self.assertAlmostEqual(core.diagonal_angle((1.0, 1.0)), math.pi / 4)
        self.assertAlmostEqual(core.diagonal_angle((-1.0, 1.02)), 3 * math.pi / 4)
        self.assertAlmostEqual(core.diagonal_angle((-1.0, -1.0)), -3 * math.pi / 4)
        self.assertAlmostEqual(core.diagonal_angle((1.0, -0.98)), -math.pi / 4)


class Glyphs(unittest.TestCase):
    def test_the_midpoint_triangle(self):
        (tri,) = core.mid_mark((5.0, 5.0), 1.0)
        self.assertEqual(len(tri), 4)  # three corners, closed
        self.assertEqual(tri[0], tri[-1])
        xs = sorted(p[0] for p in tri[:3])
        self.assertAlmostEqual(xs[1], 5.0)  # the apex above the middle

    def test_end_square_quadrant_diamond_crossing_x_centre_circle(self):
        self.assertEqual(len(core.end_mark((0.0, 0.0), 1.0)[0]), 5)
        diamond = core.quadrant_mark((0.0, 0.0), 1.0)[0]
        self.assertIn((1.0, 0.0), diamond)
        self.assertIn((0.0, 1.0), diamond)
        self.assertEqual(len(core.crossing_mark((0.0, 0.0), 1.0)), 2)
        ring, dot = core.centre_mark((0.0, 0.0), 1.0)
        self.assertAlmostEqual(core.length(ring[3]), 0.9)
        self.assertLess(max(abs(c) for p in dot for c in p), 0.2)

    def test_snap_mark_picks_the_glyph_of_its_kind(self):
        for kind, draw in core.GLYPHS.items():
            s = core.SnapPoint(kind, (1.0, 2.0))
            self.assertEqual(core.snap_mark(s, 0.5), draw((1.0, 2.0), 0.5))

    def test_the_45_glyph_is_an_arc_and_the_digits(self):
        strokes = core.diagonal_mark((0.0, 0.0), (10.0, 10.0), 1.0)
        arc = strokes[0]
        self.assertAlmostEqual(arc[0][1], 0.0)  # from level ...
        self.assertAlmostEqual(
            math.degrees(math.atan2(arc[-1][1], arc[-1][0])), 45.0
        )  # to the line
        # "4" has four strokes and "5" five
        self.assertEqual(len(strokes) - 1, 4 + 5)

    def test_digit_strokes(self):
        self.assertEqual(len(core.digit_strokes("8", (0.0, 0.0), 1.0)), 7)
        self.assertEqual(core.digit_strokes("1", (0.0, 0.0), 1.0)[0], [(1.0, 2.0), (1.0, 1.0)])


class TypedLength(unittest.TestCase):
    """A line finished with a typed length while the pointer was on a level / upright
    guide (fix-2: sketch_qa_keys R2 on GitHub, a typed vertical 12 at x 20.0302)."""

    def test_upright_within_the_guide_angle(self):
        self.assertEqual(core.typed_axis(core.VERTICAL, (20, 0), (20.0302, 12), 4.0), "Vertical")
        self.assertEqual(core.typed_axis(core.HORIZONTAL, (0, 0), (20, -0.1), 4.0), "Horizontal")

    def test_too_far_off_or_no_guide(self):
        self.assertIsNone(core.typed_axis(core.VERTICAL, (20, 0), (21.5, 12), 4.0))  # 7 deg
        self.assertIsNone(core.typed_axis(None, (20, 0), (20, 12), 4.0))
        self.assertIsNone(core.typed_axis(core.VERTICAL, (20, 0), (20, 0), 4.0))

    def test_an_angle_one_pixel_off_gives_way(self):
        # 0.04 mm pixels, the pointer 8 mm up the guide: 89.856 degrees is that pixel
        angle = math.radians(89.8558)
        self.assertTrue(core.pointer_angle(core.VERTICAL, angle, (20, 0), (20, 8), 0.04))
        self.assertTrue(core.pointer_angle(core.VERTICAL, -angle, (20, 0), (20, -8), 0.04))
        self.assertTrue(
            core.pointer_angle(core.HORIZONTAL, math.radians(0.1), (0, 0), (20, 0), 0.04)
        )

    def test_an_angle_the_person_typed_is_kept(self):
        self.assertFalse(
            core.pointer_angle(core.VERTICAL, math.radians(88), (20, 0), (20, 8), 0.04)
        )
        self.assertFalse(core.pointer_angle(None, math.radians(90), (20, 0), (20, 8), 0.04))
        self.assertFalse(
            core.pointer_angle(core.VERTICAL, math.radians(90), (20, 0), (20, 0), 0.04)
        )


class ApartFromTheStart(unittest.TestCase):
    """Full grid snap never makes a shape of no size (builder regress, wave 7): a circle's rim
    or a line's end that the nearest crossing would put on the centre / start goes to the
    nearest crossing that gives the shape a size."""

    def test_flat_with(self):
        self.assertTrue(core.flat_with((20.0, 10.0), (20.0, 10.0), False))
        self.assertFalse(core.flat_with((30.0, 10.0), (20.0, 10.0), False))
        # a rectangle level with its first corner has no width or no height
        self.assertTrue(core.flat_with((30.0, 10.0), (20.0, 10.0), True))
        self.assertTrue(core.flat_with((20.0, 40.0), (20.0, 10.0), True))
        self.assertFalse(core.flat_with((30.0, 20.0), (20.0, 10.0), True))

    def test_the_rim_leaves_the_centre(self):
        # the offset plane's sketch: centre on (20, 10), the rim clicked at (25, 15) on a
        # 10 mm grid, where (20, 10) is one of the four nearest crossings
        got = core.crossing_apart((25.0, 15.0), 10.0, (20.0, 10.0))
        self.assertIsNotNone(got)
        self.assertNotEqual(got, (20.0, 10.0))
        self.assertAlmostEqual(core.dist(got, (25.0, 15.0)), math.hypot(5.0, 5.0))

    def test_the_nearest_other_crossing(self):
        # just beside the centre: the crossing next to it on the pointer's side
        self.assertEqual(core.crossing_apart((23.0, 10.5), 10.0, (20.0, 10.0)), (30.0, 10.0))
        self.assertEqual(core.crossing_apart((19.5, 6.0), 10.0, (20.0, 10.0)), (20.0, 0.0))

    def test_a_rectangle_gets_width_and_height(self):
        got = core.crossing_apart((24.0, 11.0), 10.0, (20.0, 10.0), flat=True)
        self.assertEqual(got, (30.0, 20.0))

    def test_no_grid(self):
        self.assertIsNone(core.crossing_apart((1.0, 1.0), None, (0.0, 0.0)))


class StickySnap(unittest.TestCase):
    """A snap holds against a small wobble (Luca on the Quest, 2026-12-21: "The shapes snap,
    but any slight movement of the pointer makes it twitch around"): once caught, it stays
    until the pointer is RELEASE times its reach away (sketch_infer_core.sticky_snap)."""

    TOL = 1.0
    CORNER = core.SnapPoint(core.END, (0.0, 0.0), key=(0, 1))
    OTHER = core.SnapPoint(core.END, (3.0, 0.0), key=(1, 1))
    MIDDLE = core.SnapPoint(core.MIDDLE, (0.0, 5.0), geo=2)

    def pick(self, raw, held, points=None):
        points = [self.CORNER, self.OTHER, self.MIDDLE] if points is None else points
        found = core.nearest_snap(raw, points, self.TOL)
        return core.sticky_snap(raw, held, found, points, self.TOL)

    def test_a_wobble_across_the_edge_of_the_reach_stays_snapped(self):
        held = None
        shown = []
        for i in range(40):  # the pointer shakes about the edge of the corner's reach
            raw = (0.0, self.TOL + (-0.3 if i % 2 else 0.3))
            held = self.pick(raw, held)
            shown.append(held)
        self.assertIs(shown[0], None, "it starts outside the reach: free")
        caught = shown.index(self.CORNER)
        self.assertTrue(all(s is self.CORNER for s in shown[caught:]), "caught once, held: no flicker")
        fresh = [core.nearest_snap((0.0, self.TOL + (-0.3 if i % 2 else 0.3)), [self.CORNER], self.TOL)
                 for i in range(40)]
        self.assertGreater(sum(1 for a, b in zip(fresh, fresh[1:]) if a is not b), 30, "(without: a flip every event)")

    def test_it_lets_go_past_the_release_reach(self):
        self.assertIs(self.pick((0.0, 1.7), self.CORNER), self.CORNER)
        self.assertIsNone(self.pick((0.0, 1.9), self.CORNER))
        self.assertIsNone(self.pick((0.0, 1.7), None), "never caught there afresh")

    def test_a_quick_move_away_lets_go_at_once(self):
        self.assertIsNone(self.pick((0.0, -20.0), self.CORNER))

    def test_a_middle_holds_by_its_own_reach(self):
        reach = self.TOL * core.MIDDLE_REACH
        self.assertIs(self.pick((0.0, 5.0 + 1.7 * reach), self.MIDDLE), self.MIDDLE)
        self.assertIsNone(self.pick((0.0, 5.0 + 1.9 * reach), self.MIDDLE))

    def test_another_point_takes_over_once_the_held_ones_reach_is_left(self):
        # (between the two: still the held one; on the other: the other)
        self.assertIs(self.pick((1.5, 0.0), self.OTHER), self.OTHER)
        near = core.SnapPoint(core.END, (1.2, 0.0), key=(1, 1))
        points = [self.CORNER, near]
        self.assertIs(self.pick((0.7, 0.0), self.CORNER, points), self.CORNER, "within its own reach: held")
        self.assertIs(self.pick((1.1, 0.0), self.CORNER, points), near, "out of its own reach: the other")
        self.assertIs(self.pick((1.15, 0.0), self.CORNER, points), near)

    def test_a_much_nearer_point_wins_inside_the_reach(self):
        near = core.SnapPoint(core.END, (0.8, 0.0), key=(1, 1))
        points = [self.CORNER, near]
        self.assertIs(self.pick((0.45, 0.0), self.CORNER, points), self.CORNER, "about half way: held")
        self.assertIs(self.pick((0.78, 0.0), self.CORNER, points), near, "on the other one: it")

    def test_a_held_point_that_is_gone_is_let_go(self):
        moved = core.SnapPoint(core.END, (0.5, 0.0), key=(0, 1))  # (the curve was changed)
        self.assertIsNone(self.pick((0.0, 1.5), moved))
        self.assertTrue(core.same_snap(self.CORNER, core.SnapPoint(core.END, (0.0, 0.0), key=(0, 1))))
        self.assertFalse(core.same_snap(self.CORNER, None))


class MovingOn(unittest.TestCase):
    """A laser swept across a snap does not stick to it: only a pointer at rest holds."""

    def test_a_shake_rests_a_sweep_moves_on(self):
        self.assertTrue(core.moving_on((0.0, 0.0), None, 2.0), "no event before: nothing to hold")
        self.assertFalse(core.moving_on((0.3, 0.2), (0.0, 0.0), 2.0), "a shake")
        self.assertTrue(core.moving_on((10.0, 0.0), (0.0, 0.0), 9.6), "the Quest journey's QT sweep")
        self.assertFalse(core.moving_on((1.0, 0.0), (0.0, 0.0), 2.0), "half the reach: still at rest")
        self.assertTrue(core.moving_on((1.01, 0.0), (0.0, 0.0), 2.0))


class HeldGuides(unittest.TestCase):
    """A guide, a direction and the grid line beside them hold against a trembling hand
    (Options.held: the VR laser at rest). Without the hold a point resting at the edge of a
    guide's reach went to and fro with every tremble (the Quest: 5 mm; 2026-12-22)."""

    PX = 0.7
    GRID = 10.0

    def run_along(self, raws, start=None, acquired=(), lines=(), hold=True, reach=core.FULL):
        """The points for the pointer at `raws`, one event after the other, as sketch_draw.snap
        and sketch_infer._plan carry the hold from one to the next."""
        out, held, held_grid = [], None, None
        for raw in raws:
            opt = core.Options(grid=self.GRID, grid_reach=reach)
            if hold:
                opt.held, opt.held_grid = held, held_grid
                opt.held_margin = core.grid_hold_margin(self.GRID, reach, 8 * self.PX)
            got = core.infer(raw, start, list(acquired), list(lines), [], [], self.PX, opt)
            if got is None:
                point = (core.grid_snap(raw[0], self.GRID, reach), core.grid_snap(raw[1], self.GRID, reach))
                kept = core.grid_held(raw, opt.held_grid, self.GRID, reach, opt.held_margin)
                point = kept.point if kept is not None else point
                held, held_grid = None, [(a, point[a]) for a in (0, 1) if point[a] != raw[a]] or None
            else:
                point, held, held_grid = got.point, got, got.beside_grid
            out.append(point)
        return out

    def changes(self, points):
        return sum(1 for a, b in zip(points, points[1:]) if core.dist(a, b) > 1e-9)

    def trembling(self, at, size=0.2, n=60):
        return [(at[0] + size * math.sin(1.7 * i), at[1] + size * math.cos(2.3 * i)) for i in range(n)]

    def test_at_the_edge_of_a_guide(self):
        # a guide up from (-17.3, 33); its reach is 6 pixels, 4.2 mm
        raws = self.trembling((-17.3 - 4.2, -13.0))
        guide = [((8, 2), (-17.3, 33.0))]
        self.assertGreater(self.changes(self.run_along(raws, acquired=guide, hold=False)), 10, "the bug")
        points = self.run_along(raws, acquired=guide)
        self.assertLessEqual(self.changes(points), 1)
        self.assertEqual(points[-1][0], -17.3, "caught, it stays caught")

    def test_the_grid_line_beside_a_guide_holds_too(self):
        # on the guide, and half way between two grid lines the other way
        raws = self.trembling((-17.0, -15.0))
        guide = [((8, 2), (-17.3, 33.0))]
        self.assertGreater(self.changes(self.run_along(raws, acquired=guide, hold=False)), 10)
        self.assertEqual(self.changes(self.run_along(raws, acquired=guide)), 0)

    def test_between_two_guides(self):
        guides = [((1, 1), (20.0, 5.0)), ((2, 1), (24.0, 90.0))]
        raws = self.trembling((22.0, 48.0))
        self.assertGreater(self.changes(self.run_along(raws, acquired=guides, hold=False)), 10)
        self.assertEqual(self.changes(self.run_along(raws, acquired=guides)), 0)

    def test_a_guide_lets_go(self):
        guide = [((8, 2), (-17.3, 33.0))]
        away = [(-17.3 - 0.5 * i, -13.0) for i in range(30)]
        xs = [p[0] for p in self.run_along(away, acquired=guide)]
        self.assertEqual(xs[0], -17.3)
        self.assertNotIn(-17.3, xs[int(4.2 * core.RELEASE / 0.5) + 1:], "RELEASE times its reach away: free")

    def test_at_the_edge_of_level(self):
        # a line from the origin, 60 long, trembling about 4 degrees off level
        y = 60.0 * math.tan(math.radians(4.0))
        raws = self.trembling((63.0, 63.0 * y / 60.0))
        loose = self.run_along(raws, start=(0.0, 0.0), hold=False, reach=4.0)
        self.assertGreater(self.changes(loose), 10)
        points = self.run_along(raws, start=(0.0, 0.0), reach=4.0)
        level = [p[1] == 0.0 for p in points]
        self.assertLessEqual(sum(1 for a, b in zip(level, level[1:]) if a != b), 1)
        self.assertTrue(level[-1])

    def test_level_lets_go_of_a_long_line(self):
        # 400 long: 4 degrees are 28 mm already; the hold adds a few pixels, not 22 mm more
        opt = core.Options(held=core.Result((400.0, 0.0), kind=core.HORIZONTAL, direction=(1.0, 0.0)))
        opt.held.start = (0.0, 0.0)
        for off, kind in ((28.0, core.HORIZONTAL), (31.0, core.HORIZONTAL), (33.0, None)):
            got = core.infer((400.0, off), (0.0, 0.0), [], [], [], [], self.PX, opt)
            self.assertEqual(got.kind if got else None, kind, off)

    def test_square_to_a_line_holds_while_the_line_is_there(self):
        line = (3, (0.0, 0.0), (50.0, 20.0))
        n = core.unit((-20.0, 50.0))
        far = core.add(core.mul(n, 40.0), core.mul(core.unit((50.0, 20.0)), 40.0 * math.tan(math.radians(5.0))))
        first = core.infer(core.mul(n, 40.0), (0.0, 0.0), [], [line], [], [], self.PX, core.Options())
        self.assertEqual(first.kind, core.PERPENDICULAR)
        self.assertIsNone(core.infer(far, (0.0, 0.0), [], [line], [], [], self.PX, core.Options()))
        kept = core.infer(far, (0.0, 0.0), [], [line], [], [], self.PX, core.Options(held=first))
        self.assertEqual((kept.kind, kept.other, kept.corner), (core.PERPENDICULAR, 3, first.corner))
        self.assertIsNone(core.infer(far, (0.0, 0.0), [], [], [], [], self.PX, core.Options(held=first)), "line gone")
        self.assertIsNone(core.infer(core.add(far, (1.0, 1.0)), (1.0, 1.0), [], [line], [], [], self.PX,
                                     core.Options(held=first)), "another line's start")


class GridHeld(unittest.TestCase):
    """A free point on a grid line stays on it against a small wobble (grid_held)."""

    def test_full_grid_snap_holds_a_crossing_past_the_half_way_line(self):
        grid, reach = 10.0, core.FULL
        margin = core.grid_hold_margin(grid, reach, 2.0)
        self.assertAlmostEqual(margin, 0.8 * 2.0, 9, "the snap reach on the screen, not half the spacing")
        held = [(0, 10.0), (1, 20.0)]
        got = core.grid_held((15.5, 20.2), held, grid, reach, margin)
        self.assertEqual(got.point, (10.0, 20.0))
        self.assertEqual(got.grid, [(0, 10.0), (1, 20.0)])
        self.assertIsNone(core.grid_held((17.0, 20.2), held, grid, reach, margin), "far past it: the next line")
        self.assertIsNone(core.grid_held((12.0, 20.2), held, grid, reach, margin), "nothing to hold: no difference")

    def test_a_screen_reach_holds_up_to_its_release(self):
        grid, reach = 10.0, 1.0
        margin = core.grid_hold_margin(grid, reach, 1.0)
        self.assertAlmostEqual(margin, 0.8, 9)
        got = core.grid_held((11.5, 23.0), [(0, 10.0)], grid, reach, margin)
        self.assertEqual(got.point, (10.0, 23.0))
        self.assertEqual(got.grid, [(0, 10.0)])
        self.assertIsNone(core.grid_held((11.9, 23.0), [(0, 10.0)], grid, reach, margin))

    def test_a_line_of_another_grid_is_not_held(self):
        # (held on the 10 mm grid's line 20, the grid is now 100 mm: 20 is no line of it)
        self.assertIsNone(core.grid_held((45.0, 0.0), [(0, 20.0)], 100.0, core.FULL, 1.0))

    def test_nothing_held_no_grid(self):
        self.assertIsNone(core.grid_held((1.0, 1.0), None, 10.0, core.FULL, 1.0))
        self.assertIsNone(core.grid_held((1.0, 1.0), [(0, 0.0)], None, core.FULL, 1.0))
        self.assertIsNone(core.grid_held((1.0, 1.0), [(0, 0.0)], 10.0, None, 1.0))
        self.assertEqual(core.grid_hold_margin(None, core.FULL, 1.0), 0.0)
