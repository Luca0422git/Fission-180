# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's 3D Sketch: planes, the manipulator's squares, the triad's drag, the stored
curves (no FreeCAD)."""

import math
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from fission180 import sketch3d_core as core  # noqa: E402


def near(a, b, tol=1e-9):
    return all(abs(a[i] - b[i]) <= tol for i in range(len(a)))


class Planes(unittest.TestCase):
    def test_ray_meets_each_plane_through_the_anchor(self):
        origin, down = (5.0, 5.0, 50.0), (0.0, 0.0, -1.0)
        self.assertTrue(near(core.ray_plane(origin, down, (0, 0, 0), "XY"), (5, 5, 0)))
        self.assertTrue(near(core.ray_plane(origin, down, (0, 0, 20), "XY"), (5, 5, 20)))
        # a ray along a plane never meets it
        self.assertIsNone(core.ray_plane(origin, down, (0, 0, 0), "YZ"))
        slanted = (1.0, 0.0, -1.0)
        self.assertTrue(near(core.ray_plane((0.0, 3.0, 10.0), slanted, (4, 0, 0), "YZ"), (4, 3, 6)))

    def test_grid_snap_keeps_the_offset_and_snaps_near_lines_only(self):
        # on the ZX plane at y = 3: x and z snap, y stays
        self.assertTrue(near(core.grid_snap((9.9, 3.0, 20.1), (0, 3, 0), "ZX", 10.0), (10, 3, 20)))
        # 15 is half way between 10 and 20: not within a fifth, kept
        self.assertTrue(near(core.grid_snap((15.0, 0.0, 0.0), (0, 0, 0), "XY", 10.0), (15, 0, 0)))
        self.assertEqual(core.grid_snap((1.2, 2.3, 0.0), (0, 0, 0), "XY", None), (1.2, 2.3, 0.0))

    def test_next_plane_cycles(self):
        self.assertEqual(core.next_plane("XY"), "YZ")
        self.assertEqual(core.next_plane("ZX"), "XY")

    def test_on_sketch_plane(self):
        self.assertTrue(core.on_sketch_plane([(0, 0, 0), (3, 4, 0)]))
        self.assertFalse(core.on_sketch_plane([(0, 0, 0), (3, 4, 0.5)]))


class Manipulator(unittest.TestCase):
    def test_squares_lie_in_their_planes(self):
        sq = core.squares((1.0, 2.0, 3.0), 10.0)
        self.assertEqual(sorted(sq), ["XY", "YZ", "ZX"])
        self.assertTrue(all(abs(p[2] - 3.0) < 1e-12 for p in sq["XY"]))
        self.assertTrue(all(abs(p[0] - 1.0) < 1e-12 for p in sq["YZ"]))
        self.assertTrue(all(abs(p[1] - 2.0) < 1e-12 for p in sq["ZX"]))
        # from a fifth of the size to the size, off the anchor
        self.assertTrue(near(sq["XY"][0], (3.0, 4.0, 3.0)))
        self.assertTrue(near(sq["XY"][2], (11.0, 12.0, 3.0)))

    def test_point_in_polygon(self):
        square = [(0, 0), (10, 0), (10, 10), (0, 10)]
        self.assertTrue(core.point_in_polygon(5, 5, square))
        self.assertFalse(core.point_in_polygon(15, 5, square))

    def test_segment_distance(self):
        self.assertAlmostEqual(core.segment_distance((5, 3), (0, 0), (10, 0)), 3.0)
        self.assertAlmostEqual(core.segment_distance((13, 4), (0, 0), (10, 0)), 5.0)


class Triad(unittest.TestCase):
    def test_drag_along_an_axis(self):
        # the pointer's ray passes over x = 7 of the X axis through (0, 0, 0)
        t = core.closest_on_axis((7.0, 5.0, 20.0), (0.0, -0.3, -1.0), (0, 0, 0), (1, 0, 0))
        self.assertAlmostEqual(t, 7.0)

    def test_parallel_ray_gives_nothing(self):
        self.assertIsNone(core.closest_on_axis((0, 5, 0), (1, 0, 0), (0, 0, 0), (1, 0, 0)))

    def test_skew_lines(self):
        # Z axis through (2, 3, 0); a ray along X at height 4 crossing y = 3
        t = core.closest_on_axis((-10.0, 3.0, 4.0), (1.0, 0.0, 0.0), (2, 3, 0), (0, 0, 1))
        self.assertAlmostEqual(t, 4.0)


class Stored(unittest.TestCase):
    def test_pairs_and_splines(self):
        self.assertEqual(core.pairs([0, 1, 1, 2]), [(0, 1), (1, 2)])
        self.assertEqual(core.parse_spline("0, 3,4"), [0, 3, 4])
        self.assertEqual(core.parse_spline(""), [])

    def test_join_index(self):
        pts = [(0, 0, 0), (0, 0, 20)]
        self.assertEqual(core.join_index(pts, (0.0, 0.0, 20.0)), 1)
        self.assertIsNone(core.join_index(pts, (0.0, 0.0, 20.1)))

    def test_lengths(self):
        self.assertAlmostEqual(core.length(core.sub((3, 4, 12), (0, 0, 0))), 13.0)
        self.assertAlmostEqual(math.sqrt(core.dot((1, 2, 2), (1, 2, 2))), 3.0)


class DeleteCurves(unittest.TestCase):
    """A picked 3D line, spline or point goes with Delete (without_curves)."""

    def test_line_goes_its_lone_end_too(self):
        # two lines joined at point 1: 0-1, 1-2; the second goes, point 2 with it
        kept, lines, splines = core.without_curves(3, [0, 1, 1, 2], [], drop_lines=[1])
        self.assertEqual(kept, [0, 1, None])
        self.assertEqual(lines, [0, 1])
        self.assertEqual(splines, [])

    def test_first_line_goes_others_renumbered(self):
        kept, lines, splines = core.without_curves(4, [0, 1, 1, 2, 2, 3], ["3,1"], drop_lines=[0])
        self.assertEqual(kept, [None, 0, 1, 2])
        self.assertEqual(lines, [0, 1, 1, 2])
        self.assertEqual(splines, ["2,0"])

    def test_spline_goes(self):
        kept, lines, splines = core.without_curves(5, [0, 1], ["1,2,3,4"], drop_splines=[0])
        self.assertEqual(kept, [0, 1, None, None, None])
        self.assertEqual(lines, [0, 1])
        self.assertEqual(splines, [])

    def test_point_takes_every_curve_through_it(self):
        # 0-1, 1-2, 2-3 and a spline 3,4,5: point 1 takes the first two lines
        kept, lines, splines = core.without_curves(6, [0, 1, 1, 2, 2, 3], ["3,4,5"], drop_point=1)
        self.assertEqual(kept, [None, None, 0, 1, 2, 3])
        self.assertEqual(lines, [0, 1])
        self.assertEqual(splines, ["1,2,3"])

    def test_nothing_dropped_keeps_all(self):
        kept, lines, splines = core.without_curves(3, [0, 1, 1, 2], [])
        self.assertEqual(kept, [0, 1, 2])
        self.assertEqual(lines, [0, 1, 1, 2])

    def test_everything_goes(self):
        kept, lines, splines = core.without_curves(2, [0, 1], [], drop_lines=[0])
        self.assertEqual(kept, [None, None])
        self.assertEqual((lines, splines), ([], []))


class Include3D(unittest.TestCase):
    """Include 3D Geometry (sketch_include3d.py): what stays in space, where a 3D point
    snaps on an included edge, and the tie that keeps it there."""

    def test_leaves_plane(self):
        flat = [(0.0, 0.0, 0.0), (30.0, 0.0, 0.0), (30.0, 20.0, 1e-9)]
        self.assertFalse(core.leaves_plane(flat))
        self.assertTrue(core.leaves_plane(flat + [(30.0, 20.0, 10.0)]))
        # model geometry a hair off the plane (OpenCASCADE's tolerance) lies in it
        self.assertFalse(core.leaves_plane([(1.0, 2.0, 5e-7)]))
        self.assertTrue(core.leaves_plane([(1.0, 2.0, 2e-6)]))
        self.assertTrue(core.leaves_plane([(1.0, 2.0, -3.0)]))
        self.assertIsNone(core.leaves_plane([]))

    def test_spots_of_an_open_edge(self):
        found = dict(core.edge_spots((0, 0, 0), (10, 0, 5), (5, 0, 2.5)))
        self.assertEqual(set(found), {"s", "e", "m"})
        self.assertEqual(found["e"], (10, 0, 5))

    def test_spots_of_an_arc_and_a_circle(self):
        arc = dict(core.edge_spots((5, 0, 3), (0, 5, 3), (3.5, 3.5, 3), centre=(0, 0, 3)))
        self.assertEqual(set(arc), {"s", "e", "m", "c"})
        # a closed curve: one end, no middle (its start is its end), its centre
        circle = core.edge_spots((5, 0, 3), (5, 0, 3), (-5, 0, 3), centre=(0, 0, 3))
        self.assertEqual([s for s, _p in circle], ["s", "c"])

    def test_quadrants_follow_the_sketch_axes(self):
        # a circle parallel to the sketch: along X, Y, -X, -Y whichever way its axis points
        for axis in ((0, 0, 1), (0, 0, -1)):
            found = dict(core.quadrants((0, 0, 10), 20, axis))
            self.assertEqual(found["q0"], (20.0, 0.0, 10.0))
            self.assertEqual(found["q1"], (0.0, 20.0, 10.0))
            self.assertEqual(found["q3"], (0.0, -20.0, 10.0))
        # standing on edge (axis along X): the first along the sketch's Y, then up Z
        found = dict(core.quadrants((0, 0, 0), 5, (1, 0, 0)))
        self.assertEqual(found["q0"], (0.0, 5.0, 0.0))
        self.assertEqual(found["q1"], (0.0, 0.0, 5.0))
        self.assertEqual(core.quadrants((0, 0, 0), 0.0, (0, 0, 1)), [])
        spots = core.edge_spots(
            (5, 0, 3), (5, 0, 3), centre=(0, 0, 3), quadrants=[("q1", (0, 5, 3))]
        )
        self.assertEqual([s for s, _p in spots], ["s", "c", "q1"])
        tie = core.include_tie("IncludedCurves", 0, 0, "q3", "Pad")
        self.assertEqual(core.parse_include_tie(tie)[3], "q3")

    def test_polyline_nearest(self):
        poly = [(0, 0, 0), (10, 0, 5), (10, 10, 5)]
        screen = [(0, 0), (100, 0), (100, 100)]
        d, p = core.polyline_nearest((50, 3), poly, screen)
        self.assertAlmostEqual(d, 3.0)
        self.assertEqual(p, (5.0, 0.0, 2.5))
        d, p = core.polyline_nearest((104, 50), poly, screen)
        self.assertAlmostEqual(d, 4.0)
        self.assertEqual(p, (10.0, 5.0, 5.0))
        self.assertIsNone(core.polyline_nearest((0, 0), [(1, 2, 3)], [(0, 0)]))

    def test_tie_round_trip(self):
        tie = core.include_tie("IncludedCurves001", 3, 2, "m", "Chamfer")
        self.assertEqual(tie, "i:IncludedCurves001:3:2:m:Chamfer")
        self.assertEqual(core.parse_include_tie(tie), ("IncludedCurves001", 3, 2, "m", "Chamfer"))
        self.assertTrue(core.is_include_tie(tie))
        # no source name: still a tie (the check is skipped)
        self.assertEqual(core.parse_include_tie("i:Inc:0:0:s:"), ("Inc", 0, 0, "s", ""))

    def test_other_ties_are_not_include_ties(self):
        for tie in (
            "",
            None,
            "v:12:1",
            "i:Inc:0:0:x:Pad",  # no such spot
            "i::0:0:s:Pad",  # no object
            "i:Inc:a:0:s:Pad",
            "i:Inc:-1:0:s:Pad",
            "i:Inc:0:0:s",  # a part missing
        ):
            self.assertIsNone(core.parse_include_tie(tie), tie)
            self.assertFalse(core.is_include_tie(tie), tie)


class ClosedCurves(unittest.TestCase):
    """Splines and arcs stored as point numbers; CLOSED_MARK for ones that close on
    themselves (Break Link of an included circle or closed spline)."""

    def test_open_and_closed_texts(self):
        self.assertEqual(core.curve_text([0, 3, 4]), "0,3,4")
        self.assertEqual(core.curve_text([5, 6, 7], closed=True), "o:5,6,7")
        self.assertEqual(core.parse_spline("o:5,6,7"), [5, 6, 7])
        self.assertTrue(core.is_closed("o:5,6,7"))
        self.assertFalse(core.is_closed("5,6,7"))

    def test_older_texts_read_the_same(self):
        # a spline drawn back to its first point before (no mark) stays an open curve
        self.assertEqual(core.parse_spline("0,1,2,0"), [0, 1, 2, 0])
        self.assertFalse(core.is_closed("0,1,2,0"))

    def test_without_keeps_arcs_points_alone_and_marks(self):
        # points 0..7: a line 0-1, a closed spline o:1,2,3, an arc 4,5,6, point 7 alone
        kept, lines, splines, arcs, lone = core.without(
            8, [0, 1], ["o:1,2,3"], ["4,5,6"], [7], drop=[("line", 0)]
        )
        self.assertEqual(kept, [None, 0, 1, 2, 3, 4, 5, 6])
        self.assertEqual((lines, splines, arcs, lone), ([], ["o:0,1,2"], ["3,4,5"], [6]))
        # the arc and the point that stands alone deleted: their points go
        kept, lines, splines, arcs, lone = core.without(
            8, [0, 1], ["o:1,2,3"], ["4,5,6"], [7], drop=[("arc", 0), ("point", 0)]
        )
        self.assertEqual(kept[4:], [None, None, None, None])
        self.assertEqual((lines, splines, arcs, lone), ([0, 1], ["o:1,2,3"], [], []))

    def test_renumber_keeps_the_mark(self):
        self.assertEqual(core.renumber("o:4,6,7", {4: 0, 6: 1, 7: 2}), "o:0,1,2")
        self.assertEqual(core.renumber("2,3", {2: 0, 3: 1}), "0,1")
        with self.assertRaises(KeyError):
            core.renumber("2,9", {2: 0})



class EdgeOn(unittest.TestCase):
    def test_a_plane_seen_from_its_side_is_not_drawn_on(self):
        eye = (30.0, -160.0, 220.0)
        # a laser from x 30 to (30.01, 0, 40): along the YZ plane through x 30, all but
        along = core.sub((30.01, 0.0, 40.0), eye)
        self.assertTrue(core.edge_on(along, "YZ"))
        self.assertIsNone(core.ray_plane(eye, along, (30.0, 0.0, 0.0), "YZ"))
        hit = core.ray_plane(eye, along, (30.0, 0.0, 0.0), "ZX")
        self.assertAlmostEqual(hit[2], 40.0)
        # 6 degrees is enough
        self.assertFalse(core.edge_on((0.1, 1.0, 0.0), "YZ"))


class TurnedPlane(unittest.TestCase):
    def near(self, a, b):
        for x, y in zip(a, b):
            self.assertAlmostEqual(x, y, places=9)

    def test_in_and_out_again(self):
        frame = core.turn_frame(core.turn_frame(None, "X", 0.5), "Z", -1.2)
        v = (3.0, -4.0, 5.0)
        self.near(core.into_frame(core.out_of_frame(v, frame), frame), v)
        self.assertEqual(core.out_of_frame(v, None), v)

    def test_turned_about_x(self):
        frame = core.turn_frame(None, "X", math.pi / 2)
        self.near(core.out_of_frame((0.0, 1.0, 0.0), frame), (0.0, 0.0, 1.0))
        self.assertIsNone(core.turn_frame(frame, "X", -math.pi / 2))

    def test_the_pointer_about_an_axis(self):
        frame = core.turn_frame(None, "X", 0.3)
        # (seen along the X axis the pointer at Y is at -0.3 from the turned Y)
        got = core.angle_about((9.0, 6.0, 2.0), (-1.0, 0.0, 0.0), (1.0, 1.0, 2.0), "X", frame)
        self.assertAlmostEqual(got, -0.3)
        self.assertIsNone(core.angle_about((0, 0, 5), (1.0, 0.0, 0.0), (0, 0, 0), "Z", None))


if __name__ == "__main__":
    unittest.main()
