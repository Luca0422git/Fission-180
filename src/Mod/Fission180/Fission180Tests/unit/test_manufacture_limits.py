# SPDX-License-Identifier: LGPL-2.1-or-later
"""Unit tests for Machining Boundary and Rest Machining on a finished toolpath
(fission180/manufacture_limits.py); sizes worked out by hand.

    cd src/Mod/Fission180 && python3 -m unittest Fission180Tests.unit.test_manufacture_limits
"""

import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import numpy as np  # noqa: E402

from fission180 import manufacture_leads as leads  # noqa: E402
from fission180 import manufacture_limits as limits  # noqa: E402

FOUR = {"type": "flat", "diameter": 4.0}
TEN = {"type": "flat", "diameter": 10.0}
FLOOR = [[(0, 0), (40, 0), (40, 30), (0, 30)]]  # a pocket's floor, 40 x 30
SPEC = {
    "lift": 5.0,
    "top": 0.0,
    "hop": 3.0,
    "deep": None,
    "ramp": None,
    "ramp_feed": 8.0,
    "plunge": 5.0,
    "step": 0.25,
    "diameter": 4.0,
}


def zigzag(z=-1.0, height=lambda x: 0.0):
    """Lines 2 mm apart over x -5 to 65, y 0 to 40; the heights follow height(x)."""
    out = ["G0 Z5", "G0 X-5 Y0", "G1 F5 X-5 Y0 Z%s" % z]
    xs = [-5 + k for k in range(71)]
    for row in range(21):
        y = 2 * row
        out += ["G1 F20 X%s Y%s Z%s" % (x, y, z + height(x)) for x in (xs if row % 2 == 0 else xs[::-1])]
        if row < 20:
            end = xs[-1] if row % 2 == 0 else xs[0]
            out.append("G1 X%s Y%s Z%s" % (end, y + 2, z + height(end)))
    return "\n".join(out + ["G0 Z5"])


def moves(text):
    return [m for m in leads.read(text) if isinstance(m, leads.Move)]


class Inside(unittest.TestCase):
    BOX = [[(10, 10), (50, 10), (50, 30), (10, 30)]]

    def test_the_tool_stays_inside_by_its_radius(self):
        text, was, left = limits.kept(zigzag(), SPEC, limits.Boundary(self.BOX, 2.0))
        cuts = [m for m in moves(text) if m.cmd == "G1" and m.xy_moves()]
        xs = [p[0] for m in cuts for p in (m.start, m.end)]
        ys = [p[1] for m in cuts for p in (m.start, m.end)]
        self.assertAlmostEqual(min(xs), 12.0, places=3)
        self.assertAlmostEqual(max(xs), 48.0, places=3)
        self.assertEqual((min(ys), max(ys)), (12.0, 28.0))
        self.assertAlmostEqual(was, 21 * 70 + 20 * 2, places=6)
        self.assertAlmostEqual(left, 9 * 36, places=2)  # (y 12, 14 ... 28)

    def test_the_middle_on_the_boundary_and_outside_it(self):
        for off, x0 in ((0.0, 10.0), (-2.0, 8.0)):
            text, _was, _left = limits.kept(zigzag(), SPEC, limits.Boundary(self.BOX, off))
            xs = [m.end[0] for m in moves(text) if m.cmd == "G1" and m.xy_moves()]
            self.assertAlmostEqual(min(xs), x0, places=3)

    def test_an_island_stays_out(self):
        island = self.BOX + [[(25, 15), (35, 15), (35, 25), (25, 25)]]
        text, _was, _left = limits.kept(zigzag(), SPEC, limits.Boundary(island, 1.0))
        for m in moves(text):
            for x, y in m.points(0.2) if m.cmd == "G1" and m.xy_moves() else ():
                self.assertFalse(24.01 < x < 35.99 and 14.01 < y < 25.99, (x, y))

    def test_never_quick_below_the_top(self):
        text, _was, _left = limits.kept(zigzag(), SPEC, limits.Boundary(self.BOX, 2.0))
        for m in moves(text):
            if m.cmd == "G0":
                self.assertGreaterEqual(min(m.start[2], m.end[2]), min(m.start[2], limits.GAP) - 1e-9)
                if m.xy_moves():
                    self.assertGreaterEqual(min(m.start[2], m.end[2]), 5.0 - 1e-9)

    def test_nothing_in_it(self):
        text, _was, left = limits.kept(
            zigzag(), SPEC, limits.Boundary([[(100, 0), (110, 0), (110, 9)]], 0.0)
        )
        self.assertEqual((text, left), ("", 0.0))


