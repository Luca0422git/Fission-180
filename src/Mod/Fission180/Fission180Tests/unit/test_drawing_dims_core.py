# SPDX-License-Identifier: LGPL-2.1-or-later
"""Dimension text (drawing_dims_core): the Dimension dialog's override, text before and
after, precision, tolerances (symmetric, deviation, limits, ISO fits), basic and
reference dimensions."""

import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from fission180 import drawing_dims_core as dc  # noqa: E402

DIA = "⌀"


class SettingsTests(unittest.TestCase):
    def test_defaults_store_nothing(self):
        self.assertEqual(dc.to_json({}), "{}")
        self.assertTrue(dc.is_default(None))
        self.assertEqual(json.loads(dc.to_json({"tolerance": "Fit"})), {"tolerance": "Fit"})

    def test_bad_values_fall_back(self):
        s = dc.settings({"tolerance": "Nonsense", "upper": "x", "unknown": 1})
        self.assertEqual(s["tolerance"], "None")
        self.assertEqual(s["upper"], 0.0)
        self.assertNotIn("unknown", s)
        self.assertEqual(dc.settings('{"basic": true}')["basic"], True)
        self.assertEqual(dc.settings("not json")["tolerance"], "None")


class NumberTests(unittest.TestCase):
    def test_default_precision(self):
        self.assertEqual(dc.number(60.0), "60")
        self.assertEqual(dc.number(12.5), "12.5")
        self.assertEqual(dc.number(12.3456), "12.35")
        self.assertEqual(dc.number(25.4, units="in"), "1")
        self.assertEqual(dc.number(-0.0001), "0")

    def test_fixed_precision_keeps_zeros(self):
        self.assertEqual(dc.decimals_of("0.123", "mm"), 3)
        self.assertEqual(dc.decimals_of("0", "mm"), 0)
        self.assertIsNone(dc.decimals_of("Default", "mm"))
        self.assertEqual(dc.number(60.0, 3), "60.000")
        self.assertEqual(dc.number(12.46, 0), "12")

    def test_tolerance_numbers(self):
        self.assertEqual(dc.tolerance_number(0.018, None, "mm"), "+0.018")
        self.assertEqual(dc.tolerance_number(-0.02, None, "mm"), "-0.020")
        self.assertEqual(dc.tolerance_number(0.0, None, "mm"), "0")
        self.assertEqual(dc.tolerance_number(0.0254, None, "in"), "+0.0010")


