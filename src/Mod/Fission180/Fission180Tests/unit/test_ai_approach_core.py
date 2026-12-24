# SPDX-License-Identifier: LGPL-2.1-or-later
"""How an AI is told to go about a job (fission180/ai/approach_core.py, wave 8 builder
ai-behaviour): plan_approach's rules on realistic requests in every workspace (Relic's "make
this mesh a solid" and "make it editable", a sheet metal bracket, a study, CAM, an animation,
a drawing...), the questions it asks and the ones it does not, the cost of big parts,
list_tools' search by goal, the guard against the same small step again and again, and the
question form for AI apps that can show one. Pure Python: no FreeCAD."""

import contextlib
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from Fission180Tests.headless import work_clock  # noqa: E402
from fission180 import simulation_core  # noqa: E402
from fission180.ai import approach_core as A  # noqa: E402
from fission180.ai import catalog  # noqa: E402


@contextlib.contextmanager
def only_study_types(*more):
    """Only the small movement studies can be solved, and these."""
    kept = simulation_core.STUDY_TYPES
    types = TOOLS["create_study"]["input_schema"]["properties"]["type"]
    holds = TOOLS["add_constraint"]["input_schema"]["properties"]["kind"]
    settings = TOOLS["study_settings"]["input_schema"]["properties"]
    known, held, set_before = types["enum"], holds["enum"], dict(settings)
    first = ("static_stress", "modal", "thermal", "thermal_stress", "buckling")
    simulation_core.STUDY_TYPES = tuple((k, t, k in first + more) for k, t, _ok in kept)
    types["enum"] = list(first + more)
    if "quasi_static" in more:  # (what the catalogue has once the type is switched on)
        holds["enum"] = list(held) + ["prescribed_translation", "prescribed_rotation"]
        settings.setdefault("friction", {"type": "number"})
    falls = "event" in more and "drop_test" not in TOOLS
    if falls:
        names = {k: {} for k in ("study", "height", "direction", "floor", "event_duration")}
        TOOLS["drop_test"] = dict(TOOLS["precheck_study"], input_schema={"properties": names})
    try:
        yield
    finally:
        simulation_core.STUDY_TYPES, types["enum"] = kept, known
        if falls:
            del TOOLS["drop_test"]
        holds["enum"] = held
        settings.clear()
        settings.update(set_before)


def _catalogue():
    out = {
        t["name"]: {
            "title": t["title"],
            "category": t["category"],
            "ribbon": t["ribbon"],
            "description": t["description"],
            "input_schema": t["input_schema"],
        }
        for t in catalog.TOOLS
    }
    # The MESH tab's tools (builder ai-mesh, wave 8) where this branch does not have them yet:
    # the routes name them, plan() leaves out what a catalogue does not have.
    for name, desc in (
        ("inspect_mesh", "A mesh body's triangles, closed or open edges."),
        ("convert_mesh", "Convert Mesh: a closed mesh body becomes a solid body."),
        ("mesh_prepare", "Repair a mesh body."),
        ("mesh_modify", "Reduce or remesh a mesh body."),
    ):
        out.setdefault(
            name,
            {
                "title": name,
                "category": "inspect",
                "ribbon": "MESH",
                "description": desc,
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "body": {"type": "string"},
                        "kind": {"type": "string"},
                        "method": {"type": "string"},
                    },
                },
            },
        )
    return out


TOOLS = _catalogue()

RELIC = {"id": "Mesh", "label": "Relic", "kind": "mesh", "triangles": 8486, "closed": True}
RELIC_FACTS = {"design": True, "units": "mm", "gui": True, "meshes": [RELIC], "solids": []}
BIG_MESH = dict(RELIC, triangles=60000)
OPEN_MESH = dict(RELIC, closed=False, label="Scan")
PLATE = {
    "id": "Body",
    "label": "Plate",
    "kind": "solid",
    "faces": 40,
    "steps": 5,
    "base": "features",
    "sheet_metal": False,
    "thin": False,
}
PLATE_FACTS = {"design": True, "units": "mm", "gui": True, "solids": [PLATE], "meshes": []}
IMPORTED = dict(PLATE, id="Body001", label="Housing", faces=120, steps=0, base="import")
SHEET = dict(PLATE, id="Bracket", label="Bracket", sheet_metal=True, faces=30)
THIN = dict(PLATE, id="Plate2", label="Cover plate", thin=True, faces=12, steps=1)
REBUILT = dict(IMPORTED, faces=3209, base="mesh")
ASSEMBLY_FACTS = {
    "design": True,
    "units": "mm",
    "gui": True,
    "components": 3,
    "joints": 2,
    "solids": [
        dict(PLATE, id="Base"),
        dict(PLATE, id="Lid", label="Lid"),
        dict(PLATE, id="Pin", label="Pin"),
    ],
}
EMPTY = {"design": True, "units": "mm", "gui": True, "solids": [], "meshes": []}
NONE = {"design": False}


def plan(request, facts=None, target=None, tools=TOOLS):
    return A.plan(request, facts, target, tools)


def route(result):
    return [r["tool"] for r in result["route"]]


def asked(result):
    return [q["id"] for q in result["ask_first"]]


def goals(result):
    return [g["id"] for g in result["goals"]]


