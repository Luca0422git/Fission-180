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
from fission180 import hardware_core, sketch_move_core, text_core, typed_number  # noqa: E402
from fission180.ecad import spice  # noqa: E402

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
    # what other keyboards give: Arabic, Hindi, Japanese (full-width)
    "٢٫٥": 2.5,
    "٢,٥": 2.5,
    "١٬٠٠٠": 1000.0,
    "١٬٠٠٠٫٥": 1000.5,
    "١,٠٠٠": NO,
    "२.५": 2.5,
    "२,५": 2.5,
    "१,०००": NO,
    "२५": 25.0,
    "２．５": 2.5,
    "２。５": 2.5,
    "１２，５": 12.5,
    "\u200e2.5\u200f": 2.5,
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


class OtherSigns(unittest.TestCase):
    def test_names_and_units_stay(self):
        for text in ("höhe * 2", "طول", "लंबाई", "幅", "d1 + 3 mm", "<<部品２>>.d", "m²", "Größe2"):
            self.assertEqual(typed_number.western(text), text)
        self.assertEqual(typed_number.western("２．５ｍｍ"), "2.5mm")
        self.assertEqual(typed_number.western("幅＊２"), "幅*2")
        self.assertEqual(typed_number.western("ー２"), "-2")
        self.assertEqual(typed_number.western("−2,5"), "-2,5")

    def test_formulas(self):
        def freecad(text):
            return parameters_core.read(text, {"d1": 2.0}, "mm", "number").freecad.replace(" ", "")

        for text, wanted in {
            "max(1;2)": "max(1;2)",
            "max(1, 2)": "max(1;2)",
            "max(2,5; 3)": "max(2.5;3)",
            "max(2.5, 3)": "max(2.5;3)",
            "sqrt(2,25)": "sqrt(2.25)",
            "٢٫٥ * 2": "2.5*2",
        }.items():
            with self.subTest(text=text):
                self.assertEqual(freecad(text), wanted)
        for text in ("max(2,5, 3)", "sqrt(1,000)"):
            with self.subTest(text=text):
                self.assertRaises(ValueError, freecad, text)

    def test_a_list_of_numbers(self):
        for text in ("0; 22,5; 90", "0, 22.5, 90", "0, 22,5, 90", "٠؛ ٢٢٫٥؛ ٩٠"):
            self.assertEqual(typed_number.several(text), [0, 22.5, 90], text)
        self.assertEqual(typed_number.several("0,90,180"), [0, 90, 180])
        self.assertRaises(ValueError, typed_number.several, "0,90")

    def test_electronics_a_text_a_search_and_a_scale(self):
        for text in ("2,5k", "2.5k", "٢٫٥k", "２．５k"):
            self.assertAlmostEqual(spice.number(text), 2500.0, 9, text)
        self.assertIsNone(spice.number("1,000"))
        self.assertEqual(text_core.evaluate("'v' + 2,5", None), "v2.5")
        self.assertRaises(ValueError, text_core.evaluate, "'v' + 1,000", None)
        self.assertEqual(hardware_core.search("m2,5"), hardware_core.search("m2.5"))
        self.assertTrue(hardware_core.search("m2,5"))
        self.assertEqual(drawing_core.parse_scale("١:٢٫٥"), 0.4)

    def test_keys_that_begin_a_value(self):
        for key in "0", "٢", "२", "２", "-", ".", ",", "٫":
            self.assertTrue(typed_number.begins_value(key), key)
        for key in "a", "", "م", "Enter":
            self.assertFalse(typed_number.begins_value(key), key)

    def test_what_is_counted_is_no_decimal(self):
        self.assertEqual(typed_number.counted(44700), "44\u00a0700")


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

    def not_allowed(self, pattern, allowed=()):
        return [
            "%s: %s" % (name, line.strip())
            for name, text in self.sources()
            if name not in allowed
            for line in text.splitlines()
            if re.search(pattern, line)
        ]

    def test_no_comma_turned_by_hand(self):
        # (ecad/kicad/old.py reads what KiCad 5 wrote in a file: there a comma is the decimal point of the writer's country)
        found = self.not_allowed(r"float\([^\n]*replace\(\s*[\"'],[\"'],\s*[\"']\.[\"']\)", ("old.py",))
        self.assertEqual(found, [], "use typed_number.plain")

    # (a mode's number in a table and a line width of a fixed list, both written by the program; a solver's own words)
    READ_OK = ("simulation_results_panels.py", "drawing_settings_ui.py", "simulation_event.py")

    def test_no_typed_text_read_by_python(self):
        found = self.not_allowed(r"(?<![\w.])(?:float|int)\([^\n]*\b(?:text|currentText|toPlainText|displayText)\(\)", self.READ_OK)
        self.assertEqual(found, [], "use typed_number.plain, or number_box")

    def test_no_question_for_a_number_and_no_validator_of_qt(self):
        found = self.not_allowed(r"(?:QInputDialog\.get(?:Double|Int)\(|QtGui\.Q(?:Int|Double)Validator\()")
        self.assertEqual(found, [], "use a NumberBox in a dialog")

    def test_one_place_sets_the_locale(self):
        """The boxes read and show numbers by the one locale of number_signs (Gui.setLocale is FreeCAD's language)."""
        found = self.not_allowed(r"(?:(?<!Gui)\.setLocale\(|QLocale\((?!\))|QLocale\.setDefault|setlocale\()", ("number_signs.py",))
        found = [f for f in found if "number_signs.plain_locale()" not in f]
        self.assertEqual(found, [], "use number_signs.plain_locale()")

    def test_freecads_value_box_is_made_in_one_place(self):
        found = self.not_allowed(r"createWidget\([^)\n]*(?:SpinBox|InputField)[^)\n]*\)", ("taskui.py",))
        self.assertEqual(found, [], "use taskui.DistanceField")

    def test_no_comma_between_thousands(self):
        """"12,500 nodes" is twelve and a half to a German: typed_number.counted."""
        found = self.not_allowed(r"\{:,", ("typed_number.py",))
        found = [f for f in found if '.replace(",", " ")' not in f]
        self.assertEqual([f for f in found if not f.startswith(self.FOR_THE_AGENT)], [], "use typed_number.counted")

    FOR_THE_AGENT = ("mesh_actions.py", "progress.py", "docs_core.py", "approach_core.py")  # (English, for an AI)

    def test_no_box_of_qt(self):
        for name, text in self.sources():
            made = re.findall(r"QtWidgets\.Q(?:Double)?SpinBox\(|^class .*QtWidgets\.Q(?:Double)?SpinBox\)", text, re.M)
            self.assertEqual(len(made), self.BOXES.get(name, 0), "%s: use number_box" % name)


if __name__ == "__main__":
    unittest.main()
