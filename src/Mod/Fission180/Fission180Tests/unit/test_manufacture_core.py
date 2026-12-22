# SPDX-License-Identifier: LGPL-2.1-or-later
"""The MANUFACTURE workspace's rules (fission180/manufacture_core.py) and its stock
simulation (manufacture_sim.py): no FreeCAD needed."""

import math
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from fission180 import manufacture_core as core  # noqa: E402
from fission180 import manufacture_sim as sim  # noqa: E402

MODEL = [0.0, 0.0, 0.0, 100.0, 60.0, 10.0]


def node(key, label, icon, kind, obj=None, visible=None, children=None, **extra):
    out = {
        "key": key,
        "label": label,
        "icon": icon,
        "kind": kind,
        "object": obj,
        "children": children or [],
    }
    out.update(extra)
    return out


class Basics(unittest.TestCase):
    def test_numbers_as_people_write_them(self):
        self.assertEqual(core.fmt(12.0), "12")
        self.assertEqual(core.fmt(2.5), "2.5")
        self.assertEqual(core.fmt(0.125), "0.125")
        self.assertEqual(core.fmt(-0.0001), "0")

    def test_merge_goes_into_dictionaries_and_copies(self):
        base = {"a": {"b": 1, "c": [1, 2]}, "d": 4}
        out = core.merge(base, {"a": {"b": 2}})
        self.assertEqual(out, {"a": {"b": 2, "c": [1, 2]}, "d": 4})
        out["a"]["c"].append(3)
        self.assertEqual(base["a"]["c"], [1, 2])

    def test_digest_changes_with_the_data(self):
        self.assertEqual(core.digest({"a": 1, "b": 2}), core.digest({"b": 2, "a": 1}))
        self.assertNotEqual(core.digest({"a": 1}), core.digest({"a": 2}))


class Setup(unittest.TestCase):
    def test_defaults_are_fusions(self):
        opts = core.setup_options()
        self.assertEqual(opts["stock"]["mode"], "relative")
        self.assertEqual(opts["wcs"]["origin"], "stock_point")
        self.assertEqual(opts["wcs"]["box_point"], [0, 0, 1])

    def test_relative_stock_adds_the_offsets(self):
        stock = core.setup_options({"stock": {"side": 2, "top": 1, "bottom": 0.5}})["stock"]
        self.assertEqual(core.stock_box(MODEL, stock), [-2, -2, -0.5, 102, 62, 11])
        none = core.setup_options({"stock": {"offset_mode": "none"}})["stock"]
        self.assertEqual(core.stock_box(MODEL, none), MODEL)
        every = {
            "offset_mode": "all_sides",
            "all": {"xn": 1, "xp": 2, "yn": 3, "yp": 4, "zn": 5, "zp": 6},
        }
        every = core.setup_options({"stock": every})["stock"]
        self.assertEqual(core.stock_box(MODEL, every), [-1, -3, -5, 102, 64, 16])

    def test_round_up_grows_the_sides_evenly_and_the_top(self):
        stock = core.setup_options({"stock": {"side": 1, "top": 1, "round_up": 10}})["stock"]
        box = core.stock_box(MODEL, stock)
        self.assertEqual(core.box_size(box), [110, 70, 20])
        self.assertAlmostEqual(box[0], -5)
        self.assertAlmostEqual(box[2], 0)

    def test_fixed_stock_sits_where_the_positions_say(self):
        stock = {
            "mode": "fixed",
            "width": 120,
            "depth": 80,
            "height": 12,
            "z_position": "max",
            "z_offset": 1,
        }
        box = core.stock_box(MODEL, core.setup_options({"stock": stock})["stock"])
        self.assertEqual(box, [-10, -10, -1, 110, 70, 11])
        stock.update(x_position="min", x_offset=5)
        box = core.stock_box(MODEL, core.setup_options({"stock": stock})["stock"])
        self.assertEqual(box[0], -5)
        self.assertEqual(box[3], 115)

    def test_bad_stock_is_refused_with_a_sentence(self):
        with self.assertRaises(core.CamError):
            core.setup_options({"stock": {"mode": "fixed", "width": 0}})
        with self.assertRaises(core.CamError):  # (a round stock of no size)
            core.setup_options({"stock": {"mode": "fix_cylinder", "diameter": 0}})
        stock = core.setup_options({"stock": {"side": -60}})["stock"]
        with self.assertRaises(core.CamError):
            core.stock_box(MODEL, stock)

    def test_a_model_outside_the_stock_is_named(self):
        said = core.stock_warnings(MODEL, [5, -1, 0, 101, 61, 9])
        self.assertEqual(len(said), 2)
        self.assertIn("-X", said[0])
        self.assertIn("top", said[1])

    def test_box_points(self):
        box = [0, 0, -11, 104, 64, 0]
        self.assertEqual(core.box_point(box, [-1, -1, 1]), [0, 0, 0])
        self.assertEqual(core.box_point(box, [0, 0, 1]), [52, 32, 0])
        self.assertEqual(core.box_point(box, [1, 1, -1]), [104, 64, -11])

    def test_axes_are_right_handed(self):
        x, y, z = core.wcs_axes("model")
        self.assertEqual((x, y, z), ([1, 0, 0], [0, 1, 0], [0, 0, 1]))
        x, y, z = core.wcs_axes("z_x", z=[1, 0, 0], x=[0, 1, 0])
        self.assertEqual((x, y, z), ([0, 1, 0], [0, 0, 1], [1, 0, 0]))
        x, y, z = core.wcs_axes("z_x", z=[0, 0, 2], x=[1, 0, 0.5], flip_z=True)
        self.assertAlmostEqual(z[2], -1)
        self.assertAlmostEqual(x[0], 1)
        self.assertAlmostEqual(y[1], -1)
        x, y, z = core.wcs_axes("x_y", x=[0, 1, 0], y=[-1, 0, 0])
        self.assertEqual([round(c, 9) for c in z], [0, 0, 1])
        with self.assertRaises(core.CamError):
            core.wcs_axes("z_x", z=[0, 0, 1], x=[0, 0, 1])


class Heights(unittest.TestCase):
    REFS = {
        "model_top": -1,
        "model_bottom": -11,
        "stock_top": 0,
        "stock_bottom": -11,
        "selection": -6,
    }

    def test_fusions_defaults(self):
        h = core.resolve_heights(core.HEIGHT_DEFAULTS, self.REFS)
        self.assertEqual(h, {"clearance": 15, "retract": 5, "feed": 5, "top": 0, "bottom": -6})

    def test_without_a_selection_the_bottom_is_the_models(self):
        refs = dict(self.REFS, selection=None)
        self.assertEqual(core.resolve_heights(core.HEIGHT_DEFAULTS, refs)["bottom"], -11)

    def test_wrong_order_and_circles_are_refused(self):
        heights = core.merge(core.HEIGHT_DEFAULTS, {"bottom": {"from": "stock_top", "offset": 2}})
        with self.assertRaises(core.CamError) as caught:
            core.resolve_heights(heights, self.REFS)
        self.assertIn("nothing to cut", str(caught.exception))
        heights = core.merge(core.HEIGHT_DEFAULTS, {"retract": {"from": "stock_top", "offset": -3}})
        with self.assertRaises(core.CamError):
            core.resolve_heights(heights, self.REFS)
        loop = core.merge(
            core.HEIGHT_DEFAULTS, {"feed": {"from": "top"}, "top": {"from": "bottom"}}
        )
        loop["bottom"] = {"from": "feed", "offset": 0}
        with self.assertRaises(core.CamError) as caught:
            core.resolve_heights(loop, self.REFS)
        self.assertIn("circle", str(caught.exception))


