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

    def test_other_types_a_length_took_are_kept(self):
        schema = {"type": ["number", "null"], "description": "x (mm)"}
        kit.lengths_take_text(schema)
        self.assertEqual(schema["type"], ["number", "null", "string"])

if __name__ == "__main__":
    unittest.main()
