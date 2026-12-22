# SPDX-License-Identifier: LGPL-2.1-or-later
"""VR's text keyboard (fission180/vr_keyboard_core.py): its keys and pages, what each key
types, what its line shows (never a password), and where it sits on the left controller (clear
of the dialogs and the X panel). Runs without FreeCAD."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import vr_keyboard_core as core  # noqa: E402
from fission180 import vr_keypad_core  # noqa: E402
from fission180 import vr_math as m  # noqa: E402
from fission180 import vr_menus_core  # noqa: E402
from fission180 import vr_panels_core  # noqa: E402


class Field:
    """A small model of a line edit fed with the keyboard's actions (as Qt's QLineEdit takes
    the key presses vr_keyboard sends)."""

    def __init__(self, text="", multiline=False):
        self.text = text
        self.caret = len(text)
        self.multiline = multiline
        self.returns = self.tabs = self.done = 0

    def type(self, typing, labels):
        for label in labels:
            for action in typing.press(label, self.multiline):
                if action[0] == core.TEXT:
                    self.text = self.text[: self.caret] + action[1] + self.text[self.caret:]
                    self.caret += len(action[1])
                elif action == (core.KEY, "Backspace"):
                    if self.caret:
                        self.text = self.text[: self.caret - 1] + self.text[self.caret:]
                        self.caret -= 1
                elif action == (core.KEY, "Left"):
                    self.caret = max(self.caret - 1, 0)
                elif action == (core.KEY, "Right"):
                    self.caret = min(self.caret + 1, len(self.text))
                elif action == (core.KEY, "Return"):
                    self.returns += 1
                    if self.multiline:
                        self.text = self.text[: self.caret] + "\n" + self.text[self.caret:]
                        self.caret += 1
                elif action == (core.KEY, "Tab"):
                    self.tabs += 1
                elif action == (core.DONE,):
                    self.done += 1
        return self


class LayoutTest(unittest.TestCase):
    def test_every_row_is_the_same_width(self):
        width, _h = core.size()
        for page in (core.LETTERS_PAGE, core.SYMBOLS_PAGE):
            rows = {}
            for label, (x, y, w, h) in core.layout(page):
                rows.setdefault(round(y, 6), []).append((x, w))
                self.assertAlmostEqual(h, core.KEY_M)
            self.assertEqual(len(rows), 5)
            for keys in rows.values():
                right = max(x + w for x, w in keys)
                self.assertAlmostEqual(right, width - core.MARGIN_M, places=9)
                self.assertAlmostEqual(min(x for x, _w in keys), core.MARGIN_M, places=9)

    def test_keys_do_not_overlap_and_stay_inside(self):
        width, height = core.size()
        for page in (core.LETTERS_PAGE, core.SYMBOLS_PAGE):
            keys = core.layout(page)
            labels = [k[0] for k in keys]
            self.assertEqual(len(labels), len(set(labels)), page)
            for label, (x, y, w, h) in keys:
                self.assertGreaterEqual(x, 0.0)
                self.assertLessEqual(x + w, width + 1e-12)
                self.assertLessEqual(y + h, height + 1e-12)
                self.assertEqual(core.key_at(keys, x + w / 2, y + h / 2), label)
            dx, dy, dw, dh = core.display_rect()
            self.assertIsNone(core.key_at(keys, dx + dw / 2, dy + dh / 2))  # (the line, no key)

    def test_the_letters_page_has_the_alphabet_and_digits(self):
        labels = {k[0] for k in core.layout(core.LETTERS_PAGE)}
        for char in "abcdefghijklmnopqrstuvwxyz0123456789-_.,":
            self.assertIn(char, labels)
        for key in (core.BACKSPACE, core.SHIFT, core.ENTER, core.NEXT, core.HIDE, core.SPACE, core.LEFT,
                    core.RIGHT, core.SYMBOLS, core.ESC):
            self.assertIn(key, labels)

    def test_esc_on_both_pages(self):
        for page in (core.LETTERS_PAGE, core.SYMBOLS_PAGE):
            rects = dict(core.layout(page))
            self.assertIn(core.ESC, rects, page)
            self.assertAlmostEqual(rects[core.ESC][2], core.KEY_M, msg="one key wide")
            self.assertGreaterEqual(rects[core.SPACE][2], 3 * core.KEY_M, "the space bar still wide")

    def test_the_signs_page(self):
        labels = {k[0] for k in core.layout(core.SYMBOLS_PAGE)}
        for char in "@#$%&*+=()/!?:;'\"<>~[]{}\\|^`" + core.DEGREE:
            self.assertIn(char, labels)
        self.assertIn(core.LETTERS, labels)
        self.assertNotIn(core.SHIFT, labels)

    def test_size_is_a_small_tablet(self):
        width, height = core.size()
        self.assertAlmostEqual(width, 0.26, places=6)
        self.assertAlmostEqual(height, 0.145, places=6)


class PlaceTest(unittest.TestCase):
    def test_clear_of_the_dialogs_and_the_x_panel(self):
        width, height = core.size()
        corners = core.corners(width, height)
        # the dialogs sit left of -LEFT_GAP; the X panel right of X_RIGHT and above X_ABOVE
        self.assertTrue(all(x > -vr_panels_core.LEFT_GAP for x, _y in corners), corners)
        self.assertTrue(all(y < vr_panels_core.X_ABOVE for _x, y in corners), corners)
        # below the controller (it stays visible above the keyboard)
        self.assertTrue(all(y < 0.0 for _x, y in corners))

    def test_pose_is_in_the_plane_and_never_turns(self):
        width, height = core.size()
        frame = vr_panels_core.READ_FRAME
        pose = core.keyboard_pose(frame, width, height)
        left, top = core.place(width, height)
        expected = m.pose_mul(frame, ((left + width / 2, top - height / 2, core.LIFT), core.NO_TURN))
        for a, b in zip(pose[0] + pose[1], expected[0] + expected[1]):
            self.assertAlmostEqual(a, b)
        # the same turn as the plane: it faces where the palette faces
        for a, b in zip(pose[1], frame[1]):
            self.assertAlmostEqual(a, b)

    def test_lifted_in_front_of_the_plane(self):
        width, height = core.size()
        frame = ((0.0, 0.0, 0.0), core.NO_TURN)
        pose = core.keyboard_pose(frame, width, height)
        self.assertAlmostEqual(pose[0][2], core.LIFT)
        self.assertGreater(core.LIFT, 0.0)


class PadClearTest(unittest.TestCase):
    """The keyboard and the number pad are both shown for a moment when the focus moves between a
    text field and a number field (each layer keeps its panel GRACE_S after its field went):
    they must never overlap. Before: about 11 x 5.6 cm of the pad lay under the keyboard."""

    def pad(self, ring=None):
        class Menus:
            RING_INNER_M = ring

        return core.pad_rect(Menus if ring is not None else vr_menus_core)

    def test_the_pad_is_where_the_keypad_core_puts_it(self):
        width, height, _keys = vr_keypad_core.layout()
        scale = vr_keypad_core.fit_scale(vr_menus_core.RING_INNER_M, width, height)
        x0, y0, x1, y1 = core.pad_rect()
        self.assertAlmostEqual(x0, vr_keypad_core.PAD_GAP)
        self.assertAlmostEqual(x1 - x0, width * scale)
        self.assertAlmostEqual(y1 - y0, height * scale)
        self.assertAlmostEqual(y0 + y1, 0.0)  # (its middle level with the controller)
        # the same middle as vr_keypad_core.pad_pose puts it at (in a plane with no turn)
        pose = vr_keypad_core.pad_pose(((0.0, 0.0, 0.0), core.NO_TURN), width * scale)
        self.assertAlmostEqual(pose[0][0], (x0 + x1) / 2.0)
        self.assertAlmostEqual(pose[0][1], (y0 + y1) / 2.0)

    def test_the_old_place_overlapped_the_pad(self):
        width, height = core.size()
        old = core.rect(width, height, core.KEYBOARD_LEFT, core.KEYBOARD_TOP)
        pad = self.pad(0.163)  # (the ring's size when that was measured, before CONFIGURE)
        self.assertTrue(core.overlap(old, pad))
        across = min(old[2], pad[2]) - max(old[0], pad[0])
        down = min(old[3], pad[3]) - max(old[1], pad[1])
        self.assertAlmostEqual(across, 0.110, places=3)
        self.assertAlmostEqual(down, 0.0565, places=3)

    def test_never_over_the_pad_on_either_page(self):
        for page in (core.LETTERS_PAGE, core.SYMBOLS_PAGE):
            keys = core.layout(page)
            width, height = core.size()
            right = max(x + w for _label, (x, _y, w, _h) in keys) + core.MARGIN_M
            bottom = max(y + h for _label, (_x, y, _w, h) in keys) + core.MARGIN_M
            self.assertLessEqual(right, width + 1e-12)
            self.assertLessEqual(bottom, height + 1e-12)
            left, top = core.place(width, height)
            self.assertFalse(core.overlap(core.rect(width, height, left, top), core.pad_rect()), page)
            # its top at least PAD_CLEARANCE below the pad's bottom
            self.assertLessEqual(top, core.pad_rect()[1] - core.PAD_CLEARANCE + 1e-12)

    def test_never_over_the_pad_whatever_the_ring(self):
        width, height = core.size()
        for ring in (0.09, 0.12, vr_menus_core.RING_INNER_M, 0.2, 0.4):  # (0.4: the pad at true size)
            pad = self.pad(ring)
            left, top = core.place(width, height, pad)
            self.assertFalse(core.overlap(core.rect(width, height, left, top), pad), ring)

    def test_a_pad_elsewhere_leaves_the_keyboard_where_it_was(self):
        width, height = core.size()
        far = (1.0, -0.3, 1.2, 0.3)  # (no column in common)
        self.assertEqual(core.place(width, height, far), (core.KEYBOARD_LEFT, core.KEYBOARD_TOP))

    def test_still_clear_of_the_dialogs_and_the_x_panel(self):
        width, height = core.size()
        x0, y0, x1, y1 = core.rect(width, height, *core.place(width, height))
        self.assertGreater(x0, -vr_panels_core.LEFT_GAP)  # (the dialogs' right edges)
        self.assertLess(y1, vr_panels_core.X_ABOVE)  # (the X panel's bottom)
        self.assertLess(y1, 0.0)  # (below the controller)

    def test_overlap(self):
        self.assertTrue(core.overlap((0, 0, 2, 2), (1, 1, 3, 3)))
        self.assertFalse(core.overlap((0, 0, 1, 1), (1, 0, 2, 1)))  # (an edge in common)
        self.assertFalse(core.overlap((0, 0, 1, 1), (0, 2, 1, 3)))


class TypingTest(unittest.TestCase):
    def test_a_name(self):
        f = Field().type(core.Typing(), [core.SHIFT, "b", "o", "d", "y", core.SPACE, "2"])
        self.assertEqual(f.text, "Body 2")

    def test_shift_once_then_caps_then_off(self):
        t = core.Typing()
        f = Field().type(t, [core.SHIFT, "a", "b", core.SHIFT, core.SHIFT, "c", "d", core.SHIFT, "e"])
        self.assertEqual(f.text, "AbCDe")
        self.assertFalse(t.caps or t.shift)

    def test_shown_labels_follow_shift(self):
        t = core.Typing()
        self.assertEqual(t.shown("q"), "q")
        t.press(core.SHIFT)
        self.assertEqual(t.shown("q"), "Q")
        self.assertEqual(t.shown("1"), "1")
        self.assertEqual(t.shown(core.ENTER), core.ENTER)

    def test_the_signs_page_and_back(self):
        t = core.Typing()
        f = Field().type(t, ["w", core.SYMBOLS, "/", "2", core.LETTERS, "x"])
        self.assertEqual(f.text, "w/2x")
        self.assertEqual(t.page, core.LETTERS_PAGE)

    def test_backspace_and_the_caret_keys(self):
        # wid|th: d goes, X comes, one right (wiXt|h), then !
        f = Field("width").type(core.Typing(), [core.LEFT, core.LEFT, core.BACKSPACE, "X", core.RIGHT, "!"])
        self.assertEqual(f.text, "wiXt!h")

    def test_enter_in_a_one_line_field_takes_it_and_steps_aside(self):
        f = Field("a").type(core.Typing(), [core.ENTER])
        self.assertEqual((f.returns, f.done, f.text), (1, 1, "a"))

    def test_enter_in_a_text_box_is_a_new_line(self):
        f = Field("a", multiline=True).type(core.Typing(), [core.ENTER, "b"])
        self.assertEqual((f.returns, f.done, f.text), (1, 0, "a\nb"))

    def test_next_and_hide(self):
        t = core.Typing()
        f = Field().type(t, [core.SHIFT, core.NEXT])
        self.assertEqual((f.tabs, f.done), (1, 0))
        self.assertFalse(t.shift)
        f = Field().type(core.Typing(), [core.HIDE])
        self.assertEqual((f.text, f.done), ("", 1))

    def test_esc_is_the_esc_key_and_steps_aside(self):
        # (a value box keeps its old value, a dialog's Esc button; in a text box too)
        t = core.Typing()
        t.press(core.SHIFT)
        self.assertEqual(t.press(core.ESC), [(core.KEY, "Escape"), (core.DONE,)])
        self.assertFalse(t.shift)
        self.assertEqual(core.Typing().press(core.ESC, multiline=True), [(core.KEY, "Escape"), (core.DONE,)])

    def test_a_formula_after_the_number_pads_equals(self):
        # the pad's "= abc" typed "=" and handed the field over: width / 2
        f = Field("=").type(core.Typing(), ["w", "i", "d", "t", "h", core.SYMBOLS, "/", "2", core.ENTER])
        self.assertEqual((f.text, f.returns, f.done), ("=width/2", 1, 1))

    def test_unknown_labels_type_nothing(self):
        self.assertEqual(core.Typing().press("nothing"), [])
        self.assertEqual(core.Typing().press(""), [])


class DisplayTest(unittest.TestCase):
    def test_password_is_never_shown(self):
        before, after = core.display("sk-secret", cursor=3, password=True)
        self.assertEqual(before + after, "•" * 9)
        self.assertNotIn("s", before + after)
        self.assertEqual(core.mask("abc", True), "•••")
        self.assertEqual(core.mask(None), "")

    def test_caret_split(self):
        self.assertEqual(core.display("Body", cursor=2), ("Bo", "dy"))
        self.assertEqual(core.display("Body"), ("Body", ""))
        self.assertEqual(core.display("Body", cursor=99), ("Body", ""))
        self.assertEqual(core.display("", cursor=0), ("", ""))

    def test_a_text_box_shows_the_caret_line(self):
        self.assertEqual(core.current_line("one\ntwo\nthree", 5), ("two", 1))
        self.assertEqual(core.current_line("one\n", 4), ("", 0))
        self.assertEqual(core.display("one\ntwo", cursor=7, multiline=True), ("two", ""))

    def test_long_text_is_kept_round_the_caret(self):
        text = "x" * 100 + "|" + "y" * 100
        before, after = core.display(text, cursor=101, limit=30)
        self.assertEqual(len(before) + len(after), 30)
        self.assertTrue(before.endswith("x|"))
        self.assertTrue(after.startswith("y"))


class KeyNameTest(unittest.TestCase):
    def test_names(self):
        self.assertEqual(core.key_name("a"), "Key_A")
        self.assertEqual(core.key_name("Z"), "Key_Z")
        self.assertEqual(core.key_name("7"), "Key_7")
        self.assertEqual(core.key_name(" "), "Key_Space")
        self.assertEqual(core.key_name("Backspace"), "Key_Backspace")
        self.assertEqual(core.key_name("Return"), "Key_Return")
        self.assertEqual(core.key_name("Escape"), "Key_Escape")
        self.assertEqual(core.key_text("Escape"), "\x1b")
        self.assertEqual(core.key_name("é"), "Key_unknown")
        self.assertEqual(core.key_text("Return"), "\r")
        self.assertEqual(core.key_text("Left"), "")

    def test_every_key_has_a_qt_name(self):
        # (each name is a QtCore.Qt.Key member; checked in the GUI test where Qt is loaded:
        # here, that no typed character falls back to Key_unknown)
        for page in (core.LETTERS_PAGE, core.SYMBOLS_PAGE):
            for label, _rect in core.layout(page):
                if core.is_char(label) and label not in (core.SPACE,):
                    self.assertNotEqual(core.key_name(label), "Key_unknown", label)


if __name__ == "__main__":
    unittest.main()