class Relic(unittest.TestCase):
    """The case that started wave 8: an 8,486-triangle mesh, Claude refused and then copied
    every polygon; MESH > Convert Mesh did it in seconds."""

    def test_make_this_mesh_a_solid(self):
        r = plan("make this mesh a solid", RELIC_FACTS, RELIC)
        self.assertEqual(goals(r), ["mesh_to_solid"])
        steps = route(r)
        self.assertEqual(steps[0], "inspect_mesh")
        self.assertIn("convert_mesh", steps)
        convert = [s for s in r["route"] if s["tool"] == "convert_mesh"][0]
        self.assertEqual(convert["args"], {"body": "Mesh", "method": "prismatic"})
        self.assertNotIn("when", convert)
        repair = [s for s in r["route"] if s["tool"] == "mesh_prepare"][0]
        self.assertIn("when", repair)  # (closed: repair only if inspect_mesh says so)
        self.assertNotIn("create_sketch", steps)
        self.assertIn("editable", asked(r))  # (the one question that changes everything)
        self.assertTrue(any("facet by facet" in a for a in r["avoid"]))
        self.assertLess(r["cost"]["seconds"], 30)
        self.assertNotIn("say_first", r["cost"])
        self.assertEqual(r["next"]["tool"], "inspect_mesh")
        self.assertEqual(r["workspaces"][0]["tab"], "mesh")

    def test_make_it_editable(self):
        r = plan("make it editable", RELIC_FACTS, RELIC)
        self.assertEqual(goals(r), ["editable"])
        steps = route(r)
        self.assertIn("start_rebuild", steps)
        self.assertLess(steps.index("inspect_mesh"), steps.index("start_rebuild"))
        start = [s for s in r["route"] if s["tool"] == "start_rebuild"][0]
        self.assertEqual(start["args"], {"body": "Mesh"})
        self.assertLess(steps.index("describe_reference"), steps.index("compare_to_reference"))
        self.assertEqual(steps[-1], "finish_rebuild")
        self.assertIn("sizes_that_matter", asked(r))
        self.assertIn("exact_or_main", asked(r))
        self.assertTrue(any("convert_mesh" in n for n in r["notes"]))  # (the honest fallback)
        self.assertTrue(any("no plan" in n for n in r["notes"]))

    def test_said_in_other_words(self):
        for words in (
            "Turn this STL into a regular solid I can fillet",
            "convert the scan to a brep body",
            "can you make the triangles into a real CAD part",
        ):
            self.assertEqual(goals(plan(words, RELIC_FACTS, RELIC)), ["mesh_to_solid"], words)

    def test_a_mesh_in_the_design_needs_no_naming(self):
        r = plan("make this a solid", RELIC_FACTS)  # (nothing selected, the mesh not named)
        self.assertEqual(goals(r), ["mesh_to_solid"])
        self.assertEqual(r["route"][0]["args"], {"body": "Mesh"})

    def test_a_free_shape_is_a_form(self):
        """What nobody draws with lines goes to the FORM tools; what only holds one does not."""
        tools = {t["name"]: t for t in catalog.TOOLS}

        def route(request):
            return A.plan_text(A.plan(request, None, None, tools))

        for request in (
            "make me an ergonomic knife handle 110 mm long that fits this blade tang",
            "a rounded computer mouse 115 x 62 x 38, hollow, 2 mm walls, in two halves",
            "a bicycle saddle",
            "sculpt a pebble shaped soap dish",
        ):
            self.assertIn("create_form", route(request), request)
            self.assertNotIn("create_sketch", route(request), request)
        self.assertIn("shell -> construct_plane -> split_body", route("a computer mouse, hollow, in two halves"))
        for request in (
            "make me an L bracket 60 x 40 x 5 with four screw holes",
            "a mouse pad 200 x 150",
            "a stand for my ergonomic mouse",
            "a hook for a bicycle saddle",
            "a rounded box 60 x 40 x 20",
        ):
            self.assertNotIn("create_form", route(request), request)
            self.assertIn("create_sketch", route(request), request)

    def test_the_answer_is_fast(self):
        start = work_clock.start()
        for _ in range(50):
            plan("make this mesh a solid and then make it editable", RELIC_FACTS, RELIC)
        self.assertLess(work_clock.since(start) / 50, 0.05)

    def test_a_big_mesh_says_how_long_first(self):
        r = plan("make this a solid", dict(RELIC_FACTS, meshes=[BIG_MESH]), BIG_MESH)
        steps = route(r)
        self.assertIn("mesh_modify", steps)  # (reduce, offered)
        self.assertIn("say_first", r["cost"])
        self.assertTrue(any(s["tool"] == "convert_mesh" for s in r["cost"]["slow_steps"]))

    def test_a_big_mesh_is_reduced_before_a_rebuild(self):
        r = plan("rebuild it with a timeline", dict(RELIC_FACTS, meshes=[BIG_MESH]), BIG_MESH)
        reduce = [s for s in r["route"] if s["tool"] == "mesh_modify"][0]
        self.assertNotIn("when", reduce)  # (start_rebuild takes at most 10,000 triangles)
        self.assertIn("10,000", reduce["why"])

    def test_a_rebuild_going_on_carries_on(self):
        facts = dict(RELIC_FACTS, solids=[REBUILT], rebuild={"id": "Reference", "label": "Relic"})
        r = plan("make it editable", facts, REBUILT)
        steps = route(r)
        self.assertEqual(steps[0], "describe_reference")
        self.assertNotIn("start_rebuild", steps)
        slow = {s["tool"]: s["seconds"] for s in r["cost"]["slow_steps"]}
        self.assertGreater(slow["describe_reference"], 10)  # (4.0.3: 15 s at 3,209 faces)
        self.assertTrue(any("3,209 faces" in a for a in r["avoid"]))


