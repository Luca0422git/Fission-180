# SPDX-License-Identifier: LGPL-2.1-or-later
"""manufacture_pocket: the ways down and between a 2D Pocket's rounds, on G-code alone."""

import math
import re
import unittest

from fission180 import manufacture_leads as leads
from fission180 import manufacture_pocket as pocket

SQUARE = [[(0.0, 0.0), (40.0, 0.0), (40.0, 40.0), (0.0, 40.0), (0.0, 0.0)]]


def rounds(depths, insets=(12.0, 8.0, 4.0), top=5.0):
    """FreeCAD's way: up, over and straight down for every round of every depth."""
    out = ["G0 Z%.3f" % top]
    for z in depths:
        for d in insets:
            a, b = d, 40.0 - d
            out += ["G0 Z%.3f" % top, "G0 X%.3f Y%.3f" % (a, a), "G1 Z%.3f F5" % z]
            for x, y in ((b, a), (b, b), (a, b), (a, a)):
                out.append("G1 X%.3f Y%.3f F20" % (x, y))
    return "\n".join(out + ["G0 Z%.3f" % top]) + "\n"


def walk(gcode):
    """(command, start, end) of every move."""
    at = [0.0, 0.0, 5.0]
    out = []
    for line in gcode.splitlines():
        words = dict((w[0], float(w[1:])) for w in re.findall(r"[XYZ]-?[\d.]+", line))
        end = [words.get(k, v) for k, v in zip("XYZ", at)]
        if line[:2] in ("G0", "G1", "G2", "G3") and words:
            out.append((line.split()[0], tuple(at), tuple(end)))
            at = end
    return out


def spec(**more):
    out = {
        "floors": [SQUARE],
        "off": 3.0,
        "step": 4.0,
        "keep": True,
        "lift": 1.0,
        "top": 0.0,
        "turn": "G3",
        "diameter": 6.0,
        "ramp": {"kind": "helix", "angle": 3.0, "feed": 4.0, "diameter": 5.0},
    }
    out.update(more)
    return out


class Links(unittest.TestCase):
    def test_down_once_a_depth_and_sideways_while_down(self):
        moves = walk(pocket.link(rounds([-2.0, -4.0]), spec()))
        # no way straight down in material, and none steeper than 3 degrees (an arc is longer
        # than its two ends show: only the straight moves can be told from them)
        for cmd, a, b in moves:
            if cmd == "G1" and b[2] < a[2] - 1e-6 and a[2] <= 1e-6:
                run = math.hypot(b[0] - a[0], b[1] - a[1])
                self.assertLess((a[2] - b[2]) / max(run, 1e-9), math.tan(math.radians(3.1)))
        rapids = [m for m in moves if m[0] in ("G0", "G00")]
        before = [m for m in walk(rounds([-2.0, -4.0])) if m[0] == "G0"]
        self.assertLess(len(rapids), len(before))
        # every round is still cut, at both depths
        for z in (-2.0, -4.0):
            for d in (12.0, 8.0, 4.0):
                cut = sum(
                    math.dist(a, b)
                    for cmd, a, b in moves
                    if cmd == "G1" and a[2] == b[2] == z and max(a[0], b[0]) == 40.0 - d
                )
                self.assertGreaterEqual(cut, 40.0 - 2 * d - 1e-6, (z, d))

    def test_a_rapid_never_goes_sideways_below_the_top(self):
        for keep in (True, False):
            for cmd, a, b in walk(pocket.link(rounds([-2.0, -4.0]), spec(keep=keep))):
                if cmd in ("G0", "G00") and math.hypot(b[0] - a[0], b[1] - a[1]) > 1e-6:
                    self.assertGreater(min(a[2], b[2]), 0.0, (keep, a, b))

    def test_nothing_known_about_the_floor_leaves_the_rounds_as_they_are_cut(self):
        text = pocket.link(rounds([-2.0]), spec(floors=[]))
        cut = [m for m in walk(text) if m[0] == "G1" and m[1][2] == m[2][2] == -2.0]
        self.assertGreaterEqual(len(cut), 12)