class Tools(unittest.TestCase):
    def test_cutting_data_from_the_formulas(self):
        data = core.cutting_data("flat", 6.0, 2, "Carbide")
        self.assertEqual(data["spindle_speed"], round(1000 * 200 / (math.pi * 6) / 10) * 10)
        self.assertEqual(data["cutting_feed"], 1020.0)
        self.assertEqual(data["plunge_feed"], 340.0)
        small = core.cutting_data("flat", 1.0, 2, "Carbide")
        self.assertEqual(small["spindle_speed"], core.MAX_SPINDLE)
        drill = core.cutting_data("drill", 6.0, 2, "HSS")
        self.assertEqual(drill["spindle_speed"], 3180.0)

    def test_a_tool_round_trips_through_freecads_file_format(self):
        tool = core.make_tool("bull", 10.0, number=7, corner_radius=1.5)
        data = core.to_fctb(tool)
        self.assertEqual(data["shape"], "bullnose.fcstd")
        self.assertEqual(data["parameter"]["CornerRadius"], "1.5000 mm")
        self.assertEqual(core.from_fctb(data), tool)

    def test_a_freecad_tool_file_is_read(self):
        fc = {
            "version": 2,
            "name": "5mm Drill",
            "shape": "drill.fcstd",
            "shape-type": "Drill",
            "parameter": {
                "Diameter": "5.0000 mm",
                "Length": "50.0000 mm",
                "TipAngle": "119.0000 °",
            },
            "attribute": {},
        }
        tool = core.from_fctb(fc)
        self.assertEqual((tool["type"], tool["diameter"], tool["tip_angle"]), ("drill", 5.0, 119.0))
        inch = dict(fc, parameter={"Diameter": "0.25 in"}, **{"shape-type": "Endmill"})
        self.assertAlmostEqual(core.from_fctb(inch)["diameter"], 6.35)
        with self.assertRaises(core.CamError):
            core.from_fctb(dict(fc, **{"shape-type": "Probe", "shape": "probe.fcstd"}))

    def test_problems_are_sentences(self):
        tool = core.make_tool("flat", 6.0)
        self.assertEqual(core.tool_problems(tool), [])
        bad = core.tool(dict(tool, diameter=0, flutes=0))
        self.assertEqual(len(core.tool_problems(bad)), 2)
        bull = core.tool(dict(core.make_tool("bull", 6.0), corner_radius=3.0))
        self.assertIn("corner radius", core.tool_problems(bull)[0])

    def test_the_sample_libraries(self):
        for unit in ("mm", "in"):
            tools = core.sample_library(unit)
            self.assertGreater(len(tools), 20)
            self.assertEqual(len({t["id"] for t in tools}), len(tools))
            self.assertEqual([t["number"] for t in tools], list(range(1, len(tools) + 1)))
            self.assertEqual({t["type"] for t in tools}, set(core.TOOL_TYPES))
            for tool in tools:
                self.assertEqual(core.tool_problems(tool), [], tool["name"])
        quarter = [t for t in core.sample_library("in") if t["type"] == "flat"][3]
        self.assertEqual(core.tool_title(quarter), "#4 - 0.25 in flat end mill")
        self.assertAlmostEqual(quarter["diameter"], 6.35)


class Operations(unittest.TestCase):
    def options(self, kind, tool_type="flat", diameter=6.0, **given):
        given["tool"] = core.make_tool(tool_type, diameter)
        return core.op_options(kind, given)

    def env(self, parts=None, bottom=-6.0):
        heights = {"clearance": 15.0, "retract": 5.0, "feed": 5.0, "top": 0.0, "bottom": bottom}
        return {"heights": heights, "parts": parts or [{"base": [[0, ["Face1"]]], "diameter": 8.5}]}

    def test_every_operation_has_defaults_and_a_plan(self):
        for kind, info in core.OPERATIONS.items():
            options = self.options(kind, info["tools"][0])
            parts = core.engine_plan(kind, options, self.env())
            self.assertEqual(parts[0]["module"], info["engine"], kind)
            self.assertEqual(parts[0]["props"]["ClearanceHeight"], 5.0, kind)
            self.assertEqual(parts[0]["props"]["SafeHeight"], 5.0, kind)

    def test_kind_defaults(self):
        self.assertEqual(core.op_options("face")["heights"]["bottom"]["from"], "model_top")
        self.assertTrue(core.op_options("contour2d")["linking"]["lead_in"])
        self.assertTrue(core.op_options("adaptive2d")["passes"]["stock_to_leave"])
        self.assertEqual(core.op_options("drill")["heights"]["bottom"]["from"], "hole_bottom")
        with self.assertRaises(core.CamError) as caught:
            core.op_options("steep_shallow")
        self.assertIn("Steep and Shallow", str(caught.exception))

    def test_refusals(self):
        said = core.op_problems("contour2d", core.op_options("contour2d"), {})
        self.assertIn("Pick a tool", said[0])
        self.assertIn("Nothing is selected", said[1])
        said = core.op_problems("drill", self.options("drill", "flat"), {"holes": 2})
        self.assertIn("cannot cut with a flat end mill", said[0])
        self.assertEqual(core.op_problems("face", self.options("face", "face", 50.0), {}), [])
        tapping = self.options("drill", "drill", passes={"cycle": "tapping"})
        self.assertIn("Tapping", core.op_problems("drill", tapping, {"holes": 1})[0])
        wide = self.options("pocket2d", passes={"stepover": 9.0})
        self.assertIn("stepover", core.op_problems("pocket2d", wide, {"faces": 1})[0])

    def test_contour_side_direction_and_dress_ups(self):
        tabs = {"tabs": {"on": True, "positioning": "count", "count": 3}}
        options = self.options("contour2d", geometry=tabs, linking={"ramp": "profile"})
        parts = [
            {"base": [[0, ["Face5"]]], "side": "outside"},
            {"base": [[0, ["Face9"]]], "side": "inside"},
        ]
        plan = core.engine_plan("contour2d", options, self.env(parts))
        self.assertEqual([p["props"]["Side"] for p in plan], ["Outside", "Inside"])
        self.assertEqual([p["props"]["Direction"] for p in plan], ["CW", "CCW"])
        # with tabs and a ramp: the tabs (FreeCAD), then Fission 180's leads with the ramp at
        # the lead's start (FreeCAD's ramp dress-up is not used under leads)
        self.assertEqual([d["module"] for d in plan[0]["dressups"]], ["Tags"])
        self.assertEqual(plan[0]["leads"]["ramp"]["kind"], "profile")
        self.assertEqual(plan[0]["dressups"][0]["tabs"]["count"], 3)
        no_leads = self.options(
            "contour2d", linking={"ramp": "profile", "lead_in": False, "lead_out": False}
        )
        plain_ramp = core.engine_plan("contour2d", no_leads, self.env(parts[:1]))
        self.assertEqual(plain_ramp[0]["dressups"], [])
        self.assertEqual(plain_ramp[0]["ramped"]["kind"], "profile")  # (manufacture_pocket)
        self.assertNotIn("leads", plain_ramp[0])
        # going straight down Fission 180 makes the leads itself (manufacture_leads), tabs or
        # not: no FreeCAD lead dress-up, the leads' sizes on the part
        plain = core.engine_plan("contour2d", self.options("contour2d"), self.env(parts[:1]))
        self.assertEqual([d["module"] for d in plain[0]["dressups"]], [])
        self.assertEqual(plain[0]["leads"]["radius"], 3.0)  # (half the 6 mm tool)
        self.assertEqual(plain[0]["leads"]["comp"], "computer")
        tabbed = core.engine_plan(
            "contour2d", self.options("contour2d", geometry=tabs), self.env(parts[:1])
        )
        self.assertEqual([d["module"] for d in tabbed[0]["dressups"]], ["Tags"])
        self.assertTrue(tabbed[0]["leads"]["lead_in"] and tabbed[0]["leads"]["lead_out"])
        self.assertEqual(plan[0]["props"]["StepDown"], 6.0)
        flipped = self.options(
            "contour2d", geometry={"flip_side": True}, passes={"direction": "conventional"}
        )
        plan = core.engine_plan("contour2d", flipped, self.env(parts[:1]))
        self.assertEqual(
            (plan[0]["props"]["Side"], plan[0]["props"]["Direction"]), ("Inside", "CW")
        )

    def test_depths_stock_to_leave_and_stepover(self):
        passes = {
            "multiple_depths": True,
            "stepdown": 2.0,
            "stock_to_leave": True,
            "axial_stock": 0.3,
        }
        options = self.options("pocket2d", passes=dict(passes, radial_stock=0.4, stepover=1.5))
        plan = core.engine_plan(
            "pocket2d", options, self.env([{"base": [[0, ["Face3"]]], "bottom": -6.0}])
        )
        props = plan[0]["props"]
        self.assertEqual(props["StepDown"], 2.0)
        self.assertAlmostEqual(props["FinalDepth"], -5.7)
        self.assertEqual(props["ExtraOffset"], 0.4)
        self.assertEqual(props["StepOver"], 25)
        adaptive = self.options("adaptive2d")
        props = core.engine_plan("adaptive2d", adaptive, self.env())[0]["props"]
        self.assertEqual(props["KeepToolDownRatio"], 0.0)
        self.assertEqual(props["StockToLeave"], 0.5)

    def test_one_number_two_cutters_is_a_clash(self):
        face = core.make_tool("face", 50.0, number=1)
        mill = core.make_tool("flat", 6.0, number=1)
        found = core.tool_number_clashes([(face, "Face1"), (mill, "2D Contour1")])
        self.assertEqual(len(found), 1)
        self.assertIn("T1 is the 50 mm face mill (Face1) and the 6 mm flat end mill", found[0])
        # the same cutter in two operations (other feeds) is no clash; other numbers neither
        slower = core.make_tool("flat", 6.0, number=1, cutting={"cutting_feed": 300.0})
        self.assertEqual(core.tool_number_clashes([(mill, "A"), (slower, "B")]), [])
        other = core.make_tool("flat", 6.0, number=2)
        self.assertEqual(core.tool_number_clashes([(face, "A"), (other, "B")]), [])

    def test_adaptive3d_is_given_stock_round_the_part(self):
        plan = core.engine_plan("adaptive3d", self.options("adaptive3d", "flat", 12.0), self.env())
        self.assertEqual(plan[0]["scan_margin"], 7.0)

    def test_face_runs_the_tool_out_to_the_stock_edge(self):
        # FreeCAD keeps the whole tool inside the outline: the outline grows by the radius
        options = self.options("face", "face", 50.0, passes={"pass_extension": 2.0})
        props = core.engine_plan("face", options, self.env())[0]["props"]
        self.assertEqual(props["ExtraOffset"], 27.0)

    def test_drill_cycles(self):
        part = [{"locations": [[1, 2], [3, 4]], "top": -1.0, "bottom": -11.0, "diameter": 6.0}]
        plain = core.engine_plan("drill", self.options("drill", "drill"), self.env(part))[0]
        self.assertEqual(plain["locations"], [[1, 2], [3, 4]])
        self.assertFalse(plain["props"]["PeckEnabled"])
        self.assertEqual(
            (plain["props"]["StartDepth"], plain["props"]["FinalDepth"]), (-1.0, -11.0)
        )
        passes = {
            "cycle": "chip_breaking",
            "peck_depth": 2.0,
            "tip_through": True,
            "break_through": 1.0,
        }
        peck = core.engine_plan(
            "drill", self.options("drill", "drill", passes=passes), self.env(part)
        )[0]
        self.assertTrue(peck["props"]["PeckEnabled"] and peck["props"]["chipBreakEnabled"])
        self.assertEqual(peck["props"]["PeckDepth"], 2.0)
        self.assertEqual(peck["props"]["ExtraOffset"], "Drill Tip")
        self.assertEqual(peck["props"]["FinalDepth"], -12.0)
        dwell = core.engine_plan(
            "drill",
            self.options("drill", "drill", passes={"cycle": "counterboring"}),
            self.env(part),
        )[0]
        self.assertTrue(dwell["props"]["DwellEnabled"])

    def test_feeds_typed_in_the_operation_win(self):
        options = self.options("face", feeds={"cutting_feed": 500.0, "spindle_speed": None})
        feeds = core.feeds(options)
        self.assertEqual(feeds["cutting_feed"], 500.0)
        self.assertEqual(feeds["spindle_speed"], options["tool"]["cutting"]["spindle_speed"])
        self.assertIn("500 mm/min", core.describe_op("face", options))
        with self.assertRaises(core.CamError):
            core.feeds(core.op_options("face"))


