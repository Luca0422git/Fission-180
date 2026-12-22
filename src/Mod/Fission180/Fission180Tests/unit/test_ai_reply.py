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


class Bodies(unittest.TestCase):
    """ "Bodies now: ..." after a change."""

    def rows(self, count, **changed):
        return [
            (name, changed.get(name, "%s: 10 mm3" % name))
            for name in ("B%d" % i for i in range(count))
        ]

    def test_a_few_bodies_are_always_listed(self):
        told = reply.Told()
        for _call in range(2):
            told.next_call()
            self.assertEqual(told.words("d", self.rows(2)), "Bodies now: B0: 10 mm3; B1: 10 mm3.")
        self.assertEqual(told.words("d", []), "No solid body yet.")

    def test_of_many_only_what_changed(self):
        told = reply.Told()
        told.next_call()
        self.assertEqual(told.words("d", self.rows(9)).count("10 mm3"), 9)
        told.next_call()
        self.assertEqual(told.words("d", self.rows(9)), "Bodies now: 9, all as before.")
        told.next_call()
        now = self.rows(10, B3="B3: 7 mm3")
        text = "Bodies now: B3: 7 mm3; B9: 10 mm3. The other 8 are as before."
        self.assertEqual(told.words("d", now), text)
        self.assertEqual(told.words("d", now), text)  # (asked twice in one call: the same)
        self.assertEqual(told.words("d", now, everything=True).count("mm3"), 10)
        told.next_call()
        self.assertEqual(told.words("other", self.rows(9)).count("10 mm3"), 9)

    def test_very_many_new_ones_are_counted(self):
        told = reply.Told()
        text = told.words("d", self.rows(200))
        self.assertEqual(text.count("10 mm3"), reply.CHANGED)
        self.assertIn("188 more (inspect_design)", text)
        self.assertLess(len(text), 300)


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
