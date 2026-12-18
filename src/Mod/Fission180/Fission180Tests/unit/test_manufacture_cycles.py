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
        self.assertTrue(built["tapping"])  # (built since: Tapping with a tap)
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
        self.assertIn("Tapping needs a tap", said)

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


TAP = """G0 Z15.000000
G90
G98
G0 F0.000000 X28.000000 Y28.000000 Z2.000000
G84 R4.000000 S640.000000 X28.000000 Y28.000000 Z-11.000000 F10.666667
G84 R4.000000 S640.000000 X48.000000 Y28.000000 Z-11.000000 F10.666667
G80
G0 Z15.000000"""


class Tapping(unittest.TestCase):
    """Before: Drill > Tapping was greyed and the Tool Library had no taps."""

    def m6(self):
        return [t for t in core.sample_library("mm") if t["type"] == "tap" and t["thread"] == "M6"][
            0
        ]

    def test_sample_taps(self):
        metric = {t["thread"]: t["pitch"] for t in core.sample_library("mm") if t["type"] == "tap"}
        self.assertEqual(metric["M6"], 1.0)
        self.assertEqual(metric["M8"], 1.25)
        self.assertEqual(len(metric), 7)
        inch = {t["thread"]: t["pitch"] for t in core.sample_library("in") if t["type"] == "tap"}
        self.assertAlmostEqual(inch["1/4-20 UNC"], 25.4 / 20.0)
        m6 = self.m6()
        self.assertEqual(core.tool_problems(m6), [])
        self.assertAlmostEqual(m6["cutting"]["cutting_feed"], m6["cutting"]["spindle_speed"] * 1.0)
        self.assertIn("pitch", " ".join(core.tool_problems(core.tool(dict(m6, pitch=0.0)))))
        fctb = core.to_fctb(m6)
        self.assertEqual((fctb["shape"], fctb["parameter"]["Pitch"]), ("tap.fcstd", "1.0000 mm"))

    def test_plan_and_refusals(self):
        m6 = self.m6()
        options = core.op_options("drill", {"tool": m6, "passes": {"cycle": "tapping"}})
        self.assertEqual(core.op_problems("drill", options, {"holes": 1}), [])
        heights = {"clearance": 15.0, "retract": 5.0, "feed": 4.0, "top": 0.0, "bottom": -11.0}
        plan = core.engine_plan(
            "drill", options, {"heights": heights, "parts": [{"base": [], "locations": [[1, 1]]}]}
        )
        self.assertEqual(plan[0]["module"], "Tapping")
        self.assertAlmostEqual(plan[0]["tap"]["feed"], m6["cutting"]["spindle_speed"] * 1.0)
        drilling = core.op_options("drill", {"tool": m6, "passes": {"cycle": "drilling"}})
        self.assertIn("only taps", " ".join(core.op_problems("drill", drilling, {"holes": 1})))
        for post in ("grbl", "marlin", "smoothie", "rrf", "mach3_mach4", "refactored_masso_g3"):
            self.assertTrue(core.tap_refusal(post), post)
        for post in ("fanuc", "centroid", "linuxcnc"):
            self.assertIsNone(core.tap_refusal(post))

    def test_feeds_and_reading(self):
        text = core.tap_feeds(TAP.replace("F10.666667", "F3.333333"), 640.0 / 60.0)
        self.assertEqual(text.count("F10.666667"), 2)
        moves = segs(text)
        self.assertEqual(len([s for s in moves if s["kind"] == "lead"]), 2)  # (fed back out)
        # (as posted: mm/min, one pitch of 1 mm a turn at 640 rpm)
        body = "G21\nM3 S640\n" + text.replace("F10.666667", "F640") + "\nM5\n"
        self.assertEqual(core.check_gcode(body, {})["problems"], [])
        # the feed is not one pitch a turn: the checker says so
        wrong = body.replace("F640", "F10.666667")
        self.assertIn("no tap's pitch", " ".join(core.check_gcode(wrong, {})["problems"]))
        # Fanuc's rigid tapping (M29 S) counts as the spindle turning
        fanuc = "G21\nM29 S640\nG98\nG0 X0 Y0 Z2\nG84 X0 Y0 Z-10 R2 F640\nG80\nM5\n"
        self.assertEqual(core.check_gcode(fanuc, {})["problems"], [])

    def test_linuxcnc_rigid_tapping(self):
        text = core.tap_to_g331(TAP, 1.0)
        self.assertNotIn("G84", text)
        self.assertEqual(text.count("G33.1 Z-11.000000 K1.000000"), 2)
        body = "G21\nM3 S640\n" + text + "\nM5\n"
        self.assertEqual(core.check_gcode(body, {})["problems"], [])
        no_k = body.replace(" K1.000000", "")
        self.assertIn("pitch (K)", " ".join(core.check_gcode(no_k, {})["problems"]))
        self.assertEqual(
            core.fix_g331("G33.1 Z-11.000\nG33.1 Z-11.000\n", [1.0, 1.25]),
            "G33.1 Z-11.000 K1.0000\nG33.1 Z-11.000 K1.2500\n",
        )