class FieldsThatReachTheToolpath(unittest.TestCase):
    """Tolerance, Lead-In Feedrate and Ramp Feedrate were kept in the dialog and ignored by
    the engine (a typed value that did nothing). Each now reaches the toolpath, or its field
    is greyed with the reason (unused_fields)."""

    def options(self, kind, tool_type="flat", **given):
        given["tool"] = core.make_tool(
            tool_type,
            6.0,
            cutting={
                "spindle_speed": 12000,
                "cutting_feed": 600,
                "leadin_feed": 150,
                "ramp_feed": 90,
                "plunge_feed": 200,
                "stepdown": 3,
                "stepover": 2.4,
                "coolant": "disabled",
            },
        )
        return core.op_options(kind, given)

    def env(self):
        heights = {"clearance": 15.0, "retract": 5.0, "feed": 5.0, "top": 0.0, "bottom": -6.0}
        return {"heights": heights, "parts": [{"base": [[0, ["Face1"]]]}]}

    def test_which_fields_an_operation_uses(self):
        contour = self.options("contour2d")
        self.assertEqual(sorted(core.unused_fields("contour2d", contour)), ["ramp_feed"])
        self.assertIn("Ramp Type is Plunge", core.unused_fields("contour2d", contour)["ramp_feed"])
        ramped = self.options("contour2d", linking={"ramp": "profile"})
        self.assertEqual(core.unused_fields("contour2d", ramped), {})
        tabs = self.options("contour2d", geometry={"tabs": {"on": True}})
        self.assertNotIn("leadin_feed", core.unused_fields("contour2d", tabs))  # (leads too)
        tabs_ramp = self.options(
            "contour2d", geometry={"tabs": {"on": True}}, linking={"ramp": "profile"}
        )
        self.assertEqual(core.unused_fields("contour2d", tabs_ramp), {})  # (leads, ramp too)
        off = self.options("contour2d", linking={"lead_in": False})
        self.assertIn("Lead-In is off", core.unused_fields("contour2d", off)["leadin_feed"])
        adaptive = self.options("adaptive2d")
        self.assertEqual(sorted(core.unused_fields("adaptive2d", adaptive)), ["leadin_feed"])
        drill = self.options("drill", "drill")
        self.assertEqual(
            sorted(core.unused_fields("drill", drill)), ["leadin_feed", "ramp_feed", "tolerance"]
        )
        for kind, info in core.OPERATIONS.items():
            options = self.options(kind, info["tools"][0])
            unused = core.unused_fields(kind, options)
            follows = kind not in core.TOLERANCE_KINDS and kind != "engrave"
            self.assertEqual("tolerance" in unused, follows, kind)
            for reason in unused.values():
                self.assertTrue(reason.startswith("Not used"), reason)

    def test_roughing_and_finishing_passes(self):
        def passes(**given):
            return [
                (row["extra"], row["passes"], row["over"], row["full"])
                for row in core.wall_passes(self.options("contour2d", passes=given))
            ]

        self.assertEqual(passes(), [(0.0, 1, 0.5, False)])  # (as it always was)
        self.assertEqual(passes(finishing_passes=2), [(0.0, 3, 0.5, False)])
        final = passes(multiple_depths=True, finish_final=True)
        self.assertEqual(final, [(0.5, 1, 2.4, False), (0.0, 1, 0.5, True)])
        # (one depth: every pass is at the final depth, nothing to keep apart)
        self.assertEqual(passes(finish_final=True), [(0.0, 1, 0.5, False)])
        rough = passes(roughing_passes=True, roughing_count=2, roughing_stepover=3.0)
        self.assertEqual(rough, [(0.0, 3, 3.0, False)])
        self.assertEqual(passes(repeat_finish=True)[-1], (0.0, 1, 0.0, False))
        self.assertAlmostEqual(core.even_steps(13.0, 5.0), 13.0 / 3.0)
        self.assertAlmostEqual(core.even_steps(10.0, 5.0), 5.0)
        self.assertEqual(core.even_steps(4.0, 5.0), 5.0)
        self.assertEqual(core.pocket_walls(self.options("pocket2d")), (0.0, []))
        left, walls = core.pocket_walls(self.options("pocket2d", passes={"finishing_passes": 2}))
        self.assertEqual((left, len(walls), walls[0]["full"]), (1.0, 1, True))

    def test_presets_for_what_is_cut(self):
        mill = core.make_tool("flat", 6)
        feeds = {}
        for key in core.STOCK_MATERIALS:
            made = core.with_preset(mill, key)
            cut = made["cutting"]
            feeds[key] = cut["cutting_feed"]
            self.assertEqual(core.tool_problems(made), [], key)
            self.assertEqual(made["preset"], key)
            self.assertLessEqual(cut["spindle_speed"], core.MAX_SPINDLE)
            self.assertLess(cut["plunge_feed"], cut["cutting_feed"])
            # (never more than published router tables ask of a 1/4 in cutter: 0.33 mm a tooth)
            bite = cut["cutting_feed"] / cut["spindle_speed"] / mill["flutes"]
            self.assertTrue(0.01 < bite < 0.15, (key, bite))
            # and back: the tool's own data, whichever presets came between
            back = core.with_preset(core.with_preset(made, "steel"), core.CUSTOM_PRESET)
            self.assertEqual(back["cutting"], mill["cutting"], key)
        self.assertGreater(feeds["softwood"], feeds["hardwood"])
        self.assertGreater(feeds["hardwood"], feeds["aluminum"])
        self.assertGreater(feeds["aluminum"], feeds["steel"])
        tap = core.make_tool("tap", 6, pitch=1.0)
        self.assertEqual(core.with_preset(tap, "steel")["cutting"], tap["cutting"])
        typed = core.make_tool("flat", 6, preset="steel", cutting={"cutting_feed": 77.0})
        self.assertEqual(typed["cutting"]["cutting_feed"], 77.0)
        self.assertRaises(core.CamError, core.preset_data, mill, "unobtainium")

    def test_the_machine_bounds_the_speeds(self):
        machine = core.setup_options({"machine": {"kind": "engraver"}})["machine"]
        self.assertEqual([machine[k] for k in core.MACHINE_KEYS], [1000.0, 10000.0, 1000.0])
        mill = core.make_tool("flat", 3)["cutting"]  # (21220 rpm, 1020 mm/min)
        fits = core.fit_machine(mill, machine)
        self.assertEqual(fits["spindle_speed"], 10000.0)
        bite = mill["cutting_feed"] / mill["spindle_speed"]  # (each tooth keeps its bite)
        self.assertAlmostEqual(fits["cutting_feed"] / fits["spindle_speed"], bite, delta=bite / 20)
        self.assertEqual(core.machine_problems(fits, machine), [])
        self.assertEqual(len(core.machine_problems(dict(mill, cutting_feed=1200.0), machine)), 2)
        slow = dict(machine, max_feed=300.0)  # the feed is the limit: the spindle comes down too
        fits = core.fit_machine(mill, slow)
        self.assertLessEqual(fits["cutting_feed"], 300.0)
        self.assertLess(fits["spindle_speed"], 7000.0)
        quick = core.setup_options({"machine": {"kind": "router"}})["machine"]
        fits = core.fit_machine(core.make_tool("drill", 6)["cutting"], quick)
        self.assertEqual(fits["spindle_speed"], 10000.0)  # (its slowest)
        self.assertEqual(core.fit_machine(mill, core.setup_options()["machine"]), mill)
        self.assertEqual(core.machine_problems(mill, None), [])
        wrong = {"machine": {"kind": "mill", "min_spindle": 9000}}
        self.assertRaises(core.CamError, core.setup_options, wrong)

    def test_engrave_carves_with_a_chamfer_mill(self):
        carve = self.options("engrave", "chamfer")
        self.assertTrue(core.v_carve("engrave", carve))
        self.assertNotIn("tolerance", core.unused_fields("engrave", carve))
        line = self.options("engrave", "chamfer", passes={"v_carve": False})
        self.assertIn("tolerance", core.unused_fields("engrave", line))
        ball = self.options("engrave", "ball")  # (no V bit: along the lines, as asked)
        self.assertFalse(core.v_carve("engrave", ball))
        asked = self.options("engrave", "ball", passes={"v_carve": True})
        said = " ".join(core.op_problems("engrave", asked, {"edges": 1}))
        self.assertIn("V-Carve needs a chamfer mill", said)

    def test_the_tolerance_reaches_the_engine(self):
        for kind in core.TOLERANCE_KINDS:
            tools = core.OPERATIONS[kind]["tools"]
            options = self.options(kind, tools[0], passes={"tolerance": 0.05})
            part = core.engine_plan(kind, options, self.env())[0]
            self.assertEqual(part["tolerance"], 0.05, kind)
        adaptive = self.options("adaptive2d", passes={"tolerance": 0.05})
        self.assertEqual(
            core.engine_plan("adaptive2d", adaptive, self.env())[0]["props"]["Tolerance"], 0.05
        )
        for kind in ("parallel", "contour3d"):
            options = self.options(kind, "ball", passes={"tolerance": 0.05})
            props = core.engine_plan(kind, options, self.env())[0]["props"]
            self.assertEqual(props["LinearDeflection"], 0.05, kind)
        drill = core.engine_plan("drill", self.options("drill", "drill"), self.env())[0]
        self.assertNotIn("tolerance", drill)
        # Fusion's own defaults: 0.01 mm, roughing (adaptive) 0.1 mm
        self.assertEqual(core.op_options("contour2d")["passes"]["tolerance"], 0.01)
        self.assertEqual(core.op_options("adaptive2d")["passes"]["tolerance"], 0.1)
        self.assertEqual(core.op_options("adaptive3d")["passes"]["tolerance"], 0.1)

    def test_3d_contour_scans_round_the_part_and_steps_down(self):
        # (0.1.0-beta.4.0.3) FreeCAD's Waterline found no wall on a block with 2 mm of stock
        # at its sides, its grid left up to 1 mm on the walls, and it cut the whole wall in
        # one pass at the bottom: the engine now scans further out, finer, at every depth
        self.assertEqual(core.waterline_margin(6), 11.0)
        self.assertGreater(core.waterline_margin(10), 10 + 1)  # (measured: from 11 mm)
        self.assertEqual(core.waterline_sample(6), 0.25)
        self.assertEqual(core.waterline_sample(1), 0.1)  # never finer: the time
        self.assertEqual(core.waterline_sample(20), 0.5)
        for tool in ("flat", "ball", "bull"):
            options = self.options("contour3d", tool)
            part = core.engine_plan("contour3d", options, self.env())[0]
            d = options["tool"]["diameter"]
            self.assertEqual(part["scan_margin"], core.waterline_margin(d), tool)
            self.assertEqual(part["props"]["SampleInterval"], core.waterline_sample(d), tool)
            self.assertEqual(part["props"]["LayerMode"], "Multi-pass", tool)
            self.assertEqual(part["props"]["Algorithm"], "OCL Dropcutter")
            self.assertEqual(part["props"]["BoundBox"], "Stock")
        single = self.options("contour3d", passes={"multiple_depths": False})
        props = core.engine_plan("contour3d", single, self.env())[0]["props"]
        self.assertEqual(props["LayerMode"], "Single-pass")
        # only 3D Contour's engine scans wider
        for kind in ("parallel", "pocket3d"):
            info = core.OPERATIONS[kind]
            plan = core.engine_plan(kind, self.options(kind, info["tools"][0]), self.env())
            self.assertNotIn("scan_margin", plan[0], kind)

    def test_a_tolerance_or_feed_out_of_range_is_refused(self):
        picks = {"faces": 1}
        wide = self.options("contour2d", passes={"tolerance": 5.0})
        self.assertIn(
            "Tolerance is between 0.001 and 1 mm", core.op_problems("contour2d", wide, picks)[0]
        )
        zero = self.options("contour2d", passes={"tolerance": 0.0001})
        self.assertTrue(core.op_problems("contour2d", zero, picks))
        no_lead = self.options("contour2d", feeds={"leadin_feed": 0})
        self.assertIn("Lead-In Feedrate", core.op_problems("contour2d", no_lead, picks)[0])
        no_ramp = self.options("adaptive2d", feeds={"ramp_feed": 0})
        self.assertIn("Ramp Feedrate", core.op_problems("adaptive2d", no_ramp, picks)[0])
        # a feed the operation does not use is not checked
        unused = self.options("drill", "drill", feeds={"ramp_feed": 0, "leadin_feed": 0})
        self.assertEqual(core.op_problems("drill", unused, {"holes": 1}), [])
        # nor a tolerance it has no use for
        loose = self.options("drill", "drill", passes={"tolerance": 9})
        self.assertEqual(core.op_problems("drill", loose, {"holes": 1}), [])

    def test_the_feeds_reach_the_plan(self):
        ramped = self.options("pocket2d")  # (its default Ramp Type is Helix)
        part = core.engine_plan("pocket2d", ramped, self.env())[0]
        self.assertEqual(part["dressups"], [])
        self.assertEqual(
            (part["link"]["ramp"]["kind"], part["link"]["ramp"]["feed"]), ("helix", 90)
        )
        slot = core.engine_plan("slot", self.options("slot"), self.env())[0]
        self.assertEqual((slot["ramped"]["kind"], slot["ramped"]["feed"]), ("zigzag", 90.0))
        contour = core.engine_plan("contour2d", self.options("contour2d"), self.env())[0]
        self.assertEqual(contour["leads"]["lead_feed"], 150.0)
        self.assertNotIn("ramp_feed", contour)
        typed = self.options("contour2d", feeds={"leadin_feed": 240})
        leads = core.engine_plan("contour2d", typed, self.env())[0]["leads"]
        self.assertEqual(leads["lead_feed"], 240.0)
        # with a ramp too: the ramp at the lead's start, at the Ramp Feedrate
        ramped = self.options("contour2d", linking={"ramp": "profile"})
        part = core.engine_plan("contour2d", ramped, self.env())[0]
        self.assertEqual(part["dressups"], [])
        self.assertEqual((part["leads"]["lead_feed"], part["leads"]["ramp"]["feed"]), (150.0, 90.0))
        adaptive = core.engine_plan("adaptive2d", self.options("adaptive2d"), self.env())[0]
        self.assertEqual(adaptive["ramp_feed"], 90.0)

    # a contour as FreeCAD's engine writes it (mm and mm/s): plunge, around a 10 x 10 square
    BASE = "\n".join(
        (
            "G0 Z5.000000",
            "G0 X10.000000 Y0.000000",
            "G1 F3.333333 Z-2.000000",
            "G1 F10.000000 X10.000000 Y10.000000 Z-2.000000",
            "G1 F10.000000 X0.000000 Y10.000000 Z-2.000000",
            "G1 F10.000000 X0.000000 Y0.000000 Z-2.000000",
            "G1 F10.000000 X10.000000 Y0.000000 Z-2.000000",
            "G0 Z5.000000",
        )
    )
    # the same with a lead-in arc from (13, -3) and a lead-out arc to (13, 3)
    LEADS = "\n".join(
        (
            "G0 Z5.000000",
            "G0 X13.000000 Y-3.000000",
            "G1 F3.333333 Z-2.000000",
            "G3 F10.000000 I0.000000 J3.000000 X10.000000 Y0.000000 Z-2.000000",
            "G1 F10.000000 X10.000000 Y10.000000 Z-2.000000",
            "G1 X0.000000 Y10.000000 Z-2.000000",
            "G1 F10.000000 X0.000000 Y0.000000 Z-2.000000",
            "G1 F10.000000 X10.000000 Y0.000000 Z-2.000000",
            "G3 F10.000000 I3.000000 J0.000000 X13.000000 Y3.000000 Z-2.000000",
            "G0 Z5.000000",
        )
    )

    def feeds(self, text):
        return [
            (seg["kind"], round(seg["feed"], 3))
            for seg in core.moves(core.parse_gcode(text), feed_scale=60.0)
            if seg["feed"] is not None
        ]

    def test_the_lead_in_feedrate_is_written_onto_the_lead_in_only(self):
        text, counts = core.with_feeds(self.LEADS, leadin=2.5, before_leads=self.BASE)
        self.assertEqual(counts, {"ramp": 0, "leadin": 1})
        lines = text.splitlines()
        self.assertEqual(
            lines[3], "G3 I0.000000 J3.000000 X10.000000 Y0.000000 Z-2.000000 F2.500000"
        )
        # the plunge keeps the plunge feed, the contour and the lead-out the cutting feed
        self.assertEqual(lines[2], "G1 F3.333333 Z-2.000000")
        self.assertEqual(
            self.feeds(text),
            [("plunge", 200.0), ("cut", 150.0)] + [("cut", 600.0)] * 5,
        )
        # (the line after the lead-in had no feed of its own: it gets the cutting feed back)
        self.assertEqual(lines[5], "G1 X0.000000 Y10.000000 Z-2.000000")
        self.assertEqual(lines[4], "G1 F10.000000 X10.000000 Y10.000000 Z-2.000000")
        # nothing else changed
        self.assertEqual(
            lines[:2] + lines[6:], self.LEADS.splitlines()[:2] + self.LEADS.splitlines()[6:]
        )

    def test_a_move_without_its_own_feed_after_a_changed_one_gets_its_feed_back(self):
        leads = self.LEADS.replace(
            "G1 F10.000000 X10.000000 Y10.000000 Z-2.000000", "G1 X10.000000 Y10.000000 Z-2.000000"
        )
        text, _counts = core.with_feeds(leads, leadin=2.5, before_leads=self.BASE)
        self.assertEqual(text.splitlines()[4], "G1 X10.000000 Y10.000000 Z-2.000000 F10.000000")
        self.assertEqual(self.feeds(text)[1:3], [("cut", 150.0), ("cut", 600.0)])

    def test_the_same_feed_changes_nothing_and_no_base_changes_nothing(self):
        text, counts = core.with_feeds(self.LEADS, leadin=10.0, before_leads=self.BASE)
        self.assertEqual(text, self.LEADS)
        self.assertEqual(counts["leadin"], 1)
        self.assertEqual(
            core.with_feeds(self.LEADS, leadin=2.5), (self.LEADS, {"ramp": 0, "leadin": 0})
        )
        self.assertEqual(core.with_feeds(self.LEADS), (self.LEADS, {"ramp": 0, "leadin": 0}))

    def test_the_ramp_feedrate_is_written_onto_the_moves_that_go_down_sideways(self):
        helix = "\n".join(
            (
                "G0 Z5.000000",
                "G0 X2.000000 Y0.000000 Z5.000000",
                "G1 F3.333333 X2.000000 Y0.000000 Z0.000000",
                "G1 X0.000000 Y2.000000 Z-0.500000 F3.333333",
                "G1 X-2.000000 Y0.000000 Z-1.000000 F3.333333",
                "G2 I2.000000 J0.000000 X-2.000000 Y0.000000 Z-2.000000 F3.333333",
                "G1 X5.000000 Y0.000000 Z-2.000000 F10.000000",
                "G1 X5.000000 Y0.000000 Z-1.000000 F3.333333",
                "G0 Z5.000000",
            )
        )
        text, counts = core.with_feeds(helix, ramp=1.5)
        self.assertEqual(counts, {"ramp": 3, "leadin": 0})
        self.assertEqual(
            [feed for _kind, feed in self.feeds(text)], [200.0, 90.0, 90.0, 90.0, 600.0, 200.0]
        )
        # (a full turn of a helix as one arc ends over where it started: still a ramp; the
        # straight plunge before and the lift after are not)
        self.assertTrue(text.splitlines()[5].endswith("F1.500000"))
        self.assertEqual(text.splitlines()[2], helix.splitlines()[2])
        self.assertEqual(text.splitlines()[7], helix.splitlines()[7])