class Design(unittest.TestCase):
    def test_imported_part_rebuild(self):
        r = plan(
            "rebuild this imported part with a timeline",
            dict(PLATE_FACTS, solids=[IMPORTED]),
            IMPORTED,
        )
        self.assertEqual(goals(r), ["editable"])
        self.assertEqual(
            [s for s in r["route"] if s["tool"] == "start_rebuild"][0]["args"], {"body": "Body001"}
        )

    def test_a_part_with_a_timeline_is_made_parametric_not_rebuilt(self):
        r = plan("make the plate parametric", PLATE_FACTS, PLATE)
        self.assertEqual(goals(r), ["editable"])
        steps = route(r)
        self.assertNotIn("start_rebuild", steps)
        self.assertIn("set_parameter", steps)
        self.assertIn("set_model_parameter", steps)

    def test_round_the_edges_is_one_step(self):
        r = plan("round the edges", PLATE_FACTS)
        self.assertEqual(goals(r), ["single"])
        self.assertTrue(r["single_step"])
        self.assertEqual(r["next"]["tool"], "fillet")
        self.assertEqual(asked(r), ["edges_and_size"])
        r = plan("round all the outside edges with 2 mm", PLATE_FACTS)
        self.assertEqual(asked(r), [])  # (the size is given)

    def test_make_it_hollow_is_a_shell_not_a_new_part(self):
        r = plan("make it hollow with 2 mm walls", PLATE_FACTS)
        self.assertEqual(goals(r), ["single"])
        self.assertEqual(r["next"]["tool"], "shell")

    def test_a_new_part_from_words(self):
        r = plan("make me a 40 x 30 x 10 box with 3 mm rounded edges", NONE)
        self.assertEqual(goals(r), ["new_part"])
        steps = route(r)
        self.assertEqual(steps[0], "examples_search")
        self.assertLess(steps.index("extrude"), steps.index("fillet"))
        self.assertNotIn("main_sizes", asked(r))  # (given)
        self.assertNotIn("shell", steps)  # (a box with rounded edges is not hollow)
        fillet = [s for s in r["route"] if s["tool"] == "fillet"][0]
        self.assertNotIn("when", fillet)

    def test_a_new_part_without_sizes_asks_for_them(self):
        r = plan("design a bracket for a shelf", EMPTY)
        self.assertEqual(goals(r), ["new_part"])
        self.assertIn("size", asked(r))  # (what the shelf carries, with ordinary numbers)
        self.assertIn("purpose", asked(r))
        self.assertIn("main_sizes", asked(plan("design a bracket for a motor", EMPTY)))
        self.assertNotIn("units", asked(r))  # (the design's units are a fact, never asked)

    def test_shapes_pick_their_tool(self):
        self.assertIn("gear", route(plan("make me a spur gear with 20 teeth", NONE)))
        knob = route(plan("model a knob 30 mm across", NONE))
        self.assertIn("revolve", knob)
        self.assertNotIn("extrude", knob)
        self.assertIn("coil", route(plan("create a spring", NONE)))

    def test_holes_and_repeats_are_holes_and_patterns(self):
        r = plan("make a 100 x 60 x 5 plate with a row of 6 holes", NONE)
        hole = [s for s in r["route"] if s["tool"] == "hole"][0]
        pattern = [s for s in r["route"] if s["tool"] == "rectangular_pattern"][0]
        self.assertNotIn("when", hole)
        self.assertNotIn("when", pattern)
        self.assertTrue(any("pattern" in a for a in r["avoid"]))

    def test_a_part_described_without_a_verb(self):
        # (the AI hunt of 2026-12-21: "one change: fillet", with nothing in the design)
        text = "an L bracket 60 x 40 x 50 with filleted corners and 4 mounting holes on a pattern"
        for facts in (NONE, EMPTY):
            r = plan(text, facts)
            self.assertEqual(goals(r), ["new_part"])
            self.assertLess(route(r).index("extrude"), route(r).index("fillet"))
        self.assertEqual(goals(plan("round the edges", PLATE_FACTS)), ["single"])

    def test_one_word_does_not_make_a_moulded_part(self):
        r = plan("a phone stand with a lip at the front", NONE)
        self.assertEqual(goals(r), ["new_part"])
        self.assertNotIn("plastic_rule", route(r))
        self.assertEqual(goals(plan("a molded cover, 2 mm walls", NONE)), ["plastic"])
        self.assertEqual(goals(plan("an enclosure with screw bosses", NONE)), ["plastic"])

    def test_a_gear_with_a_keyway(self):
        steps = route(plan("a spur gear with 24 teeth and a keyed shaft hole", NONE))
        self.assertIn("gear", steps)
        self.assertNotIn("revolve", steps)
        self.assertLess(steps.index("gear"), steps.index("extrude"))  # (the keyway's cut)

    def test_an_assembly_from_nothing_makes_its_parts_first(self):
        r = plan("a two part assembly: a hinge with a pin, revolute joint", NONE)
        self.assertEqual(goals(r), ["assembly"])
        steps = route(r)
        self.assertEqual(steps[:4], ["docs_read", "new_design", "set_parameter", "new_component"])
        self.assertLess(steps.index("extrude"), steps.index("as_built_joint"))

    # -- the six jobs of 2026-12-22, as an AI app asked for them ---------------------------------
    def test_a_new_thing_is_new_with_another_design_open(self):
        for request, goal, tools in (
            (
                "Make a parametric L bracket: base 80 x 60 x 8 mm, an upright wall 50 mm high, "
                "four M6 counterbored bolt holes, a 6 mm fillet inside the corner. I will change "
                "the sizes later.",
                "new_part",
                ["set_parameter", "create_sketch", "extrude", "hole", "fillet"],
            ),
            (
                "Design a two-part plastic enclosure 100 x 70 x 40 mm with a lid, four screw "
                "bosses, a lip and groove, and M3 screws from the hardware library.",
                "plastic",
                ["create_sketch", "extrude", "shell", "lip", "boss", "insert_hardware"],
            ),
            (
                "A sheet metal box 120 x 80 x 30 mm open on top, 1.5 mm aluminium, two 5 mm "
                "mounting holes in the base, and export the flat pattern as DXF.",
                "sheet",
                ["sheet_metal_rule", "create_sketch", "flange", "hole", "export_flat_pattern"],
            ),
            (
                "A door hinge: two leaves 60 x 30 x 3 mm around a 6 mm pin, a revolute joint "
                "between them with limits from 0 to 180 degrees.",
                "assembly",
                ["new_component", "create_sketch", "extrude", "as_built_joint", "interference"],
            ),
            (
                "A hollow drawer handle: a profile 16 x 10 mm swept along an arched path 120 mm "
                "long, lofted feet at both ends, shelled to 2 mm wall.",
                "new_part",
                ["create_curve_sketch", "create_sketch", "sweep", "loft", "shell"],
            ),
        ):
            for facts in (NONE, PLATE_FACTS):
                r = plan(request, facts)
                self.assertEqual(goals(r), [goal], request)
                always = [row["tool"] for row in r["route"] if not row.get("when")]
                self.assertEqual([t for t in always if t in tools], tools, request)
                self.assertNotIn("convert_to_sheet_metal", route(r))
                self.assertIn("new_design", route(r), request)
                self.assertNotIn("new_design", route(plan(request, EMPTY)), request)

    def test_the_sheet_a_request_names_is_not_asked_for(self):
        for words, thickness in (
            ("a box with a lid from sheet steel of 1 mm, 120 mm long", "1 mm"),
            ("a tray, 100 x 60 x 20 mm, from 1.5 mm galvanised steel", "1.5 mm"),
            ("a bracket of folded sheet, thickness 2 mm, 60 mm wide", "2 mm"),
            ("a sheet metal bracket from 1/16 in steel", "0.0625 in"),
            ("a sheet metal box 120 mm long with 5 mm holes", ""),
            ("a steel sheet with 3 mm hems", ""),
        ):
            self.assertEqual(A.sheet_thickness(words), thickness, words)
        r = plan("I want to fold a box with a lid from sheet steel of 1 mm, 120 x 80 x 40 mm, at "
                 "most half a millimetre of room between them, laser cut", NONE)
        self.assertNotIn("sheet", [q["id"] for q in r["ask_first"]])
        rule = [row for row in r["route"] if row["tool"] == "sheet_metal_rule"][0]
        self.assertIn("1 mm", rule["why"])
        # (the lid as wide as the sheet and the play ask for: the bend's room goes into its height)
        lid = [row["why"] for row in r["route"] if "lid's plate" in row["why"]][0]
        self.assertIn("lift the lid", lid)

    def test_changes_of_the_open_design_edit_its_steps(self):
        r = plan(
            "In this case move the mounting hole 2 mm to the left, make the walls 3 mm thick and "
            "suppress the ventilation slots.",
            PLATE_FACTS,
        )
        self.assertEqual(goals(r), ["edit"])
        self.assertEqual(route(r)[0], "get_timeline")
        for tool in ("set_sketch_dimension", "edit_step", "suppress_step"):
            self.assertIn(tool, route(r))
        for request in ("Move the hole 5 mm to the right", "make the box 10 mm longer"):
            self.assertEqual(goals(plan(request, PLATE_FACTS)), ["edit"], request)
        for request in ("make a 5 mm hole in the lid", "round the top edges 2 mm"):
            self.assertEqual(goals(plan(request, PLATE_FACTS)), ["single"], request)

    def test_an_answer_says_nothing_twice(self):
        r = plan("A sheet metal box 120 x 80 x 30 mm", NONE)
        short = A.brief(r)
        self.assertNotIn("request", short)
        self.assertEqual([row["tool"] for row in short["route"]], route(r))
        self.assertTrue(all(row["why"] for row in short["route"]))
        self.assertLess(len(json.dumps(short)), 0.75 * len(json.dumps(r)))

    def test_fix_a_failed_step(self):
        r = plan("fix the broken fillet", PLATE_FACTS)
        self.assertEqual(goals(r), ["fix"])
        self.assertEqual(route(r)[0], "check_design")
        self.assertIn("edit_step", route(r))

    def test_repair_a_mesh(self):
        r = plan("repair this STL", dict(RELIC_FACTS, meshes=[OPEN_MESH]), OPEN_MESH)
        self.assertEqual(goals(r), ["fix"])
        repair = [s for s in r["route"] if s["tool"] == "mesh_prepare"][0]
        self.assertNotIn("when", repair)  # (it is open: repair for sure)
        self.assertNotIn("convert_mesh", route(r))

    def test_questions_about_the_design_ask_nothing(self):
        r = plan("how heavy is it in steel?", PLATE_FACTS)
        self.assertEqual(goals(r), ["inspect"])
        self.assertIn("physical_properties", route(r))
        self.assertEqual(asked(r), [])

    def test_assembly_with_a_hinge(self):
        r = plan("make the lid rotate on a hinge", ASSEMBLY_FACTS)
        self.assertEqual(goals(r), ["assembly"])
        self.assertIn("joint", route(r))
        self.assertNotIn("components_from_bodies", route(r))  # (it has components)
        two = dict(PLATE_FACTS, solids=[PLATE, dict(PLATE, id="Lid")])
        self.assertEqual(
            route(plan("assemble these with joints", two))[0], "components_from_bodies"
        )

    def test_a_plastic_enclosure(self):
        r = plan("a plastic enclosure with snap fits and screw bosses", EMPTY)
        self.assertEqual(goals(r), ["plastic"])
        steps = route(r)
        for tool in ("plastic_rule", "shell", "boss", "snap_fit", "draft", "design_advice"):
            self.assertIn(tool, steps)
        self.assertEqual(r["workspaces"][0]["tab"], "plastic")


    def test_two_halves_get_one_rule(self):
        r = plan("a plastic box 60 x 36 x 21 mm and a lid that clicks on with snap hooks", EMPTY)
        self.assertEqual(goals(r), ["plastic"])
        steps = route(r)
        self.assertLess(steps.index("new_component"), steps.index("plastic_rule"))
        rule = [s for s in r["route"] if s["tool"] == "plastic_rule"][0]
        self.assertEqual(rule["args"], {"component": "all"})
        self.assertNotIn("when", [s for s in r["route"] if s["tool"] == "snap_fit"][0])
        self.assertNotIn("new_component", route(plan("a molded cover, 2 mm walls", NONE)))


