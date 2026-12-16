# SPDX-License-Identifier: LGPL-2.1-or-later
"""What VR shows while Fission works, and the selection box (fission180/vr_feedback_core.py, the
VR audit's items 9 and 10, the VR round 4): the "working" note in front of you, the selection box
on the plane through the laser's dot, and which recomputes are slow enough for a working note.
The round 4's own message line under the laser's dot was dropped in the merge with VR's one
message line (vr_messages, merge/vr-round4): what it tested (a refusal shows, then fades; a new
message replaces the old one; the same refusal again shows again; a clock that went back; the
sketch tool's prompt and its refusals; a tooltip said once) is tested there, on the line that
stays (test_vr_messages_core.py: LineTiming, SayAndHistory, Durations). Runs without FreeCAD."""

import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import vr_feedback_core as core  # noqa: E402
from fission180 import vr_math as m  # noqa: E402


def degrees(a, b):
    return math.degrees(math.acos(max(-1.0, min(1.0, m.dot(m.normalized(a), m.normalized(b))))))


class Words(unittest.TestCase):
    def test_plain_takes_rich_text_and_spaces_out(self):
        self.assertEqual(core.plain("<b>Select</b> a face&nbsp;first &amp; then OK"), "Select a face first & then OK")
        self.assertEqual(core.plain("  two\nlines\t here "), "two lines here")
        self.assertEqual(core.plain(None), "")
        self.assertEqual(core.plain("<p></p>"), "")

    def test_wrap_keeps_words_and_lines_short(self):
        text = "Select a sketch (or a flat face) first, then Save As DXF."
        lines = core.wrap(text)
        self.assertGreater(len(lines), 1)
        self.assertTrue(all(len(line) <= core.WRAP_CHARS for line in lines), lines)
        self.assertEqual(" ".join(lines), text)

    def test_wrap_cuts_what_does_not_fit(self):
        lines = core.wrap("word " * 200)
        self.assertEqual(len(lines), core.MAX_LINES)
        self.assertTrue(lines[-1].endswith("…"), lines[-1])
        self.assertTrue(all(len(line) <= core.WRAP_CHARS for line in lines), lines)

    def test_wrap_splits_a_long_word(self):
        lines = core.wrap("x" * (core.WRAP_CHARS * 2 + 5))
        self.assertTrue(all(len(line) <= core.WRAP_CHARS for line in lines), lines)

    def test_short_text_one_line(self):
        self.assertEqual(core.wrap("Saving Bracket…"), ["Saving Bracket…"])
        self.assertEqual(core.wrap(""), [])


class NotePlace(unittest.TestCase):
    EYE = (0.0, 1.6, 0.0)

    def test_the_working_note_is_in_front_of_your_eyes(self):
        head = (self.EYE, m.axis_angle((0.0, 1.0, 0.0), math.radians(-40.0)))
        centre, turn, height = core.note_place(head, 1)
        ahead = m.forward(head[1])
        self.assertAlmostEqual(m.length(m.sub(centre, self.EYE)), core.NOTE_M, places=6)
        self.assertAlmostEqual(degrees(ahead, m.sub(centre, self.EYE)), core.NOTE_DOWN_DEG, delta=1e-6)
        seen = 2.0 * math.degrees(math.atan(height / 2.0 / core.NOTE_M))
        self.assertAlmostEqual(seen, core.NOTE_DEG, delta=0.05)
        self.assertLess(degrees(m.qrot(turn, (0.0, 0.0, 1.0)), m.sub(self.EYE, centre)), 1e-6)


class Box(unittest.TestCase):
    def test_corners_on_the_plane_through_the_dot(self):
        origin = (0.0, 0.0, 0.0)
        dot = (0.0, 0.0, -3.0)
        rays = [(origin, m.normalized((x, y, -1.0))) for x, y in ((0.0, 0.0), (0.1, 0.0), (0.1, 0.05), (0.0, 0.05))]
        corners = core.on_plane(rays, dot, (0.0, 0.0, -1.0))
        expected = [(0.0, 0.0, -3.0), (0.3, 0.0, -3.0), (0.3, 0.15, -3.0), (0.0, 0.15, -3.0)]
        for got, want in zip(corners, expected):
            self.assertLess(m.length(m.sub(got, want)), 1e-9, (got, want))

    def test_parallel_rays_of_an_orthographic_camera(self):
        rays = [((x, y, 0.0), (0.0, 0.0, -1.0)) for x, y in ((0.0, 0.0), (5.0, 0.0), (5.0, 3.0))]
        corners = core.on_plane(rays, (0.0, 0.0, -100.0), (0.0, 0.0, 1.0))
        self.assertEqual([tuple(round(c, 9) for c in p) for p in corners],
                         [(0.0, 0.0, -100.0), (5.0, 0.0, -100.0), (5.0, 3.0, -100.0)])

    def test_a_ray_along_or_away_from_the_plane_gives_no_box(self):
        self.assertIsNone(core.on_plane([((0.0, 0.0, 0.0), (1.0, 0.0, 0.0))], (0.0, 0.0, -3.0), (0.0, 0.0, -1.0)))
        self.assertIsNone(core.on_plane([((0.0, 0.0, 0.0), (0.0, 0.0, 1.0))], (0.0, 0.0, -3.0), (0.0, 0.0, -1.0)))
        self.assertIsNone(core.on_plane([], (0.0, 0.0, -3.0), (0.0, 0.0, -1.0)))


class Slow(unittest.TestCase):
    def test_only_after_a_slow_one(self):
        slow = core.Slow()
        self.assertFalse(slow.due("Turntable"))  # never measured: a quick one is the rule
        slow.took("Turntable", core.SLOW_S / 2.0)
        self.assertFalse(slow.due("Turntable"))
        slow.took("Turntable", core.SLOW_S * 3.0)
        self.assertTrue(slow.due("Turntable"))
        self.assertFalse(slow.due("Bracket"))
        slow.took("Turntable", 0.01)  # (it got quick again: an edit made it small)
        self.assertFalse(slow.due("Turntable"))

    def test_it_forgets_old_designs(self):
        slow = core.Slow()
        for i in range(500):
            slow.took("design %d" % i, 1.0)
        self.assertLessEqual(len(slow.last), core.Slow.KEEP)
        self.assertTrue(slow.due("design 499"))

    def test_a_clock_that_went_back_is_no_time(self):
        slow = core.Slow()
        slow.took("x", -5.0)
        self.assertFalse(slow.due("x"))


if __name__ == "__main__":
    unittest.main()