class TabsAtPointsAndPrecedingStock(unittest.TestCase):
    """What the book's two CAM projects need beyond the first build: tabs at clicked points
    and the second setup's stock From preceding setup."""

    def options(self, **tabs):
        tabs.setdefault("on", True)
        return core.op_options(
            "contour2d", {"tool": core.make_tool("flat", 6.0), "geometry": {"tabs": tabs}}
        )

    def env(self, **more):
        heights = {"clearance": 15.0, "retract": 5.0, "feed": 5.0, "top": 0.0, "bottom": -6.0}
        env = {"heights": heights, "parts": [{"base": [[0, ["Face1"]]]}]}
        env.update(more)
        return env

    def test_positioning_at_points_is_offered(self):
        self.assertEqual([k for k, _t in core.TAB_POSITIONING], ["distance", "count", "points"])
        self.assertEqual(dict(core.TAB_POSITIONING)["points"], "At points")
        self.assertEqual(core.op_options("contour2d")["geometry"]["tabs"]["points"], [])
        with self.assertRaises(core.CamError):
            self.options(positioning="somewhere")

    def test_points_are_kept_as_three_numbers(self):
        got = self.options(positioning="points", points=[[1, 2, 3], (4, 5)])
        self.assertEqual(got["geometry"]["tabs"]["points"], [[1.0, 2.0, 3.0], [4.0, 5.0, 0.0]])
        for bad in ([["a", 1, 2]], [[1]], [[1, 2, 3, 4]], [[float("nan"), 0, 0]]):
            with self.assertRaises(core.CamError):
                self.options(positioning="points", points=bad)

    def test_without_a_point_it_says_what_to_do(self):
        said = core.op_problems("contour2d", self.options(positioning="points"), {"faces": 1})
        self.assertEqual(len(said), 1)
        self.assertIn("click on the contour where each tab goes", said[0])
        ready = self.options(positioning="points", points=[[5, 0, 0]])
        self.assertEqual(core.op_problems("contour2d", ready, {"faces": 1}), [])
        # (the points are only asked for when tabs are on and placed at points)
        off = self.options(on=False, positioning="points")
        self.assertEqual(core.op_problems("contour2d", off, {"faces": 1}), [])

    def test_the_points_reach_the_plan_in_setup_coordinates(self):
        options = self.options(positioning="points", points=[[60, 0, 15]])
        plan = core.engine_plan("contour2d", options, self.env(tab_points=[[-40.0, -60.0]]))
        tags = plan[0]["dressups"][0]
        self.assertEqual(tags["module"], "Tags")
        self.assertEqual(tags["tabs"]["positioning"], "points")
        self.assertEqual(tags["tabs"]["points"], [[-40.0, -60.0]])
        # a click on the model's edge is the tool's radius (and 1 mm) from the toolpath
        self.assertEqual(tags["tabs"]["reach"], 4.0)
        counted = core.engine_plan("contour2d", self.options(positioning="count"), self.env())
        self.assertEqual(counted[0]["dressups"][0]["tabs"]["points"], [])

    def test_stock_from_the_preceding_setup_is_a_mode(self):
        modes = {k: (title, built) for k, title, built, _why in core.STOCK_MODES}
        self.assertEqual(modes["preceding"], ("From preceding setup", True))
        opts = core.setup_options({"stock": {"mode": "preceding"}})
        self.assertEqual(opts["stock"]["mode"], "preceding")
        # it has no box of its own: manufacture.Frame takes the preceding setup's block
        with self.assertRaises(core.CamError):
            core.stock_box(MODEL, opts["stock"])


