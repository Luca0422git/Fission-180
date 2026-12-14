# SPDX-License-Identifier: LGPL-2.1-or-later
"""What the desktop says next to the mouse, said in VR too (fission180/vr_feedback_core.py, the VR
audit's items 3, 9 and 10): the message line (a refusal, a tooltip, the sketch tool's prompt:
which one shows, for how long, how it fades), where it sits (under the laser's dot, facing you,
the same size in your view however far the dot is), the "working" note in front of you, the
selection box on the plane through the laser's dot, and which recomputes are slow enough for a
working note. Runs without FreeCAD."""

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


class Line(unittest.TestCase):
    def test_nothing_to_show(self):
        line = core.MessageLine()
        self.assertIsNone(line.shown(0.0))
        self.assertFalse(line.say("   "))
        self.assertIsNone(line.shown(0.0))

    def test_a_refusal_shows_then_fades_then_goes(self):
        line = core.MessageLine()
        self.assertTrue(line.say("Select a face first.", "refusal"))
        # its time starts at the first frame that shows it (the frame's clock, never the wall's)
        self.assertEqual(line.shown(100.0), ("Select a face first.", "refusal", 1.0))
        self.assertEqual(line.shown(100.0 + core.SHOW_S), ("Select a face first.", "refusal", 1.0))
        text, kind, alpha = line.shown(100.0 + core.SHOW_S + core.FADE_S / 2.0)
        self.assertAlmostEqual(alpha, 0.5)
        self.assertIsNone(line.shown(100.0 + core.SHOW_S + core.FADE_S))
        self.assertIsNone(line.shown(200.0))

    def test_a_new_message_replaces_and_starts_again(self):
        line = core.MessageLine()
        line.say("first", "refusal")
        line.shown(0.0)
        line.say("second", "note")
        self.assertEqual(line.shown(core.SHOW_S - 0.1), ("second", "note", 1.0))
        self.assertEqual(line.shown(2.0 * core.SHOW_S - 0.2), ("second", "note", 1.0))

    def test_the_same_refusal_again_shows_again(self):
        line = core.MessageLine()
        line.say("Select a face first.", "refusal")
        line.shown(0.0)
        self.assertIsNone(line.shown(core.SHOW_S + core.FADE_S))
        line.say("Select a face first.", "refusal")  # (clicked again)
        self.assertEqual(line.shown(50.0), ("Select a face first.", "refusal", 1.0))

    def test_an_unknown_kind_is_a_note(self):
        line = core.MessageLine()
        line.say("hello", "shouting")
        self.assertEqual(line.shown(0.0)[1], "note")

    def test_a_clock_that_went_back_starts_the_time_again(self):
        line = core.MessageLine()
        line.say("hello")
        line.shown(10.0)
        self.assertEqual(line.shown(1.0)[2], 1.0)  # (a new session's frame time)
        self.assertIsNotNone(line.shown(1.0 + core.SHOW_S))


class Prompt(unittest.TestCase):
    def test_the_prompt_shows_and_a_repeat_does_not_restart_it(self):
        line = core.MessageLine()
        self.assertTrue(line.prompt("Line: click the start", False))
        self.assertEqual(line.shown(0.0), ("Line: click the start", "prompt", 1.0))
        # (the tool says it again on every move: it does not stay up for ever)
        self.assertFalse(line.prompt("Line: click the start", False))
        self.assertIsNone(line.shown(core.SHOW_S + core.FADE_S))
        self.assertFalse(line.prompt("Line: click the start", False))
        self.assertIsNone(line.shown(core.SHOW_S + core.FADE_S + 1.0))

    def test_a_changed_prompt_shows_again(self):
        line = core.MessageLine()
        line.prompt("Line: click the start", False)
        line.shown(0.0)
        self.assertTrue(line.prompt("Line: click the end", False))
        self.assertEqual(line.shown(10.0), ("Line: click the end", "prompt", 1.0))

    def test_the_tools_refusal_is_orange_then_the_prompt_comes_back(self):
        line = core.MessageLine()
        line.prompt("Line: click the start", False)
        line.shown(0.0)
        self.assertTrue(line.prompt("Line: too short", True))
        self.assertEqual(line.shown(1.0), ("Line: too short", "refusal", 1.0))
        self.assertTrue(line.prompt("Line: click the start", False))  # (the Hint goes back)
        self.assertEqual(line.shown(3.5), ("Line: click the start", "prompt", 1.0))

    def test_the_tool_ending_takes_its_prompt_away(self):
        line = core.MessageLine()
        line.prompt("Line: click the start", False)
        line.shown(0.0)
        line.prompt(None)
        self.assertIsNone(line.shown(0.1))
        # ... and the same prompt from the next tool shows again
        self.assertTrue(line.prompt("Line: click the start", False))

    def test_the_tool_ending_leaves_another_message(self):
        line = core.MessageLine()
        line.prompt("Line: click the start", False)
        line.say("Select a face first.", "refusal")
        line.prompt(None)
        self.assertEqual(line.shown(0.0), ("Select a face first.", "refusal", 1.0))


