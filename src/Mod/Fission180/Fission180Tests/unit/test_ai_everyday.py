# SPDX-License-Identifier: LGPL-2.1-or-later
"""plan_approach on requests as people type them (fission180/ai/everyday.py): twenty of them were
each done by a fresh AI on 2026-12-22, and for most the plan named the wrong job. Pure Python."""

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from fission180.ai import approach_core, catalog, everyday  # noqa: E402

TOOLS = {entry["name"]: entry for entry in catalog.TOOLS}
OPEN = {
    "design": True,
    "name": "Part",
    "units": "mm",
    "meshes": [],
    "solids": [{"id": "Body", "label": "Body1", "faces": 14, "steps": 3, "base": "features"}],
}
NEW = {"design": None}

# (the request, tools its route has, a word its questions or notes have)
THINGS = (
    ("make me a phone stand", ("extrude", "check_print"), "thick"),
    ("a box for my screws with a lid", ("docs_read", "shell", "new_body"), "inside"),
    ("a clip that holds my charger cable on the edge of my desk", ("extrude",), "thick"),
    ("hook for my headphones to go on the wall", ("extrude",), "screws"),
    ("i need a new knob for my oven, 6mm shaft with a flat side", ("revolve",), "flat"),
    ("something to put my pens and scissors in", ("extrude",), "fit"),
    ("spacer 10mm high for m5", ("revolve", "hole"), "5.5 mm"),
    ("wall mount for a 25mm pipe", ("extrude",), "outside"),
    ("small plant pot and the tray under it for the water", ("revolve", "new_body"), "wide"),
    ("a 2 inch cube with a hole in the middle", ("primitive", "hole"), "inches"),
    ("a foot for my table, the leg is 40x40", ("extrude",), "leg"),
    ("hook for a towel", ("extrude",), "screws"),
)
WISHES = (
    ("this bracket but for a 40 mm fan", "other_size", ("run_steps",), "32 mm apart"),
    ("make it stronger", "stronger", ("set_sketch_dimension", "fillet"), "carry"),
    ("change this so i can print it without supports", "no_support", ("check_print",), ""),
    ("print this without supports", "no_support", ("check_print",), ""),
    ("the holes are too tight, my m4 screws dont go in", "hole_fit",
     ("set_sketch_dimension",), "4.5 mm"),
    ("can you make this nicer to hold", "comfort", ("fillet",), "across"),
    ("make this half the size but keep the screw holes", "resize", ("scale",), "line up"),
    ("make a second gear that goes with this one and turns half as fast", "second_gear",
     ("gear", "interference"), "backlash"),
    ("i cant get my sensor in, make it so it opens and closes again", "opens",
     ("split_body", "lip"), "goes in"),
    ("put TOM on it", "words_on_it", ("sketch_text", "extrude"), "engraved"),
)  # fmt: skip
# what CAD words already say well, or a question: none of them is a wish
NO_WISH = (
    "is it strong enough?",
    "will it break if i hang 5 kg on it",
    "make a drawing of it",
    "put a 5 mm hole in the top",
    "open the bracket",
    "send it to the 3d printer",
    "make the walls 3 mm thick",
    "move the hole 2 mm to the left",
    "make it hollow with 2 mm walls",
    "add a 4 mm hole in the lid",
)


def words(result):
    asked = [q["question"] + str(q.get("default")) for q in result["ask_first"]]
    return " ".join(asked + result["notes"])


class Everyday(unittest.TestCase):
    def test_a_thing_is_a_new_part(self):
        for request, tools, word in THINGS:
            with self.subTest(request=request):
                result = approach_core.plan(request, NEW, None, TOOLS)
                self.assertEqual([g["id"] for g in result["goals"]], ["new_part"])
                route = [row["tool"] for row in result["route"]]
                for tool in tools:
                    self.assertIn(tool, route)
                self.assertNotIn("pipe", route)
                self.assertIn(word, words(result))

    def test_a_wish_about_what_is_open(self):
        for request, wish, tools, word in WISHES:
            with self.subTest(request=request):
                text = approach_core.normalise(request)
                self.assertEqual(everyday.change(text)[0], wish)
                result = approach_core.plan(request, OPEN, None, TOOLS)
                self.assertEqual([g["id"] for g in result["goals"]], ["wish"])
                route = [row["tool"] for row in result["route"]]
                for tool in tools:
                    self.assertIn(tool, route)
                self.assertIn(word, words(result))

    def test_words_of_cad_keep_their_own_plan(self):
        for request in NO_WISH:
            with self.subTest(request=request):
                result = approach_core.plan(request, OPEN, None, TOOLS)
                self.assertNotIn("wish", [g["id"] for g in result["goals"]])

    def test_a_wish_needs_something_to_change(self):
        result = approach_core.plan("make it stronger", NEW, None, TOOLS)
        self.assertNotIn("wish", [g["id"] for g in result["goals"]])

    def test_every_tool_and_recipe_is_there(self):
        for row in everyday.CHANGES:
            for tool, _why, _when in row[3]:
                self.assertIn(tool, TOOLS, row[0])
        for row in everyday.THINGS:
            if row[2]:
                self.assertTrue(os.path.exists(os.path.join(ROOT, "docs", "ai", row[2])), row[2])

    def test_a_plan_that_does_not_know_says_so_once(self):
        text = approach_core.plan_text(approach_core.plan("hmm, purple", NEW, None, TOOLS))
        self.assertNotIn("Nothing to ask", text)

    def test_the_answers_stay_short(self):
        for request, facts in [(row[0], NEW) for row in THINGS] + [(r[0], OPEN) for r in WISHES]:
            result = approach_core.plan(request, facts, None, TOOLS)
            size = len(approach_core.plan_text(result)) + len(str(approach_core.brief(result)))
            self.assertLess(size, 4200, request)


if __name__ == "__main__":
    unittest.main()