class RoundStock(unittest.TestCase):
    """Before: Relative / Fixed size cylinder were greyed ("round stock is for turning");
    Fusion mills round bar stock too."""

    def test_relative_cylinder(self):
        stock = core.setup_options(
            {"stock": {"mode": "rel_cylinder", "side": 2, "top": 1, "bottom": 0}}
        )["stock"]
        cx, cy, r, z0, z1 = core.stock_cylinder([0, 0, -10, 40, 30, 0], stock)
        self.assertEqual((cx, cy), (20.0, 15.0))
        self.assertAlmostEqual(r, 25.0 + 2.0)  # (half the 40 x 30 diagonal, and the side offset)
        self.assertEqual((z0, z1), (-10.0, 1.0))
        self.assertEqual(
            core.stock_box([0, 0, -10, 40, 30, 0], stock), [-7.0, -12.0, -10.0, 47.0, 42.0, 1.0]
        )
        # the model's own reach (a round part) instead of its box's corners
        self.assertAlmostEqual(core.stock_cylinder([0, 0, -10, 40, 30, 0], stock, 20.0)[2], 22.0)

    def test_fixed_cylinder(self):
        stock = core.setup_options(
            {
                "stock": {
                    "mode": "fix_cylinder",
                    "diameter": 60,
                    "height": 14,
                    "z_position": "max",
                    "z_offset": 1,
                }
            }
        )["stock"]
        self.assertEqual(
            core.stock_cylinder([0, 0, -10, 40, 30, 0], stock), (20.0, 15.0, 30.0, -13.0, 1.0)
        )
        modes = {k: built for k, _t, built, _why in core.STOCK_MODES}
        self.assertTrue(modes["rel_cylinder"] and modes["fix_cylinder"])


