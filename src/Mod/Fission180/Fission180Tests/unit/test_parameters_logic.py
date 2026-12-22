# SPDX-License-Identifier: LGPL-2.1-or-later
"""if, and, or, not, sign, log and names with accents in formulas (no FreeCAD)."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import parameters_core as core  # noqa: E402

KINDS = {"W": "length", "N": "number", "Gr\u00f6\u00dfe": "length"}


def read(text, expect="length"):
    return core.read(text, KINDS, "mm", expect)


class Logic(unittest.TestCase):
    def test_written_for_freecad(self):
        for typed, want in (
            ("if(W > 30 mm; 5; 9 mm)", "(Parameters.F180_W > 30 mm ? 5 mm : 9 mm)"),
            ("log(100) * 1 mm", "log10(100) * 1 mm"),
            ("ln(N) * 1 mm", "log(Parameters.F180_N) * 1 mm"),
        ):
            self.assertEqual(read(typed).freecad, want)

    def test_shown_as_typed(self):
        for typed in (
            "if(W > 30 mm; 5 mm; 9 mm)",
            "if(and(W > 30 mm; N < 9; N > 1); 25 mm; 9 mm)",
            "if(or(N == 5; not(N > 2)); 1 mm; if(N > 3; 2 mm; 3 mm))",
            "if(or(and(N > 3; W > 30 mm); N == 0); 7 mm; 8 mm)",
            "log(N) * 1 mm + ln(N) * 1 mm",
            "Gr\u00f6\u00dfe * 2",
        ):
            self.assertEqual(read(typed).formula, typed)

    def test_no_condition_inside_a_condition(self):
        # (FreeCAD writes it without its brackets: another formula once opened again)
        for typed in ("if(if(N > 3; 1; 0) = 1; 2; 3)", "((N > 3 ? 1 : 0) == 1) ? 2 : 3"):
            with self.assertRaisesRegex(core.ParameterError, "inside the condition"):
                read(typed)
        for typed in ("if(and(N > 3; not(N > 5)); 1; 2)", "sign(N) * W"):
            read(typed)  # (no condition inside one: taken)

    def test_said_in_words(self):
        for typed, words in (
            ("if(N > 3; 5 mm)", "is written like this: if"),
            ("random() * 5", "every edit"),
            ("wobble(3)", "is not a function"),
        ):
            with self.assertRaisesRegex(core.ParameterError, words):
                read(typed)


class Accents(unittest.TestCase):
    def test_names(self):
        for name in ("Gr\u00f6\u00dfe", "\u00c9paisseur_2", "\u5bbd", "na\u00efve", "W", "Width"):
            core.check_name(name)
            prop = core.prop_name(name)
            self.assertTrue(prop.isascii() and prop.isidentifier(), prop)
            self.assertEqual(core.display_name(prop), name)

    def test_one_name_however_it_is_typed(self):
        # (an o and a combining diaeresis, as a Mac types it)
        self.assertEqual(read("Gro\u0308\u00dfe * 2").names, ["Gr\u00f6\u00dfe"])

    def test_not_names(self):
        for name in ("2a", "a b", "a-b", "\u00b5", "if", "and", "sign", "a\u20ac"):
            with self.assertRaises(core.ParameterError):
                core.check_name(name)

    def test_made_while_typing(self):
        self.assertEqual(core.split_assignment("H\u00f6he = 5 mm"), ("H\u00f6he", "5 mm"))


if __name__ == "__main__":
    unittest.main()
