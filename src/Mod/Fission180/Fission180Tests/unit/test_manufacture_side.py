# SPDX-License-Identifier: LGPL-2.1-or-later
"""Toolpaths beside a drawn curve (manufacture_side): the side, the distance, corners, narrow
places, closed curves, depths. No FreeCAD."""

import math
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))

from fission180 import manufacture_leads as leads  # noqa: E402
from fission180 import manufacture_side as side  # noqa: E402

V = "G0 X0 Y0 Z0\nG1 X40 Y0 Z0\nG1 X40 Y30 Z0"  # right, then up: a left bend
SQUARE = "G0 X0 Y0 Z0\nG1 X20 Y0 Z0\nG1 X20 Y20 Z0\nG1 X0 Y20 Z0\nG1 X0 Y0 Z0"


def moves(text):
    return [m for m in leads.read(text) if isinstance(m, leads.Move) and m.cmd != "G0"]


def places(run, step=0.1):
    return [p for m in run for p in m.points(step)]


def away(point, curve):
    best = 1e9
    for m in curve:
        for q in m.points(0.05):
            best = min(best, math.hypot(point[0] - q[0], point[1] - q[1]))
    return best


class Beside(unittest.TestCase):
    def test_left_of_a_line_is_left(self):
        runs = side.beside(moves("G0 X0 Y0 Z0\nG1 X40 Y0 Z0"), 3.0, True)
        self.assertEqual(len(runs), 1)
        self.assertEqual([m.start[:2] for m in runs[0]] + [runs[0][-1].end[:2]], [(0, 3), (40, 3)])
        right = side.beside(moves("G0 X0 Y0 Z0\nG1 X40 Y0 Z0"), 3.0, False)
        self.assertEqual(right[0][0].start[:2], (0, -3))

    def test_never_nearer_than_asked(self):
        curve = moves(V)
        for left in (True, False):
            runs = side.beside(curve, 3.0, left)
            self.assertEqual(len(runs), 1, left)
            near = min(away(p, curve) for p in places(runs[0]))
            self.assertGreater(near, 2.995)

    def test_an_inside_corner_is_cut_short_and_an_outside_one_rounded(self):
        inner = side.beside(moves(V), 3.0, True)[0]
        self.assertEqual([m.cmd for m in inner], ["G1", "G1"])
        self.assertAlmostEqual(inner[0].end[0], 37.0, places=2)
        outer = side.beside(moves(V), 3.0, False)[0]
        self.assertEqual([m.cmd for m in outer], ["G1", "G3", "G1"])
        self.assertAlmostEqual(outer[1].radius(), 3.0, places=6)

    def test_arcs_stay_arcs(self):
        # (a quarter of a circle round (0, 0), anticlockwise: its left side is inside)
        curve = moves("G0 X10 Y0 Z0\nG3 X0 Y10 I-10 J0 Z0")
        self.assertAlmostEqual(side.beside(curve, 2.0, True)[0][0].radius(), 8.0, places=6)
        self.assertAlmostEqual(side.beside(curve, 2.0, False)[0][0].radius(), 12.0, places=6)
        self.assertEqual(side.beside(curve, 12.0, True), [])  # (no room inside it)

    def test_a_closed_curve_closes(self):
        for left, size in ((True, 14.0), (False, 26.0)):
            runs = side.beside(moves(SQUARE), 3.0, left)
            self.assertEqual(len(runs), 1, left)
            self.assertTrue(side.is_closed(runs[0]), left)
            xs = [p[0] for p in places(runs[0])]
            self.assertAlmostEqual(max(xs) - min(xs), size, places=2)

    def test_a_narrow_slit_is_left_out(self):
        # a slit 4 mm wide in a line: a 6 mm tool goes past it, a 3 mm one into it
        slit = "G0 X0 Y0 Z0\nG1 X20 Y0 Z0\nG1 X20 Y-15 Z0\nG1 X24 Y-15 Z0\nG1 X24 Y0 Z0\nG1 X44 Y0 Z0"
        curve = moves(slit)
        lows = {}
        for d in (6.0, 3.0):
            runs = side.beside(curve, d / 2.0, True)
            lows[d] = min(p[1] for run in runs for p in places(run))
            near = min(away(p, curve) for run in runs for p in places(run))
            self.assertGreater(near, d / 2.0 - 0.01)
        self.assertGreater(lows[6.0], 0.0)
        self.assertLess(lows[3.0], -12.0)

    def test_turned_back(self):
        back = side.turned_back(moves("G0 X10 Y0 Z0\nG3 X0 Y10 I-10 J0 Z0"))
        self.assertEqual(back[0].cmd, "G2")
        self.assertAlmostEqual(back[0].start[0], 0.0)


class Path(unittest.TestCase):
    SPEC = {
        "curve": V,
        "left": True,
        "offs": [3.0],
        "back": False,
        "levels": [-1.0, -2.0],
        "lift": 5.0,
        "feed": 10.0,
        "plunge": 5.0,
    }

    def test_each_depth_is_a_pass_leads_can_read(self):
        text = side.path(self.SPEC)
        items = leads.read(text)
        found = leads.passes(items)
        self.assertEqual(len(found), 2)
        self.assertEqual(
            [round(items[a - 1].end[2], 6) for a, _b in found], [-1.0, -2.0]
        )  # (the way down before each)
        quick = [m for m in items if isinstance(m, leads.Move) and m.cmd == "G0"]
        self.assertTrue(all(m.end[2] >= 5.0 for m in quick))

    def test_back_runs_the_other_way_on_the_same_side(self):
        there = moves(side.path(dict(self.SPEC, levels=[-1.0])))
        back = moves(side.path(dict(self.SPEC, levels=[-1.0], back=True)))
        there = [m for m in there if m.xy_moves()]
        back = [m for m in back if m.xy_moves()]
        self.assertEqual(
            [round(c, 5) for c in there[0].start], [round(c, 5) for c in back[-1].end]
        )

    def test_levels(self):
        self.assertEqual(side.levels(0.0, -5.0, 2.0), [-2.0, -4.0, -5.0])
        self.assertEqual(side.levels(0.0, -5.0, 1e6), [-5.0])
        self.assertEqual(side.levels(-5.0, -5.0, 1.0), [-5.0])


if __name__ == "__main__":
    unittest.main()