class TextTests(unittest.TestCase):
    def test_plain(self):
        t = dc.texts(60.0, "Distance")
        self.assertEqual(t["main"], "60")
        self.assertEqual((t["over"], t["under"], t["framed"]), ("", "", False))
        self.assertEqual(dc.texts(12.0, "Diameter")["main"], DIA + "12")
        self.assertEqual(dc.texts(5.0, "Radius")["main"], "R5")
        self.assertEqual(dc.texts(90.0, "Angle")["main"], "90°")

    def test_prefix_suffix_override(self):
        t = dc.texts(12.0, "Diameter", data={"prefix": "4x ", "suffix": " THRU"})
        self.assertEqual(t["main"], "4x " + DIA + "12 THRU")
        t = dc.texts(12.0, "Diameter", data={"override": "12.7"})
        self.assertEqual(t["main"], DIA + "12.7")

    def test_symmetric(self):
        t = dc.texts(40.0, data={"tolerance": "Symmetric", "upper": 0.1})
        self.assertEqual(t["main"], "40 ±0.100")
        t = dc.texts(40.0, data={"tolerance": "Symmetric", "upper": 0.1, "tol_precision": "0.1"})
        self.assertEqual(t["main"], "40 ±0.1")

    def test_deviation(self):
        t = dc.texts(40.0, data={"tolerance": "Deviation", "upper": 0.1, "lower": -0.05})
        self.assertEqual((t["main"], t["over"], t["under"]), ("40", "+0.100", "-0.050"))

    def test_limits(self):
        t = dc.texts(
            40.0, data={"tolerance": "Limits", "upper": 0.1, "lower": -0.05, "precision": "0.12"}
        )
        self.assertEqual(t["lines"], ["40.10", "39.95"])
        self.assertEqual(
            dc.limit_values(40.0, {"tolerance": "Limits", "upper": 0.1, "lower": -0.05}),
            (40.1, 39.95),
        )

    def test_fit_class(self):
        data = {"tolerance": "Fit", "fit": "H7/g6", "fit_member": "Hole"}
        self.assertEqual(dc.texts(12.0, "Diameter", data=data)["main"], DIA + "12 H7")
        data["fit_member"] = "Shaft"
        self.assertEqual(dc.texts(12.0, "Diameter", data=data)["main"], DIA + "12 g6")

    def test_fit_with_tolerances_and_limits(self):
        data = {"tolerance": "Fit", "fit": "H7/g6", "fit_display": "Class and tolerances"}
        t = dc.texts(12.0, "Diameter", data=data)
        self.assertEqual((t["main"], t["over"], t["under"]), (DIA + "12 H7", "+0.018", "0"))
        data["fit_display"] = "Limits"
        t = dc.texts(12.0, "Diameter", data=data)
        self.assertEqual(t["lines"], [DIA + "12.018", DIA + "12.000"])
        self.assertEqual(t["over"], "")
        data["fit_display"] = "Fit"
        self.assertEqual(dc.texts(12.0, "Diameter", data=data)["main"], DIA + "12 H7/g6")
        lim = dc.limit_values(12.0, {"tolerance": "Fit", "fit": "H7/g6"})
        self.assertAlmostEqual(lim[0], 12.018)
        self.assertAlmostEqual(lim[1], 12.0)

    def test_fit_out_of_range_says_why(self):
        t = dc.texts(600.0, "Diameter", data={"tolerance": "Fit"})
        self.assertIn("500", t["main"])
        self.assertIn("500", dc.validate({"tolerance": "Fit"}, 600.0, "Diameter"))

    def test_basic_and_reference(self):
        t = dc.texts(30.0, data={"basic": True, "tolerance": "Deviation", "upper": 0.1})
        self.assertTrue(t["framed"])
        self.assertEqual((t["main"], t["over"]), ("30", ""))
        t = dc.texts(30.0, "Diameter", data={"reference": True})
        self.assertEqual(t["main"], "(" + DIA + "30)")

    def test_angles(self):
        t = dc.texts(45.0, "Angle", data={"tolerance": "Symmetric", "upper": 0.5})
        self.assertEqual(t["main"], "45° ±0.50°")
        self.assertIn("angle", dc.validate({"tolerance": "Fit"}, 45.0, "Angle"))

    def test_inches(self):
        t = dc.texts(
            25.4, data={"tolerance": "Deviation", "upper": 0.127, "lower": 0.0}, units="in"
        )
        self.assertEqual((t["main"], t["over"], t["under"]), ("1", "+0.0050", "0"))

    def test_one_line(self):
        t = dc.texts(
            12.0, "Diameter", data={"tolerance": "Fit", "fit_display": "Class and tolerances"}
        )
        self.assertEqual(dc.one_line(t), DIA + "12 H7 +0.018/0")
        t = dc.texts(30.0, data={"basic": True})
        self.assertEqual(dc.one_line(t), "[30]")

    def test_validate(self):
        self.assertEqual(dc.validate({}), "")
        self.assertIn("upper", dc.validate({"tolerance": "Deviation", "upper": -0.1, "lower": 0.1}))
        self.assertIn("±", dc.validate({"tolerance": "Symmetric", "upper": 0.0}))
        self.assertIn("H7", dc.validate({"tolerance": "Fit", "fit": "H7"}))



