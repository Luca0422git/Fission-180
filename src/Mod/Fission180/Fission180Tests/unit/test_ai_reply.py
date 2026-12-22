# SPDX-License-Identifier: LGPL-2.1-or-later
"""Unit tests for how the AI tools' answers are written (fission180/ai/reply.py): few
characters, the same data, and nothing left out without a word.

    cd src/Mod/Fission180 && python3 -m unittest Fission180Tests.unit.test_ai_reply
"""

import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180.ai import catalog, reply  # noqa: E402


class Writing(unittest.TestCase):
    def test_whole_numbers_and_measures(self):
        data = {
            "bbox_mm": [0.0, 0.0, 60.0],
            "volume_mm3": 16036.504592,
            "area_mm2": 404119.915707,
            "mass_g": 126.688386,
            "small_g": 0.000123456789,
            "radius_mm": 3.1234567,
            "ref": {"radius": 3.1234567, "normal": [0.0, 0.707106781, 0.707106781]},
            "ok": True,
            "none": None,
            "big": 1e300,
        }
        tidy = reply.tidy(data)
        self.assertEqual(
            json.dumps(tidy["bbox_mm"] + [tidy["volume_mm3"], tidy["area_mm2"], tidy["mass_g"]]),
            "[0, 0, 60, 16036.5046, 404119.92, 126.6884]",
        )
        self.assertEqual(tidy["small_g"], 0.00012346)
        # what goes back into a selector (compared to 1e-6) keeps its digits
        self.assertEqual(tidy["ref"], data["ref"])
        self.assertEqual(tidy["radius_mm"], 3.1234567)
        self.assertIs(tidy["ok"], True)
        self.assertEqual(tidy["big"], 1e300)

    def test_rows_on_lines_and_no_spaces(self):
        rows = [{"id": "Body%d" % i, "bbox_mm": [0, 0, i], "label": "Panel"} for i in range(30)]
        text = reply.compact({"bodies": rows, "n": 30})
        self.assertEqual(json.loads(text), {"bodies": rows, "n": 30})
        self.assertEqual(len(text.splitlines()), 32)
        self.assertIn('\n{"id":"Body1","bbox_mm":[0,0,1],"label":"Panel"},\n', text)
        self.assertLess(len(text), 0.6 * len(json.dumps({"bodies": rows, "n": 30}, indent=1)))

    def test_pages_say_what_is_missing(self):
        rows = list(range(100))
        self.assertEqual(reply.page(rows, 30), (rows[:30], 70))
        self.assertEqual(reply.page(rows, 30, 90), (rows[90:], 90))
        self.assertEqual(reply.page(rows, 30, 200), ([], 100))
        with reply.everything():
            self.assertEqual(reply.page(rows, 30), (rows, 0))
        self.assertEqual(reply.page(rows, 30)[1], 70)
        self.assertEqual(reply.few({str(i): i for i in range(10)})[1], 0)
        kept, left = reply.few({str(i): i for i in range(60)})
        self.assertEqual((len(kept), left), (8, 52))
        named = reply.names([{"id": "Body", "label": "Lid"}, {"id": "Body2", "label": "Body2"}])
        self.assertEqual(named, "Body (Lid), Body2")

    def test_usual_values_are_left_out(self):
        row = {"id": "Body", "shown": True, "closed": False, "tip": None}
        self.assertEqual(
            reply.usual(row, shown=True, closed=True), {"id": "Body", "closed": False, "tip": None}
        )


