# SPDX-License-Identifier: LGPL-2.1-or-later
"""VR's number pad (fission180/vr_keypad_core.py): its keys, where each one is, what a key
types into the value field, and where the pad sits (in the hole of the Y palette's ring, on the
left controller). Runs without FreeCAD."""

import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import vr_keypad_core as core  # noqa: E402
from fission180 import vr_math as m  # noqa: E402


class Field:
    """A small model of a line edit: its text, everything selected or not, the caret."""

    def __init__(self, text="10 mm", reselect=False, refill=None):
        self.text = text
        self.selected = False
        self.caret = len(text)
        self.reselect = reselect  # FreeCAD's box while Fission is not the active window:
        # after every key it selects its number again (EditableDatumLabel.setFocusToSpinbox)
        self.refill = refill  # FreeCAD's sketch box emptied: it shows the pointer's value again
        self.enters = 0
        self.tabs = 0

    def apply(self, actions):
        for action in actions:
            kind = action[0]
            if kind == "select_all":
                self.selected = True
            elif kind == "end":
                self.selected, self.caret = False, len(self.text)
            elif kind == "caret":
                # the pad's text so far: the caret after it (a unit the field shows after it
                # stays after it); an empty one: all selected (the next key replaces what the app
                # put back); else the app changed it: retyped (vr_keypad._restore)
                expected = action[1]
                if not expected:
                    self.selected = True
                    continue
                at = core.caret_after(self.text, expected)
                if at is None:
                    self.text, at = expected, len(expected)
                self.selected, self.caret = False, at
            elif kind == "type":
                for char in action[1]:
                    if self.selected:
                        self.text, self.caret, self.selected = char, 1, False
                    else:
                        self.text = self.text[: self.caret] + char + self.text[self.caret:]
                        self.caret += 1
                    if self.reselect:
                        self.selected = True
            elif kind == "backspace":
                for _ in range(action[1]):
                    if self.selected:
                        self.text, self.caret, self.selected = "", 0, False
                    elif self.caret > 0:
                        self.text = self.text[: self.caret - 1] + self.text[self.caret:]
                        self.caret -= 1
                    if not self.text and self.refill is not None:
                        self.text, self.caret = self.refill, len(self.refill)
                    if self.reselect:
                        self.selected = True
            elif kind == "enter":
                self.enters += 1
            elif kind == "tab":
                self.tabs += 1


def typed(keys, text="10 mm", reselect=False, refill=None):
    """What the field shows after these keys, starting from `text` with the pad fresh."""
    field = Field(text, reselect, refill)
    t = core.Typing()
    for key in keys:
        field.apply(t.press(key, field.text))
    return field.text, field.enters


class Keys(unittest.TestCase):
    def test_operations_always_shown_no_ops_or_equals_key(self):
        _w, _h, keys = core.layout()
        labels = [label for label, _rect in keys]
        for op in ("+", "−", "×", "÷", "(", ")"):
            self.assertIn(op, labels)
        self.assertNotIn("ops", labels)
        self.assertNotIn("=", labels)

    def test_enter_and_next(self):
        _w, _h, keys = core.layout()
        rects = dict(keys)
        self.assertIn(core.ENTER, rects)
        self.assertIn(core.NEXT, rects)
        self.assertGreater(rects[core.ENTER][2], 3 * core.KEY_M)  # a wide Enter bar
        self.assertEqual(core.ROWS[-1], (core.ENTER,))  # (with VR's keyboard: "= abc" beside it, FORMULA_ROWS)

    def test_every_key_once(self):
        _w, _h, keys = core.layout()
        labels = [label for label, _rect in keys]
        self.assertEqual(len(labels), len(set(labels)))
        for digit in "0123456789.":
            self.assertIn(digit, labels)
        self.assertIn(core.BACKSPACE, labels)
        self.assertIn("unit", labels)

    def test_keys_do_not_overlap(self):
        _w, _h, keys = core.layout()
        for i, (_a, (ax, ay, aw, ah)) in enumerate(keys):
            for _b, (bx, by, bw, bh) in keys[i + 1:]:
                apart = ax + aw <= bx or bx + bw <= ax or ay + ah <= by or by + bh <= ay
                self.assertTrue(apart)

    def test_key_at(self):
        _w, _h, keys = core.layout()
        x, y, w, h = dict(keys)["5"]
        self.assertEqual(core.key_at(keys, x + w / 2, y + h / 2), "5")
        self.assertIsNone(core.key_at(keys, x - core.GAP_M / 2, y + h / 2))
        self.assertIsNone(core.key_at(keys, -1, -1))


