# SPDX-License-Identifier: LGPL-2.1-or-later
"""Unit tests for what the newer options of MANUFACTURE's operations ask of the engine:
Machining Boundary, Rest Machining, paths beside sketch curves, presets of one's own
(fission180/manufacture_core.py).

    cd src/Mod/Fission180 && python3 -m unittest Fission180Tests.unit.test_manufacture_options3d
"""

import ast
import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import manufacture_core as core  # noqa: E402

LOOP = [[(0, 0), (40, 0), (40, 30), (0, 30)]]
HEIGHTS = {"clearance": 15.0, "retract": 6.0, "feed": 4.0, "top": 1.0, "bottom": -6.0}
STOCK = [-5, -5, -10, 45, 35, 1.0]


def options(kind, tool_type="ball", diameter=6.0, **given):
    given["tool"] = core.make_tool(tool_type, diameter)
    return core.op_options(kind, given)


def plan(kind, opts, part=None, **heights):
    env = {"heights": dict(HEIGHTS, **heights), "parts": [part or {}], "stock": STOCK}
    return core.engine_plan(kind, opts, env)


class Boundaries(unittest.TestCase):
    def test_where_the_tool_stays(self):
        def off(where, more):
            return core.boundary_off(
                options("parallel", geometry={"containment": where, "boundary_offset": more})
            )

        self.assertEqual([off(w, 0.0) for w in ("inside", "center", "outside")], [3.0, 0.0, -3.0])
        # the offset: further out, and with the tool inside further in
        self.assertEqual([off(w, 2.0) for w in ("inside", "center", "outside")], [5.0, -2.0, -5.0])

    def test_what_the_path_is_cut_down_to(self):
        given = options("parallel", geometry={"boundary": "box", "containment": "inside"})
        made = plan("parallel", given, {"boundary": LOOP})[0]["limits"]
        self.assertEqual((made["loops"], made["off"], made["rest"]), (LOOP, 3.0, None))
        self.assertEqual((made["lift"], made["top"], made["under"]), (4.0, 1.0, None))
        # 3D Adaptive's engine gets the area itself, and clears inside it
        given = options("adaptive3d", "flat", geometry={"boundary": "box"})
        made = plan("adaptive3d", given, {"boundary": LOOP, "areas": [0]})[0]
        self.assertIsNone(made["limits"])
        self.assertEqual(made["props"]["Side"], "Inside")
        self.assertEqual(plan("adaptive3d", given)[0]["props"]["Side"], "Outside")

    def test_a_selection_is_asked_for(self):
        for kind in core.BOUNDARY_KINDS:
            given = options(kind, core.OPERATIONS[kind]["tools"][0])
            self.assertEqual(core.op_problems(kind, given, {}), [], kind)
            given["geometry"]["boundary"] = "selection"
            self.assertIn("Machining Boundary", core.op_problems(kind, given, {})[0], kind)
            self.assertEqual(core.op_problems(kind, given, {"faces": 1}), [], kind)

    def test_unknown_words_are_refused(self):
        for key, value in (("boundary", "round"), ("containment", "in"), ("rest_source", "x")):
            with self.assertRaises(core.CamError):
                core.op_options("parallel", {"geometry": {key: value}})
        with self.assertRaises(core.CamError):
            core.op_options("trace", {"passes": {"sideways": "up"}})


class TopAndSide(unittest.TestCase):
    def test_parallel_stays_under_a_lower_top_height(self):
        made = plan("parallel", options("parallel"), top=-2.0, feed=0.0)[0]["limits"]
        # (what is over it is left out; the stock still stands there: over it at the Retract Height)
        self.assertEqual((made["under"], made["top"], made["lift"]), (-2.0, 1.0, 6.0))

    def test_contours_climb_and_go_down_at_the_plunge_feed(self):
        for direction, climb in (("climb", True), ("conventional", False)):
            given = options(
                "contour3d", passes={"direction": direction}, feeds={"plunge_feed": 222.0}
            )
            made = plan("contour3d", given)[0]["limits"]
            self.assertIs(made["climb"], climb)
            self.assertEqual(made["plunge"], 222.0)
        self.assertIsNone(plan("parallel", options("parallel"))[0]["limits"]["climb"])


