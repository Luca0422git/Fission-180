# SPDX-License-Identifier: LGPL-2.1-or-later
"""AI tools take a length as a text with its unit (units hunt): "1 1/2 in", "3/4 in", "38 mm"
are made millimetres before the tool runs; a number stays a number of mm. No FreeCAD."""

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from fission180 import parameters_core as pc  # noqa: E402
from fission180.ai import catalog  # noqa: E402
from fission180.ai.catalog import kit  # noqa: E402


def inch_reader(text):
    out = pc.read(text, {}, "in", "length", True, None, "deg")
    if not out.plain:
        raise ValueError("a formula (worked out by FreeCAD in the program)")
    return out.value


class LengthText(unittest.TestCase):
    def test_extrude_distance_takes_a_text_with_its_unit(self):
        args, problems = catalog.lengths_from_text("extrude", {"distance": "1 1/2 in"}, inch_reader)
        self.assertEqual(problems, [])
        self.assertAlmostEqual(args["distance"], 38.1)
        args, problems = catalog.lengths_from_text("extrude", {"distance": "38 mm"}, inch_reader)
        self.assertAlmostEqual(args["distance"], 38.0)

    def test_a_number_stays_millimetres(self):
        args, problems = catalog.lengths_from_text("extrude", {"distance": 12.5}, inch_reader)
        self.assertEqual((args, problems), ({"distance": 12.5}, []))

    def test_a_text_that_is_no_length_is_refused_with_the_reason(self):
        _args, problems = catalog.lengths_from_text("extrude", {"distance": "ten"}, inch_reader)
        self.assertEqual(len(problems), 1)
        self.assertIn("distance", problems[0])
        self.assertIn("'ten' is not a length", problems[0])

    def test_the_schemas_say_so(self):
        distance = catalog.tool("extrude")["input_schema"]["properties"]["distance"]
        self.assertEqual(distance["type"], ["number", "string"])
        self.assertIn("1 1/2 in", distance["description"])
        self.assertIn("A length may also be given as a text", kit.UNITS)

    def test_angles_and_counts_stay_numbers(self):
        for entry in catalog.TOOLS:
            props = entry["input_schema"].get("properties", {})
            for name in ("angle", "taper", "count"):
                kinds = props.get(name, {}).get("type")
                kinds = kinds if isinstance(kinds, list) else [kinds]
                if "number" in kinds or "integer" in kinds:
                    self.assertNotIn("string", kinds, (entry["name"], name))

    def _read(self, tool, args):
        """As executor.run reads a call in a design in inches."""
        args, _notes = catalog.spellings.read(tool, args)
        args, problems = catalog.lengths_from_text(tool, args, inch_reader)
        self.assertEqual(problems, [])
        return args

    def test_a_point_in_inches(self):
        """["1", "1 1/2"] was 1 mm and 38.1 mm: a whole number given as a text was made a number
        (of mm) before the lengths were read (the inch walk, 2026-12-22)."""
        top = {"normal": [0, 0, 1], "count": 1}
        args = self._read("hole", {"face": top, "at": ["1", "1 1/2", "2"], "diameter": "1"})
        self.assertEqual(
            [round(v, 6) for v in args["at"] + [args["diameter"]]], [25.4, 38.1, 50.8, 25.4]
        )
        near = {"kind": "line", "near": ["-2", "0"]}
        args = self._read("add_drawing_dimension", {"view": "V", "picks": [near]})
        self.assertEqual(args["picks"][0]["near"], [-50.8, 0.0])
        arc = {"plane": "XY", "curves": [{"arc": ["0", "1", "2", "0", 90]}]}
        got = self._read("create_curve_sketch", arc)["curves"][0]["arc"]
        self.assertEqual([float(v) for v in got], [0.0, 25.4, 50.8, 0.0, 90.0])
        self.assertEqual(self._read("hole", {"face": top, "at": [1, 2, 3]})["at"], [1, 2, 3])

    def test_a_selector_in_inches(self):
        """{"at": {"axis": "z", "value": "0.5"}} was the faces at 0.5 mm, "1/2" was refused."""
        z = {"axis": "z", "value": "0.5"}
        edges = {"type": "line", "at": z, "on_faces": {"near": ["1", "0", "3 mm"]}, "count": 4}
        args = self._read("fillet", {"edges": edges, "radius": "0.125"})
        self.assertAlmostEqual(args["edges"]["at"]["value"], 12.7)
        self.assertEqual(args["edges"]["on_faces"]["near"], [25.4, 0.0, 3.0])
        args = self._read("query_geometry", {"select": {"at": [z, {"axis": "x", "value": "max"}]}})
        self.assertAlmostEqual(args["select"]["at"][0]["value"], 12.7)
        self.assertEqual(args["select"]["at"][1]["value"], "max")

    def test_a_step_value_in_inches(self):
        """set_model_parameter {"value": "2"} was 2 mm, "1 1/2" was refused as no number."""
        for text in ("2", "1 1/2", '1/2"', "width / 2"):
            args = {"step": "Extrude1", "label": "Distance", "value": text}
            read, problems = catalog.spellings.check("set_model_parameter", args, catalog.validate)
            self.assertEqual(problems, [])
            self.assertEqual((read.get("expression"), read.get("value")), (text, None))

    def test_the_doors_before_the_executor_take_them(self):
        """(the MCP server refused "1 1/2" in a point: 'at[1] must be a number')"""
        top = {"at": {"axis": "z", "value": "1/2"}, "count": 1}
        for tool, args in (
            ("hole", {"face": top, "at": ["1", "1 1/2", "1/2"], "diameter": "1/4", "depth": "1"}),
            ("query_geometry", {"select": {"near": ["1", "1", "1 1/2 in"]}}),
        ):
            read, problems = catalog.spellings.check(tool, args, catalog.validate)
            self.assertEqual(problems, [])
            self.assertIn("1 1/2", str(read))  # (the text itself goes on to the executor)

    def test_an_outline_all_by_formulas_passes_the_first_look(self):
        """Every name stood for the same number, so a rectangle by four parameters 'has no area'
        and was refused before FreeCAD saw it (blind round 3)."""
        corners = [["a", "b"], ["c", "b"], ["c", "d"], ["a", "d"]]
        chain = [{"line": ["-r", 0, "r", 0]}, {"line": ["r", 0, "r", "h"]},
                 {"arc": [0, "h", "r", 0, 180]}, {"line": ["-r", "h", "-r", 0]}]  # fmt: skip
        for shape in ({"polyline": corners}, {"segments": chain}):
            args = {"plane": "XY", "geometry": [shape]}
            _read, problems = catalog.spellings.check("create_sketch", args, catalog.validate)
            self.assertEqual(problems, [])
        curve = {"plane": "XY", "curves": [{"circle": [0, 0, "r / 2"]}]}
        _read, problems = catalog.spellings.check("create_curve_sketch", curve, catalog.validate)
        self.assertEqual(problems, [])

    def test_a_step_that_deletes_says_what_to_do_instead(self):
        """"Not in it: deleting" was read over: the refusal says it, with the tool's name."""
        steps = [{"tool": "delete_parameter", "args": {"name": "a"}}]
        problems = catalog.validate("run_steps", {"steps": steps})
        self.assertTrue(problems)
        self.assertIn("Take it out, run the rest, then call it", problems[0])
        self.assertIn("delete_parameter", problems[0])

    def test_a_start_offset_alone_is_an_offset_start(self):
        """It was dropped without a word: three knuckles in one place (the hinge recipe)."""
        given = {"profile": "Sketch1", "distance": 5, "start_offset": 10}
        step = catalog.to_steps("extrude", given, "s")[0]
        self.assertEqual((step["start"], step["start_offset"]), ("offset", 10))
        step = catalog.to_steps("extrude", dict(given, start_offset=0), "s")[0]
        self.assertNotIn("start", step)

    def test_other_types_a_length_took_are_kept(self):
        schema = {"type": ["number", "null"], "description": "x (mm)"}
        kit.lengths_take_text(schema)
        self.assertEqual(schema["type"], ["number", "null", "string"])


if __name__ == "__main__":
    unittest.main()