class FormulaKey(unittest.TestCase):
    """The Quest's pad (VR has its text keyboard there): "= abc" left of Enter hands the field to
    the VR keyboard for a parameter name or a formula (Luca: "=width/2"; the pad has no letters).
    The PC's pad is unchanged."""

    def test_the_pcs_pad_is_unchanged(self):
        self.assertEqual(core.layout(), core.layout(formula=False))
        self.assertNotIn(core.FORMULA, dict(core.layout()[2]))

    def test_left_of_enter_on_the_quest(self):
        width, height, keys = core.layout(formula=True)
        self.assertEqual((width, height), core.layout()[:2], "the same size: it fits the same place")
        rects = dict(keys)
        fx, fy, fw, fh = rects[core.FORMULA]
        ex, ey, ew, eh = rects[core.ENTER]
        self.assertAlmostEqual(fx, core.MARGIN_M)
        self.assertAlmostEqual(fw, core.KEY_M, msg="one key wide")
        self.assertAlmostEqual(fy, ey)
        self.assertAlmostEqual(ex, fx + fw + core.GAP_M)
        self.assertAlmostEqual(ex + ew, width - core.MARGIN_M, msg="Enter takes the rest of the row")
        self.assertGreater(ew, 2 * core.KEY_M)
        for label, (x, y, w, h) in keys:
            self.assertEqual(core.key_at(keys, x + w / 2, y + h / 2), label)
        others = [k for k in keys if k[0] != core.FORMULA]
        self.assertEqual([k[0] for k in others], [k[0] for k in core.layout()[2]], "every other key kept")

    def test_first_it_types_equals_and_hands_over(self):
        t = core.Typing()
        self.assertEqual(t.press(core.FORMULA, "10 mm"),
                         [("select_all",), ("type", "="), (core.TO_KEYBOARD,)])
        field = Field("10 mm")
        field.apply(core.Typing().press(core.FORMULA, field.text))
        self.assertEqual(field.text, "=", "a formula starts in place of the value")

    def test_after_other_keys_it_only_hands_over(self):
        # 2 × then a parameter's name: "2*width"
        self.assertEqual(typed(["2", "×"]), ("2*", 0))
        t = core.Typing()
        for key in ("2", "×"):
            t.press(key, "")
        self.assertEqual(t.press(core.FORMULA, "2*"), [(core.TO_KEYBOARD,)])

    def test_it_may_start_typing_into_a_box_over_the_3d_view(self):
        self.assertIn(core.FORMULA, core.VIEW_FIRST_KEYS)