class SampleHolders(unittest.TestCase):
    """Before: the sample tools had no holder, so Simulate never checked one."""

    def test_every_sample_but_face_mills_has_an_er_holder(self):
        for unit in ("mm", "in"):
            for t in core.sample_library(unit):
                if t["type"] == "face":
                    self.assertEqual(float(t["holder"]["diameter"]), 0.0)
                    continue
                self.assertGreater(t["holder"]["diameter"], t["shaft_diameter"], t["name"])
                self.assertTrue(t["holder"]["name"].startswith("ER"), t["name"])
                self.assertGreaterEqual(t["body_length"], t["shoulder_length"] + 2.0 - 1e-9)
                self.assertLessEqual(t["body_length"], t["overall_length"] + 1e-9)


class LeftHandTaps(unittest.TestCase):
    """Before: taps were right hand only, and the tool editor's Suggest gave a tap the
    cutting data of a drill-sized end mill."""

    def test_the_tap_turns_the_way_its_hand_says(self):
        m6 = [t for t in core.sample_library("mm") if t["type"] == "tap" and t["thread"] == "M6"][0]
        left = core.tool(dict(m6, hand="left"))
        self.assertEqual(core.tool_problems(left), [])
        self.assertEqual(core.to_fctb(left)["parameter"]["SpindleDirection"], "Reverse")
        self.assertEqual(core.to_fctb(m6)["parameter"]["SpindleDirection"], "Forward")
        self.assertIn("right hand or left hand", " ".join(core.tool_problems(dict(m6, hand="up"))))

    def test_the_checker_reads_the_spindle_direction(self):
        head = "G21\nG98\nG0 X0 Y0 Z2\n"
        good_r = "M3 S640\n" + head + "G84 X0 Y0 Z-10 R2 F640\nG80\nM5\n"
        good_l = "M4 S640\n" + head + "G74 X0 Y0 Z-10 R2 F640\nG80\nM5\n"
        for text in (good_r, good_l):
            self.assertEqual(core.check_gcode(text, {})["problems"], [], text)
        wrong = good_l.replace("M4 S640", "M3 S640")
        self.assertIn("driven the wrong way", " ".join(core.check_gcode(wrong, {})["problems"]))
        wrong = good_r.replace("M3 S640", "M4 S640")
        self.assertIn("driven the wrong way", " ".join(core.check_gcode(wrong, {})["problems"]))
        # Fanuc's rigid tapping (M29): the cycle says which way
        rigid = "M4 S640\nM29 S640\n" + head + "G74 X0 Y0 Z-10 R2 F640\nG80\nM5\n"
        self.assertEqual(core.check_gcode(rigid, {})["problems"], [])

    def test_suggest_gives_a_tap_its_tapping_data(self):
        data = core.cutting_data("tap", 6.0, 3, "HSS", 1.0)
        self.assertAlmostEqual(data["cutting_feed"], data["spindle_speed"] * 1.0)
        self.assertLessEqual(data["spindle_speed"], 1000.0)
        coarse = core.cutting_data("tap", 8.0, 3, "HSS", 1.25)
        self.assertAlmostEqual(coarse["plunge_feed"], coarse["spindle_speed"] * 1.25)

    def test_mach3_and_masso_stay_refused_with_why(self):
        self.assertIn("no tapping of its own", core.tap_refusal("mach3_mach4"))
        self.assertIn("no tapping of its own", core.tap_refusal("refactored_masso_g3"))