class SheetMetal(unittest.TestCase):
    def test_a_bracket_for_the_laser_from_nothing(self):
        r = plan("I want to laser cut a bracket from 2 mm steel", EMPTY)
        self.assertEqual(goals(r), ["sheet"])
        steps = route(r)
        first = ["set_parameter", "sheet_metal_rule", "create_sketch", "flange"]
        self.assertEqual(steps[:4], first)
        self.assertEqual(steps[-2:], ["flat_pattern", "export_flat_pattern"])
        self.assertNotIn("sheet", asked(r))  # ("2 mm steel" said it)
        self.assertEqual(r["workspaces"][0]["tab"], "sheet_metal")

    def test_a_sheet_metal_part_only_needs_its_flat_pattern(self):
        r = plan("flat pattern DXF for the laser", dict(PLATE_FACTS, solids=[SHEET]))
        self.assertEqual(route(r), ["flat_pattern", "export_flat_pattern"])
        self.assertNotIn("cutter_file", asked(r))  # ("DXF")

    def _always(self, r):
        return [s["tool"] for s in r["route"] if not s.get("when")]

    def test_a_channel_cut_across_its_bends(self):
        # (it was "one change: bend")
        text = "a U-channel of 2 mm aluminium, 200 long, with cut-outs that run across the bends"
        steps = self._always(plan(text, NONE))
        self.assertEqual(goals(plan(text, NONE)), ["sheet"])
        self.assertEqual(steps[4:8], ["flange", "unfold", "extrude", "refold"])
        self.assertNotIn("sheet", goals(plan("a bracket milled from 5 mm steel, no bends", NONE)))

    def test_a_chassis_with_its_lid_while_another_part_is_open(self):
        # (its "flat patterns as DXF" made it the open part's flat pattern)
        text = (
            "an electronics chassis of 1 mm steel, 160 x 100 x 40 mm, screw tabs, a separate lid, "
            "vents, and both flat patterns as DXF"
        )
        r = plan(text, dict(PLATE_FACTS, solids=[SHEET]))
        self.assertEqual(route(r)[:3], ["new_design", "set_parameter", "sheet_metal_rule"])
        steps = self._always(r)
        self.assertLess(steps.index("new_component"), steps.index("flat_pattern"))
        self.assertIn("hole", steps)
        self.assertNotIn("new_design", self._always(plan(text, EMPTY)))

    def test_hems_and_holes_are_named(self):
        r = plan("a sheet metal bracket, 1.5 mm steel, hems on the edges, two M4 holes", NONE)
        self.assertIn("hem", self._always(r))
        self.assertIn("hole", self._always(r))
        self.assertNotIn("new_component", route(r))

    def test_a_flat_plate_is_converted(self):
        r = plan("laser cut this plate", dict(PLATE_FACTS, solids=[THIN]), THIN)
        self.assertEqual(route(r)[:2], ["activate", "convert_to_sheet_metal"])
        self.assertEqual(r["route"][0]["args"], {"target": "Plate2"})


class GenerativeDesign(unittest.TestCase):
    ASKED = "use generative design to grow a light bracket between two bolts"

    def test_not_offered_while_its_workspace_is_grey(self):
        from unittest import mock

        from fission180.ai import catalog
        from fission180.ai.catalog import generative_tools

        offered = {t["name"] for t in catalog.TOOLS} & {"generative_study", "generate_outcomes", "list_outcomes", "make_outcome"}
        self.assertEqual(len(offered), 4 if generative_tools.READY else 0)
        for ready in (False, True):
            with mock.patch.object(generative_tools, "READY", ready):
                plan = str(A.plan(self.ASKED))
            self.assertEqual("generate_outcomes" in plan, ready)
            self.assertEqual("not switched on yet" in plan, not ready)