class RoundStockAlongXAndTubes(unittest.TestCase):
    """Before: round stock stood along the setup's Z only, and Fixed size tube was not there."""

    def test_along_x(self):
        stock = core.setup_options(
            {"stock": {"mode": "rel_cylinder", "axis": "x", "side": 2, "top": 3, "bottom": 1}}
        )["stock"]
        r = core.round_stock([0, 0, -10, 40, 30, 0], stock, reach=12.0)
        self.assertEqual(r["axis"], 0)
        self.assertEqual((r["lo"], r["hi"], r["radius"]), (-1.0, 43.0, 14.0))
        self.assertEqual(core.round_box(r), [-1.0, 1.0, -19.0, 43.0, 29.0, 9.0])

    def test_tube(self):
        stock = core.setup_options(
            {"stock": {"mode": "fix_tube", "diameter": 66, "inner_diameter": 26, "height": 12}}
        )["stock"]
        r = core.round_stock([-30, -30, -11, 30, 30, -1], stock)
        self.assertEqual((r["radius"], r["inner"], r["lo"], r["hi"]), (33.0, 13.0, -12.0, 0.0))
        with self.assertRaises(core.CamError):
            core.setup_options(
                {"stock": {"mode": "fix_tube", "diameter": 20, "inner_diameter": 30}}
            )
        with self.assertRaises(core.CamError):
            core.setup_options({"stock": {"mode": "rel_cylinder", "axis": "w"}})


class Paths(unittest.TestCase):
    def test_parse_keeps_commands_parameters_and_lines(self):
        got = core.parse_gcode("(a comment)\nN10 G0 X1 Y-2.5 ; go\nG1 Z-1 F100\nX5\n%\nM3 S1000\n")
        self.assertEqual(got[0], ("G0", {"X": 1.0, "Y": -2.5}, 2))
        self.assertEqual(got[1], ("G1", {"Z": -1.0, "F": 100.0}, 3))
        self.assertEqual(got[2], ("", {"X": 5.0}, 4))
        self.assertEqual(got[3], ("M3", {"S": 1000.0}, 6))
        self.assertEqual(
            core.strip_comment("G91 G0 G43 Z-[#[2000+#4120]] H#4120"), "G91 G0 G43 Z-  H#4120"
        )

    def moves(self, text, **kw):
        return core.moves(core.parse_gcode(text), **kw)

    def test_lines_and_kinds(self):
        segs = self.moves("G0 Z5\nG0 X0 Y0\nG1 Z-1 F60\nG1 X10 F120\nG1 X20 Z-2\nG1 Z5\nX30\n")
        self.assertEqual([s["kind"] for s in segs], ["plunge", "cut", "lead", "lead", "cut"])
        self.assertEqual(segs[1]["points"], [(0.0, 0.0, -1.0), (10.0, 0.0, -1.0)])
        self.assertEqual(segs[1]["feed"], 120.0)
        stats = core.path_stats(segs, rapid_rate=6000)
        self.assertAlmostEqual(stats["cut_length"], 6 + 10 + math.sqrt(101) + 7 + 10, places=3)
        self.assertEqual(stats["min_cut_z"], -2.0)
        self.assertEqual(stats["bounds"], [0, 0, -2, 30, 0, 5])

    def test_moves_before_the_place_is_known_are_left_out(self):
        segs = self.moves("G0 Z5\nG1 X1 F60\n")
        self.assertEqual(segs, [])

    def test_an_arc_has_its_own_length(self):
        segs = self.moves("G0 X3 Y0 Z0\nG3 X0 Y3 I-3 J0 F60\nG2 X0 Y3 Z-1 I0 J-3 F60\n")
        self.assertAlmostEqual(segs[0]["length"], 1.5 * math.pi, places=9)
        self.assertEqual(segs[0]["kind"], "cut")
        self.assertAlmostEqual(segs[0]["points"][-1][1], 3.0)
        for x, y, _z in segs[0]["points"]:
            self.assertAlmostEqual(math.hypot(x, y), 3.0, places=6)
        self.assertEqual(segs[1]["kind"], "lead")  # a full turn going down: a helix
        self.assertAlmostEqual(segs[1]["length"], math.hypot(6 * math.pi, 1.0), places=9)

    def test_feeds_of_freecads_own_paths_are_per_second(self):
        segs = self.moves("G0 X0 Y0 Z0\nG1 X10 F5\n", feed_scale=60.0)
        self.assertEqual(segs[0]["feed"], 300.0)
        self.assertAlmostEqual(core.path_stats(segs)["time_s"], 2.0)

    def test_drilling_cycles_become_moves(self):
        text = "G0 Z5\nG98\nG0 X1 Y1\nG81 X1 Y1 Z-10 R2 F60\nG81 X5 Y1 Z-10 R2\nG80\nG0 Z5\n"
        segs = self.moves(text)
        kinds = [s["kind"] for s in segs]
        self.assertEqual(kinds, ["rapid", "plunge", "rapid", "rapid", "rapid", "plunge", "rapid"])
        self.assertEqual(segs[1]["points"], [(1.0, 1.0, 2.0), (1.0, 1.0, -10.0)])
        self.assertEqual(segs[2]["points"][-1], (1.0, 1.0, 5.0))  # G98: back to where it started
        self.assertAlmostEqual(core.path_stats(segs)["cut_length"], 24.0)
        peck = self.moves("G0 X0 Y0 Z5\nG99\nG83 X0 Y0 Z-6 R1 Q3 F60\n")
        plunges = [s for s in peck if s["kind"] == "plunge"]
        self.assertEqual(len(plunges), 3)
        self.assertEqual(peck[-1]["points"][-1], (0.0, 0.0, 1.0))  # G99: back to R
        dwell = self.moves("G0 X0 Y0 Z5\nG82 X0 Y0 Z-1 R1 P2 F60\n")
        self.assertAlmostEqual(
            core.path_stats(dwell)["time_s"], 2.0 + 2.0 + 60 * 10 / 5000.0, places=2
        )

    def test_clearance_moves_are_added_around_a_path(self):
        out = core.with_clearance("G0 Z5\nG1 X1 F1\n", 15.0, 5.0)
        self.assertEqual(out.splitlines()[0], "G0 Z15.000000")
        self.assertEqual(out.splitlines()[-1], "G0 Z15.000000")
        self.assertEqual(core.with_clearance("G0 Z5\n", 5.0, 5.0), "G0 Z5\n")
        self.assertEqual(core.with_clearance("", 15.0, 5.0), "")

    def test_time_text(self):
        self.assertEqual(core.time_text(75), "1:15")
        self.assertEqual(core.time_text(3725), "1:02:05")