class HelixRapids(unittest.TestCase):
    """Before: Bore and Circular kept FreeCAD's Helix rapid moves down to the hole's top and
    across to the helix's start: with stock above the hole (1 mm by default), a rapid move
    into material."""

    HELIX = """G0 Z15.000000
G0 F0.000000 Z5.000000
G0 F0.000000 X-30.000000 Y-15.000000 Z5.000000
G0 F0.000000 X-30.000000 Y-15.000000 Z-1.000000
G0 F0.000000 X-27.000000 Y-15.000000
G1 F5.666667 Z-1.000000
G3 F17.000000 I-3.000000 J0.000000 X-33.000000 Y-15.000000 Z-2.500000
G0 Z15.000000"""

    def test_no_rapid_below_the_feed_height(self):
        text = core.feeds_below(self.HELIX, 4.0, 2.0, 10.0)
        lines = text.splitlines()
        self.assertEqual(lines[3], "G1 F2.000000 X-30.000000 Y-15.000000 Z-1.000000")
        self.assertEqual(lines[4], "G1 F10.000000 X-27.000000 Y-15.000000 Z-1.000000")
        self.assertEqual(lines[-1], "G0 Z15.000000")  # (up and away stays rapid)
        for s in segs(text):  # (a rapid may only end at or above the Feed Height: up is fine)
            if s["kind"] == "rapid":
                self.assertGreaterEqual(s["points"][-1][2], 4.0 - 1e-9, s)

    def test_planned_for_bore_and_circular(self):
        heights = {"clearance": 15.0, "retract": 5.0, "feed": 4.0, "top": -1.0, "bottom": -16.0}
        for kind in ("bore", "circular"):
            options = core.op_options(kind, {"tool": core.tool({"diameter": 6.0})})
            plan = core.engine_plan(
                kind, options, {"heights": heights, "parts": [{"base": [], "diameter": 12.0}]}
            )
            self.assertEqual(plan[0]["feed_below"]["z"], 4.0)


class ParallelWallSteps(unittest.TestCase):
    """Parallel (a drop cutter) cut straight from one sample to the next: across a pocket's
    edge that line went down through the top of the wall."""

    def moves(self, text):
        return [line for line in text.splitlines() if line.startswith("G1")]

    def test_a_drop_over_a_wall_goes_across_then_down(self):
        g = "\n".join(
            [
                "G0 X0 Y0 Z5",
                "G1 F10 X0 Y0 Z-1",
                "G1 F10 X5 Y0 Z-1",
                "G1 F10 X6 Y0 Z-13",  # over the wall's edge
                "G1 F10 X20 Y0 Z-13",
                "G1 F10 X21 Y0 Z-1",  # up the far wall
                "G1 F10 X30 Y0 Z-1",
            ]
        )
        out = self.moves(core.wall_steps(g, 1.0))
        self.assertIn("G1 F10.000000 X6.000000 Y0.000000 Z-1.000000", out)
        self.assertIn("G1 F10.000000 X20.000000 Y0.000000 Z-1.000000", out)
        # never lower than both ends of a cut across x 5..6 or 20..21
        pos = None
        for line in out:
            words = dict((w[0], float(w[1:])) for w in line.split()[1:])
            end = (words["X"], words["Z"])
            if pos is not None and (5 <= pos[0] < 6 or 20 <= pos[0] < 21) and end[0] != pos[0]:
                self.assertEqual(end[1], pos[1], line)
            pos = end

    def test_smooth_and_long_slopes_are_kept(self):
        dome = ["G0 X0 Y0 Z5"] + [
            "G1 F10 X%d Y0 Z%.4f" % (i, -0.05 * i * i) for i in range(0, 10)
        ]
        g = "\n".join(dome + ["G1 F10 X30 Y0 Z-30"])  # (FreeCAD joins a flat slope: 1 cut)
        self.assertEqual(core.wall_steps(g, 1.0), g)

