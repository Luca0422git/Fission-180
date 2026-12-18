# SPDX-License-Identifier: LGPL-2.1-or-later
"""shortcut_pins: Fusion's Pin to Shortcuts (the command search box, S) as data."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from fission180 import shortcut_pins as pins  # noqa: E402


class Pins(unittest.TestCase):
    def test_pin_appends_once_in_pin_order(self):
        s = pins.pin({}, "design", "Fission180_Shell")
        s = pins.pin(s, "design", "Fission180_Fillet")
        s = pins.pin(s, "design", "Fission180_Shell")
        self.assertEqual(pins.pinned(s, "design"), ["Fission180_Shell", "Fission180_Fillet"])
        self.assertTrue(pins.is_pinned(s, "design", "Fission180_Fillet"))

    def test_each_workspace_has_its_own(self):
        s = pins.pin({}, "design", "Fission180_Fillet")
        s = pins.pin(s, "manufacture", "Fission180_CamPost")
        self.assertEqual(pins.pinned(s, "design"), ["Fission180_Fillet"])
        self.assertEqual(pins.pinned(s, "manufacture"), ["Fission180_CamPost"])
        self.assertEqual(pins.pinned(s, "drawing"), [])

    def test_unpin_only_there(self):
        s = pins.pin({}, "design", "Std_ViewFitAll")
        s = pins.pin(s, "drawing", "Std_ViewFitAll")
        s = pins.unpin(s, "design", "Std_ViewFitAll")
        self.assertEqual(s, {"drawing": ["Std_ViewFitAll"]})
        self.assertEqual(pins.unpin(s, "drawing", "Std_ViewFitAll"), {})

    def test_the_store_given_is_not_changed(self):
        s = {"design": ["A"]}
        pins.pin(s, "design", "B")
        pins.unpin(s, "design", "A")
        self.assertEqual(s, {"design": ["A"]})

    def test_option_words(self):
        s = pins.pin({}, "design", "A")
        self.assertEqual(pins.option(s, "design", "A"), ("Unpin from Shortcuts", False))
        self.assertEqual(pins.option(s, "design", "B"), ("Pin to Shortcuts", True))
        self.assertEqual(pins.option(s, "drawing", "A"), ("Pin to Shortcuts", True))

    def test_no_workspace_is_design(self):
        s = pins.pin({}, None, "A")
        self.assertEqual(pins.pinned(s, "design"), ["A"])

    def test_entries_in_pin_order_first_listed_one_each(self):
        listed = [
            {"name": "Fission180_DrawingTable", "text": "Table", "ribbon": True},
            {"name": "Fission180_Fillet", "text": "Fillet", "ribbon": True},
            {"name": "Fission180_DrawingTable", "text": "Parts List", "ribbon": True},
            {"name": "Std_Undo", "text": "Undo"},
        ]
        s = pins.pin({}, "drawing", "Std_Undo")
        s = pins.pin(s, "drawing", "Fission180_DrawingTable")
        s = pins.pin(s, "drawing", "Fission180_Gone")  # (not listed here: left out)
        got = [e["text"] for e in pins.entries(s, "drawing", listed)]
        self.assertEqual(got, ["Undo", "Table"])
        self.assertEqual(pins.entries(s, "design", listed), [])


if __name__ == "__main__":
    unittest.main()