class OverTheSurface(unittest.TestCase):
    """A ridge along Y: 4 high at x 30, 45 degrees both sides."""

    @staticmethod
    def ridge(x):
        return max(0.0, 4.0 - abs(x - 30.0))

    def surface(self):
        points, tris = [], []
        xs = [-10, 26, 30, 34, 70]
        for x in xs:
            z = -1.0 + self.ridge(x)
            points += [(x, -10, z), (x, 50, z)]
        for k in range(len(xs) - 1):
            a = 2 * k
            tris += [(a, a + 1, a + 2), (a + 1, a + 3, a + 2)]
        field = limits.Field.of_part(points, tris, [FOUR], 3.0)
        return field, field.tips(FOUR, 1.0)

    def test_a_piece_beside_is_reached_without_going_up(self):
        box = limits.Boundary([[(20, 9), (60, 9), (60, 31), (20, 31)]], 0.0)
        path = zigzag(height=lambda x: max(self.ridge(x - 2), self.ridge(x), self.ridge(x + 2)))
        field, tips = self.surface()
        text, _was, _left = limits.kept(path, SPEC, box, None, (field, tips))
        self.assertEqual(sum(m.cmd == "G0" and m.xy_moves() for m in moves(text)), 1)
        low = min(m.end[2] for m in moves(text))
        self.assertGreaterEqual(low, -1.0 - 1e-6)

    def test_over_the_ridge_and_not_through_it(self):
        # two pieces on either side of the ridge, 9 mm apart
        path = "G0 Z5\nG0 X0 Y10\nG1 F5 Z-1\nG1 F20 X60 Y10 Z-1"
        gap = limits.Boundary(
            [[(0, 0), (25.5, 0), (25.5, 20), (0, 20)], [(34.5, 0), (60, 0), (60, 20), (34.5, 20)]], 0.0
        )
        field, tips = self.surface()
        text, _was, _left = limits.kept(path, dict(SPEC, hop=20.0), gap, None, (field, tips))
        # (straight across would leave the boundary: up, over and down)
        across = [m for m in moves(text) if m.cmd == "G0" and m.xy_moves()]
        self.assertEqual([(m.start[0], m.end[0], m.end[2]) for m in across], [(25.5, 34.5, 5.0)])
        here, start = (24.0, 10.0, -1.0), (36.0, 10.0, -1.0)
        over = limits._over(here, start, dict(SPEC, hop=20.0), None, (field, tips), 20.0)
        self.assertEqual((over[0].start, over[-1].end), (here, start))
        for m in over:
            for k in range(5):
                x, _y, z = m.point_at(k / 4.0)
                need = max(self.ridge(x + d) for d in (-2.0, 0.0, 2.0)) - 1.0
                if abs(x - 30.0) < 2.0:
                    need = 3.0
                self.assertGreaterEqual(z, need - 0.05, (x, z))