class TypingKeys(unittest.TestCase):
    def test_first_key_replaces(self):
        self.assertEqual(typed(["1", "2", ".", "5", core.ENTER]), ("12.5", 1))

    def test_several_digits_even_when_the_field_selects_its_number_again(self):
        """Luca: "I can only say up to 9 millimeters". FreeCAD's sketch box selects its
        number again after every key while Fission is not the active window: the pad puts the
        caret back after what it typed, so 1 2 5 is 125, not 5."""
        self.assertEqual(typed(["1", "2", "5"], reselect=True), ("125", 0))
        self.assertEqual(typed(["1", "2", core.BACKSPACE, "3"], reselect=True), ("13", 0))

    def test_erased_then_typed_again(self):
        """FreeCAD's sketch box, emptied, shows the pointer's value again: the next key replaces
        it (it went in front of it: a 40 typed became 4030)."""
        keys = ["1", "2", "5", core.BACKSPACE, core.BACKSPACE, core.BACKSPACE, "4", "0"]
        self.assertEqual(typed(keys, "30.00 mm", refill="30.00 mm"), ("40", 0))
        self.assertEqual(typed(keys, "30.00 mm", reselect=True, refill="30.00 mm"), ("40", 0))

    def test_field_changed_meanwhile_gets_the_pads_text_again(self):
        field = Field("10 mm")
        t = core.Typing()
        field.apply(t.press("1", field.text))
        field.apply(t.press("2", field.text))
        field.text = "12.00 mm"  # (the app wrote the value its own way)
        field.apply(t.press("5", field.text))
        self.assertEqual(field.text, "125")
        field.text = "something else"
        field.apply(t.press("0", field.text))
        self.assertEqual(field.text, "1250")

    def test_a_field_that_only_starts_with_the_pads_text_gets_it_again(self):
        """Review (2026-12-12): the app put its own number in the field (FreeCAD's sketch box
        showing the pointer's 13.27 mm again) and it happens to start with what the pad typed
        ("1"): the next key went after that 1, into the app's number (123.27 mm). The field
        must show exactly what the pad typed (a unit after it allowed) to go on from it."""
        field = Field("10 mm")
        t = core.Typing()
        field.apply(t.press("1", field.text))
        field.text = "13.27 mm"
        field.apply(t.press("2", field.text))
        self.assertEqual(field.text, "12")

    def test_a_unit_the_field_shows_after_the_number_stays_after_it(self):
        field = Field("10 mm")
        t = core.Typing()
        field.apply(t.press("1", field.text))
        field.text = "1 mm"  # (a spin box that shows its unit after the number)
        field.apply(t.press("2", field.text))
        self.assertEqual(field.text, "12 mm")


    def test_minus_first_is_a_negative_number(self):
        """Luca: "I can't do any negative numbers ... if I want to extrude into a body"."""
        self.assertEqual(typed(["−", "5"]), ("-5", 0))
        self.assertEqual(typed(["−", "2", ".", "5"], reselect=True), ("-2.5", 0))

    def test_bracket_first_starts_a_formula(self):
        self.assertEqual(typed(["(", "2", "+", "3", ")", "×", "4"]), ("(2+3)*4", 0))

    def test_other_operations_first_work_on_the_value(self):
        self.assertEqual(typed(["×", "2"]), ("10 mm*2", 0))
        self.assertEqual(typed(["+", "1"]), ("10 mm+1", 0))

    def test_operations_after_a_number(self):
        self.assertEqual(typed(["5", "−", "(", "1", "÷", "2", ")"]), ("5-(1/2)", 0))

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

    def test_text_is_what_the_pad_typed(self):
        t = core.Typing()
        self.assertIsNone(t.text)
        t.press("−", "10 mm")
        t.press("4", "-")
        self.assertEqual(t.text, "-4")
        t.press(core.BACKSPACE, "-4")
        self.assertEqual(t.text, "-")
        t.press("×", "x")
        self.assertEqual(t.text, "-*")

    def test_enter_resets(self):
        t = core.Typing()
        t.press("1")
        self.assertEqual(t.press(core.ENTER), [("enter",)])
        self.assertTrue(t.fresh)
        self.assertIsNone(t.text)
        self.assertEqual(t.press("2"), [("select_all",), ("type", "2")])

    def test_next_is_tab_and_the_next_field_starts_fresh(self):
        """Luca chose Next for a rectangle's width after its height: Tab, as on the desktop."""
        t = core.Typing()
        t.press("4")
        t.press("0")
        self.assertEqual(t.press(core.NEXT), [("tab",)])
        self.assertTrue(t.fresh)
        self.assertEqual(t.press("2"), [("select_all",), ("type", "2")])

    def test_unknown_key(self):
        self.assertEqual(core.Typing().press("nonsense"), [])
        self.assertEqual(core.Typing().press("ops"), [])
        self.assertEqual(core.Typing().press("="), [])

    def test_view_first_keys(self):
        """On the 3D view (Extrude's box, a sketch tool's box) a first key is one the view
        hands to the box: a digit, the point, minus (a negative value), Enter or Next."""
        for key in "0123456789.":
            self.assertIn(key, core.VIEW_FIRST_KEYS)
        for key in ("−", core.ENTER, core.NEXT):
            self.assertIn(key, core.VIEW_FIRST_KEYS)
        for key in ("(", ")", "×", "unit", core.BACKSPACE):
            self.assertNotIn(key, core.VIEW_FIRST_KEYS)