GOOD = """(Program 1001)
G17 G90
G21
G54
M3 S12000
G0 Z15.000
G0 X0.000 Y0.000
G0 Z5.000
G1 Z-3.000 F200.000
G1 X50.000 F600.000
G2 X50.000 Y10.000 I0 J5
G0 Z15.000
M5
M2
"""


class Checker(unittest.TestCase):
    EXPECT = {"units": "mm", "min_z": -3.0, "safe_z": 0.0, "bounds": [0, 0, 60, 10]}

    def test_a_good_program_passes(self):
        got = core.check_gcode(GOOD, self.EXPECT)
        self.assertEqual(got["problems"], [])
        self.assertEqual(got["notes"], [])
        self.assertEqual((got["units"], got["min_z"], got["max_z"]), ("mm", -3.0, 15.0))
        self.assertEqual(got["bounds"], [0.0, 0.0, 50.0, 10.0])
        self.assertTrue(got["ended"])

    def problems(self, text, expect=None):
        return core.check_gcode(text, self.EXPECT if expect is None else expect)["problems"]

    def test_units(self):
        self.assertIn("before the units are set", self.problems(GOOD.replace("G21\n", ""))[0])
        self.assertIn("in mm but in was asked", self.problems(GOOD, {"units": "in"})[0])

    def test_spindle_and_feed(self):
        said = self.problems(GOOD.replace("M3 S12000\n", ""))
        self.assertIn("before the spindle is turned on", said[0])
        said = self.problems(GOOD.replace("M3 S12000", "M3"))
        self.assertIn("without a speed", said[0])
        said = self.problems(GOOD.replace(" F200.000", "").replace(" F600.000", ""))
        self.assertIn("before a feedrate", said[0])
        said = self.problems(GOOD.replace("M5\n", ""))
        self.assertIn("never stopped", said[0])

    def test_depth_bounds_and_rapids(self):
        self.assertIn(
            "below the lowest height", self.problems(GOOD.replace("Z-3.000", "Z-3.500"))[0]
        )
        self.assertIn(
            "outside the area", self.problems(GOOD.replace("X50.000 F600", "X70.000 F600"))[0]
        )
        crash = GOOD.replace("G1 X50.000 F600.000", "G0 X50.000")
        self.assertIn("sideways at rapid speed at Z -3", self.problems(crash)[0])
        kept = core.check_gcode(crash, dict(self.EXPECT, stay_down=True))
        self.assertEqual(kept["problems"], [])
        self.assertIn("Keep Tool Down", kept["notes"][0])

    def test_machine_moves_and_mode_words_are_not_followed(self):
        fanuc = GOOD.replace("G54\n", "G53 G00 G17\nG28 G91 Z0\nG90\n")
        self.assertEqual(self.problems(fanuc), [])
        self.assertEqual(self.problems("G21\nM30\n"), ["The program has no moves."])

    def test_an_end_word_is_a_note(self):
        got = core.check_gcode(GOOD.replace("M2\n", ""), self.EXPECT)
        self.assertEqual(got["problems"], [])
        self.assertIn("no end word", got["notes"][0])

    def test_drilling_cycles_count_for_the_depth(self):
        text = "G21\nG90\nM3 S3000\nG0 Z5\nG0 X1 Y1\nG81 X1 Y1 Z-12 R2 F100\nG80\nG0 Z5\nM5\nM30\n"
        got = core.check_gcode(text, {"min_z": -11.0})
        self.assertIn("below the lowest height", got["problems"][0])
        self.assertEqual(got["min_z"], -12.0)


class Posts(unittest.TestCase):
    def test_every_post_has_a_name_and_an_extension(self):
        self.assertIn(core.DEFAULT_POST, core.POSTS)
        for name, (title, ext, what) in core.POSTS.items():
            self.assertTrue(title and ext.startswith(".") and what, name)
        self.assertFalse(set(core.POSTS) & set(core.POSTS_LEFT_OUT))

    def test_file_names_and_arguments(self):
        self.assertEqual(core.post_file_name("1001", "grbl"), "1001.nc")
        self.assertEqual(core.post_file_name("my part/2", "linuxcnc"), "my_part_2.ngc")
        self.assertEqual(core.post_args("grbl"), "--no-show-editor")
        self.assertIn("--inches", core.post_args("grbl", "in"))


class Sheet(unittest.TestCase):
    def test_the_setup_sheet_lists_tools_and_operations(self):
        data = {
            "design": "Plate <1>",
            "setup": "Setup1",
            "program": "1001",
            "stock": [104, 64, 11],
            "model": [100, 60, 10],
            "tools": [
                {"number": 1, "name": "6 mm flat end mill", "type": "Flat end mill", "diameter": 6}
            ],
            "operations": [
                {
                    "label": "Face1",
                    "strategy": "Face",
                    "tool": "#1",
                    "time_s": 75,
                    "cut_length": 100,
                    "min_z": -1,
                },
                {
                    "label": "Drill1",
                    "strategy": "Drill",
                    "tool": "#2",
                    "time_s": 15,
                    "state": "Needs regenerating",
                },
            ],
        }
        page = core.setup_sheet_html(data)
        self.assertIn("Plate &lt;1&gt;", page)
        self.assertIn("104 x 64 x 11 mm", page)
        self.assertIn("<td>Face1</td>", page)
        self.assertIn("1:30", page)  # the total machining time
        self.assertIn("Needs regenerating", page)
        self.assertIn(core.SAFETY_NOTE.split(":")[0], page)


class Browser(unittest.TestCase):
    def test_the_tree_and_its_menus(self):
        setups = [
            {
                "name": "CamSetup",
                "label": "Setup1",
                "state": "valid",
                "operations": [
                    {
                        "name": "CamOp",
                        "label": "Face1",
                        "kind": "face",
                        "state": "valid",
                        "tool_number": 1,
                    },
                    {
                        "name": "CamOp001",
                        "label": "Drill1",
                        "kind": "drill",
                        "state": "stale",
                        "tool_number": 3,
                    },
                    {"name": "CamOp002", "label": "Bore1", "kind": "bore", "state": "suppressed"},
                ],
            }
        ]
        tree = core.tree_nodes("Plate", "mm", setups, node=node)
        self.assertEqual(tree["kind"], "sim_cam_document")
        setup = tree["children"][-1]["children"][0]
        self.assertEqual(setup["kind"], "sim_cam_setup")
        rows = setup["children"]
        self.assertEqual([r["label"] for r in rows], ["[T1] Face1", "[T3] Drill1", "Bore1"])
        self.assertEqual([r["status"] for r in rows], ["ok", "warning", "suppressed"])
        self.assertEqual(rows[1]["icon"], "cam_drill")
        self.assertIn("Needs regenerating", rows[1]["tip"])
        self.assertIn("Generate", core.menu_for(rows[0]))
        self.assertIn("Unsuppress", core.menu_for(rows[2]))
        self.assertNotIn("Suppress", core.menu_for(rows[2]))
        self.assertEqual(core.menu_for(setup)[0], "Edit")
        # NC Programs: a folder of their own after the setups, only when there is one
        programs = [{"name": "CamNCProgram", "label": "NC Program1", "tip": "1001.nc"}]
        tree = core.tree_nodes("Plate", "mm", setups, node=node, programs=programs)
        folder = tree["children"][-1]
        self.assertEqual((folder["kind"], folder["label"]), ("sim_cam_programs", "NC Programs"))
        row = folder["children"][0]
        self.assertEqual((row["kind"], row["label"]), ("sim_cam_program", "NC Program1"))
        self.assertEqual(core.menu_for(row)[:2], ["Edit", "Post"])
        self.assertEqual(
            core.tree_nodes("Plate", "mm", setups, node=node)["children"][-1]["kind"],
            "sim_cam_setups",
        )

    def test_nc_program_settings(self):
        opts = core.nc_options({"name": " 2001 ", "post": "linuxcnc"})
        self.assertEqual((opts["name"], opts["units"], opts["operations"]), ("2001", "mm", []))
        self.assertEqual(core.nc_file_name(opts), "2001.ngc")
        self.assertEqual(core.nc_file_name(dict(opts, file="side a")), "side a.ngc")
        self.assertEqual(core.nc_file_name(dict(opts, file="a/b.tap")), "a_b.tap")
        for bad in ({"name": ""}, {"post": "nowhere"}, {"units": "cm"}):
            with self.assertRaises(core.CamError):
                core.nc_options(bad)


