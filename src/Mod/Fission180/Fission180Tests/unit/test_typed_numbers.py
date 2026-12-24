# SPDX-License-Identifier: LGPL-2.1-or-later
"""One rule for every typed number (fission180/typed_number.py): the same texts through every
reader of the app that needs no FreeCAD, and no reader of its own left."""

import os
import re
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from fission180 import drawing_core, parameters_core, sheetmetal_core  # noqa: E402
from fission180 import simulation_setup_core as setup_core  # noqa: E402
from fission180 import sketch_move_core, typed_number  # noqa: E402

NO = None  # refused, with a sentence
TEXTS = {
    "2.5": 2.5,
    "2,5": 2.5,
    "12,50": 12.5,
    "0,125": 0.125,
    "1000": 1000.0,
    "1,000.5": 1000.5,
    "1.000,5": 1000.5,
    "1,234,567": 1234567.0,
    "1.234.567": 1234567.0,
    "1.000": 1.0,
    "1,000": NO,
    "12,500": NO,
    "1 000": NO,
    "1,00,000": NO,
    "1,5,5": NO,
    "abc": NO,
}
SUMS = {"1/2": 0.5, "2*2,5": 5.0, "1,000/2": NO}


def in_box(text):
    return parameters_core.read(text, {}, "mm", "length").value


def in_formula(text):
    """A number inside a sum, as FreeCAD is given it."""
    return eval(parameters_core.read(text + " + 0", {}, "mm", "number").freecad)  # noqa: S307


READERS = {
    "a value box": in_box,
    "a formula": in_formula,
    "a plain number": typed_number.plain,
    "a load": lambda t: setup_core.parse_quantity(t, "force", "N"),
    "a sheet metal rule": sheetmetal_core.evaluate_expression,
    "a sketch's scale factor": sketch_move_core.parse_factor,
    "a sketch's scale in percent": lambda t: sketch_move_core.parse_percent(t) * 100,
}


class OneRule(unittest.TestCase):
    def test_every_reader(self):
        for name, read in READERS.items():
            for text, wanted in TEXTS.items():
                with self.subTest(reader=name, text=text):
                    if wanted is NO:
                        self.assertRaises(ValueError, read, text)
                    else:
                        self.assertAlmostEqual(read(text), wanted, 9)

    def test_a_scale_on_a_sheet(self):
        self.assertEqual(drawing_core.parse_scale("1:2,5"), 0.4)
        self.assertEqual(drawing_core.parse_scale("0,5"), 0.5)
        self.assertIsNone(drawing_core.parse_scale("1:1,000"))

    def test_both_readings_are_said(self):
        for read in (in_box, in_formula, typed_number.plain, READERS["a load"]):
            with self.assertRaises(ValueError) as caught:
                read("12,500")
            self.assertIn("12500", str(caught.exception))
            self.assertIn("12.5", str(caught.exception))

    def test_sums(self):
        for name in ("a load", "a sheet metal rule"):
            for text, wanted in SUMS.items():
                with self.subTest(reader=name, text=text):
                    if wanted is NO:
                        self.assertRaises(ValueError, READERS[name], text)
                    else:
                        self.assertAlmostEqual(READERS[name](text), wanted, 9)

    def test_inches(self):
        for unit in ("mm", "in"):
            got = parameters_core.read("1 1/2 in", {}, unit, "length")
            self.assertAlmostEqual(got.value, 38.1, 9)

    def test_a_list_keeps_its_commas(self):
        self.assertEqual(parameters_core.read("max(10,200)", {}, "mm", "number").freecad, "max(10;200)")

    def test_big_and_small_newtons(self):
        read = READERS["a load"]
        self.assertAlmostEqual(read("5 MN"), 5e6, 3)
        self.assertAlmostEqual(read("5 mN"), 5e-3, 9)


class NoReaderOfItsOwn(unittest.TestCase):
    """A comma turned into a dot by hand reads "1,000" as 1, and Qt's number boxes read "1,5" as
    15: both go through typed_number and number_box."""

    FOLDER = os.path.join(os.path.dirname(__file__), "..", "..", "fission180")
    # Qt's own under a reader of their own (they take formulas), and number_box itself
    BOXES = {"number_box.py": 2, "fillet_ui.py": 1, "pattern_ui.py": 1}

    def sources(self):
        for folder, _dirs, names in os.walk(self.FOLDER):
            for name in names:
                if name.endswith(".py"):
                    with open(os.path.join(folder, name), encoding="utf-8") as handle:
                        yield name, handle.read()

    def test_no_comma_turned_by_hand(self):
        found = []
        for name, text in self.sources():
            for match in re.finditer(r"float\([^\n]*replace\(\s*[\"'],[\"'],\s*[\"']\.[\"']\)", text):
                found.append("%s: %s" % (name, match.group()))
        # (taskui and blend_field look at the text first: "1,000" does not get there;
        # ecad/kicad/old.py reads what KiCad 5 wrote in a file: there a comma is the decimal point of the writer's country)
        found = [f for f in found if not f.startswith(("taskui.py", "blend_field.py", "old.py"))]
        self.assertEqual(found, [], "use typed_number.plain")

    def test_no_box_of_qt(self):
        for name, text in self.sources():
            made = re.findall(r"QtWidgets\.Q(?:Double)?SpinBox\(|^class .*QtWidgets\.Q(?:Double)?SpinBox\)", text, re.M)
            self.assertEqual(len(made), self.BOXES.get(name, 0), "%s: use number_box" % name)


if __name__ == "__main__":
    unittest.main()
