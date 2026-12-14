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
        self.assertEqual(core.ROWS[-1], ((core.ABC, 1), (core.ENTER, 3)))  # the ABC key beside it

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

    def test_a_name_has_no_unit_after_it(self):
        """In a name field, letters after what the pad typed are the app's (a completion)."""
        self.assertIsNone(core.caret_after("Arial", "Ar", unit=False))
        self.assertEqual(core.caret_after("Ar", "Ar", unit=False), 2)
        self.assertEqual(core.caret_after("a\nb", "a\nb", unit=False), 3)

    def test_anything_else_is_the_apps_own_text(self):
        for shown, pad in (("13.27 mm", "1"), ("12.00 mm", "12"), ("125", "12"), ("1e3", "1"), ("12 + 3", "12"),
                           ("", "1"), ("7", "1"), ("12 mm 3", "12")):
            self.assertIsNone(core.caret_after(shown, pad), (shown, pad))


def typed_on(keys, text="10 mm", page=None, multiline=False):
    """What the field shows after these keys pressed on the whole pad (its pages, Shift)."""
    field = Field(text)
    pad = core.Keyboard()
    pad.start(page or core.NUMBERS)
    for key in keys:
        field.apply(pad.press(key, field.text, multiline=multiline))
    return field.text, field.enters


class LetterPage(unittest.TestCase):
    """Luca's swarm (2026-12-14): the audit's items 5 and 6, "you can't type words": an ABC page
    on the pad (a compact QWERTY in the same place) for names, the text of SKETCH > Text, a
    search, and a parameter's name in a formula (width/2)."""

    def labels(self, page):
        return [label for label, _rect in core.layout(page)[2]]

    def test_qwerty_rows(self):
        rows = ["".join(label for label in self.labels(core.LETTERS) if len(label) == 1 and label.isalpha()
                        and core.layout(core.LETTERS)[2][self.labels(core.LETTERS).index(label)][1][1] == y)
                for y in sorted({rect[1] for _l, rect in core.layout(core.LETTERS)[2]})]
        self.assertEqual([r for r in rows if r][:3], ["qwertyuiop", "asdfghjkl", "zxcvbnm"])

    def test_every_letter_once_and_the_keys_text_needs(self):
        labels = self.labels(core.LETTERS)
        self.assertEqual(len(labels), len(set(labels)))
        for letter in "abcdefghijklmnopqrstuvwxyz":
            self.assertIn(letter, labels)
        for key in (core.SHIFT, core.SPACE, core.BACKSPACE, core.ENTER, core.NUMBERS_KEY, "_", "-"):
            self.assertIn(key, labels)

    def test_keys_do_not_overlap_and_stay_on_the_pad(self):
        width, height, keys = core.layout(core.LETTERS)
        for i, (_a, (ax, ay, aw, ah)) in enumerate(keys):
            self.assertTrue(0.0 <= ax and ax + aw <= width + 1e-9 and 0.0 <= ay and ay + ah <= height + 1e-9)
            for _b, (bx, by, bw, bh) in keys[i + 1:]:
                self.assertTrue(ax + aw <= bx or bx + bw <= ax or ay + ah <= by or by + bh <= ay)

    def test_a_wide_space_and_enter(self):
        rects = dict(core.layout(core.LETTERS)[2])
        self.assertGreater(rects[core.SPACE][2], 3 * core.KEY_M)
        self.assertGreater(rects[core.ENTER][2], rects["q"][2])

    def test_number_page_has_the_abc_key(self):
        self.assertIn(core.ABC, self.labels(core.NUMBERS))
        self.assertNotIn(core.ABC, self.labels(core.LETTERS))
        self.assertEqual(core.layout(), core.layout(core.NUMBERS))

    def test_fits_the_ring_with_keys_big_enough_to_hit(self):
        """In the same hole of the Y palette's ring as the number pad (vr_menus_core.RING_INNER_M),
        its letters at least 10 mm wide (the number keys are about 23 mm)."""
        from fission180 import vr_menus_core

        radius = core.ring_inner(vr_menus_core)
        width, height, keys = core.layout(core.LETTERS)
        scale = core.fit_scale(radius, width, height)
        far = math.hypot(core.PAD_GAP + scale * width, scale * height / 2.0)
        self.assertLessEqual(far, radius - core.PAD_EDGE + 1e-9)
        self.assertGreaterEqual(dict(keys)["q"][2] * scale, 0.010)

    def test_display_on_every_page(self):
        for page in core.PAGES:
            x, y, w, h = core.display_rect(page)
            width, _h, keys = core.layout(page)
            self.assertAlmostEqual(x + w + core.MARGIN_M, width)
            self.assertTrue(all(rect[1] >= y + h for _l, rect in keys))