class LeftOver(unittest.TestCase):
    """What a 10 mm tool leaves of a 40 x 30 pocket for a 4 mm one: its four corners, each
    (4 - pi) / 4 x 25 = 5.365 mm2, less what 4 mm leaves itself, (4 - pi) / 4 x 4 = 0.858."""

    def setUp(self):
        self.field = limits.Field.of_floor(FLOOR, -5.0, 0.0, [TEN, FOUR], 6.0)
        self.left = self.field.left_by(TEN)

    def test_the_corners_by_hand(self):
        own = self.field.left_by(FOUR)
        area = ((self.left - own) > 0.05).sum() * self.field.cell**2
        # (a cell counts by its middle: half a cell all round the four pieces is 2 mm2)
        self.assertAlmostEqual(area, 4 * (5.365 - 0.858), delta=2.0)

    def test_only_the_corners_are_cut(self):
        rest = limits.Rest(self.field, self.left, FOUR)
        self.assertTrue(rest.any)
        ring = "G0 Z5\nG0 X2 Y15\nG1 F5 Z-5\nG1 F20 X2 Y2\nG1 X38 Y2\nG1 X38 Y28\nG1 X2 Y28\nG1 X2 Y15\nG0 Z5"
        text, was, left = limits.kept(ring, SPEC, None, rest)
        self.assertAlmostEqual(was, 124.0, places=6)
        self.assertLess(left, 40.0)
        self.assertGreater(left, 4 * 2 * 2.5)
        corners = {
            (round(m.end[0]), round(m.end[1])) for m in moves(text) if m.cmd == "G1" and m.xy_moves()
        }
        self.assertTrue({(2, 2), (38, 2), (38, 28), (2, 28)} <= corners)
        # (down beside the corner, where nothing stands: quickly to half a millimetre over the floor)
        self.assertEqual(sum(m.cmd == "G0" and m.xy_moves() for m in moves(text)), 4)
        for m in moves(text):
            if m.cmd == "G0" and m.end[2] < 0:
                self.assertAlmostEqual(m.end[2], -5.0 + limits.GAP, places=6)

    def test_nothing_left_for_the_same_tool(self):
        self.assertFalse(limits.Rest(self.field, self.left, TEN).any)

    def test_above_what_stands_is_air(self):
        rest = limits.Rest(self.field, self.left, FOUR)
        self.assertEqual(list(rest.keeps([(2, 2, -5), (2, 2, 0.0), (20, 15, -5)])), [True, False, False])


class Slopes(unittest.TestCase):
    def test_the_ramp_is_never_under_the_piece_nor_steeper_than_asked(self):
        path = zigzag(height=lambda x: 0.2 * abs(x - 30.0))
        spec = dict(SPEC, top=8.0, lift=12.0, deep=2.0, ramp=3.0)
        box = limits.Boundary([[(20, 9), (60, 9), (60, 31), (20, 31)]], 0.0)
        text, _was, _left = limits.kept(path, spec, box)
        down = [
            m for m in moves(text) if m.cmd == "G1" and m.xy_moves() and m.feed == SPEC["ramp_feed"]
        ]
        self.assertTrue(down)
        for m in down:
            for p in (m.start, m.end):
                self.assertGreaterEqual(p[2], -1.0 + 0.2 * abs(p[0] - 30.0) - 1e-6)
            steep = (m.start[2] - m.end[2]) / m.length()
            own = 0.2 * abs(abs(m.start[0] - 30.0) - abs(m.end[0] - 30.0)) / m.length()
            self.assertLessEqual(steep, math.tan(math.radians(3.0)) + own + 1e-6)


