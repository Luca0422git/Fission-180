# SPDX-License-Identifier: LGPL-2.1-or-later
"""The obvious spellings an AI app gives the tools' arguments are read as meant
(ai/catalog/spellings.py), and a right call is never touched. No FreeCAD."""

import glob
import json
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from fission180.ai import catalog, mcp_core  # noqa: E402
from fission180.ai.catalog import spellings  # noqa: E402

TOP = {"normal": [0, 0, 1], "count": 1}
EDGES = {"parallel": [0, 0, 1], "count": 4}

# (tool, as an AI app wrote it, as the tool takes it): all refused before 2026-12-22, each a
# call an app had to make again.
READ = [
    ("create_sketch", {"plane": "Top", "geometry": [{"rect": [0, 0, 4, 3]}]}, {"plane": "XY"}),
    ("create_sketch", {"plane": "Half", "geometry": [{"circle": [0, 0, 3]}]}, {"on": "Half"}),
    (
        "create_sketch",
        {"plane": "xy", "geometry": '[{"rect": [0, 0, 4, 3]}]'},
        {"plane": "XY", "geometry": [{"rect": [0, 0, 4, 3]}]},
    ),
    (
        "create_sketch",
        {"plane": "XY", "geometry": {"rect": [0, 0, 4, 3]}},
        {"geometry": [{"rect": [0, 0, 4, 3]}]},
    ),
    (
        "create_sketch",
        {
            "plane": "XY",
            "geometry": [{"type": "rectangle", "x": 1, "y": 2, "width": 4, "height": 3}],
        },
        {"geometry": [{"rect": [1, 2, 5, 5]}]},
    ),
    (
        "create_sketch",
        {"plane": "XY", "geometry": [{"type": "circle", "center": [1, 2], "radius": 5}]},
        {"geometry": [{"circle": [1, 2, 5]}]},
    ),
    (
        "create_sketch",
        {"plane": "XY", "geometry": [{"circle": {"center": [1, 2], "diameter": 10}}]},
        {"geometry": [{"circle": [1, 2, 5]}]},
    ),
    ("render", {"section": "XZ"}, {"section": {"plane": "XZ"}}),
    ("extrude", {"sketch": "Outline", "distance": 10}, {"profile": "Outline"}),
    ("extrude", {"profile": "Outline", "height": 10}, {"distance": 10}),
    ("extrude", {"profile": "O", "distance": 1, "operation": "NewBody"}, {"operation": "new_body"}),
    ("extrude", {"profile": "O", "distance": 1, "operation": "new"}, {"operation": "new_body"}),
    ("shell", {"faces": "top", "thickness": 2}, None),
    ("shell", {"face": TOP, "thickness": 2}, {"faces": TOP}),
    ("chamfer", {"edges": EDGES, "size": 1}, {"distance": 1}),
    ("fillet", {"edges": {"parallel": "Z", "count": "4"}, "radius": 2}, None),
    ("fillet", {"edges": {"type": "line", "at": "top", "count": 4}, "radius": 1}, None),
    ("fillet", {"edges": "all", "radius": 1}, None),
    (
        "hole",
        {"face": TOP, "position": [1, 1, 1], "diameter": 5, "through": True},
        {"at": [1, 1, 1], "through_all": True},
    ),
    ("circular_pattern", {"features": "Hole1", "axis": "z", "count": 3}, {"axis": "Z"}),
    ("set_parameter", {"name": "t", "expression": "5 mm"}, {"value": "5 mm"}),
    (
        "set_model_parameter",
        {"step": "Primitive1", "label": "Diameter", "value": "size * 2"},
        {"expression": "size * 2"},
    ),
    ("edit_step", {"step": "Extrude1", "distance": 12}, {"set": {"distance": 12}}),
    ("rename", {"id": "Extrude1", "name": "Slab"}, {"target": "Extrude1"}),
    ("suppress_step", {"step": "Hole1"}, {"steps": ["Hole1"]}),
    ("query_geometry", {"body": "Block", "type": "edges"}, {"of": "Block", "element": "edges"}),
    ("export", {"format": "STEP", "path": "/tmp/a.step"}, {"format": "step"}),
    (
        "primitive",
        {"kind": "box", "size": [1, 2, 3], "position": [4, 5, 0]},
        {"length": 1, "width": 2, "height": 3, "x": 4, "y": 5},
    ),
    ("combine", {"target": "A", "tool": "B", "operation": "subtract"}, {"operation": "cut"}),
    # (the twenty vague requests of 2026-12-22)
    (
        "set_parameter",
        {"parameters": [{"name": "wall", "value": 2}, {"name": "gap", "expression": "wall / 2"}]},
        {"parameters": {"wall": 2, "gap": "wall / 2"}},
    ),
    ("extrude", {"profile": "O", "distance": 9, "through_all": True}, {"through_all": True}),
    ("docs_read", {"uri": "golden/bracket"}, {"path": "golden/bracket"}),
    (
        "add_constraint",
        {"kind": "fixed", "on": [{"type": "cylinder", "radius": 2.5, "count": 2}]},
        {"on": [{"face": {"type": "cylinder", "radius": 2.5, "count": 2}}]},
    ),
]