class CaretBack(unittest.TestCase):
    """caret_after: where the pad's next key goes in what the field shows now."""

    def test_exactly_what_the_pad_typed(self):
        self.assertEqual(core.caret_after("12", "12"), 2)
        self.assertEqual(core.caret_after("-2.5", "-2.5"), 4)
        self.assertEqual(core.caret_after("4mm", "4mm"), 3)

    def test_a_unit_after_it_is_left_out(self):
        for shown in ("12 mm", "12mm", "12 °", "12°", '12"', "12 in", "12 mm^2", "12 mm²", "12 µm", "12 mm/s"):
            self.assertEqual(core.caret_after(shown, "12"), 2, shown)

    def test_anything_else_is_the_apps_own_text(self):
        for shown, pad in (("13.27 mm", "1"), ("12.00 mm", "12"), ("125", "12"), ("1e3", "1"), ("12 + 3", "12"),
                           ("", "1"), ("7", "1"), ("12 mm 3", "12")):
            self.assertIsNone(core.caret_after(shown, pad), (shown, pad))


class WordsAreTheKeyboards(unittest.TestCase):
    """The VR round 4 gave the pad an ABC page for words (names, SKETCH > Text, a search, a name in
    a formula); the merge with the Quest's text keyboard (merge/vr-round4) kept ONE way to type
    words: VR's keyboard (vr_keyboard_core), on the PC and the Quest. The pad keeps the values and
    hands a field to the keyboard with "= abc" (FormulaKey above). What the round 4 tested on the
    ABC page is tested here on the way that stays."""

    def labels(self, formula=False):
        return [label for label, _rect in core.layout(formula=formula)[2]]

    def test_the_pad_has_no_letters(self):
        for formula in (False, True):
            for label in self.labels(formula):
                self.assertFalse(len(label) == 1 and label.isalpha(), label)

    def test_a_letter_on_the_pad_types_nothing(self):
        t = core.Typing()
        self.assertEqual(t.press("q", "1"), [])

    def test_a_formula_with_a_name_pad_then_keyboard(self):
        """width/2 in a value box (the round 4's "a formula across both pages"): "= abc" on the
        pad types "=" and hands the field over, VR's keyboard types the rest (its signs page has
        "/" and the digits)."""
        from fission180 import vr_keyboard_core as kb

        field = Field("12 mm")
        actions = core.Typing().press(core.FORMULA, field.text)
        self.assertIn((core.TO_KEYBOARD,), actions)
        field.apply([a for a in actions if a[0] != core.TO_KEYBOARD])
        typing = kb.Typing()
        for label in ["w", "i", "d", "t", "h", kb.SYMBOLS, "/", "2"]:
            for action in typing.press(label):
                if action[0] == kb.TEXT:
                    field.text += action[1]
        self.assertEqual(field.text, "=width/2")

    def test_a_name_with_a_capital_on_the_keyboard(self):
        """The round 4's "Shift once is one capital", on VR's keyboard: ⇧ b r a c k e t."""
        from fission180 import vr_keyboard_core as kb

        typing, text = kb.Typing(), ""
        for label in [kb.SHIFT] + list("bracket"):
            for action in typing.press(label):
                if action[0] == kb.TEXT:
                    text += action[1]
        self.assertEqual(text, "Bracket")

    def test_enter_in_a_text_of_several_lines_is_a_new_line(self):
        """SKETCH > Text's box holds lines: on VR's keyboard Enter is the Return key there (a new
        line) and the keyboard stays; in a one-line field Enter takes it and steps aside."""
        from fission180 import vr_keyboard_core as kb

        several = kb.Typing().press(kb.ENTER, True)
        one = kb.Typing().press(kb.ENTER, False)
        self.assertIn((kb.KEY, "Return"), several)
        self.assertNotIn((kb.DONE,), several)
        self.assertIn((kb.DONE,), one)


