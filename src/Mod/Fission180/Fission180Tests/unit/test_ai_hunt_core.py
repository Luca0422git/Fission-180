# SPDX-License-Identifier: LGPL-2.1-or-later
"""The pure parts of what a bug hunt on the AI tools fixed (the rest, in real FreeCAD:
test_ai_hunt_freecad.py): a misspelt argument gets the right name suggested, a refusal of a
selector says how to fix it, a nut is never given a washer's place on a screw."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from fission180 import hardware_core  # noqa: E402
from fission180.ai import catalog  # noqa: E402
from fission180.ai.catalog import create_tools  # noqa: E402
from fission180.ai.ops import selectors  # noqa: E402


class SuggestedNames(unittest.TestCase):
    """An argument the tool does not know: the known one it was surely meant for."""

    def problems(self, tool, args):
        return "; ".join(catalog.validate(tool, args))

    def test_the_singular_for_the_plural(self):
        text = self.problems("delete_step", {"step": "Fillet1"})
        self.assertIn("step is not a known argument (did you mean steps?)", text)
        text = self.problems("fillet", {"edge": {"count": 1}, "radius": 2})
        self.assertIn("edge is not a known argument (did you mean edges?)", text)

    def test_a_typo(self):
        text = self.problems("extrude", {"profile": "S", "distance": 5, "operaton": "cut"})
        self.assertIn("(did you mean operation?)", text)
        args = {"standard": "iso4762", "size": "3", "lenght": 10, "face": {"count": 1}, "at": [0, 0, 0]}
        self.assertIn("(did you mean length?)", self.problems("insert_hardware", args))

    def test_no_guess_when_nothing_is_close(self):
        text = self.problems("extrude", {"profile": "S", "distance": 5, "colour": "red"})
        self.assertIn("colour is not a known argument", text)
        self.assertNotIn("did you mean", text)
        # (through is not through_all: a section line is no breakout's "through everything")
        text = self.problems("add_drawing_view", {"kind": "section", "parent": "B", "through": [0, 0]})
        self.assertNotIn("did you mean", text)

    def test_an_argument_given_already_is_no_suggestion(self):
        text = self.problems("delete_step", {"steps": ["A"], "step": "B"})
        self.assertNotIn("did you mean steps", text)


class SelectorHints(unittest.TestCase):
    def test_too_many(self):
        text = selectors.count_hint(4, 2, "edges")
        self.assertIn("Narrow it to 2", text)
        self.assertIn("count 4 to take all of them", text)
        self.assertIn("query_geometry", text)

    def test_one_place_only(self):
        text = selectors.count_hint(3, 1, "edges", all_ok=False)
        self.assertIn("Narrow it to 1", text)
        self.assertNotIn("count 3", text)

    def test_nothing(self):
        text = selectors.count_hint(0, 1, "faces")
        self.assertIn("Nothing on the part matches it", text)
        self.assertIn("query_geometry with fewer filters lists the faces", text)


class HardwareStack(unittest.TestCase):
    """stack (head / tip) is a washer's: a nut given stack head was placed where a washer
    under the head goes, on top of the nut already on the screw."""

    def test_a_nut_is_refused_stack(self):
        text = "; ".join(
            catalog.validate(
                "insert_hardware", {"standard": "iso4032", "size": "6", "onto": "H", "stack": "head"}
            )
        )
        self.assertIn("iso4032 is no washer", text)
        self.assertIn("leave stack out", text)

    def test_a_washer_takes_it(self):
        for standard in create_tools._WASHERS:
            args = {"standard": standard, "size": "6", "onto": "H", "stack": "head"}
            self.assertEqual(catalog.validate("insert_hardware", args), [], standard)

    def test_the_washers_are_hardwares_washers(self):
        washers = {s for s in hardware_core.STANDARDS if hardware_core.kind_of(s) == "washer"}
        self.assertEqual(set(create_tools._WASHERS), washers)


if __name__ == "__main__":
    unittest.main()