class TheDirection(unittest.TestCase):
    """Sideways Compensation (climb or conventional) changes the path wherever a dialog offers
    it: 2D Adaptive offered it and did nothing with it."""

    TOOLS = {"chamfer2d": "chamfer", "thread": "thread"}

    def offered(self):
        path = os.path.join(os.path.dirname(core.__file__), "manufacture_op_ui.py")
        with open(path, encoding="utf-8") as handle:
            tree = ast.parse(handle.read())
        rows = next(
            node.value
            for node in tree.body
            if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "PASSES"
        )
        return {
            key.value
            for key, value in zip(rows.keys, rows.values)
            if any(getattr(n, "value", None) == "direction" for n in ast.walk(value))
        }

    def test_an_adaptive_does_not_offer_it(self):
        offered = self.offered()
        self.assertIn("pocket2d", offered)
        self.assertIn("contour3d", offered)
        self.assertFalse(offered & set(core.CLIMB_ONLY), offered)

    def test_it_reaches_the_path(self):
        part = {"side": "outside", "locations": [[10, 10]], "diameter": 20.0, "top": 0, "bottom": -6}
        for kind in sorted(self.offered()):
            with self.subTest(kind=kind):
                tool = self.TOOLS.get(kind, "flat")
                made = [
                    plan(
                        kind,
                        options(kind, tool, passes={"direction": way, "thread": "M10x1.5"}),
                        dict(part, **({"side": "inside", "diameter": 8.5} if kind == "thread" else {})),
                    )
                    for way in ("climb", "conventional")
                ]
                self.assertNotEqual(made[0], made[1])

    def test_a_design_kept_with_it(self):
        for kind in core.CLIMB_ONLY:
            kept = options(kind, "flat", passes={"direction": "conventional"})
            self.assertEqual(kept["passes"]["direction"], "climb")


class RestOf(unittest.TestCase):
    def test_what_is_asked_for(self):
        rest = {"rest": True, "rest_diameter": 10.0, "rest_corner": 5.0, "rest_ignore": 0.3}
        made = plan("parallel", options("parallel", geometry=rest))[0]["limits"]["rest"]
        self.assertEqual(
            (made["source"], made["diameter"], made["corner"], made["ignore"]),
            ("tool", 10.0, 5.0, 0.3),
        )
        source = {"floors": [LOOP], "bottom": -6.0}
        flat = options("adaptive2d", "flat", geometry=rest)
        made = plan("adaptive2d", flat, source)[0]["limits"]["rest"]
        self.assertEqual((made["corner"], made["floors"], made["bottom"]), (0.0, [LOOP], -6.0))
        # 2D Pocket's rest is areas for the engine (manufacture_regions), no cut down path
        pocket = options("pocket2d", "flat", geometry=rest)
        self.assertNotIn("limits", plan("pocket2d", pocket, {"base": [[0, ["Face1"]]]})[0])

    def test_refusals(self):
        def said(**rest):
            given = options("parallel", geometry=dict(rest, rest=True))
            return " ".join(core.op_problems("parallel", given, {}))

        self.assertIn("smaller tool", said(rest_diameter=4.0))
        self.assertIn("Corner Radius", said(rest_diameter=10.0, rest_corner=6.0))
        self.assertIn("Ignore Less Than", said(rest_diameter=10.0, rest_ignore=-1.0))
        self.assertEqual(said(rest_diameter=10.0), "")
        # (from the operations before: no tool is asked about)
        self.assertEqual(said(rest_diameter=4.0, rest_source="operations"), "")


