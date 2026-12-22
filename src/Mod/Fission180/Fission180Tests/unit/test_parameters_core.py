# SPDX-License-Identifier: LGPL-2.1-or-later
"""Parameter names in expressions. Runs without FreeCAD."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import parameters_core as core  # noqa: E402

NAMES = {"width", "wall", "d"}


class ExpressionTests(unittest.TestCase):
    def test_bare_names_become_qualified(self):
        self.assertEqual(
            core.to_freecad("width * 2 + wall", NAMES), "Parameters.width * 2 + Parameters.wall"
        )

    def test_units_functions_and_other_objects_untouched(self):
        self.assertEqual(core.to_freecad("width + 5 mm", NAMES), "Parameters.width + 5 mm")
        self.assertEqual(core.to_freecad("max(width; 3)", NAMES), "max(Parameters.width; 3)")
        self.assertEqual(core.to_freecad("Sketch.width", NAMES), "Sketch.width")
        self.assertEqual(core.to_freecad("width2 + widths", NAMES), "width2 + widths")

    def test_quoted_text_untouched(self):
        self.assertEqual(core.to_freecad("'width'", NAMES), "'width'")

    def test_round_trip(self):
        for expr in ("width * 2 + wall", "d / 2 + 1 mm", "max(width; wall)"):
            self.assertEqual(core.from_freecad(core.to_freecad(expr, NAMES)), expr)

    def test_from_freecad_handles_bracket_syntax(self):
        self.assertEqual(core.from_freecad("<<Parameters>>.width * 2"), "width * 2")

    def test_from_freecad_leaves_other_objects(self):
        self.assertEqual(core.from_freecad("MyParameters.width"), "MyParameters.width")


class NameTests(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(core.check_name("wall_thickness"), "wall_thickness")

    def test_invalid(self):
        for bad in ("", "2wide", "my width", "mm", "sin", "for"):
            with self.assertRaises(core.ParameterError):
                core.check_name(bad)

    def test_duplicate(self):
        with self.assertRaises(core.ParameterError):
            core.check_name("width", existing={"width"})

    def test_units(self):
        # (wave 7: a length parameter may be negative; FreeCAD holds a PropertyLength at 0)
        self.assertEqual(core.property_type("mm"), "App::PropertyDistance")
        self.assertEqual(core.unit_of("App::PropertyLength"), "mm")  # designs made before
        self.assertEqual(core.unit_of("App::PropertyAngle"), "deg")
        with self.assertRaises(core.ParameterError):
            core.property_type("furlong")



class InchFractionTests(unittest.TestCase):
    """An inch design types fractions (hunt-units): "1 1/2", "3/4 in", "1 3/8 in"."""

    def test_thousands_are_never_a_thousandth(self):
        with mock.patch.object(core, "decimal_comma", return_value=False):
            for text, whole in (("1,000", "1000"), ("12,500 mm", "12500"), ("5 + 1,250", "1250")):
                with self.assertRaisesRegex(core.ParameterError, "can mean %s or" % whole):
                    self.value(text)
            self.assertAlmostEqual(self.value("2,5 mm"), 2.5)
            self.assertAlmostEqual(self.value("0,125 mm"), 0.125)
            self.assertEqual(core.read("max(100,200)", {}, "mm", "length").freecad, "max(100 mm;200 mm)")
        with mock.patch.object(core, "decimal_comma", return_value=True):
            self.assertAlmostEqual(self.value("1,250 mm"), 1.25)
        for text in ("1,234,567", "1,000.5"):
            with self.assertRaisesRegex(core.ParameterError, "without the commas"):
                self.value(text)

    def test_a_unit_after_a_bracket(self):
        out = core.read("2*(3 + 4) mm", {}, "in", "length")
        self.assertEqual(out.freecad, "2*(3 + 4) * 1 mm")
        self.assertEqual(core.read("(30 + 15)°", {}, "mm", "angle").kind, "angle")
        with self.assertRaises(core.ParameterError):
            core.read("(3 + 4) Width", {"Width": "length"}, "mm", "length")

    def value(self, text, unit="in"):
        out = core.read(text, {}, unit, "length", True, None, "deg")
        self.assertTrue(out.plain, (text, out.freecad))
        return out.value

    def test_mixed_numbers(self):
        self.assertAlmostEqual(self.value("1 1/2"), 38.1)
        self.assertAlmostEqual(self.value("1 3/8 in"), 34.925)
        self.assertAlmostEqual(self.value("2 1/4\""), 57.15)

    def test_a_unit_belongs_to_the_whole_fraction(self):
        self.assertAlmostEqual(self.value("3/4 in"), 19.05)
        self.assertAlmostEqual(self.value("1/2 mm"), 0.5)

    def test_other_fractions_stay_divisions(self):
        self.assertEqual(core.fractions("Width/2"), "Width/2")
        self.assertEqual(core.fractions("1/2"), "1/2")
        self.assertEqual(core.fractions("10/0 in"), "10/0 in")  # (refused later, not here)
        self.assertEqual(core.fractions("1.5 1/2"), "1.5 1/2")
        out = core.read("2 * 1 1/2", {}, "in", "length", True, None, "deg")
        self.assertEqual(out.freecad, "2 in * 1.5")

    def test_mixed_units_in_a_formula(self):
        out = core.read("1/2 in + 3 mm", {}, "in", "length", True, None, "deg")
        self.assertEqual(out.freecad, "0.5 in + 3 mm")


if __name__ == "__main__":
    unittest.main()
