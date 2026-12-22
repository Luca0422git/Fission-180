# SPDX-License-Identifier: LGPL-2.1-or-later
"""manufacture_post: what is put right in the programs FreeCAD's posts write."""

import unittest

from fission180 import manufacture_core as core
from fission180 import manufacture_post as post


class OneOperation(unittest.TestCase):
    def test_sideways_at_the_clearance_height(self):
        path = "(Op)\nG0 Z15\nG0 Z5\nG0\nG0 X10 Y20\nG1 Z-2 F5\nG0 Z15"
        self.assertEqual(
            [ln for ln in post.start_high(path).splitlines() if ln != "G0"],
            [
                "(Op)",
                "G0 Z15",
                "G0 X10.000000 Y20.000000",
                "G0 Z5.000000",
                "G1 Z-2 F5",
                "G0 Z15",
            ],
        )
        self.assertEqual(post.start_high(post.start_high(path)), post.start_high(path))

    def test_a_drill_keeps_its_cycle_words(self):
        path = "G0 Z15\nG90\nG0 Z5\nG98\nG0 X1 Y2\nG0 Z4\nG83 X1 Y2 Z-9 R4 Q2 F5\nG80"
        lines = post.start_high(path).splitlines()
        self.assertLess(lines.index("G98"), lines.index("G0 X1.000000 Y2.000000"))
        self.assertEqual(lines[-4:], ["G0 Z5.000000", "G0 Z4", "G83 X1 Y2 Z-9 R4 Q2 F5", "G80"])

    def test_no_dive_before_it_is_over_its_beginning(self):
        # FreeCAD's 3D Contour: down to the Feed Height (in the stock here) and up again first
        path = "(Op)\nG0 Z5\nG0 Z-4\nG0 Z5\nG0 X10 Y20\nG1 Z-9 F5"
        self.assertEqual(
            post.start_high(path).splitlines(),
            ["(Op)", "G0 Z5", "G0 X10 Y20", "G1 Z-9 F5"],
        )
        path = "G0 Z-4\nG0 Z5\nG0 X10 Y20 Z5\nG1 Z-9 F5"
        self.assertEqual(post.start_high(path).splitlines()[0], "G0 Z5")

    def test_a_path_that_begins_with_a_cut_is_left_alone(self):
        for path in ("G1 X1 Y1 Z-1 F5\nG0 Z5", "G0 Z5\nG0 X1 Y1", ""):
            self.assertEqual(post.start_high(path), path)

    def test_a_tiny_arc_is_no_whole_circle(self):
        path = "G0 X0 Y0 Z0\nG2 X0.0004 Y0 I1 J0 F5\nG2 X0.0004 Y0 I1 J0 F5\nG3 X1 Y1 I0 J1 F5"
        lines = post.short_arcs(path).splitlines()
        self.assertTrue(lines[1].startswith("G1 X0.000400"))
        self.assertEqual(lines[2:], path.splitlines()[2:])  # (a whole circle and an arc: kept)

    def test_coolant_on_once_and_off(self):
        steps = [
            ("flood", 1, False),
            ("flood", 1, False),
            ("mist", 2, False),
            ("disabled", 2, False),
        ]
        self.assertEqual(
            post.coolant(steps), [(["M8"], []), ([], ["M9"]), (["M7"], ["M9"]), ([], [])]
        )
        # (off while the part is turned)
        self.assertEqual(
            post.coolant([("flood", 1, False), ("flood", 1, True)]), [(["M8"], ["M9"])] * 2
        )


class Program(unittest.TestCase):
    GRBL = "\n".join(
        [
            "(Exported by FreeCAD)",
            "(Begin preamble)",
            "G17 G90",
            "G21",
            "G54",
            "( M6 T1 )",
            "M3 S9000",
            "(Finish operation: T1)",
            "(Pocket)",
            "(Begin Custom)",
            "G0 Z15.000",
            "G0",
            "G0 X1.000 Y1.000",
            "G1 Z-1.000 F200",
            "G0 Z15.000",
            "( M6 T2 )",
            "M3 S5000",
            "G0 Z15.000",
            "G0 X2.000 Y2.000",
            "G1 Z-1.000 F200",
            "G0 Z15.000",
            "M5",
            "M2",
        ]
    )

    def dressed(self, name="grbl", **more):
        names = {1: "6 mm (end) mill", 2: "drill"}
        text = core.tool_change_stops(self.GRBL, names)
        return post.dress(text, name, names=names, **more).splitlines()

    def test_the_state_at_the_start(self):
        lines = self.dressed()
        self.assertEqual(lines[:4], ["G17 G90", "G21", "G94 G91.1", "G54"])
        self.assertIn("G64 P0.025", self.dressed("linuxcnc"))
        self.assertIn("G64 P0.001", self.dressed("linuxcnc", units="in"))

    def test_up_before_the_spindle_turns(self):
        lines = self.dressed()
        for i, line in enumerate(lines):
            if line.startswith("M3"):
                self.assertEqual(lines[i - 1], "G0 Z15.000")

    def test_the_first_tool_is_named_and_the_noise_is_gone(self):
        lines = self.dressed()
        self.assertIn("(Put in T1 6 mm end mill before you start)", lines)
        self.assertIn("(Pocket)", lines)
        self.assertFalse([ln for ln in lines if "Begin" in ln or "Exported" in ln or ln == "G0"])

    def test_safe_retracts(self):
        lines = self.dressed(retract="G53")
        self.assertEqual(lines.count("G53 G0 Z0"), 3)
        self.assertEqual(lines[lines.index("M0") - 3 : lines.index("M0")][0], "G53 G0 Z0")
        self.assertEqual(lines[-3:], ["G53 G0 Z0", "M5", "M2"])
        self.assertIsNone(post.retract_refusal("grbl", "G28"))
        self.assertIn("homes", post.retract_refusal("marlin", "G28"))

    def test_marlin(self):
        lines = self.dressed("marlin", rapid=2000)
        self.assertFalse([ln for ln in lines if "(" in ln])
        self.assertIn("M117 put in T2 drill", lines)
        feeds = [ln for ln in lines if ln.startswith("G0")]
        self.assertTrue(feeds[0].endswith(" F2000"))
        after = lines[lines.index("G1 Z-1.000 F200") + 1]
        self.assertEqual(after, "G0 Z15.000 F2000")

    def test_another_post_is_left_alone(self):
        self.assertEqual(post.dress(self.GRBL, "fanuc"), self.GRBL)

    def test_the_settings_are_kept_and_checked(self):
        self.assertEqual(core.nc_options({})["split"], "none")
        self.assertEqual(core.nc_options({"split": "tool", "retract": "G53"})["retract"], "G53")
        for wrong in ({"split": "x"}, {"retract": "up"}, {"post": "marlin", "retract": "G28"}):
            with self.assertRaises(core.CamError):
                core.nc_options(wrong)


if __name__ == "__main__":
    unittest.main()