class KeyCodes(unittest.TestCase):
    def test_names(self):
        self.assertEqual(core.key_name("7"), "Key_7")
        self.assertEqual(core.key_name("."), "Key_Period")
        self.assertEqual(core.key_name("*"), "Key_Asterisk")
        self.assertEqual(core.key_name("-"), "Key_Minus")
        self.assertEqual(core.key_name("m"), "Key_M")
        self.assertEqual(core.key_name("("), "Key_ParenLeft")
        self.assertEqual(core.key_name(" "), "Key_Space")


_S = math.sqrt(0.5)
FRAME = ((0.0, 0.03, 0.0), m.from_axes((1.0, 0.0, 0.0), (0.0, _S, -_S), (0.0, _S, _S)))


class Place(unittest.TestCase):
    """Luca: "in between the controller and the selection wheel of all the tools. There's some
    empty space that it could fit in": inside the tool ring's inner radius, static to the
    left controller."""

    def corners(self, radius):
        width, height, _keys = core.layout()
        scale = core.fit_scale(radius, width, height)
        w, h = width * scale, height * scale
        pose = core.pad_pose(FRAME, w)
        local = m.pose_mul(m.pose_inverse(FRAME), pose)  # in the palette's plane
        cx, cy, cz = local[0]
        return scale, [(cx + sx * w / 2, cy + sy * h / 2, cz) for sx in (-1, 1) for sy in (-1, 1)], local

    def test_fits_inside_the_ring(self):
        for radius in (0.075, 0.09, 0.12):
            scale, corners, local = self.corners(radius)
            for x, y, _z in corners:
                self.assertLessEqual(math.hypot(x, y), radius - core.PAD_EDGE + 1e-9)
                self.assertGreaterEqual(x, core.PAD_GAP - 1e-9)  # right of the controller
            self.assertGreater(scale, 0.2)

    def test_as_big_as_fits(self):
        scale, corners, _local = self.corners(0.09)
        far = max(math.hypot(x, y) for x, y, _z in corners)
        self.assertAlmostEqual(far, 0.09 - core.PAD_EDGE, places=6)

    def test_never_bigger_than_true_size(self):
        width, height, _keys = core.layout()
        self.assertEqual(core.fit_scale(5.0, width, height), 1.0)

    def test_in_the_palettes_plane_in_front_of_it(self):
        _scale, _corners, local = self.corners(0.09)
        self.assertAlmostEqual(local[0][2], core.PAD_LIFT)
        self.assertTrue(all(abs(a - b) < 1e-9 for a, b in zip(local[1], (0.0, 0.0, 0.0, 1.0))))
        self.assertAlmostEqual(local[0][1], 0.0)  # level with the ring's centre

    def test_ring_radius_fallback(self):
        class NoRing:
            pass

        class Ring:
            RING_INNER_M = 0.11

        self.assertEqual(core.ring_inner(NoRing()), core.RING_INNER_FALLBACK)
        self.assertEqual(core.ring_inner(Ring()), 0.11)
        self.assertEqual(core.RING_INNER_FALLBACK, 0.09)


if __name__ == "__main__":
    unittest.main()