@unittest.skipIf(sim.np is None, "numpy is not installed")
class Simulation(unittest.TestCase):
    BOX = [0.0, 0.0, -10.0, 40.0, 20.0, 0.0]

    def test_the_tools_shapes(self):
        flat = core.make_tool("flat", 6.0)
        ball = core.make_tool("ball", 6.0)
        drill = core.make_tool("drill", 6.0, tip_angle=90.0)
        self.assertEqual(sim.tool_profile(flat, 2.9), 0.0)
        self.assertIsNone(sim.tool_profile(flat, 3.1))
        self.assertAlmostEqual(sim.tool_profile(ball, 3.0), 3.0)
        self.assertAlmostEqual(sim.tool_profile(drill, 2.0), 2.0)

    def test_a_slot_takes_its_volume_away(self):
        stock = sim.Stock(self.BOX, cell=0.25)
        self.assertAlmostEqual(stock.volume(), 40 * 20 * 10, delta=1.0)
        stock.set_tool(core.make_tool("flat", 6.0))
        stock.cut((10.0, 10.0, -2.0), (30.0, 10.0, -2.0))
        removed = stock.start_volume() - stock.volume()
        want = (20 * 6 + math.pi * 9) * 2  # a 20 mm slot with round ends, 2 mm deep
        self.assertAlmostEqual(removed, want, delta=0.04 * want)
        self.assertAlmostEqual(stock.heights.min(), -2.0)

    def test_cutting_never_goes_below_the_stock(self):
        stock = sim.Stock(self.BOX, cell=0.5)
        stock.set_tool(core.make_tool("flat", 6.0))
        stock.stamp(20.0, 10.0, -30.0)
        self.assertEqual(stock.heights.min(), -10.0)

    def playback(self, text):
        segs = core.moves(core.parse_gcode(text))
        ops = [{"label": "Op", "tool": core.make_tool("flat", 6.0), "segments": segs}]
        return sim.Playback(self.BOX, ops, rapid_rate=6000.0, cell=0.25)

    def test_playback_cuts_in_machining_time(self):
        play = self.playback("G0 X10 Y10 Z5\nG1 Z-2 F60\nG1 X30 F120\nG0 Z5\n")
        self.assertAlmostEqual(play.total, 7.0 + 10.0 + 0.07, places=2)
        self.assertEqual(play.statistics()["removed"], 0.0)
        play.advance(7.0)
        self.assertAlmostEqual(play.position[2], -2.0, places=6)
        half = play.advance(5.0)
        self.assertAlmostEqual(half[0], 20.0, places=6)
        mid = play.statistics()["removed"]
        play.finish()
        self.assertTrue(play.done())
        self.assertGreater(play.statistics()["removed"], mid)
        self.assertEqual(play.collisions, [])
        self.assertAlmostEqual(play.progress(), 1.0)
        back = play.seek(7.0)
        self.assertAlmostEqual(back[0], 10.0)
        self.assertLess(play.statistics()["removed"], mid)

    def test_a_rapid_into_the_stock_is_flagged(self):
        play = self.playback("G0 X10 Y10 Z5\nG0 Z-2\nG1 X30 F120\nG0 X10\nG0 Z5\n")
        play.finish()
        self.assertEqual(len(play.collisions), 1)
        self.assertEqual(play.collisions[0]["line"], 2)
        self.assertAlmostEqual(play.collisions[0]["depth"], 2.0, places=3)

    def test_stepping_move_by_move(self):
        play = self.playback("G0 X10 Y10 Z5\nG1 Z-2 F60\nG1 X30 F120\nG0 Z5\n")
        play.step_moves(1)
        self.assertEqual(play.position, (10.0, 10.0, -2.0))
        play.step_moves(5)
        self.assertTrue(play.done())


class InInches(unittest.TestCase):
    """A design in inches starts with round numbers of inches, not with 0.394 in and
    23.62 in/min (10 mm and 600 mm/min)."""

    def round(self, mm, what):
        size = mm / 25.4
        near = min(abs(size * n - round(size * n)) / n for n in (1000.0, 64.0, 10000.0))
        self.assertLess(near, 1e-6, "%s: %.5f in" % (what, size))

    def test_heights_and_passes(self):
        for kind in core.OPERATIONS:
            made = core.op_options(kind, None, "in")
            offsets = {key: made["heights"][key]["offset"] / 25.4 for key in core.HEIGHT_KEYS}
            self.assertAlmostEqual(offsets["clearance"], 0.5)
            self.assertAlmostEqual(offsets["retract"], 0.25)
            self.assertAlmostEqual(offsets["feed"], 0.25)
            self.assertAlmostEqual(
                made["passes"]["tolerance"] / 25.4, 0.004 if "adaptive" in kind else 0.0004
            )
            for key, value in made["passes"].items():
                if key in core.START_LENGTHS["passes"] + ("tolerance", "pitch_diameter_offset"):
                    self.round(value, (kind, key))
            for height in made["heights"].values():
                self.round(height["offset"], kind)
            for key in core.START_LENGTHS["tabs"]:
                self.round(made["geometry"]["tabs"][key], (kind, key))
            self.assertEqual(core.op_options(kind, made), made)  # (kept as they are, read again)

    def test_what_is_given_wins_and_millimetres_stay(self):
        given = {"heights": {"retract": {"from": "stock_top", "offset": 3.0}}, "geometry": {"tabs": True}}
        made = core.op_options("contour2d", given, "in")
        self.assertEqual(made["heights"]["retract"]["offset"], 3.0)
        self.assertAlmostEqual(made["heights"]["clearance"]["offset"], 12.7)
        self.assertEqual((made["geometry"]["tabs"]["on"], made["geometry"]["tabs"]["width"]), (True, 6.35))
        self.assertEqual(core.op_options("contour2d")["heights"]["clearance"]["offset"], 10.0)
        self.assertEqual(core.op_options("contour2d", None, "cm"), core.op_options("contour2d"))
        self.assertEqual(core.setup_options()["stock"]["side"], 1.0)

    def test_the_stock_of_a_setup(self):
        stock = core.setup_options(None, "in")["stock"]
        for key in core.START_STOCK:
            self.round(stock[key], key)
        self.assertAlmostEqual(stock["side"] / 25.4, 0.04)
        self.assertAlmostEqual(stock["all"]["xn"] / 25.4, 0.04)
        self.assertAlmostEqual(stock["width"] / 25.4, 4.0)

    def test_feeds(self):
        cutting = core.no_tool("in")["cutting"]
        self.assertEqual([round(cutting[k] / 25.4, 6) for k in core.FEED_KEYS], [24, 24, 8, 12])
        self.assertEqual(core.no_tool()["cutting"]["cutting_feed"], 600.0)
        tools = core.sample_library("in")
        self.assertGreater(len(tools), 30)
        for t in tools:
            if t["type"] == "tap":  # (a tap's feed is its pitch a turn, exactly)
                self.assertAlmostEqual(
                    t["cutting"]["cutting_feed"], t["cutting"]["spindle_speed"] * t["pitch"], 2
                )
                continue
            for key in (None,) + tuple(core.STOCK_MATERIALS):
                data = core.preset_data(t, key) if key else t["cutting"]
                for feed in core.FEED_KEYS:
                    size = data[feed] / 25.4
                    self.assertAlmostEqual(size, round(size), 6, "%s %s %s" % (t["name"], key, feed))
                    self.assertGreaterEqual(size, 1.0)
                for step in ("stepdown", "stepover"):
                    self.round(data[step], (t["name"], key, step))


class HeightsInsideTheStock(unittest.TestCase):
    """The tool goes to these heights at rapid speed: below the stock's top it can break."""

    HEIGHTS = {"clearance": 5.0, "retract": 2.0, "feed": -3.0, "top": -4.0, "bottom": -9.0}

    def test_only_what_is_reached_fast(self):
        self.assertEqual(core.heights_inside("pocket2d", self.HEIGHTS, 0.0), ["feed"])
        self.assertEqual(core.heights_inside("parallel", self.HEIGHTS, 0.0), [])
        self.assertEqual(core.heights_inside("parallel", self.HEIGHTS, 3.0), ["retract"])
        self.assertEqual(core.heights_inside("pocket2d", self.HEIGHTS, -3.0), [])  # (on it)

    def test_said_in_plain_words(self):
        text = core.heights_inside_text(["feed"], self.HEIGHTS, 0.0)
        self.assertTrue(text.startswith("The Feed Height (-3 mm) is inside the stock"), text)
        self.assertIn("Raise it over the stock", text)
        text = core.heights_inside_text(["retract", "feed"], self.HEIGHTS, 4.0)
        self.assertIn("The Retract Height (2 mm) and Feed Height (-3 mm) are inside", text)
        self.assertEqual(core.heights_inside_text([], self.HEIGHTS, 0.0), "")


if __name__ == "__main__":
    unittest.main()
