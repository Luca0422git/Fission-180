# SPDX-License-Identifier: LGPL-2.1-or-later
"""The lengths of an answer's sentences in the unit of the design (fission180/ai/person_units.py)."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from fission180.ai import person_units  # noqa: E402

INCH = ("in", 25.4)


class Inches(unittest.TestCase):
    def test_fractions_come_back_as_given(self):
        for value, said in (
            (17 / 64, "17/64"), (2.125, "2 1/8"), (0.5, "0.5"), (2.25, "2.25"), (0.375, "3/8"),
            (-0.375, "-3/8"), (0.7071, "0.7071"), (0, "0"), (4, "4"), (6.747 / 25.4, "17/64"),
        ):  # fmt: skip
            self.assertEqual(person_units.inches(value), said)

    def test_sentences(self):
        for text, said in (
            ("Extrude 9.525 mm", "Extrude 3/8 in"),
            ("50.8 x 25.4 x 38.1 mm", "2 x 1 x 1.5 in"),
            ("moved [0, -12.7, 0] mm", "moved [0, -0.5, 0] in"),
            ("D = 0.25 in (6.35 mm)", "D = 0.25 in (6.35 mm)"),
            ("16387.064 mm3", "1 in3"),
            ("2 holes, 12.7 mm across", "2 holes, 0.5 in across"),
            ("a feed of 5 mm/min", "a feed of 5 mm/min"),
            ('Done. 25.4 mm\n{"a": "25.4 mm"}', 'Done. 1 in\n{"a": "25.4 mm"}'),
            ('{"a": "25.4 mm"}', '{"a": "25.4 mm"}'),
        ):
            self.assertEqual(person_units.sentences(text, INCH), said)

    def test_a_design_in_mm_reads_as_before(self):
        text = "Extrude 9.525 mm, 100 mm3"
        self.assertEqual(person_units.sentences(text, ("mm", 1.0)), text)
        self.assertIsNone(person_units.sentences(None, INCH))

    def test_shown(self):
        self.assertEqual(person_units.shown("0.265625 in"), "17/64 in")
        self.assertEqual(person_units.shown("25 mm"), "25 mm")
        self.assertIsNone(person_units.shown(None))


if __name__ == "__main__":
    unittest.main()