class LongLists(unittest.TestCase):
    """The largest answers of blind round 2 (50 faces, 70 sizes): the keys are said once."""

    FACES = [
        {"name": "Face%d" % i, "type": "plane" if i % 2 else "cylinder", "edges": 4}
        | ({"normal": [0, 0, 1]} if i % 2 else {"radius_mm": 2.0})
        | {"bbox_mm": [130.786705, 0, 0, 1, 1, 1]}
        for i in range(1, 31)
    ]

    def test_a_table_and_its_rows(self):
        table = reply.table(self.FACES, "type", digits={"bbox_mm": 3})
        self.assertEqual(table["plane"][0], ["name", "edges", "normal", "bbox_mm"])
        self.assertEqual(table["plane"][1], ["Face1", 4, [0, 0, 1], [130.787, 0, 0, 1, 1, 1]])
        self.assertLess(len(reply.compact(table)), 0.67 * len(reply.compact(self.FACES)))
        back = sorted(reply.rows_of(table, "type"), key=lambda r: int(r["name"][4:]))
        self.assertEqual([r["name"] for r in back], [r["name"] for r in self.FACES])
        self.assertEqual(back[1]["radius_mm"], 2.0)
        self.assertNotIn("normal", back[1])

    def test_few_rows_stay_rows(self):
        self.assertIs(reply.table(self.FACES[:3], "type")[0], self.FACES[0])
        with reply.everything():
            self.assertEqual(reply.table(self.FACES, "type"), self.FACES)
            self.assertEqual(reply.rows_of(self.FACES, "type"), self.FACES)

    def test_sizes_by_step(self):
        rows = [
            {"step": "Extrude1", "label": "Distance", "name": "d1", "value": 35.4,
             "expression": "box_height"},
            {"step": "Extrude1", "label": "Taper", "name": "d2", "value": 0.0, "unit": "deg"},
            {"step": "Sketch1", "label": "outline.y", "value": 28.9, "side": "minus"},
        ]  # fmt: skip
        self.assertEqual(reply.by_step(rows), rows)
        self.assertEqual(
            reply.by_step(rows, least=1),
            {
                "Extrude1": "Distance (d1) 35.4 = box_height; Taper (d2) 0 deg",
                "Sketch1": "outline.y 28.9 on the minus side",
            },
        )

    def test_values_and_parameters_in_a_line(self):
        values = {"Distance": {"value": 8.0, "expression": "plate_t"}, "Taper": 0, "Radius": 15}
        self.assertEqual(reply.values_line(values), "Distance 8 = plate_t; Radius 15")
        rows = [
            {"name": "wall", "value": 2.4},
            {"name": "tilt", "value": 30.0, "unit": "deg"},
            {"name": "box_l", "value": 66.8, "expression": "inner + 2 * wall", "comment": "out"},
        ]
        self.assertEqual(reply.parameters_table(rows), rows)
        self.assertEqual(
            reply.parameters_table(rows, least=1),
            {"wall": 2.4, "tilt": "30 deg", "box_l": "66.8 = inner + 2 * wall (out)"},
        )


class HelpPages(unittest.TestCase):
    def test_a_page_says_each_thing_once(self):
        """(blind round 2) The units stood on every argument, the shapes twice, extrude's three
        targets in full each."""
        for name, most in (("create_sketch", 4700), ("extrude", 4500), ("hole", 4300)):
            page = catalog.tool_help(name)
            self.assertLess(len(page), most, name)
            self.assertEqual(page.count("a text with its unit"), 1, name)
        page = catalog.tool_help("extrude")
        self.assertIn("  to2: object. as to\n", page)
        self.assertEqual(catalog.tool_help("create_sketch").count("center_rect [cx, cy"), 1)


class Asking(unittest.TestCase):
    def test_long_lists_can_be_read_on(self):
        for name in ("get_timeline", "list_parameters", "get_sketch"):
            known = catalog.tool(name)["input_schema"]["properties"]
            self.assertLessEqual({"start", "limit"}, set(known), name)
        self.assertEqual(catalog.validate("list_parameters", {"step": "Sketch1", "start": 80}), [])

    def test_pictures_are_small_unless_asked(self):
        for name, pixels in (("render", 640 * 480), ("screenshot", 800 * 600)):
            known = catalog.tool(name)["input_schema"]["properties"]
            self.assertLessEqual(known["width"]["default"] * known["height"]["default"], pixels)


if __name__ == "__main__":
    unittest.main()