class DocumentTests(unittest.TestCase):
    """The drawing's own settings (drawing_settings.py) and a dimension's before them."""

    def said(self, value, kind="Distance", units="mm", data=None, **document):
        return dc.texts(value, kind, units, data or {}, document)["main"]

    def test_nothing_set_is_as_before(self):
        self.assertEqual(self.said(12.5), "12.5")
        self.assertEqual(self.said(25.4, units="in"), "1")

    def test_precision_and_zeros(self):
        self.assertEqual(self.said(10, linear="0.123"), "10")
        self.assertEqual(self.said(10, linear="0.123", trailing=True), "10.000")
        self.assertEqual(self.said(12.3456, linear="0.1"), "12.3")
        self.assertEqual(self.said(0.5, leading=False), ".5")
        self.assertEqual(self.said(-0.5, leading=False), "-.5")
        self.assertEqual(self.said(0, leading=False), "0")
        self.assertEqual(self.said(100, linear="0"), "100")

    def test_a_dimensions_own_go_first(self):
        self.assertEqual(self.said(10, data={"precision": "0.12"}, linear="0"), "10.00")
        self.assertEqual(self.said(10, data={"trailing": "Hide", "precision": "0.12"}), "10")
        self.assertEqual(self.said(25.4, data={"alternate": "Hide"}, alternate=True), "25.4")
        self.assertEqual(self.said(25.4, data={"alternate": "Show"}), "25.4 [1]")

    def test_two_units(self):
        self.assertEqual(self.said(12.7, units="in", alternate=True), "0.5 [12.7]")
        self.assertEqual(self.said(12.7, alternate=True, units_shown=True), "12.7 mm [0.5 in]")
        self.assertEqual(self.said(20, "Diameter", alternate=True), "\u230020 [\u23000.787]")
        limits = {"tolerance": "Limits", "upper": 0.1, "lower": -0.1}
        got = self.said(25.4, data=limits, alternate=True)
        self.assertEqual(got, "25.5 [1.004]\n25.3 [0.996]")
        self.assertEqual(self.said(25.4, data={"override": "SEE A"}, alternate=True), "SEE A")

    def test_angles(self):
        self.assertEqual(self.said(45, "Angle", angular="0.1", trailing=True), "45.0\u00b0")
        self.assertEqual(self.said(45, "Angle", alternate=True, units_shown=True), "45\u00b0")


    def test_fractions_of_an_inch(self):
        inch = 25.4
        for value, step, want in (
            (1.375, "1/16", "1 3/8"),
            (0.3125, "1/16", "5/16"),
            (2.0, "1/64", "2"),
            (0.0, "1/8", "0"),
            (1.97, "1/16", "2"),  # (31.52 sixteenths: 32)
            (1.95, "1/16", "1 15/16"),  # (31.2: 31)
            (0.999, "1/16", "1"),
        ):
            self.assertEqual(dc.fraction(value * inch, step), want)
        said = self.said(34.925, units="in", fraction="1/16", alternate=True, units_shown=True)
        self.assertEqual(said, "1 3/8 in [34.92 mm]")
        self.assertEqual(self.said(34.925, units="mm", fraction="1/16"), "34.92")
        own = {"precision": "0.123"}
        self.assertEqual(self.said(34.925, units="in", data=own, fraction="1/16"), "1.375")
        self.assertEqual(self.said(12.7, "Radius", units="in", fraction="1/8"), "R1/2")


class TextInItsLine(unittest.TestCase):
    """What the PDFs showed (3.5 mm text, 3.5 mm arrows): the line is broken for the text where
    that was readable, the text goes beside it where the line ran through it."""

    def fits(self, length, along, wide, off=0.0):
        return dc.text_fits_line(length, off, along, wide, 3.5, 3.5)

    def test_level(self):
        self.assertFalse(self.fits(16.5, (1.0, 0.0), 6.9))
        self.assertTrue(self.fits(18.0, (1.0, 0.0), 6.9))
        self.assertFalse(self.fits(21.0, (1.0, 0.0), 11.5))
        self.assertTrue(self.fits(22.5, (1.0, 0.0), 11.5))

    def test_upright(self):
        self.assertFalse(self.fits(12.7, (0.0, 1.0), 6.9))
        self.assertFalse(self.fits(16.5, (0.0, 1.0), 6.9))
        self.assertTrue(self.fits(19.5, (0.0, -1.0), 11.5))

    def test_text_moved_to_an_end(self):
        self.assertTrue(self.fits(76.2, (1.0, 0.0), 6.9, 20.0))
        self.assertFalse(self.fits(76.2, (1.0, 0.0), 6.9, 45.0))


if __name__ == "__main__":
    unittest.main()