class BesideCurves(unittest.TestCase):
    CURVE = ["G1"]

    def own(self, kind, opts, **part):
        return plan(kind, opts, dict({"curve": self.CURVE, "bottom": 0.0}, **part))

    def test_an_open_line_keeps_its_side_and_climb_turns_the_way(self):
        side = {}
        for flip in (False, True):
            for direction in ("climb", "conventional"):
                given = options(
                    "contour2d", "flat", geometry={"flip_side": flip}, passes={"direction": direction}
                )
                made = self.own("contour2d", given, open=True)[0]
                self.assertEqual(made["own"]["offs"], [3.0])
                self.assertEqual(made["leads"]["free"], "left" if direction == "climb" else "right")
                side[flip, direction] = (made["own"]["left"], made["own"]["back"])
        # climb: the material on the tool's right, so left of the line is the way it was drawn
        self.assertEqual(side[False, "climb"], (True, False))
        self.assertEqual(side[False, "conventional"], (True, True))
        self.assertEqual(side[True, "climb"], (False, True))
        self.assertEqual(side[True, "conventional"], (False, False))

    def test_trace_to_the_side(self):
        for where, left in (("left", True), ("right", False)):
            given = options("trace", "flat", passes={"sideways": where})
            made = self.own("trace", given)[0]["own"]
            self.assertEqual((made["offs"], made["left"]), ([3.0], left))
        given = options("trace", "flat")  # (on the curve: FreeCAD's engine)
        self.assertNotIn("own", plan("trace", given, {"base": [[0, ["Edge1"]]]})[0])

    def test_a_chamfer_on_a_sketch_line(self):
        given = options(
            "chamfer2d", "chamfer", 10.0, passes={"chamfer_width": 1.0, "chamfer_tip_offset": 0.5}
        )
        made = self.own("chamfer2d", given)[0]["own"]
        # 45 degrees: the tip 1.5 mm under the line and 0.5 mm beside it takes 1 mm off
        self.assertAlmostEqual(made["bottom"], -1.5)
        self.assertAlmostEqual(made["offs"][0], 0.5)
        given["tool"]["taper_angle"] = 30.0
        lean = math.tan(math.radians(30.0))
        made = self.own("chamfer2d", given)[0]["own"]
        self.assertAlmostEqual(made["bottom"], -(1.0 / lean + 0.5))
        self.assertAlmostEqual(made["offs"][0], 0.5 * lean)

    def test_tabs_need_a_closed_curve(self):
        given = options("contour2d", "flat", geometry={"tabs": {"on": True}})
        self.assertIn("Tabs", core.op_problems("contour2d", given, {"edges": 1, "open": 1})[0])


class OwnPresets(unittest.TestCase):
    CUT = {"spindle_speed": 9000.0, "cutting_feed": 450.0, "plunge_feed": 90.0, "stepdown": 1.1}

    def setUp(self):
        self.tool = core.add_preset(core.make_tool("flat", 6.0), " Birch ", self.CUT)

    def test_kept_with_the_tool_and_picked_by_name(self):
        self.assertEqual([r["name"] for r in self.tool["presets"]], ["Birch"])
        self.assertEqual(core.preset_choices(self.tool)[1], ("Birch", "own:Birch"))
        used = core.with_preset(self.tool, "own:birch")
        self.assertEqual(used["cutting"]["spindle_speed"], 9000.0)
        self.assertEqual(used["cutting"]["stepdown"], 1.1)
        back = core.with_preset(used, core.CUSTOM_PRESET)
        self.assertEqual(back["cutting"], self.tool["cutting"])
        # the setup's machine still has the last word
        machine = dict(zip(core.MACHINE_KEYS, (0.0, 4500.0, 0.0)))
        slow = core.with_preset(self.tool, "own:Birch", machine)
        self.assertEqual(slow["cutting"]["spindle_speed"], 4500.0)
        self.assertEqual(slow["cutting"]["cutting_feed"], 220.0)  # (half, in tens)

    def test_a_tool_file_carries_them(self):
        again = core.from_fctb(core.to_fctb(self.tool))
        self.assertEqual(again["presets"], self.tool["presets"])

    def test_names(self):
        for bad in ("", "  ", "Aluminum", "mild STEEL"):
            with self.assertRaises(core.CamError):
                core.add_preset(self.tool, bad, self.CUT)
        with self.assertRaises(core.CamError):
            core.add_preset(self.tool, "Stopped", dict(self.CUT, spindle_speed=0.0))
        same = core.add_preset(self.tool, "birch", dict(self.CUT, stepdown=2.0))
        self.assertEqual([r["cutting"]["stepdown"] for r in same["presets"]], [2.0])

    def test_rename_and_delete(self):
        two = core.add_preset(self.tool, "Oak", self.CUT)
        two = core.rename_preset(two, "own:Birch", "Ply")
        self.assertEqual([r["name"] for r in two["presets"]], ["Ply", "Oak"])
        with self.assertRaises(core.CamError):
            core.rename_preset(two, "own:Ply", "oak")
        self.assertEqual([r["name"] for r in core.delete_preset(two, "own:Ply")["presets"]], ["Oak"])
        with self.assertRaises(core.CamError):
            core.preset_data(two, "own:Birch")

    def test_a_broken_entry_is_left_out(self):
        got = core.tool({"presets": [None, {"name": ""}, {"name": "A"}, {"name": "B", "cutting": {}}]})
        self.assertEqual([r["name"] for r in got["presets"]], ["B"])


if __name__ == "__main__":
    unittest.main()