class Workspaces(unittest.TestCase):
    def test_will_it_break(self):
        r = plan("will this bracket break if I hang 20 kg on it?", PLATE_FACTS)
        self.assertEqual(goals(r), ["strength"])
        steps = route(r)
        for tool in ("create_study", "add_constraint", "add_load", "solve_study", "study_results"):
            self.assertIn(tool, steps)
        self.assertLess(steps.index("precheck_study"), steps.index("solve_study"))
        self.assertNotIn("load", asked(r))  # ("20 kg")
        self.assertIn("material", asked(r))
        self.assertIn("fixed_where", asked(r))
        self.assertEqual(r["workspaces"][0]["workspace"], "simulation")
        show = [s for s in r["route"] if s["tool"] == "show_workspace"][0]
        self.assertEqual(show["args"], {"workspace": "simulation"})
        self.assertEqual(steps[:2], ["create_study", "show_workspace"])  # (SIMULATION needs one)

    def test_a_study_with_everything_said(self):
        r = plan(
            "check the stress with 500 N on the top face, aluminium, bolted at the holes, "
            "safety factor 3",
            PLATE_FACTS,
        )
        self.assertEqual(asked(r), [])

    def test_a_big_part_says_the_solve_takes_minutes(self):
        big = dict(PLATE, faces=3000)
        r = plan("is it strong enough?", dict(PLATE_FACTS, solids=[big]))
        self.assertIn("say_first", r["cost"])
        self.assertIn("minutes", r["cost"]["say_first"])

    def test_the_study_a_question_needs(self):
        from fission180.ai.catalog import cooling_tools

        for text, kind in (
            ("simulate the thermal behaviour", "thermal"),
            ("will it stay under 70 degrees with a 10 W chip on it?", "thermal"),
            ("what is the stress when it heats up to 120 degrees?", "thermal_stress"),
            ("does the fan keep the chip cool enough?", "electronics_cooling"),
            ("is the airflow through my case good enough?", "electronics_cooling"),
            ("how hot does the 5 W chip get, the case has vents", "electronics_cooling"),
            ("at which frequencies does it vibrate?", "modal"),
            ("find its natural frequencies", "modal"),
            ("will it buckle under 5 kN?", "buckling"),
        ):
            if kind == cooling_tools.KIND and not cooling_tools.READY:
                continue  # (its card is grey)
            with self.subTest(text=text):
                r = plan(text, PLATE_FACTS)
                self.assertEqual(goals(r), ["strength"])
                made = [s for s in r["route"] if s["tool"] == "create_study"][0]
                self.assertEqual(made["args"], {"type": kind})
                self.assertFalse(any("no drop" in n for n in r["notes"] if "SIMULATION" in n))
        for text in (
            "make a holder for a temperature sensor, 40 x 20 mm",
            "design a vibration damper mount",
            "make a fan grille 80 x 80 mm",
            "make a case with vents for a raspberry pi",
            "make a buckle for a 25 mm strap",
        ):
            with self.subTest(text=text):
                self.assertNotIn("strength", goals(plan(text, PLATE_FACTS)))

    def test_other_studies_are_not_there(self):
        with only_study_types():
            r = plan("do a drop test simulation under load", PLATE_FACTS)
            self.assertTrue(any("no drop, impact" in n for n in r["notes"]))
            self.assertTrue(any("do not call the part safe to drop" in n for n in r["notes"]))
            r = plan("simulate it with nonlinear large deflections", PLATE_FACTS)
            self.assertTrue(any("nonlinear" in n and "has no" in n for n in r["notes"]))
            self.assertIn("cannot follow the part further yet", " ".join(r["notes"]))
            made = [s for s in r["route"] if s["tool"] == "create_study"][0]
            self.assertNotIn("args", made)

    def test_what_bends_far_or_yields_is_followed_step_by_step(self):
        with only_study_types("nonlinear_static"):
            for text in (
                "simulate it with nonlinear large deflections",
                "will the clip stay bent, or does it go past its yield point under 50 N?",
                "how much force does it take to squash this rubber foot by 3 mm?",
            ):
                with self.subTest(text=text):
                    r = plan(text, PLATE_FACTS)
                    self.assertEqual(goals(r), ["strength"])
                    made = [s for s in r["route"] if s["tool"] == "create_study"][0]
                    self.assertEqual(made["args"], {"type": "nonlinear_static"})
                    self.assertFalse(any("has no" in n for n in r["notes"]))
            # a small question stays with Static Stress, which says when it is not enough
            r = plan("will this bracket hold 50 kg?", PLATE_FACTS)
            made = [s for s in r["route"] if s["tool"] == "create_study"][0]
            self.assertNotIn("args", made)
            self.assertIn("half the thickness of a thin plate", " ".join(r["notes"]))
            self.assertIn("make a nonlinear_static study instead", " ".join(r["notes"]))
            # ... and nobody promises a fall
            r = plan("will it survive a drop from 1 m?", PLATE_FACTS)
            told = " ".join(r["notes"])
            self.assertIn("has no drop, impact, fatigue or flow studies", told)
            self.assertIn("Nonlinear Static Stress", told)
            for text in ("make a box with a rubber gasket", "make a holder for my impact driver"):
                self.assertNotIn("strength", goals(plan(text, PLATE_FACTS)))
        with only_study_types("nonlinear_static", "quasi_static"):
            for text in (
                "how much force does it take to push the snap fit in?",
                "will the snap hook break when the lid clips on?",
                "simulate the press fit of the pin in this hole",
                "is the clip too stiff? it snaps onto a 20 mm pipe",
            ):
                with self.subTest(text=text):
                    r = plan(text, PLATE_FACTS)
                    self.assertEqual(goals(r)[0], "strength")
                    made = [s for s in r["route"] if s["tool"] == "create_study"][0]
                    self.assertEqual(made["args"], {"type": "quasi_static"})
                    moved = [s for s in r["route"] if s["tool"] == "add_constraint"][1]
                    self.assertEqual(moved["args"], {"kind": "prescribed_translation"})
                    self.assertIn("not by a force", " ".join(r["notes"]))
            for text in (
                "a plastic enclosure with snap fits and screw bosses",
                "a box with a lid that clips on, 60 x 40 x 20 mm",
                "make the hole a press fit for a 6 mm pin",
            ):
                with self.subTest(text=text):
                    self.assertNotIn("strength", goals(plan(text, EMPTY)))
            r = plan("will this bracket hold 50 kg?", PLATE_FACTS)
            self.assertIn("a quasi_static one", " ".join(r["notes"]))
        with only_study_types("nonlinear_static", "quasi_static", "event"):
            for text, height in (
                ("will it survive a drop from 1 m?", 1000),
                ("does the case break when it falls from 30 inches?", 762),
                ("simulate a drop test, 80 cm", 800),
                ("run a drop test on it", 1000),
            ):
                with self.subTest(text=text):
                    r = plan(text, PLATE_FACTS)
                    self.assertNotIn("create_study", route(r))  # (one tool does it all)
                    made = [s for s in r["route"] if s["tool"] == "drop_test"][0]
                    self.assertAlmostEqual(made["args"]["height"], height)
                    self.assertLess(route(r).index("drop_test"), route(r).index("solve_study"))
            self.assertEqual("fall" in asked(r), True)
            self.assertNotIn("fall", asked(plan("will it survive a drop from 1 m?", PLATE_FACTS)))
            told = " ".join(r["notes"])
            for word in ("never the fall", "minutes to hours", "linear_global", "never a promise"):
                self.assertIn(word, told)
            self.assertNotIn("has no", told)
            r = plan("simulate an impact test on this guard", PLATE_FACTS)
            made = [s for s in r["route"] if s["tool"] == "create_study"][0]
            self.assertEqual(made["args"], {"type": "event"})
            self.assertNotIn("drop_test", route(r))
            r = plan("will this bracket hold 50 kg?", PLATE_FACTS)
            self.assertIn("for a fall or a blow an event one", " ".join(r["notes"]))

    def test_cnc(self):
        r = plan("make it on my CNC", PLATE_FACTS)
        self.assertEqual(goals(r), ["cnc"])
        self.assertEqual(route(r)[0], "show_workspace")
        self.assertLess(route(r).index("cam_generate"), route(r).index("cam_post"))
        sheet = [s for s in r["route"] if s["tool"] == "cam_setup_sheet"]
        self.assertTrue(sheet and sheet[0]["when"])  # (only when the person wants it)
        self.assertIn("machine", asked(r))
        self.assertIn("stock", asked(r))
        haas = plan(
            "generate g-code for my Haas from a 60 x 40 x 12 block of aluminium", PLATE_FACTS
        )
        self.assertEqual(asked(haas), [])

    def test_lathe_is_said_plainly(self):
        r = plan("turn this shaft on a lathe", PLATE_FACTS)
        self.assertTrue(any("mills only" in n for n in r["notes"]))

    def test_print_a_part_and_print_a_mesh(self):
        r = plan("3D print this", PLATE_FACTS)
        self.assertEqual(goals(r), ["print"])
        self.assertEqual(route(r)[-1], "print_part")  # (UTILITIES > MAKE > 3D Print)
        self.assertIn("printer", asked(r))
        bare = {k: v for k, v in TOOLS.items() if k != "print_part"}
        older = plan("3D print this", PLATE_FACTS, tools=bare)
        self.assertEqual(older["route"][-1]["tool"], "export")  # (where there is no 3D Print)
        self.assertEqual(older["route"][-1]["args"], {"format": "3mf"})
        mesh = plan("print the mesh on my Prusa", RELIC_FACTS, RELIC)
        self.assertEqual(goals(mesh), ["print"])
        self.assertNotIn("convert_mesh", route(mesh))  # (a mesh prints as it is)
        self.assertEqual(mesh["route"][-1]["args"], {"bodies": ["Mesh"]})
        self.assertEqual(asked(mesh), [])

    def test_a_drawing(self):
        r = plan("make a drawing with dimensions", PLATE_FACTS)
        self.assertEqual(goals(r), ["drawing"])
        self.assertEqual(route(r)[0], "create_drawing")
        self.assertEqual(route(r)[-1], "export_drawing")
        self.assertIn("views", asked(r))

    def test_an_assembly_drawing(self):
        r = plan("an assembly drawing with a parts list", ASSEMBLY_FACTS)
        notes = [s["why"] for s in r["route"] if s["tool"] == "add_drawing_annotation"][0]
        self.assertIn("parts list", notes)

    def test_an_exploded_video(self):
        r = plan("make an exploded view video", ASSEMBLY_FACTS)
        self.assertEqual(goals(r), ["animation"])
        steps = route(r)
        self.assertIn("anim_explode", steps)
        self.assertEqual(steps[-1], "anim_publish_video")
        self.assertNotIn("components_from_bodies", steps)

    def test_an_animation_of_bodies_makes_components_first(self):
        r = plan("animate it", PLATE_FACTS)
        self.assertEqual(route(r)[0], "components_from_bodies")

    def test_two_goals_in_order(self):
        r = plan("make this mesh a solid and then 3D print it", RELIC_FACTS, RELIC)
        self.assertEqual(goals(r), ["print"])  # (a mesh prints as it is: no conversion)
        r = plan("convert this mesh to a solid, then make a drawing of it", RELIC_FACTS, RELIC)
        self.assertEqual(goals(r), ["mesh_to_solid", "drawing"])
        self.assertLess(route(r).index("convert_mesh"), route(r).index("create_drawing"))

    def test_render_is_a_picture_not_a_photo(self):
        r = plan("render it photorealistic", PLATE_FACTS)
        self.assertNotIn("not_here", r)  # (the RENDER workspace is there since track F)
        self.assertIn("render_picture", [s["tool"] for s in r["route"]])