def right_calls():
    """Every call the documentation and the tools' examples show."""
    for entry in catalog.TOOLS:
        for sample in entry["examples"]:
            yield entry["name"], sample["arguments"]
    for path in sorted(glob.glob(os.path.join(ROOT, "docs", "ai", "**", "*.md"), recursive=True)):
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        for block in re.findall(r"```json fission180-calls\n(.*?)```", text, re.S):
            for call in json.loads(block):
                yield call["tool"], call.get("args", {})


class Spellings(unittest.TestCase):
    def test_the_obvious_spellings_are_read(self):
        for tool, given, meant in READ:
            with self.subTest(tool=tool, given=given):
                self.assertTrue(catalog.validate(tool, given), "it was right already")
                args, problems = spellings.check(tool, given, catalog.validate)
                self.assertEqual(problems, [])
                for key, value in (meant or {}).items():
                    self.assertEqual(args[key], value)

    def test_a_depth_of_through(self):
        # (validate takes any text for a length: a formula; "through" is none)
        given = {"face": TOP, "at": [1, 1, 1], "diameter": 5, "depth": "through"}
        args, _notes = spellings.read("hole", given)
        self.assertNotIn("depth", args)
        self.assertTrue(args["through_all"])

    def test_a_right_call_is_not_touched(self):
        seen = 0
        for tool, args in right_calls():
            if catalog.tool(tool) is None or catalog.validate(tool, args):
                continue
            seen += 1
            self.assertEqual(spellings.read(tool, args), (args, []), tool)
        self.assertGreater(seen, 500)

    def test_what_it_cannot_read_is_explained(self):
        _args, problems = spellings.check(
            "extrude", {"profile": "O", "distance": 1, "wibble": 2}, catalog.validate
        )
        self.assertIn("wibble is not a known argument", problems[0])
        self.assertIn("extrude takes profile", problems[0])
        for odd in (None, 3, [], "x", {"edges": 3}, {"edges": [None]}, {"radius": {}}):
            spellings.read("fillet", odd)  # (never raises)
            spellings.read("no_such_tool", odd)

    def test_a_name_for_a_step_is_kept_apart(self):
        args = {"face": TOP, "at": [1, 1, 1], "diameter": 5, "through_all": True}
        got, name = spellings.step_name("hole", dict(args, name="Bolt hole"))
        self.assertEqual((got, name), (args, "Bolt hole"))
        self.assertEqual(spellings.step_name("extrude", {"name": "A"}), ({"name": "A"}, None))

    def test_the_connector_takes_them_and_gives_the_program_the_call_as_it_came(self):
        calls = []

        def call_tool(name, args, _progress=None):
            calls.append((name, args))
            return {"text": "ok", "is_error": False}

        given = {"sketch": "Outline", "distance": 10}
        message = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "extrude", "arguments": given},
        }
        try:
            answer = mcp_core.handle(message, call_tool, "1")
        except TypeError:
            answer = mcp_core.handle(message, lambda n, a: call_tool(n, a), "1")
        self.assertFalse(answer["result"]["isError"])
        self.assertEqual(calls, [("extrude", given)])

    def test_a_tool_under_the_name_the_ai_app_shows(self):
        """Claude Code shows mcp__fission180__extrude: taken wherever a tool is named."""
        from fission180.ai import mcp_core
        from fission180.ai.catalog import core_set, registry, spellings

        long = "mcp__fission180__%s"
        for name in ("extrude", "get_help"):
            for given in (long % name, "mcp__fission-180__" + name, "fission180:" + name, name):
                self.assertEqual(registry.bare(given), name)
        self.assertEqual(registry.bare("mcp__other__extrude"), "mcp__other__extrude")
        self.assertEqual(catalog.tool(long % "hole")["name"], "hole")
        self.assertEqual(spellings.read("get_help", {"tool": long % "hole"})[0], {"tool": "hole"})
        self.assertEqual(spellings.read("get_help", {"topic": long % "hole"})[0]["topic"], "hole")
        found = spellings.read("examples_search", {"tool": long % "hole"})[0]
        self.assertEqual(found["tool"], "hole")
        steps = {"steps": [{"tool": long % "undo"}, {long % "extrude": {"distance": 5}}]}
        read = spellings.read("run_steps", steps)[0]["steps"]
        self.assertEqual([s["tool"] for s in read], ["undo", "extrude"])
        self.assertEqual(mcp_core.called({"name": long % "hole"})[0], "hole")
        self.assertIn("hole", core_set.find({"names": [long % "hole"]})[0])
        self.assertNotIn("There is no tool", core_set.find({"names": [long % "hole"]})[0])

    def test_docs_read_takes_an_uri(self):
        from fission180.ai.catalog import spellings, validate

        for key in ("uri", "url", "document"):
            read, wrong = spellings.check("docs_read", {key: "handbook.md"}, validate)
            self.assertEqual((read, wrong), ({"path": "handbook.md"}, []), key)


if __name__ == "__main__":
    unittest.main()
