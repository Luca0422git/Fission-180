# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Manufacture bug hunt of 2026-12-21 (docs/fission180/dev/hunt-reports/manufacture.md):
the parts that need no FreeCAD. The same bugs in real FreeCAD:
Fission180Tests/headless/manufacture_hunt_check.py."""

import unittest

from fission180 import manufacture_core as core


class ChamferMillAngle(unittest.TestCase):
    """Before: a 90 degree chamfer mill (Taper angle 45, one side from the axis) was given to
    FreeCAD as CuttingEdgeAngle 45, which its 2D Chamfer reads as the whole angle: the mill
    went 0.7 mm too deep, 0.3 mm too close to the wall."""

    def test_the_whole_angle_goes_to_freecad(self):
        fctb = core.to_fctb(core.make_tool("chamfer", 6))
        self.assertEqual(fctb["parameter"]["CuttingEdgeAngle"], "90.0000 °")

    def test_own_files_read_back_the_same(self):
        t = core.make_tool("chamfer", 6, taper_angle=30.0)
        self.assertEqual(core.from_fctb(core.to_fctb(t))["taper_angle"], 30.0)


class DrillStart(unittest.TestCase):
    """Before: the drilling cycle started at the Feed Height (hole top + 5) even when that was
    inside the stock (a hole 7 mm under the part's top): a rapid move into material."""

    H = {"clearance": 15.0, "retract": 5.0, "feed": -2.0, "top": -7.0, "bottom": -17.0}

    def test_feed_height_inside_the_stock_starts_over_it(self):
        self.assertEqual(core.drill_start(self.H, [-43, -33, -27, 43, 33, 0.0]), 1.0)

    def test_feed_height_over_the_stock_is_kept(self):
        self.assertEqual(core.drill_start(dict(self.H, feed=4.0), [0, 0, -27, 1, 1, 0.0]), 4.0)

    def test_never_over_the_retract_height(self):
        self.assertEqual(core.drill_start(dict(self.H, retract=0.5), [0, 0, -27, 1, 1, 0.0]), 0.5)

    def test_cycle_and_safe_height_use_it(self):
        options = core.op_options("drill", {"tool": core.make_tool("drill", 5)})
        env = {"heights": self.H, "parts": [{"base": []}], "stock": [-43, -33, -27, 43, 33, 0.0]}
        props = core.engine_plan("drill", options, env)[0]["props"]
        self.assertEqual((props["RetractHeight"], props["SafeHeight"]), (1.0, 1.0))

    def test_tapping_too(self):
        options = core.op_options(
            "drill",
            {"tool": core.make_tool("tap", 6, pitch=1.0), "passes": {"cycle": "tapping"}},
        )
        env = {"heights": self.H, "parts": [{"base": []}], "stock": [-43, -33, -27, 43, 33, 0.0]}
        part = core.engine_plan("drill", options, env)[0]
        self.assertEqual(part["props"]["RetractHeight"], 1.0)
        self.assertEqual(part["rapids_above"], 1.0)


class TappingRapids(unittest.TestCase):
    """FreeCAD's Tapping goes to 3 mm over the hole's top at rapid speed, whatever its heights."""

    def test_rapid_lifted_to_the_cycle_start(self):
        text = "G0 F0.000000 Z5.000000\nG0 F0.000000 X25.000000 Y-15.000000 Z-4.000000\n" + (
            "G84 R1.000000 X25.000000 Y-15.000000 Z-17.000000 F10.666667\nG0 Z5.000000"
        )
        lines = core.lift_rapids(text, 1.0).splitlines()
        self.assertEqual(lines[1], "G0 F0.000000 X25.000000 Y-15.000000 Z1.000000")
        self.assertEqual(lines[0], "G0 F0.000000 Z5.000000")
        self.assertIn("Z-17.000000", lines[2])  # (the cycle's own depth is left)


if __name__ == "__main__":
    unittest.main()


def _problems(kind, tool, **groups):
    given = {"tool": tool}
    given.update(groups)
    try:
        options = core.op_options(kind, given)
    except core.CamError as exc:
        return [str(exc)]
    return core.op_problems(kind, options, {"faces": 1, "edges": 1, "holes": 1})


class ImpossibleValues(unittest.TestCase):
    """Before: these were taken without a word (a ramp angle of 0 became 2 degrees, a peck
    depth of -1 a 0.05 mm peck, a Bore pitch of 0 a 0.05 mm helix, a Tolerance of 0 became
    0.01) or raised a Python error deep in the plan (text from an AI's JSON or an old file)."""

    FLAT = core.make_tool("flat", 6)

    def assertRefused(self, words, problems):
        self.assertTrue(any(words in p for p in problems), problems)

    def test_numbers_the_operation_uses(self):
        drill = core.make_tool("drill", 5)
        self.assertRefused(
            "Pecking Depth",
            _problems("drill", drill, passes={"cycle": "deep_drilling", "peck_depth": -1}),
        )
        self.assertRefused(
            "Dwelling Period",
            _problems("drill", drill, passes={"cycle": "counterboring", "dwell": -1}),
        )
        self.assertRefused("Pitch", _problems("bore", self.FLAT, passes={"pitch": 0}))
        self.assertRefused(
            "Ramp Angle",
            _problems("pocket2d", self.FLAT, linking={"ramp": "helix", "ramp_angle": 0}),
        )
        self.assertRefused(
            "Ramp Angle", _problems("adaptive2d", self.FLAT, linking={"ramp_angle": 95})
        )
        self.assertRefused(
            "Optimal Load", _problems("adaptive2d", self.FLAT, passes={"optimal_load": 0})
        )
        self.assertRefused("Tolerance", _problems("pocket2d", self.FLAT, passes={"tolerance": 0}))
        self.assertRefused(
            "Chamfer Width",
            _problems("chamfer2d", core.make_tool("chamfer", 6), passes={"chamfer_width": 0}),
        )
        self.assertRefused(
            "finishing passes", _problems("contour2d", self.FLAT, passes={"finishing_passes": -1})
        )
        self.assertRefused(
            "Pass Extension", _problems("face", self.FLAT, passes={"pass_extension": -2})
        )

    def test_fields_another_operation_uses_are_left_alone(self):
        self.assertEqual(_problems("face", self.FLAT, passes={"peck_depth": -1, "pitch": 0}), [])
        self.assertEqual(
            _problems("pocket2d", self.FLAT, linking={"ramp": "plunge", "ramp_angle": 0}), []
        )

    def test_text_and_nan_are_named(self):
        for groups in (
            {"passes": {"stepover": "abc"}},
            {"passes": {"tolerance": float("nan")}},
            {"passes": {"finishing_passes": 1.5}},
            {"linking": {"lead_radius": [1]}},
            {"linking": {"entry_points": 3}},
            {"geometry": {"tabs": {"count": "four"}}},
        ):
            problems = _problems("contour2d", self.FLAT, **groups)
            self.assertTrue(problems, groups)

    def test_a_tool_number_of_infinity(self):
        with self.assertRaises(core.CamError):
            core.tool({"number": float("inf")})


class SameNameClash(unittest.TestCase):
    """Before: "T2 is the 6 mm flat end mill (2D Pocket1) and the 6 mm flat end mill (2D
    Contour1)": two cutters of one name, nothing telling them apart."""

    def test_what_differs_is_said(self):
        a = core.make_tool("flat", 6, number=2)
        b = core.make_tool("flat", 6, number=2, flute_length=30)
        said = core.tool_number_clashes([(a, "2D Pocket1"), (b, "2D Contour1")])
        self.assertEqual(len(said), 1)
        self.assertIn("flute length 18 mm (2D Pocket1)", said[0])
        self.assertIn("flute length 30 mm (2D Contour1)", said[0])

    def test_different_names_stay_short(self):
        a = core.make_tool("flat", 6, number=2)
        said = core.tool_number_clashes([(a, "P"), (core.make_tool("drill", 5, number=2), "D")])
        self.assertEqual(said[0].count(","), 0, said)


class MetricOnlyPosts(unittest.TestCase):
    """FreeCAD's Marlin and RepRapFirmware posts write mm only; given --inches they stopped
    with SystemExit (in Fission 180's own process: the end of the program)."""

    def test_inches_refused_with_why(self):
        for post in ("marlin", "rrf"):
            self.assertIn("millimetres only", core.units_refusal(post, "in"))
            self.assertIsNone(core.units_refusal(post, "mm"))
        self.assertIsNone(core.units_refusal("grbl", "in"))

    def test_an_nc_program_says_so(self):
        with self.assertRaises(core.CamError):
            core.nc_options({"post": "marlin", "units": "in"})
        self.assertEqual(core.nc_options({"post": "grbl", "units": "in"})["units"], "in")


class ToolChangeStops(unittest.TestCase):
    """FreeCAD's Grbl and Marlin posts write a tool change as a comment only: the machine went
    on with the cutter it had (a 50 mm face mill into a 25 x 20 mm pocket)."""

    GRBL = "\n".join(
        [
            "( M6 T1 )",
            "M3 S1270",
            "G1 X0 Y0 Z-1 F400",
            "G0 Z15.000",
            "(Begin toolchange)",
            "( M6 T2 )",
            "M3 S10610",
            "G1 X1 Y1 Z-5 F400",
        ]
    )

    def test_a_stop_at_each_change_after_the_first(self):
        lines = core.tool_change_stops(self.GRBL, {2: "6 mm flat end mill"}).splitlines()
        self.assertEqual(lines[0], "( M6 T1 )")  # (the first tool goes in before the start)
        at = lines.index("M0")
        self.assertEqual(lines[at - 2], "M5")
        self.assertEqual(
            lines[at - 1], "(Tool change: put in T2 6 mm flat end mill, then Cycle Start)"
        )
        self.assertEqual(lines[at + 1], "M3 S10610")  # (the post's own spindle start)
        self.assertNotIn("( M6 T2 )", lines)

    def test_marlin_spelling(self):
        text = "(M6 T1.0)\nM3 S1\n(M6 T3.0)\nM3 S2"
        self.assertIn("M0", core.tool_change_stops(text).splitlines())

    def test_only_those_posts(self):
        self.assertEqual(core.NO_TOOL_CHANGE_POSTS, ("grbl", "marlin"))