class Rules(unittest.TestCase):
    def test_at_most_five_questions_each_with_a_default_or_a_reason(self):
        r = plan(
            "design a new bracket, simulate it under load, mill it on my CNC and make a " "drawing",
            EMPTY,
        )
        self.assertLessEqual(len(r["ask_first"]), A.MAX_QUESTIONS)
        for q in r["ask_first"]:
            self.assertTrue(q["question"].endswith("?"), q)

    def test_tools_that_are_not_there_are_left_out_and_said(self):
        bare = {k: v for k, v in TOOLS.items() if k not in ("convert_mesh", "inspect_mesh")}
        r = plan("make this mesh a solid", RELIC_FACTS, RELIC, tools=bare)
        self.assertNotIn("convert_mesh", route(r))
        self.assertTrue(any("convert_mesh" in n and "Not in this" in n for n in r["notes"]))

    def test_argument_hints_only_use_the_tools_keys(self):
        for request, facts, target in (
            ("make this mesh a solid", RELIC_FACTS, RELIC),
            ("will it break", PLATE_FACTS, None),
            ("laser cut this plate", dict(PLATE_FACTS, solids=[THIN]), THIN),
            ("make a drawing", PLATE_FACTS, None),
            ("3D print this", PLATE_FACTS, None),
        ):
            for step in plan(request, facts, target)["route"]:
                if step["tool"] not in catalog.TOOL_NAMES or not step.get("args"):
                    continue
                problems = [
                    p for p in catalog.validate(step["tool"], step["args"]) if "missing" not in p
                ]
                self.assertEqual(problems, [], (request, step))

    def test_every_tool_a_route_names_exists(self):
        named = set()
        for request, facts, target in (
            ("make this mesh a solid", RELIC_FACTS, RELIC),
            ("make it editable", RELIC_FACTS, RELIC),
            ("rebuild it", dict(RELIC_FACTS, meshes=[BIG_MESH]), BIG_MESH),
            ("repair this STL", dict(RELIC_FACTS, meshes=[OPEN_MESH]), OPEN_MESH),
            ("design a part with holes in a row, rounded, a gear, a spring, a knob", NONE, None),
            ("a plastic enclosure", EMPTY, None),
            ("laser cut a bracket", EMPTY, None),
            ("laser cut this plate", dict(PLATE_FACTS, solids=[THIN]), THIN),
            ("will it break", PLATE_FACTS, None),
            ("mill it on a cnc", PLATE_FACTS, None),
            ("3d print it", PLATE_FACTS, None),
            ("print the mesh", RELIC_FACTS, RELIC),
            ("assembly drawing", ASSEMBLY_FACTS, None),
            ("exploded video", PLATE_FACTS, None),
            ("make them move with joints", dict(PLATE_FACTS, solids=[PLATE, PLATE]), None),
            ("fix the error", PLATE_FACTS, None),
            ("make it parametric", PLATE_FACTS, PLATE),
            ("how heavy is it, do the parts collide, measure the gap", PLATE_FACTS, None),
        ):
            named |= set(route(plan(request, facts, target, tools=None)))
        missing = sorted(n for n in named if n not in TOOLS)
        self.assertEqual(missing, [])  # (a route never names a tool nobody makes)
        soon = sorted(n for n in named if n not in catalog.TOOL_NAMES)
        # (until ai-mesh's branch is merged: the MESH tab's tools)
        self.assertLessEqual(
            set(soon), {"inspect_mesh", "convert_mesh", "mesh_prepare", "mesh_modify"}
        )

    def test_odd_input_never_raises(self):
        for request in (None, "", "   ", 42, "?!", "a" * 5000):
            r = A.plan(request, None, None, TOOLS)
            self.assertTrue(r["route"])
            self.assertTrue(A.plan_text(r))
        r = A.plan("hello", NONE, None, TOOLS)
        self.assertTrue(any("does not name a job" in n for n in r["notes"]))

    def test_plan_text_says_route_questions_and_next(self):
        r = plan("make this mesh a solid", RELIC_FACTS, RELIC)
        text = A.plan_text(r)
        self.assertIn("Relic", text)
        self.assertIn("8,486 triangles", text)
        self.assertIn("inspect_mesh -> ", text)
        self.assertIn("ask the person in one message", text)
        self.assertIn("Next: inspect_mesh", text)
        single = A.plan_text(plan("round the edges with 2 mm", PLATE_FACTS))
        self.assertIn("A single step: just call fillet", single)
        self.assertIn("None of the usual questions is open", single)

    def test_words(self):
        self.assertEqual(A.normalise("Mill it, 3-D print it!"), " mill it 3d print it ")
        self.assertIn("2.5", A.normalise("a 2.5 mm wall."))
        self.assertTrue(A.has(A.normalise("Molded ABS"), "moulded"))
        self.assertTrue(A.has(" milling ", "mill*"))
        self.assertFalse(A.has(" hammer ", "ham"))
        self.assertTrue(A.sizes_given(A.normalise("40 x 30 x 10")))
        self.assertTrue(A.sizes_given(A.normalise("a 6mm hole")))
        self.assertFalse(A.sizes_given(A.normalise("20 teeth")))
        self.assertTrue(A.force_given(A.normalise("hang 20 kg on it")))
        self.assertTrue(A.force_given(A.normalise("500 N")))

    def test_purpose(self):
        self.assertEqual(
            A.purpose("Round edges of the body (a radius). More text."),
            "Round edges of the body (a radius).",
        )
        self.assertLessEqual(len(A.purpose("word " * 100)), 170)
        self.assertEqual(
            A.purpose("Plan the whole job first: give the words."), "Plan the whole job first"
        )

    def test_estimates_grow_with_the_part(self):
        self.assertLess(A.estimate("check_design", faces=100), 1.0)
        self.assertGreater(A.estimate("describe_reference", faces=3209), 12)
        self.assertGreater(A.estimate("solve_study", faces=366), 90)
        self.assertEqual(A.seconds_text(0.4), "under a second")
        self.assertEqual(A.seconds_text(15), "about 15 s")
        self.assertEqual(A.seconds_text(600), "about 10 minutes")

    def test_every_category_has_a_workspace(self):
        for key in registry_keys():
            self.assertIn(key, A.CATEGORY_WORKSPACE, key)
        for tool in catalog.TOOLS:
            self.assertIn(catalog.workspace_of(tool["name"]), A.WORKSPACE_KEYS + ("any",))


class BlindRoundTwo(unittest.TestCase):
    """What fifteen blind readers found in plan_approach's routes and questions."""

    def tools_of(self, request, facts=None):
        return [r["tool"] for r in plan(request, facts)["route"]]

    def questions(self, request):
        return " ".join(q["question"] for q in plan(request).get("ask_first") or [])

    def test_no_question_when_every_size_is_given(self):
        text = (
            "Make me an open box for my screws: on the outside 100 mm long, 60 mm wide and 30 mm "
            "high, with walls and a floor of 2 mm."
        )
        self.assertFalse(plan(text).get("ask_first"))

    def test_posts_and_plastic_are_open_until_said(self):
        text = (
            "I need a plastic cover for a small circuit board, made in a mould: 90 x 60 mm, 25 mm "
            "high, open underneath, walls 2 mm thick, with four posts for screws."
        )
        asked = self.questions(text)
        self.assertIn("posts", asked)
        self.assertIn("plastic", asked)

    def test_parts_that_turn_together(self):
        route = self.tools_of(
            "a base plate with two uprights, a shaft through both, a drum and a crank; the crank, "
            "the shaft and the drum turn together"
        )
        self.assertIn("rigid_group", route)
        self.assertLess(route.index("rigid_group"), route.index("as_built_joint"))

    def test_a_hinge_from_a_file_with_bigger_holes(self):
        route = self.tools_of(
            "I got this hinge from a shop as a STEP file: two leaves and a pin. Put it in a new "
            "design and let me open and close it there. The screw holes are too small: make "
            "them 5 mm instead of 4 mm."
        )
        self.assertEqual(route[:2], ["new_design", "import_file"])
        self.assertIn("as_built_joint", route)
        self.assertIn("press_pull", route)
        self.assertNotIn("hole", route)

    def test_a_check_comes_once_between_changes(self):
        route = self.tools_of("a stand for my phone, I will print it on my 3D printer")
        for tool in ("check_design", "check_print"):
            self.assertEqual(route.count(tool), 1, (tool, route))
        self.assertEqual([r["step"] for r in plan("a phone stand, 3D printed")["route"]][:3], [1, 2, 3])
        fixed = self.tools_of("this part shows an error, repair it", PLATE_FACTS)
        self.assertEqual(fixed.count("check_design"), 2, fixed)  # (before and after)

    def test_the_search_words_are_the_things(self):
        for row in plan(
            "I would like something for my desk to put my pens in, about ten normal pens."
        )["route"]:
            query = (row.get("args") or {}).get("query", "")
            for word in ("would", "like", "something", "about"):
                self.assertNotIn(word, query.split(), query)


