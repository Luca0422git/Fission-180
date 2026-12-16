# SPDX-License-Identifier: LGPL-2.1-or-later
"""The AI panel in VR (fission180/vr_ai_core.py; Luca, 2026-12-14: "I'd like to be able to open
the AI tab and see the AI working in real time in VR"): when VR shows it, where it sits on the left
controller, how big, the typing note, and when a minimized window's panel is looked at again.
Runs without FreeCAD."""

import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import vr_ai_core as core  # noqa: E402
from fission180 import vr_math as m  # noqa: E402
from fission180 import vr_panels_core as panels  # noqa: E402

FRAME = panels.READ_FRAME
GRIP = ((-0.2, 1.1, -0.3), m.axis_angle((1.0, 0.0, 0.0), math.radians(30.0)))


def near(a, b, tol=1e-6):
    if isinstance(a, (tuple, list)):
        return len(a) == len(b) and all(near(x, y, tol) for x, y in zip(a, b))
    return abs(a - b) < tol


def plane_point(pose, x, y):
    """A point of a panel (its own x, y in metres from its middle) in the left hand's plane."""
    return m.pose_apply(m.pose_inverse(FRAME), m.pose_apply(pose, (x, y, 0.0)))


class WhenShown(unittest.TestCase):
    def test_vr_shows_it_while_the_desktop_does(self):
        self.assertTrue(core.mirrored(shown=True, floating=False))
        self.assertFalse(core.mirrored(shown=False, floating=False))

    def test_a_floating_panel_is_a_window_of_its_own(self):
        """Pulled out of the main window it is a window: VR's pop-up windows show it (vr_windows),
        not twice."""
        self.assertFalse(core.mirrored(shown=True, floating=True))


class Placement(unittest.TestCase):
    """Anchored to the left controller like the dialogs (Luca, round 2: "I want all the dialog
    boxes and options to be anchored to the left controller ... I don't want it to follow my
    gaze"), on its left side, beyond the dialogs open now."""

    def test_alone_left_of_the_controller(self):
        size = (0.12, 0.34)
        pose = core.panel_pose([], size, FRAME)
        right = plane_point(pose, size[0] / 2.0, 0.0)
        self.assertTrue(near(right[0], -panels.LEFT_GAP))  # where the first dialog would be
        top = plane_point(pose, size[0] / 2.0, size[1] / 2.0)
        self.assertTrue(near(top[1], panels.LEFT_TOP))  # its top in the dialogs' line
        self.assertTrue(near(pose, panels.left_stack([size], FRAME)[0]))  # turned as they are

    def test_beyond_the_dialogs(self):
        """A dialog wants an answer: it stays nearest the controller, the AI panel moves out."""
        dialogs = [(0.25, 0.2), (0.18, 0.08)]
        size = (0.12, 0.34)
        pose = core.panel_pose(dialogs, size, FRAME)
        stacked = panels.left_stack(dialogs, FRAME)
        nearest_dialog_edge = min(plane_point(p, -w / 2.0, 0.0)[0] for p, (w, _h) in zip(stacked, dialogs))
        right = plane_point(pose, size[0] / 2.0, 0.0)[0]
        self.assertLessEqual(right, nearest_dialog_edge - panels.LEFT_STACK_GAP + 1e-9)
        self.assertTrue(near(pose, panels.left_stack(dialogs + [size], FRAME)[-1]))

    def test_static_to_the_controller(self):
        """In the controller's own space, knowing nothing of the head."""
        a = core.panel_pose([(0.2, 0.1)], (0.12, 0.3), FRAME)
        self.assertEqual(a, core.panel_pose([(0.2, 0.1)], (0.12, 0.3), FRAME))
        room = m.pose_mul(GRIP, a)
        self.assertTrue(near(m.pose_mul(m.pose_inverse(GRIP), room)[0], a[0]))


class Size(unittest.TestCase):
    def test_readable_text(self):
        """Its pixels per metre: the X panel's browser's (13 px text is 6.5 mm at arm's length)."""
        self.assertEqual(core.AI_PX_PER_M, panels.BROWSER_PX_PER_M)

    def test_a_short_panel_keeps_its_pixels_per_metre(self):
        self.assertTrue(near(core.size_m(300, 500), (0.15, 0.25)))

    def test_the_tall_dock_is_shown_at_most_AI_MAX_H(self):
        """The dock is as tall as the main window: shown smaller, never taller than AI_MAX_H."""
        w, h = core.size_m(320, 1000)
        self.assertTrue(near(h, core.AI_MAX_H))
        self.assertTrue(near(w / h, 320 / 1000.0))
        self.assertGreater(core.AI_MAX_H, 0.25)
        self.assertLess(core.AI_MAX_H, 0.4)


class TypingNote(unittest.TestCase):
    """VR's text keyboard (vr_keyboard) types into the panel's text boxes: the chat's message box,
    the key and address boxes get it and no note (review, round 4: "Type your message on the
    keyboard" said the opposite of what VR does; the round 4's pad ABC page was merged into VR's
    keyboard); a value box gets the number pad, no note either; a text box neither serves still
    says it is typed on the keyboard."""

    def test_a_box_the_pad_serves(self):
        self.assertIsNone(core.note_text("pad"))

    def test_a_box_vrs_keyboard_serves(self):
        self.assertIsNone(core.note_text("keyboard"))

    def test_the_chat_box_has_no_keyboard_note(self):
        self.assertIsNone(core.note_text("chat"))
        self.assertNotIn("Type your message on the keyboard", core.NOTES.values())

    def test_a_box_neither_serves(self):
        self.assertEqual(core.note_text("text"), "Type it on the keyboard")

    def test_nothing_typed(self):
        self.assertIsNone(core.note_text(None))

    def test_above_the_panel_wide_enough(self):
        pose = ((0.1, 0.2, 0.3), (0.0, 0.0, 0.0, 1.0))
        note = core.note_pose(pose, 0.3)
        self.assertTrue(near(note[0], (0.1, 0.2 + 0.15 + core.NOTE_SIZE[1] / 2.0 + core.NOTE_GAP, 0.3 + core.NOTE_LIFT)))
        self.assertTrue(near(note[1], pose[1]))
        # its longest text fits at its font (bold: a letter about 0.62 of the font's size wide)
        letter = core.NOTE_SIZE[1] * core.NOTE_FONT * 0.62
        self.assertGreaterEqual(core.NOTE_SIZE[0], letter * max(len(t) for t in core.NOTES.values()))


class MinimizedWindow(unittest.TestCase):
    """Qt paints nothing of a minimized window, so no repaint says the AI panel changed: VR
    takes a new picture now and then instead (the picture is uploaded only when it changed)."""

    def test_a_shown_window_waits_for_its_repaints(self):
        self.assertFalse(core.poll_due(10.0, None, minimized=False))
        self.assertFalse(core.poll_due(10.0, 1.0, minimized=False))

    def test_minimized_every_POLL_S(self):
        self.assertTrue(core.poll_due(10.0, None, minimized=True))
        self.assertFalse(core.poll_due(10.0 + core.POLL_S / 2.0, 10.0, minimized=True))
        self.assertTrue(core.poll_due(10.0 + core.POLL_S, 10.0, minimized=True))
        self.assertTrue(core.poll_due(5.0, 10.0, minimized=True))  # (the clock went back: now)
        self.assertLessEqual(core.POLL_S, 1.0)  # "within about a second"


if __name__ == "__main__":
    unittest.main()
