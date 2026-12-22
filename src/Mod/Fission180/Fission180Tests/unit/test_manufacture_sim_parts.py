# SPDX-License-Identifier: LGPL-2.1-or-later
"""Simulate checks the parts of the tool that do not cut: the shoulder above the flutes, the
shaft and the holder (manufacture_sim.tool_parts, Stock.touches, Playback.hits). Before,
Simulate checked the cutter's rapid moves only: a tool plunged deeper than its flutes, or a
holder brought down into the stock, went through without a word."""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))

try:
    import numpy  # noqa: F401

    from fission180 import manufacture_sim as sim
except Exception:  # pragma: no cover
    sim = None

BOX = [0.0, 0.0, -20.0, 40.0, 40.0, 0.0]
TOOL = {
    "type": "flat",
    "diameter": 6.0,
    "flute_length": 5.0,
    "shoulder_length": 6.0,
    "shaft_diameter": 6.0,
    "body_length": 20.0,
    "holder": {"name": "ER16", "diameter": 30.0, "length": 40.0},
}


def play(segments, tool=TOOL):
    p = sim.Playback(BOX, [{"label": "Op", "tool": tool, "segments": segments}], cell=0.5)
    p.finish()
    return p


def plunge(depth, x=20.0, y=20.0, line=3):
    return {"kind": "plunge", "points": [(x, y, 1.0), (x, y, -depth)], "feed": 100.0, "line": line}


@unittest.skipIf(sim is None, "numpy is not here")
class ToolParts(unittest.TestCase):
    def test_the_parts_from_the_tool_sizes(self):
        self.assertEqual(
            sim.tool_parts(TOOL),
            [("shoulder", 5.0, 3.0), ("shaft", 6.0, 3.0), ("holder", 20.0, 15.0)],
        )
        plain = dict(TOOL, shoulder_length=5.0, holder={"diameter": 0.0})
        self.assertEqual(sim.tool_parts(plain), [("shaft", 5.0, 3.0)])  # (no holder size)

    def test_a_plunge_deeper_than_the_flutes(self):
        found = play([plunge(10.0)])
        self.assertEqual({h["part"] for h in found.hits}, {"shoulder", "shaft"})
        self.assertEqual(found.statistics()["holder_collisions"], len(found.hits))
        self.assertEqual(found.collisions, [])  # (it was a cutting move, not a rapid)

    def test_out_of_a_hole_drilled_through_is_no_crash(self):
        # the tip 3.5 mm below the stock (Drill Tip Through Bottom), out at rapid speed: before,
        # "a rapid move into the stock, 3.5 mm deep" for every hole drilled through
        drill = {"type": "drill", "diameter": 8.0, "tip_angle": 118.0, "flute_length": 40.0}
        out = {"kind": "rapid", "points": [(20.0, 20.0, -23.5), (20.0, 20.0, 1.0)], "line": 4}
        self.assertEqual(play([plunge(23.5), out], drill).statistics()["collisions"], 0)
        # beside the hole it still is one: 5 mm into the material left there
        side = {"kind": "rapid", "points": [(20.0, 20.0, -5.0), (30.0, 20.0, -5.0)], "line": 5}
        self.assertEqual(play([plunge(23.5), out, side], drill).statistics()["collisions"], 1)

    def test_within_the_flutes_nothing(self):
        self.assertEqual(play([plunge(4.5)]).hits, [])

    def test_step_by_step_nothing(self):
        steps = [plunge(4.0), plunge(8.0), plunge(12.0)]
        self.assertEqual(play(steps).hits, [])

    def test_the_holder_into_the_stock(self):
        # 20 mm below the holder, 21 mm down: the holder's face is 1 mm into the stock
        steps = [plunge(4.0 * k) for k in range(1, 6)] + [plunge(21.0)]
        found = play(steps)
        self.assertEqual({h["part"] for h in found.hits}, {"holder"})
        self.assertAlmostEqual(max(h["depth"] for h in found.hits), 1.0, places=6)

    def test_a_wall_beside_the_tool_is_not_a_crash(self):
        # a slot 10 deep along a wall: cut in steps, then the tool runs beside the wall it
        # cut (its shoulder touches the wall, as a contour's does the part)
        segs = []
        for k in range(1, 4):
            z = -3.0 * k
            segs.append(
                {"kind": "plunge", "points": [(5, 20, z + 3), (5, 20, z)], "feed": 100, "line": k}
            )
            segs.append(
                {"kind": "cut", "points": [(5, 20, z), (35, 20, z)], "feed": 600, "line": k}
            )
            segs.append(
                {"kind": "rapid", "points": [(35, 20, z), (35, 20, 1.0)], "feed": None, "line": k}
            )
            segs.append(
                {"kind": "rapid", "points": [(35, 20, 1.0), (5, 20, 1.0)], "feed": None, "line": k}
            )
        segs.append(
            {"kind": "cut", "points": [(5, 20, -9.0), (35, 20, -9.0)], "feed": 600, "line": 9}
        )
        found = play(segs)
        self.assertEqual(found.hits, [], found.hits[:3])
        self.assertEqual(found.collisions, [])


if __name__ == "__main__":
    unittest.main()