class RampsOfPockets(unittest.TestCase):
    """The ramp of a pocket's rings and of a slot (manufacture_pocket.ramped). A square ring of 20 (80 mm
    round), 2 mm steps, 3 degrees from the horizontal: tan 3 = 0.05241."""

    RING = [(20, 0), (20, 20), (0, 20), (0, 0)]

    def _path(self, levels, rings=1):
        lines = ["G0 Z5"]
        for z in levels:
            for k in range(rings):
                at = [
                    (x + (1.6 if x else -1.6) * k, y + (1.6 if y else -1.6) * k)
                    for x, y in self.RING
                ]
                lines += ["G0 X%s Y%s" % at[-1], "G1 F5 X%s Y%s Z%s" % (at[-1] + (z,))]
                lines += ["G1 F17 X%s Y%s Z%s" % (p + (z,)) for p in at]
                lines += ["G0 Z5"]
        return "\n".join(lines)

    def _ramped(self, text, kind="profile", angle=3.0):
        spec = {
            "kind": kind,
            "angle": angle,
            "feed": 8.0,
            "top": 0.0,
            "diameter": 3.0,
            "near": 2.56,
        }
        return [m for m in leads.read(pocket.ramped(text, spec)) if isinstance(m, leads.Move)]

    def _slopes(self, moves):
        return [
            math.degrees(math.atan2(m.start[2] - m.end[2], m.length()))
            for m in moves
            if m.cmd != "G0" and m.xy_moves() and m.end[2] < m.start[2] - 1e-9
        ]

    def test_never_steeper_than_the_angle_and_a_flat_lap_at_every_level(self):
        for kind in ("profile", "helix", "zigzag"):
            moves = self._ramped(self._path([-2, -4]), kind)
            self.assertLessEqual(max(self._slopes(moves)), 3.0 + 1e-4, kind)
            for z in (-2.0, -4.0):
                flat = sum(
                    m.length() for m in moves if m.cmd != "G0" and m.start[2] == m.end[2] == z
                )
                self.assertGreaterEqual(flat, 80.0 - 1e-6, kind)

    def test_straight_down_only_through_air(self):
        """To half a millimetre over the material: Z 0.5 first, then Z -1.5 (the level before)."""
        moves = self._ramped(self._path([-2, -4]))
        downs = [m.end[2] for m in moves if not m.xy_moves() and m.end[2] < m.start[2]]
        self.assertEqual(downs, [0.5, -1.5])

    def test_the_way_down_is_as_long_as_the_angle_asks(self):
        moves = self._ramped(self._path([-2]))
        down = sum(m.length() for m in moves if m.end[2] < m.start[2] and m.xy_moves())
        self.assertAlmostEqual(down, 2.5 / math.tan(math.radians(3.0)), places=3)  # 47.70 mm

    def test_the_next_ring_comes_in_from_the_one_cut_before(self):
        moves = self._ramped(self._path([-2], rings=2))
        self.assertAlmostEqual(
            sum(m.start[2] - m.end[2] for m in moves if m.xy_moves() and m.end[2] < m.start[2]),
            2.5,
            places=6,
        )  # (one ramp for the level, not one for each ring)
        last_down = [i for i, m in enumerate(moves) if leads._is_plunge(m)][-1]
        self.assertEqual(moves[last_down].end[2], -2.0)
        x, y = moves[last_down].end[:2]
        self.assertAlmostEqual(min(abs(x), abs(y)), 0.0, places=6)  # (on the first ring)
        self.assertEqual(moves[last_down + 1].end, (-1.6, -1.6, -2.0))

    def test_an_open_path_goes_back_and_forth(self):
        text = "G0 Z5\nG0 X0 Y0\nG1 F5 X0 Y0 Z-2\nG1 F17 X30 Y0 Z-2\nG0 Z5"
        moves = self._ramped(text)
        self.assertLessEqual(max(self._slopes(moves)), 3.0 + 1e-4)
        self.assertEqual(moves[-2].end, (30.0, 0.0, -2.0))
        self.assertEqual(max(m.end[0] for m in moves), 30.0)

    def test_an_arc_ring(self):
        text = (
            "G0 Z5\nG0 X10 Y0\nG1 F5 X10 Y0 Z-2\nG3 F17 I-10 J0 X-10 Y0 Z-2\n"
            "G3 F17 I10 J0 X10 Y0 Z-2\nG0 Z5"
        )
        moves = self._ramped(text)
        self.assertLessEqual(max(self._slopes(moves)), 3.0 + 1e-4)
        for m in moves:
            if m.is_arc():
                self.assertAlmostEqual(math.hypot(*m.end[:2]), 10.0, places=6)


class Ramped(unittest.TestCase):
    def test_a_line_there_and_back(self):
        text = "G0 Z5\nG0 X0 Y0\nG1 Z-2 F5\nG1 X60 Y0 F20\nG0 Z5\n"
        how = {"kind": "zigzag", "angle": 3.0, "feed": 4.0, "diameter": 3.0, "top": 0.0}
        moves = walk(pocket.ramped(text, how))
        down = [(a, b) for cmd, a, b in moves if cmd == "G1" and b[2] < a[2] - 1e-9 and a[2] <= 0]
        self.assertTrue(down)
        for a, b in down:
            self.assertLess((a[2] - b[2]) / math.dist(a[:2], b[:2]), math.tan(math.radians(3.1)))
            self.assertLessEqual(max(a[0], b[0]), 6.0 + 1e-6)  # (its first two diameters)
        # the whole line is cut at the depth, its beginning too
        level = [(a, b) for cmd, a, b in moves if cmd == "G1" and a[2] == b[2] == -2.0]
        self.assertEqual(min(min(a[0], b[0]) for a, b in level), 0.0)
        self.assertEqual(max(max(a[0], b[0]) for a, b in level), 60.0)

    def test_a_drill_like_stab_is_left_alone(self):
        text = "G0 Z5\nG0 X0 Y0\nG1 Z-2 F5\nG0 Z5\n"
        how = {"kind": "profile", "angle": 3.0, "feed": 4.0, "diameter": 3.0, "top": 0.0}
        moves = walk(pocket.ramped(text, how))
        self.assertIn(("G1", (0.0, 0.0, 5.0), (0.0, 0.0, -2.0)), moves)


if __name__ == "__main__":
    unittest.main()
