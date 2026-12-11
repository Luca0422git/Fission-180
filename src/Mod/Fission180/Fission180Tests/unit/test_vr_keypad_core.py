# SPDX-License-Identifier: LGPL-2.1-or-later
"""VR's number pad (fission180/vr_keypad_core.py): its keys, where each one is, and what a key
types into the value field. Runs without FreeCAD."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import vr_keypad_core as core  # noqa: E402


def typed(keys):
    """What the field shows after these keys, starting from "10 mm" with the pad fresh (a
    small model of a line edit: select all, end, type, backspace)."""
    text, selected = "10 mm", False
    t = core.Typing()
    enters = 0
    for key in keys:
        for action in t.press(key):
            if action[0] == "select_all":
                selected = True
            elif action[0] == "end":
                selected = False
            elif action[0] == "type":
                text = action[1] if selected else text + action[1]
                selected = False
            elif action[0] == "backspace":
                for _ in range(action[1]):
                    text = "" if selected else text[:-1]
                    selected = False
            elif action[0] == "enter":
                enters += 1
    return text, enters


class Keys(unittest.TestCase):
    def test_rows(self):
        self.assertEqual(core.ROWS[0], ("7", "8", "9", core.BACKSPACE))
        self.assertEqual(core.ROWS[-1], ("=",))
        self.assertEqual(core.OPS, ("+", "−", "×", "÷"))

    def test_layout_keys_are_about_3_cm(self):
        width, height, keys = core.layout(ops_open=True)
        seven = dict(keys)["7"]
        self.assertAlmostEqual(seven[2], core.KEY_M)
        self.assertAlmostEqual(seven[3], core.KEY_M)
        self.assertLess(width, 0.16)
        self.assertLess(height, 0.26)
        equals = dict(keys)["="]
        self.assertGreater(equals[2], 3 * core.KEY_M)  # a wide = bar

    def test_ops_row_only_when_open(self):
        _w, h1, closed = core.layout(ops_open=False)
        _w, h2, opened = core.layout(ops_open=True)
        self.assertNotIn("+", dict(closed))
        self.assertIn("+", dict(opened))
        self.assertEqual(h1, h2)  # the pad keeps its size

    def test_key_at(self):
        _w, _h, keys = core.layout(ops_open=False)
        x, y, w, h = dict(keys)["5"]
        self.assertEqual(core.key_at(keys, x + w / 2, y + h / 2), "5")
        self.assertIsNone(core.key_at(keys, x - core.GAP_M / 2, y + h / 2))
        self.assertIsNone(core.key_at(keys, -1, -1))


class TypingKeys(unittest.TestCase):
    def test_first_key_replaces(self):
        self.assertEqual(typed(["1", "2", ".", "5", "="]), ("12.5", 1))

    def test_backspace(self):
        self.assertEqual(typed(["1", "2", core.BACKSPACE, "3"]), ("13", 0))
        self.assertEqual(typed([core.BACKSPACE]), ("", 0))  # first: clears

    def test_unit_cycles(self):
        self.assertEqual(typed(["4", "unit"]), ("4mm", 0))
        self.assertEqual(typed(["4", "unit", "unit"]), ("4cm", 0))
        self.assertEqual(typed(["4", "unit", "unit", "unit"]), ("4m", 0))
        self.assertEqual(typed(["4", "unit", "unit", "unit", "unit"]), ("4in", 0))
        self.assertEqual(typed(["4", "unit"] + ["unit"] * 4), ("4ft", 0))
        self.assertEqual(typed(["4", "unit"] + ["unit"] * 5), ("4mm", 0))

    def test_unit_after_another_key_starts_again(self):
        self.assertEqual(typed(["4", "unit", "unit", "+", "1", "unit"]), ("4cm+1mm", 0))

    def test_unit_first_keeps_the_value(self):
        self.assertEqual(typed(["unit"]), ("10 mmmm", 0))  # (appended: the value stays)

    def test_operators(self):
        self.assertEqual(typed(["ops", "×", "2"]), ("10 mm*2", 0))
        self.assertEqual(typed(["5", "ops", "−", "(", "1", "÷", "2", ")"]), ("5-(1/2)", 0))

    def test_ops_toggles(self):
        t = core.Typing()
        self.assertEqual(t.press("ops"), [])
        self.assertTrue(t.ops_open)
        t.press("ops")
        self.assertFalse(t.ops_open)

    def test_equals_resets(self):
        t = core.Typing()
        t.press("1")
        self.assertEqual(t.press("="), [("enter",)])
        self.assertTrue(t.fresh)
        self.assertEqual(t.press("2"), [("select_all",), ("type", "2")])

    def test_unknown_key(self):
        self.assertEqual(core.Typing().press("nonsense"), [])


class KeyCodes(unittest.TestCase):
    def test_names(self):
        self.assertEqual(core.key_name("7"), "Key_7")
        self.assertEqual(core.key_name("."), "Key_Period")
        self.assertEqual(core.key_name("*"), "Key_Asterisk")
        self.assertEqual(core.key_name("m"), "Key_M")
        self.assertEqual(core.key_name("("), "Key_ParenLeft")


if __name__ == "__main__":
    unittest.main()