def registry_keys():
    from fission180.ai.catalog import registry

    return registry.CATEGORY_KEYS


class Inches(unittest.TestCase):
    """A request in inches: a design in inches, so the person reads and types inches in it
    (what a fresh reader ran into, 2026-12-22: new_design came without units)."""

    REQUEST = "Make a bracket 3 in wide and 2 in deep with two 1/4 in holes"

    def _new_design(self, request, facts):
        steps = A.plan(request, facts, tools=_catalogue())["route"]
        return [s for s in steps if s["tool"] == "new_design"]

    def test_nothing_open_or_an_empty_design_in_mm(self):
        for facts in ({}, {"design": False}, {"design": True, "units": "mm"}):
            found = self._new_design(self.REQUEST, facts)
            self.assertEqual([s.get("args") for s in found], [{"units": "in"}], facts)

    def test_a_design_in_inches_is_open(self):
        self.assertEqual(self._new_design(self.REQUEST, {"design": True, "units": "in"}), [])

    def test_a_request_in_mm(self):
        request = "Make a bracket 80 mm wide with two holes"
        found = self._new_design(request, {})
        self.assertEqual([s.get("args") for s in found], [None])
        self.assertEqual(self._new_design(request, {"design": True, "units": "mm"}), [])

    def test_the_units_of_a_design_are_found(self):
        for goal in ("change the design units", "work in inches", "metric or imperial"):
            names = [name for name, _score in A.find_tools(goal, _catalogue())]
            self.assertIn("design_units", names[:2], goal)
            self.assertIn("new_design", names, goal)


class FindTools(unittest.TestCase):
    CASES = (
        ("round the edges", "fillet"),
        ("rounded corners", "fillet"),
        ("make it hollow", "shell"),
        ("bevel the edges", "chamfer"),
        ("drill a row of holes", "hole"),
        ("bolt circle", "circular_pattern"),
        ("turn a mesh into a solid", "convert_mesh"),
        ("make an imported part editable", "start_rebuild"),
        ("will it break under load", "create_study"),
        ("CNC milling toolpaths", "cam_setup"),
        ("laser cutting flat pattern", "sheet_metal_rule"),
        ("exploded view video", "anim_storyboard"),
        ("technical drawing pdf", "create_drawing"),
        ("engrave my name", "sketch_text"),
        ("show the simulation workspace", "show_workspace"),
        ("plan the job", "plan_approach"),
        ("weight in aluminium", "physical_material"),
        ("hinge between two parts", "joint"),
        ("pen holder 3D printed", "create_sketch"),
        ("pen holder for a desk, 3D printed", "extrude"),
        ("a cup for my pens", "shell"),
        ("change the limits of a joint", "edit_step"),
        ("engrave my name on the front face", "sketch_text"),
        ("posts for screws in a one part cover", "extrude"),
        ("3D print the bracket", "print_part"),
        ("make the holes bigger", "press_pull"),
        ("crank, shaft and drum turn together", "rigid_group"),
        ("open the lid 90 degrees", "drive_joint"),
    )

    def test_goals_find_their_tool_first_or_close(self):
        for words, tool in self.CASES:
            found = [name for name, _s in A.find_tools(words, TOOLS, limit=4)]
            self.assertIn(tool, found, (words, found))

    def test_the_first_one_is_the_tool_to_use(self):
        for words, tool in (("pen holder for a desk, 3D printed", "create_sketch"),
                            ("change the limits of a joint", "edit_step"),
                            ("engrave my name on the front face", "sketch_text"),
                            ("3D print the bracket", "print_part")):  # fmt: skip
            self.assertEqual(A.find_tools(words, TOOLS)[0][0], tool, words)

    def test_catalogue_search(self):
        rows = catalog.tool_list(None, goal="round the edges")
        self.assertEqual(rows[0]["name"], "fillet")
        self.assertTrue(rows[0]["purpose"])
        self.assertEqual(rows[0]["workspace"], "design")
        self.assertEqual(catalog.tool_list(None, goal="zzz qqq"), [])
        sim = catalog.tool_list(None, workspace="simulation")
        self.assertTrue(sim and all(r["workspace"] == "simulation" for r in sim))
        plain = catalog.tool_list(None)
        self.assertNotIn("purpose", plain[0])  # (the whole list stays short)


class RepeatGuard(unittest.TestCase):
    def test_the_facet_copying_pattern_gets_a_note(self):
        watch = A.RepeatWatch()
        notes = []
        for i in range(10):
            notes.append(
                watch.note(
                    "create_sketch",
                    {"plane": "XY", "geometry": [{"polyline": [[i, 0], [i + 1, 0], [i, 1]]}]},
                    True,
                    True,
                )
            )
            notes.append(
                watch.note("extrude", {"profile": "Sketch%d" % i, "distance": 0.2}, True, True)
            )
        noted = [n for n in notes if n]
        self.assertTrue(noted)
        self.assertIn("convert_mesh", noted[0])
        self.assertIn("pattern", noted[0])
        self.assertLessEqual(len(noted), 3)  # (said again only after a while)

    def test_a_normal_part_gets_none(self):
        watch = A.RepeatWatch()
        calls = [
            ("create_sketch", {"plane": "XY", "geometry": [{"rect": [0, 0, 60, 40]}]}),
            ("extrude", {"profile": "Sketch1", "distance": 10}),
            ("create_sketch", {"plane": "XY", "offset": 10, "geometry": [{"circle": [5, 5, 3]}]}),
            ("hole", {"sketch": "Sketch2", "diameter": 6}),
            ("rectangular_pattern", {"features": ["Hole1"], "count": 4}),
            ("fillet", {"edges": {"type": "line", "count": 4}, "radius": 2}),
            ("chamfer", {"edges": {"type": "circle", "count": 4}, "distance": 1}),
            ("shell", {"faces": {"normal": [0, 0, 1], "count": 1}, "thickness": 2}),
            ("rename", {"target": "Body", "name": "Plate"}),
        ]
        for tool, args in calls * 2:
            self.assertEqual(watch.note(tool, args, True, True), "", tool)

    def test_failed_and_reading_calls_do_not_count(self):
        watch = A.RepeatWatch()
        for _ in range(20):
            self.assertEqual(
                watch.note("extrude", {"profile": "S", "distance": 1}, True, False), ""
            )
            self.assertEqual(watch.note("inspect_design", {}, False, True), "")

    def test_a_sketch_of_hundreds_of_points(self):
        watch = A.RepeatWatch()
        points = [[i * 0.1, (i % 7) * 0.1] for i in range(400)]
        note = watch.note(
            "create_sketch", {"plane": "XY", "geometry": [{"polyline": points}]}, True, True
        )
        self.assertIn("401 points", note)
        self.assertIn("convert_mesh", note)