class Tooltips(unittest.TestCase):
    def test_a_new_tooltip_shows_as_a_note(self):
        line = core.MessageLine()
        self.assertTrue(line.tooltip("Can't move the marker there: Fillet1 needs Extrude1"))
        self.assertEqual(line.shown(0.0)[:2], ("Can't move the marker there: Fillet1 needs Extrude1", "note"))

    def test_a_tooltip_that_stays_up_is_said_once(self):
        line = core.MessageLine()
        line.tooltip("tip")
        line.shown(0.0)
        for t in (1.0, 2.0, core.SHOW_S + core.FADE_S, 30.0):
            line.tooltip("tip")
        self.assertIsNone(line.shown(30.0))

    def test_a_refusals_own_tooltip_keeps_it_orange(self):
        line = core.MessageLine()
        line.say("Select a face first.", "refusal")  # commands.tell shows a tooltip of it too
        self.assertFalse(line.tooltip("Select a face first."))
        self.assertEqual(line.shown(0.0)[1], "refusal")

    def test_an_old_tooltip_never_comes_back_over_a_newer_message(self):
        line = core.MessageLine()
        line.say("Select a face first.", "refusal")
        line.tooltip("Select a face first.")
        line.prompt("Line: click the start", False)
        self.assertFalse(line.tooltip("Select a face first."))  # (still up on the desktop)
        self.assertEqual(line.shown(0.0)[0], "Line: click the start")

    def test_the_tooltip_shown_again_later_is_said_again(self):
        line = core.MessageLine()
        line.tooltip("tip")
        line.shown(0.0)
        line.tooltip(None)  # hidden
        line.shown(core.SHOW_S + core.FADE_S)
        self.assertTrue(line.tooltip("tip"))


class Places(unittest.TestCase):
    EYE = (0.0, 1.6, 0.0)

    def check_line(self, dot, lines=1):
        centre, turn, height = core.line_place(self.EYE, dot, lines)
        dist = m.length(m.sub(dot, self.EYE))
        # pulled a little towards you (in front of the panel or the face the dot is on)
        self.assertAlmostEqual(m.length(m.sub(centre, self.EYE)) / dist, core.PULL, delta=0.02)
        # the same size in your view whatever the distance
        seen = 2.0 * math.degrees(math.atan(height / 2.0 / (dist * core.PULL)))
        self.assertAlmostEqual(seen, core.LINE_DEG * lines, delta=0.05)
        # under the dot: its top edge BELOW_DEG under it
        top = m.add(centre, m.mul(m.qrot(turn, (0.0, 1.0, 0.0)), height / 2.0))
        self.assertAlmostEqual(degrees(m.sub(dot, self.EYE), m.sub(top, self.EYE)), core.BELOW_DEG, delta=0.05)
        self.assertLess(top[1] - self.EYE[1], (dot[1] - self.EYE[1]) * core.PULL + 1e-9)
        # facing you (square to where the dot is), level (its +X stays horizontal)
        self.assertLess(degrees(m.qrot(turn, (0.0, 0.0, 1.0)), m.sub(self.EYE, dot)), 1e-6)
        self.assertLess(degrees(m.qrot(turn, (0.0, 0.0, 1.0)), m.sub(self.EYE, centre)),
                        core.BELOW_DEG + core.LINE_DEG * lines / 2.0 + 0.01)
        self.assertAlmostEqual(m.qrot(turn, (1.0, 0.0, 0.0))[1], 0.0, places=9)
        return centre, turn, height

    def test_the_line_sits_under_the_dot_facing_you(self):
        for dot in ((0.0, 1.6, -3.0), (0.4, 1.2, -0.6), (-1.0, 2.0, -0.5), (0.2, 1.5, 0.8)):
            self.check_line(dot)

    def test_far_or_near_it_looks_the_same_size(self):
        near = self.check_line((0.0, 1.6, -0.5))[2]
        far = self.check_line((0.0, 1.6, -3.0))[2]
        self.assertAlmostEqual(far / near, 6.0, places=6)

    def test_more_lines_are_taller(self):
        one = self.check_line((0.0, 1.6, -1.0), 1)[2]
        three = self.check_line((0.0, 1.6, -1.0), 3)[2]
        self.assertAlmostEqual(three / one, 3.0, delta=0.01)

    def test_a_dot_straight_above_still_gets_a_place(self):
        centre, turn, height = core.line_place(self.EYE, (0.0, 3.6, 0.0))
        self.assertGreater(height, 0.0)
        self.assertTrue(all(math.isfinite(c) for c in centre + turn))

    def test_no_dot_no_place(self):
        self.assertIsNone(core.line_place(self.EYE, self.EYE))

    def test_no_laser_the_line_is_ahead_and_down(self):
        head = (self.EYE, m.axis_angle((0.0, 1.0, 0.0), math.radians(30.0)))
        dot = core.no_laser_dot(head)
        ahead = m.forward(head[1])
        self.assertAlmostEqual(m.length(m.sub(dot, self.EYE)), core.NO_LASER_M, places=9)
        self.assertAlmostEqual(degrees(ahead, m.sub(dot, self.EYE)), core.NO_LASER_DOWN_DEG, places=6)
        self.assertLess(dot[1], self.EYE[1])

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