class PadKeys(unittest.TestCase):
    """The whole pad: its two pages and Shift around Typing."""

    def test_a_name(self):
        self.assertEqual(typed_on(["b", "o", "l", "t", core.ENTER], "Body", core.LETTERS), ("bolt", 1))

    def test_shift_once_is_one_capital(self):
        keys = [core.SHIFT, "b", "r", "a", "c", "k", "e", "t"]
        self.assertEqual(typed_on(keys, "Body", core.LETTERS), ("Bracket", 0))

    def test_shift_twice_locks_capitals_a_third_time_lets_go(self):
        keys = [core.SHIFT, core.SHIFT, "m", "x", core.SHIFT, "a"]
        self.assertEqual(typed_on(keys, "", core.LETTERS), ("MXa", 0))

    def test_shift_shows_capitals(self):
        pad = core.Keyboard()
        pad.start(core.LETTERS)
        self.assertEqual(pad.shown("q"), "q")
        pad.press(core.SHIFT)
        self.assertEqual(pad.shown("q"), "Q")
        self.assertEqual(pad.shown(core.ENTER), core.ENTER)
        self.assertEqual(pad.shift, 1)

    def test_space_underscore_and_hyphen(self):
        keys = ["m", "3", core.SPACE, "b", "_", "x", "-", "y"]
        self.assertEqual(typed_on(keys, "", core.LETTERS)[0], "m b_x-y")  # (3 is on the other page)

    def test_a_formula_across_both_pages(self):
        """width/2: the name on the ABC page, the rest on the number page; switching pages
        keeps what was typed (the first key replaced the value)."""
        keys = [core.ABC, "w", "i", "d", "t", "h", core.NUMBERS_KEY, "÷", "2", core.ENTER]
        self.assertEqual(typed_on(keys, "12 mm"), ("width/2", 1))

    def test_switching_pages_types_nothing(self):
        pad = core.Keyboard()
        pad.start(core.NUMBERS)
        self.assertEqual(pad.press(core.ABC, "12"), [])
        self.assertEqual(pad.page, core.LETTERS)
        self.assertEqual(pad.press(core.NUMBERS_KEY, "12"), [])
        self.assertEqual(pad.page, core.NUMBERS)
        self.assertTrue(pad.typing.fresh)  # (the next key still replaces the value)

    def test_start_opens_a_page_afresh(self):
        pad = core.Keyboard()
        pad.start(core.LETTERS)
        pad.press(core.SHIFT)
        pad.press("a", "x")
        pad.start(core.NUMBERS)
        self.assertEqual((pad.page, pad.shift, pad.typing.fresh), (core.NUMBERS, 0, True))

    def test_letters_on_the_number_page_are_not_keys(self):
        pad = core.Keyboard()
        pad.start(core.NUMBERS)
        self.assertEqual(pad.press("q", "1"), [])

    def test_enter_in_a_text_of_several_lines_is_a_new_line(self):
        """SKETCH > Text's box holds lines: Enter starts the next one (as on the desktop), and
        the typing goes on (the next letter does not replace the text)."""
        keys = ["a", core.ENTER, "b"]
        self.assertEqual(typed_on(keys, "Text", core.LETTERS, multiline=True), ("a\nb", 0))

    def test_view_keys(self):
        """On the 3D view (a sketch tool's box) a letter is the tool's shortcut until something
        was typed (the tool takes letters into its box once a value is being typed)."""
        pad = core.Keyboard()
        pad.start(core.NUMBERS)
        self.assertFalse(core.view_allows("w", pad.typing))
        self.assertFalse(core.view_allows(core.SPACE, pad.typing))
        self.assertTrue(core.view_allows("2", pad.typing))
        self.assertTrue(core.view_allows(core.ABC, pad.typing))  # (a page: nothing typed)
        pad.press("2", "10 mm")
        self.assertTrue(core.view_allows("w", pad.typing))
        pad.press(core.BACKSPACE, "2")
        self.assertFalse(core.view_allows("w", pad.typing))  # (emptied again)
        self.assertTrue(core.view_allows("(", pad.typing))


class KeyCodes(unittest.TestCase):
    def test_names(self):
        self.assertEqual(core.key_name("7"), "Key_7")
        self.assertEqual(core.key_name("."), "Key_Period")
        self.assertEqual(core.key_name("*"), "Key_Asterisk")
        self.assertEqual(core.key_name("-"), "Key_Minus")
        self.assertEqual(core.key_name("m"), "Key_M")
        self.assertEqual(core.key_name("("), "Key_ParenLeft")
        self.assertEqual(core.key_name("M"), "Key_M")
        self.assertEqual(core.key_name("_"), "Key_Underscore")
        self.assertEqual(core.key_name(" "), "Key_Space")
        self.assertEqual(core.key_name("\n"), "Key_Return")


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