class QuestionForm(unittest.TestCase):
    QUESTIONS = [
        {
            "id": "editable",
            "question": "A solid or an editable timeline?",
            "choices": ["a solid", "an editable timeline"],
            "default": "a solid",
        },
        {"question": "Which sizes matter?", "default": "the holes"},
        {"id": "editable", "question": "Keep the mesh?"},
    ]

    def test_form_schema(self):
        schema, order = A.form_schema(self.QUESTIONS)
        self.assertEqual(order, ["editable", "q2", "editable_2"])
        props = schema["properties"]
        self.assertEqual(props["editable"]["enum"], ["a solid", "an editable timeline"])
        self.assertEqual(props["editable"]["default"], "a solid")
        self.assertEqual(props["q2"]["type"], "string")
        self.assertIn("If you have no preference", props["q2"]["description"])
        for field in props.values():  # (MCP: a flat object of primitive fields)
            self.assertIn(field["type"], ("string", "number", "integer", "boolean"))

    def test_answers(self):
        _schema, order = A.form_schema(self.QUESTIONS)
        text, err = A.answers_text(
            self.QUESTIONS,
            order,
            {"action": "accept", "content": {"editable": "a solid", "q2": ""}},
        )
        self.assertFalse(err)
        self.assertIn("A solid or an editable timeline? a solid", text)
        self.assertIn("use the default, the holes", text)
        text, _err = A.answers_text(self.QUESTIONS, order, {"action": "decline"})
        self.assertIn("declined", text)
        self.assertIn("Ask in your reply", text)
        text, _err = A.answers_text(self.QUESTIONS, order, {"action": "cancel"})
        self.assertIn("without answering", text)


class BlindRound3(unittest.TestCase):
    """The requests of blind round 3, and what each plan left out."""

    def test_a_plate_in_inches(self):
        text = (
            "I measured an old plate and drew it on paper. Please make it, everything in inches: 4 "
            "long, 2 1/2 wide and 3/8 thick. Seen from above, the top right corner is cut off at 45 "
            "degrees, 1/2 along both sides, and the bottom right corner is round with a radius of "
            "1/2. On the left are two holes of 17/64 right through. On the right is a slot right "
            "through, 1 1/4 long from end to end and 5/16 wide."
        )
        r = plan(text, NONE)
        steps = {s["tool"]: s for s in r["route"]}
        self.assertEqual(steps["new_design"]["args"], {"units": "in"})
        self.assertIn("chamfer", steps)
        self.assertNotIn("when", steps["fillet"])
        self.assertTrue(any("slot [x0" in s["why"] for s in r["route"]))
        self.assertEqual(steps["examples_search"]["args"]["query"], "plate corner holes slot")
        self.assertIn(A.INCH_NOTE, r["notes"])
        self.assertFalse(A.in_inches("put a pin in the box of 20 mm"))

    def test_a_winch_of_six_parts_and_its_drawing(self):
        text = (
            "Make me a model of a small winch: a base plate of 120 x 80 mm, 8 mm thick; two "
            "uprights, 8 mm thick, standing on it; a round shaft of 10 mm that goes through both; a "
            "drum on the shaft; and a crank at one end. When I turn the crank, the shaft and the "
            "drum have to turn with it. All of steel. I also need a drawing on A4 with a list of "
            "all the parts."
        )
        r = plan(text, NONE)
        steps = {s["tool"]: s for s in r["route"]}
        self.assertNotIn("when", steps["copy_component"])
        self.assertIn("physical_material", steps)
        self.assertTrue(steps["create_drawing"]["args"]["parts_list"])
        self.assertIn(A.AT_THE_END, r["notes"])

    def test_a_lid_that_swings_open_has_its_recipe(self):
        r = plan("Make me a small box with a lid that swings open on a hinge at the back", NONE)
        self.assertEqual(r["next"]["args"], {"path": "recipes/hinge-with-pin.md"})
        self.assertIn("shell", route(r))

    def test_which_leaf_stays_is_asked(self):
        text = (
            "I got this hinge as a STEP file: two leaves and a pin. Let me open and close it: one "
            "leaf stays where it is, together with the pin, and the other leaf turns. File: /tmp/h.step"
        )
        r = plan(text, NONE)
        self.assertIn("which", asked(r))
        self.assertNotIn("copy_component", route(r))  # (the file has both leaves)
        self.assertNotIn("docs_read", route(r))

    def test_a_lid_for_a_jar_has_its_recipe(self):
        text = (
            "My jar has a screw thread on its neck, M64 x 4, and 12 mm of the neck goes into the lid. "
            "Make me a lid for it that I can 3D print and really screw on, 3 mm thick. On the outside "
            "it needs grooves or ribs all around."
        )
        r = plan(text, NONE)
        self.assertEqual(r["next"]["args"], {"path": "recipes/jar-with-screw-lid.md"})
        self.assertIn("circular_pattern", route(r))
        self.assertNotIn("rectangular_pattern", [s["tool"] for s in r["route"]])
        self.assertNotIn("new_body", route(r))  # (only the lid is made)

    def test_the_flat_piece_is_shown(self):
        text = (
            "a bracket for a small shelf, folded from one piece of sheet metal. I also want to see "
            "the flat piece as it is before folding"
        )
        r = plan(text, NONE)
        self.assertIn("render", route(r))
        self.assertIn("size", asked(r))
        text = "a box folded from 1 mm sheet steel, 40 mm high on the outside, 120 x 80"
        flange = [s for s in plan(text, NONE)["route"] if s["tool"] == "flange"][0]
        self.assertIn("datum outer", flange["why"])

    def test_the_load_list_has_what_the_plan_speaks_of(self):
        known = set(TOOLS)
        for text in ("a box with a lid that swings open on a hinge", "a bracket 60 x 40 x 5 mm"):
            r = plan(text, NONE)
            found = A.tools_to_load(r, known)
            for name in ("run_steps", "set_parameter", "query_geometry", "check_design", "save"):
                self.assertIn(name, found, text)
            self.assertEqual(len(found), len(set(found)))
            self.assertLessEqual(set(found), known)
        self.assertIn("activate", A.tools_to_load(plan("two parts with a hinge", NONE), known))
        r = plan("round the edges", PLATE_FACTS)
        self.assertEqual(A.tools_to_load(r, known), route(r))  # (one step: nothing beside it)


class Beside(unittest.TestCase):
    """What the newer tools do, asked for beside a part (2026-12-23: the plan knew none of it)."""

    def goals(self, text, facts=None):
        return [g["id"] for g in plan(text, facts or {"design": False})["goals"]]

    def test_a_lattice_comes_after_what_needs_the_solid(self):
        got = self.goals("Make a drone arm with a gyroid lattice inside, in three lengths 120, 160 and 200 mm, tell me "
                         "at what frequency it vibrates, a drawing and a 3MF for my printer")
        self.assertEqual(got, ["new_part", "variants", "strength", "drawing", "lattice", "print"])

    def test_a_program_is_the_part(self):
        r = plan("Make a heat sink from a short program so I can change it, with 5, 7, 9 and 11 fins", {"design": False})
        self.assertEqual([g["id"] for g in r["goals"]], ["coded", "variants"])
        self.assertNotIn("create_sketch", [s["tool"] for s in r["route"]])
        self.assertIn("coded", self.goals("a vase made by a formula"))

    def test_words_that_are_no_program_and_no_variant(self):
        for text in ("a tag with a qr code on it", "make a plate with two holes of different sizes",
                     "a box 80 x 50 x 30 with 2 mm walls", "a holder for 5, 8 and 10 mm drills",
                     "from this photo of a broken knob, make me a new one"):
            got = self.goals(text)
            self.assertFalse({"coded", "variants", "lattice", "picture"} & set(got), (text, got))

    def test_buckling_and_a_photo(self):
        r = plan("A shelf bracket that must not buckle under 20 kg, and a nice photo of it", {"design": False})
        self.assertEqual([g["id"] for g in r["goals"]], ["new_part", "strength", "picture"])
        study = next(s for s in r["route"] if s["tool"] == "create_study")
        self.assertEqual(study["args"], {"type": "buckling"})


if __name__ == "__main__":
    unittest.main()
