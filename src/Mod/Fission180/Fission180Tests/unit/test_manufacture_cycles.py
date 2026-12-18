# SPDX-License-Identifier: LGPL-2.1-or-later
"""Drill's Reaming cycle (G85, fed back out) and the cycles written as plain moves for
controllers without them (manufacture_core.expand_cycles: Grbl, Marlin, Smoothieware,
RepRapFirmware get G73 and G85 as G0 / G1). Before, Reaming was greyed, and a chip-breaking
G73 reached a Grbl controller as a cycle it does not know."""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))

from fission180 import manufacture_core as core  # noqa: E402

# a reaming toolpath as FreeCAD 1.1.4 writes it (mm, mm/s)
REAM = """G0 Z15.000000
G90
G0 F0.000000 Z5.000000
G98
G0 F0.000000 X28.000000 Y28.000000
G0 F0.000000 Z4.000000
G85 F6.333333 R4.000000 X28.000000 Y28.000000 Z-11.000000
G85 R4.000000 X48.000000 Y28.000000 Z-11.000000
G80
G0 Z5.000000
G0 Z15.000000"""
PECK = REAM.replace("G85 F6.333333 R4.000000", "G73 F6.333333 Q4.000000 R4.000000").replace(
    "G85 R4.000000", "G73 Q4.000000 R4.000000"
)


def segs(text):
    return core.moves(core.iter_gcode(text), feed_scale=60.0)


class Reaming(unittest.TestCase):
    def test_offered_and_planned(self):
        built = {k: b for k, _t, b in core.DRILL_CYCLES}
        self.assertTrue(built["reaming"])
        self.assertFalse(built["tapping"])
        self.assertFalse(built["boring"])
        options = core.op_options(
            "drill",
            {"tool": core.tool({"type": "drill", "diameter": 6.0}), "passes": {"cycle": "reaming"}},
        )
        self.assertEqual(core.op_problems("drill", options, {"holes": 1}), [])
        heights = {"clearance": 15.0, "retract": 5.0, "feed": 4.0, "top": 0.0, "bottom": -11.0}
        plan = core.engine_plan(
            "drill", options, {"heights": heights, "parts": [{"base": [], "locations": [[1, 1]]}]}
        )
        self.assertTrue(plan[0]["props"]["feedRetractEnabled"])
        tapping = core.op_options(
            "drill",
            {"tool": core.tool({"type": "drill", "diameter": 6.0}), "passes": {"cycle": "tapping"}},
        )
        said = " ".join(core.op_problems("drill", tapping, {"holes": 1}))
        self.assertIn("tap", said)

    def test_the_reader_feeds_back_out(self):
        moves = segs(REAM)
        ups = [s for s in moves if s["kind"] == "lead"]  # (fed upwards)
        self.assertEqual(len(ups), 2)
        for s in ups:
            self.assertEqual((s["points"][0][2], s["points"][-1][2]), (-11.0, 4.0))
            self.assertAlmostEqual(s["feed"], 380.0, places=3)
        self.assertEqual(core.check_gcode("G21\nM3 S1000\n" + REAM + "\nM5\n", {})["problems"], [])


class Expanded(unittest.TestCase):
    def test_reaming_as_moves(self):
        text = core.expand_cycles(REAM)
        self.assertNotIn("G85", text)
        self.assertNotIn("G80", text)
        a, b = segs(REAM), segs(text)
        for got, want in ((b, a),):
            self.assertEqual(
                sorted(
                    (
                        round(s["points"][-1][0], 3),
                        round(s["points"][-1][1], 3),
                        round(s["points"][-1][2], 3),
                    )
                    for s in got
                    if s["kind"] != "rapid"
                ),
                sorted(
                    (
                        round(s["points"][-1][0], 3),
                        round(s["points"][-1][1], 3),
                        round(s["points"][-1][2], 3),
                    )
                    for s in want
                    if s["kind"] != "rapid"
                ),
            )
        self.assertAlmostEqual(core.path_stats(b)["cut_length"], core.path_stats(a)["cut_length"])
        # no sideways rapid below the R plane
        for s in b:
            p, q = s["points"][0], s["points"][-1]
            if s["kind"] == "rapid" and (abs(p[0] - q[0]) > 1e-9 or abs(p[1] - q[1]) > 1e-9):
                self.assertGreaterEqual(min(p[2], q[2]), 4.0 - 1e-9, s)

    def test_chip_breaking_as_moves(self):
        text = core.expand_cycles(PECK)
        self.assertNotIn("G73", text)
        b = segs(text)
        bottoms = [s for s in b if s["kind"] != "rapid" and abs(s["points"][-1][2] + 11.0) < 1e-9]
        self.assertEqual(len(bottoms), 2)  # (each hole reaches the bottom)
        pecks = [s for s in b if s["kind"] == "plunge"]
        # 15 mm from R 4 to -11 in 4 mm pecks: 4 feeds a hole
        self.assertEqual(len(pecks), 8)
        self.assertTrue(all(s["points"][0][2] - s["points"][-1][2] <= 4.5 + 1e-9 for s in pecks))
        self.assertEqual(core.check_gcode("G21\nM3 S1000\n" + text + "\nM5\n", {})["problems"], [])

    def test_others_untouched(self):
        drill = REAM.replace("G85", "G81")
        self.assertEqual(core.expand_cycles(drill), drill)
        self.assertEqual(core.EXPAND_CYCLES_POSTS, ("grbl", "marlin", "smoothie", "rrf"))


if __name__ == "__main__":
    unittest.main()