class TheEnginesWays(unittest.TestCase):
    """What FreeCAD's 3D operations do not do themselves: Top Height, the plunge feed, rows without
    going up, climb milling on either side."""

    def rows(self):
        """Parallel's rows at height -1, each reached from above at the cutting feed (20)."""
        out = ["G0 Z5"]
        for row in range(6):
            a, b = (0, 40) if row % 2 == 0 else (40, 0)
            out += ["G0 X%s Y%s" % (a, 2 * row), "G1 F20 Z-1", "G1 X%s" % b, "G0 Z5"]
        return "\n".join(out)

    def flat(self):
        field = limits.Field((-5, -5, 45, 15), 0.25)
        field.heights[:] = -1.0
        return field, field.tips(FOUR, 1.0)

    def test_down_at_the_plunge_feed(self):
        text, was, left = limits.kept(self.rows(), SPEC)
        self.assertAlmostEqual(was, left, 3)
        downs = [m for m in moves(text) if m.cmd == "G1" and not m.xy_moves()]
        self.assertEqual([m.feed for m in downs], [5.0] * 6)
        self.assertEqual({m.feed for m in moves(text) if m.cmd == "G1" and m.xy_moves()}, {20.0})

    def test_from_row_to_row_without_going_up(self):
        text, _was, _left = limits.kept(
            self.rows(), dict(SPEC, link=True), surface=self.flat()
        )
        self.assertEqual(sum(1 for m in moves(text) if m.end[2] > m.start[2] + 1e-6), 1)
        plain, _was, _left = limits.kept(self.rows(), SPEC, surface=self.flat())
        self.assertEqual(sum(1 for m in moves(plain) if m.end[2] > m.start[2] + 1e-6), 6)

    def test_nothing_over_the_top_height(self):
        hill = zigzag(z=0.0, height=lambda x: max(0.0, 5.0 - abs(x - 30) / 2.0) - 6.0)
        spec = dict(SPEC, lift=5.0)
        text, was, left = limits.kept(hill, spec, limits.Boundary(None, 0.0, under=-3.0))
        cuts = [m for m in moves(text) if m.cmd == "G1" and m.xy_moves()]
        self.assertLess(left, 0.95 * was)
        self.assertLessEqual(max(p[2] for m in cuts for p in (m.start, m.end)), -3.0 + 0.01)
        self.assertAlmostEqual(max(p[2] for m in cuts for p in (m.start, m.end)), -3.0, 1)

    def round_(self, x, y, r, back=False):
        points = [
            (x + r * math.cos(a * math.pi / 18), y + r * math.sin(a * math.pi / 18))
            for a in range(37)
        ]
        points = points[::-1] if back else points
        out = ["G0 Z5", "G0 X%.4f Y%.4f" % points[0], "G1 F5 Z-2"]
        return "\n".join(out + ["G1 F20 X%.4f Y%.4f" % p for p in points[1:]] + ["G0 Z5"])

    def turns(self, text):
        """The area each round goes about: more than 0 is anticlockwise."""
        out, now = [], 0.0
        for m in moves(text) + [None]:
            if m is not None and m.cmd == "G1" and m.xy_moves():
                now += 0.5 * (m.start[0] * m.end[1] - m.end[0] * m.start[1])
            elif now:
                out.append(round(now))
                now = 0.0
        return out

    def test_climb_keeps_the_material_on_the_right(self):
        # a boss 20 across at (20, 20), a pocket 20 across at (60, 20) in the plate beside it
        field = limits.Field((0, 0, 80, 40), 0.25)
        x, y = np.meshgrid(*field.middles())
        boss = np.hypot(x - 20, y - 20) < 10
        plate = (x > 40) & (np.hypot(x - 60, y - 20) > 10)
        field.heights = np.where(boss | plate, 0.0, -5.0)
        for back in (False, True):  # whichever way the engine's rounds go
            text = self.round_(20, 20, 12, back) + "\n" + self.round_(60, 20, 8, back)
            boss_, pocket = self.turns(limits.sided(text, field, FOUR, True))
            self.assertLess(boss_, -440)  # clockwise round the boss
            self.assertGreater(pocket, 195)  # anticlockwise in the pocket
            boss_, pocket = self.turns(limits.sided(text, field, FOUR, False))
            self.assertGreater(boss_, 440)
            self.assertLess(pocket, -195)
            self.assertAlmostEqual(
                sum(m.length() for m in moves(text)),
                sum(m.length() for m in moves(limits.sided(text, field, FOUR, True))),
                3,
            )


if __name__ == "__main__":
    unittest.main()
