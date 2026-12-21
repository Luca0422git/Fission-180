# SPDX-License-Identifier: LGPL-2.1-or-later
"""VR's message line, its pure parts (fission180/vr_messages_core.py) and what vr_messages.py
does without Qt (say, the Messages page's list, Fission's report lines read): a message shows for
a time that grows with its length and fades at its end, the next one waits its turn, the same text
again starts it again, a burst keeps the newest, the sketch prompt and the selection read-out show
when no message does; the lines are cut to the line's width; the line sits under the scale label on
the right controller. Every time here is a clock the test drives. Runs without FreeCAD."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import fission180  # noqa: E402
from fission180 import vr_math as m  # noqa: E402
from fission180 import vr_messages  # noqa: E402
from fission180 import vr_messages_core as core  # noqa: E402
from fission180 import vr_room_core  # noqa: E402

REFUSED = "Shell needs a solid: make one first (Create Sketch, then Extrude)."


def near(a, b, tol=1e-9):
    return all(abs(x - y) < tol for x, y in zip(a, b))


class Clean(unittest.TestCase):
    def test_plain_one_line(self):
        self.assertEqual(core.clean("  Two\n  lines\tand  spaces "), "Two lines and spaces")
        self.assertEqual(core.clean(None), "")
        self.assertEqual(core.clean(""), "")
        self.assertEqual(core.clean(42), "42")

    def test_a_tooltips_rich_text(self):
        self.assertEqual(core.clean("<b>Fillet</b> cannot move<br>before <i>Extrude1</i>"),
                         "Fillet cannot move before Extrude1")
        self.assertEqual(core.clean("<p>A &amp; B &lt; 3 mm</p>"), "A & B < 3 mm")
        self.assertEqual(core.clean("Wall &gt; 2 mm"), "Wall > 2 mm")


class Wrap(unittest.TestCase):
    def test_short_text_one_line(self):
        self.assertEqual(core.wrap("Nothing to redo."), ["Nothing to redo."])
        self.assertEqual(core.wrap(""), [])

    def test_lines_at_word_ends_within_the_width(self):
        lines = core.wrap(REFUSED, width=20, max_lines=10)
        self.assertTrue(all(len(line) <= 20 for line in lines), lines)
        self.assertEqual(" ".join(lines), REFUSED)

    def test_at_most_three_lines_the_last_with_an_ellipsis(self):
        text = " ".join(["word%d" % i for i in range(60)])
        lines = core.wrap(text)
        self.assertEqual(len(lines), core.MAX_LINES)
        self.assertTrue(lines[-1].endswith(core.ELLIPSIS))
        self.assertTrue(all(len(line) <= core.MAX_CHARS for line in lines), lines)

    def test_a_long_word_is_cut(self):
        path = "/storage/emulated/0/Documents/Fission 180/" + "x" * 80 + ".FCStd"
        lines = core.wrap("Saved to " + path, width=30, max_lines=10)
        self.assertTrue(all(len(line) <= 30 for line in lines), lines)
        self.assertEqual(lines[0], "Saved to")
        self.assertEqual("".join(lines[1:]).replace(" ", ""), path.replace(" ", ""))


class TellKind(unittest.TestCase):
    def test_good_news_is_no_refusal(self):
        for text in ("Saved Box (v1)", "Copied: paste it into the AI app.", "Exported part.step",
                     "Compute All: 2 steps in 0.0 s, all computed."):
            self.assertEqual(core.tell_kind(text), core.INFO, text)

    def test_the_rest_is(self):
        for text in ("Saved, but the version could not be recorded: x", "Compute All: 1 of 2 steps failed.",
                     "Trim: click on a curve.", "The design could not be saved: x", "", None):
            self.assertEqual(core.tell_kind(text), core.REFUSAL, text)


class Durations(unittest.TestCase):
    def test_longer_text_longer_never_past_the_most(self):
        short, longer = core.show_seconds("Nothing to undo."), core.show_seconds(REFUSED)
        self.assertGreater(longer, short)
        self.assertGreaterEqual(short, core.BASE_S)
        self.assertEqual(core.show_seconds("x" * 1000), core.MAX_S)

    def test_refusals_and_problems_stay_at_least_warn_min(self):
        for kind in core.WARN_KINDS:
            self.assertGreaterEqual(core.show_seconds("No.", kind), core.WARN_MIN_S)
        self.assertLess(core.show_seconds("No.", core.INFO), core.WARN_MIN_S)

    def test_warning_kinds(self):
        self.assertTrue(core.is_warning(core.REFUSAL) and core.is_warning(core.ERROR) and core.is_warning(core.WARNING))
        self.assertFalse(core.is_warning(core.INFO) or core.is_warning(core.PROMPT) or core.is_warning(core.READOUT))


class LineTiming(unittest.TestCase):
    """The clock is the test's: VR passes the frame's time."""

    def test_a_message_shows_its_time_fades_then_goes(self):
        line = core.Line()
        self.assertIsNone(line.current(100.0))
        self.assertTrue(line.add(REFUSED, core.REFUSAL))
        seconds = core.show_seconds(REFUSED, core.REFUSAL)
        text, kind, alpha, serial = line.current(100.0)  # (first shown now: its time starts here)
        self.assertEqual((text, kind, alpha), (REFUSED, core.REFUSAL, 1.0))
        self.assertGreater(serial, 0)
        self.assertEqual(line.current(100.0 + seconds - core.FADE_S - 0.01)[2], 1.0)  # not fading yet
        half = line.current(100.0 + seconds - core.FADE_S / 2.0)[2]
        self.assertAlmostEqual(half, 0.5, places=6)
        self.assertIsNone(line.current(100.0 + seconds))

    def test_time_starts_when_first_shown_not_when_told(self):
        line = core.Line()
        line.add("Nothing to undo.")
        self.assertIsNotNone(line.current(500.0))  # (told long before: still its whole time)
        self.assertIsNotNone(line.current(500.0 + core.show_seconds("Nothing to undo.") - 0.1))

    def test_the_same_text_again_starts_it_again(self):
        line = core.Line()
        line.add("Nothing to undo.")
        line.current(0.0)
        seconds = core.show_seconds("Nothing to undo.")
        self.assertFalse(line.add("Nothing to undo."))  # (no copy queued)
        line.current(seconds - 0.2)  # shown again from here
        self.assertEqual(len(line.queue), 1)
        self.assertEqual(line.current(2 * seconds - 0.3)[0], "Nothing to undo.")

    def test_told_again_keeps_the_more_serious_kind(self):
        line = core.Line()
        line.add(REFUSED, core.REFUSAL)
        line.add(REFUSED, core.INFO)  # (the same text seen as a tooltip)
        self.assertEqual(line.current(0.0)[1], core.REFUSAL)
        line.add("Fillet1 failed.", core.INFO)
        line.add("Fillet1 failed.", core.ERROR)
        self.assertEqual(line.queue[-1].kind, core.ERROR)

    def test_the_next_waits_at_least_min_s_then_takes_the_place(self):
        line = core.Line()
        line.add("First.", core.REFUSAL)
        self.assertEqual(line.current(10.0)[0], "First.")
        line.add("Second.", core.REFUSAL)
        self.assertEqual(line.current(10.0 + core.MIN_S - 0.01)[0], "First.")
        self.assertEqual(line.current(10.0 + core.MIN_S - 0.01)[2], 1.0)  # (no fade: the next waits)
        self.assertEqual(line.current(10.0 + core.MIN_S)[0], "Second.")
        # the second's own time starts when it is first shown
        seconds = core.show_seconds("Second.", core.REFUSAL)
        self.assertEqual(line.current(10.0 + core.MIN_S + seconds - 0.01)[0], "Second.")
        self.assertIsNone(line.current(10.0 + core.MIN_S + seconds))

    def test_a_new_message_gets_a_new_number(self):
        line = core.Line()
        line.add("A.")
        a = line.current(0.0)[3]
        line.add("B.")
        b = line.current(core.MIN_S)[3]
        self.assertNotEqual(a, b)

    def test_a_burst_keeps_the_newest_and_drops_notes_before_refusals(self):
        line = core.Line()
        line.add("Shown.", core.REFUSAL)
        line.current(0.0)
        line.add("Refused 1.", core.REFUSAL)
        line.add("A note.", core.INFO)
        line.add("Refused 2.", core.REFUSAL)
        line.add("Refused 3.", core.REFUSAL)
        waiting = [e.text for e in line.queue[1:]]
        self.assertEqual(len(waiting), core.MAX_WAITING)
        self.assertEqual(waiting, ["Refused 1.", "Refused 2.", "Refused 3."])  # (the note went first)
        self.assertEqual(line.queue[0].text, "Shown.")  # (the one shown stays)
        line.add("Refused 4.", core.REFUSAL)
        self.assertEqual([e.text for e in line.queue[1:]], ["Refused 2.", "Refused 3.", "Refused 4."])
        self.assertEqual(line.dropped, 2)

    def test_steady_prompt_then_readout_when_no_message(self):
        line = core.Line()
        line.set_steady(readout="Area 812.278 mm^2")
        self.assertEqual(line.current(0.0)[:3], ("Area 812.278 mm^2", core.READOUT, 1.0))
        line.set_steady(prompt="Midpoint Line: click the middle")
        self.assertEqual(line.current(0.0)[:2], ("Midpoint Line: click the middle", core.PROMPT))
        line.add(REFUSED, core.REFUSAL)  # a message shows over both...
        self.assertEqual(line.current(1.0)[0], REFUSED)
        seconds = core.show_seconds(REFUSED, core.REFUSAL)
        self.assertEqual(line.current(1.0 + seconds)[1], core.PROMPT)  # ... then the prompt again
        line.set_steady(prompt="")
        self.assertEqual(line.current(1.0 + seconds)[1], core.READOUT)
        line.set_steady(readout="")
        self.assertIsNone(line.current(1.0 + seconds))
        line.set_steady()  # (None: unchanged)
        self.assertIsNone(line.current(2.0 + seconds))

    def test_steady_texts_never_fade(self):
        line = core.Line()
        line.set_steady(prompt="Line: click the start point")
        self.assertEqual(line.current(0.0)[2], 1.0)
        self.assertEqual(line.current(1e6)[2], 1.0)

    def test_nothing_to_say(self):
        line = core.Line()
        self.assertFalse(line.add(""))
        self.assertFalse(line.add("   "))
        self.assertFalse(line.add(None))
        self.assertIsNone(line.current(0.0))

    def test_a_clock_that_goes_back_does_not_freeze_the_line(self):
        line = core.Line()
        line.add("A note.")
        line.current(1000.0)
        self.assertIsNotNone(line.current(5.0))  # (a new time base: shown from here)
        self.assertIsNone(line.current(5.0 + core.MAX_S))


class History(unittest.TestCase):
    def test_newest_first_and_kept_to_its_size(self):
        hist = core.History(size=3)
        for i in range(5):
            self.assertTrue(hist.add("12:00:0%d" % i, core.INFO, "line %d" % i))
        self.assertEqual([t for _s, _k, t in hist.newest()], ["line 4", "line 3", "line 2"])
        self.assertEqual(len(hist.newest(2)), 2)

    def test_the_same_text_among_the_last_few_is_listed_once_keeping_the_more_serious_kind(self):
        hist = core.History()
        hist.add("12:00:00", core.REFUSAL, REFUSED)  # (the line's: commands.tell)
        self.assertFalse(hist.add("12:00:00", core.INFO, REFUSED))  # (the report's line of it)
        self.assertEqual(hist.newest(), [("12:00:00", core.REFUSAL, REFUSED)])
        hist.add("12:00:01", core.INFO, "a step")
        self.assertFalse(hist.add("12:00:02", core.ERROR, "a step"))
        self.assertEqual(hist.newest()[0][1], core.ERROR)
        for i in range(core.DEDUPE_LAST):
            hist.add("12:00:03", core.INFO, "other %d" % i)
        self.assertTrue(hist.add("12:00:04", core.REFUSAL, REFUSED))  # (long ago: listed again)

    def test_nothing_is_not_listed(self):
        hist = core.History()
        self.assertFalse(hist.add("12:00:00", core.INFO, " "))
        self.assertEqual(hist.newest(), [])


class Report(unittest.TestCase):
    def test_parse_fission_report_lines(self):
        self.assertEqual(core.parse_recent("12:34:56 info Quest mode: VR started"),
                         ("12:34:56", core.INFO, "Quest mode: VR started"))
        self.assertEqual(core.parse_recent("12:34:56 WARNING VR menus: broke"),
                         ("12:34:56", core.WARNING, "VR menus: broke"))
        self.assertEqual(core.parse_recent("odd"), ("", core.INFO, "odd"))
        self.assertEqual(core.parse_recent(None), ("", core.INFO, ""))

    def test_vr_frame_rate_lines_are_chatter(self):
        self.assertTrue(core.is_chatter("VR: 72 frames per second, world 1:1; ok"))
        self.assertFalse(core.is_chatter("VR: now showing Box"))
        self.assertFalse(core.is_chatter("Line cannot start here."))

    def test_reader_gives_only_new_lines(self):
        reader = core.RecentReader()
        recent = ["%02d info a" % 0, "%02d info b" % 1]
        self.assertEqual(reader.read(recent), recent)  # (the first read: all of them)
        self.assertEqual(reader.read(recent), [])
        new = "02 info c"
        recent.append(new)
        self.assertEqual(reader.read(recent), [new])
        del recent[:2]  # (the list loses its oldest)
        later = "03 info d"
        recent.append(later)
        self.assertEqual(reader.read(recent), [later])
        self.assertEqual(reader.read([]), [])

    def test_reader_after_more_lines_than_kept(self):
        reader = core.RecentReader()
        recent = ["a" + "x"]
        reader.read(recent)
        recent[:] = ["b" + str(i) for i in range(5)]  # (the last one read is gone)
        self.assertEqual(reader.read(recent), recent)

    def test_the_same_words_twice_are_two_lines(self):
        reader = core.RecentReader()
        first = "".join(["12:00:00 info ", "same"])
        recent = [first]
        reader.read(recent)
        second = "".join(["12:00:00 info ", "same"])  # (equal, but its own string: a new line)
        recent.append(second)
        self.assertEqual(reader.read(recent), [second])


class FailedSteps(unittest.TestCase):
    def test_one_step(self):
        self.assertEqual(core.failed_text([("Fillet1", "The edges could not be rounded.")]),
                         "Fillet1 failed: The edges could not be rounded.")
        self.assertEqual(core.failed_text([("Pad", "")]), "Pad failed.")

    def test_more_steps(self):
        text = core.failed_text([("Pad", "No profile"), ("Fillet", "x"), ("Shell", "y")])
        self.assertEqual(text, "Pad failed: No profile. 2 more steps failed too.")
        self.assertTrue(core.failed_text([("Pad", ""), ("Fillet", "")]).endswith("1 more step failed too."))
        self.assertEqual(core.failed_text([]), "")


class Place(unittest.TestCase):
    def test_under_the_scale_label_in_its_plane(self):
        label_at, turn = vr_room_core.status_pose()
        height = core.block_height(2)
        at, line_turn = core.line_pose(height)
        self.assertTrue(near(line_turn, turn))  # (turned as the label: read the same way)
        down = m.qrot(turn, (0.0, -1.0, 0.0))
        offset = m.sub(at, label_at)
        expected = vr_room_core.STATUS_HEIGHT / 2.0 + core.GAP_M + height / 2.0
        self.assertAlmostEqual(m.dot(offset, down), expected, places=9)
        self.assertAlmostEqual(m.length(m.sub(offset, m.mul(down, expected))), 0.0, places=9)
        # its top edge clears the label's bottom edge
        self.assertGreater(m.dot(offset, down) - height / 2.0, vr_room_core.STATUS_HEIGHT / 2.0)
        # towards the wrist (grip +z), away from where the laser starts
        self.assertGreater(at[2], label_at[2])

    def test_readable_size(self):
        self.assertGreaterEqual(core.LINE_M, 0.012)  # (letters about 8 mm: the ≡ menu's are 9)
        self.assertGreater(core.block_height(3), core.block_height(1))
        self.assertLessEqual(core.MAX_CHARS * core.LINE_M * 0.66 * 0.6, 0.25)  # (at most about 20 cm wide)


class FakeLayer:
    def __init__(self):
        self.line = core.Line()


class SayAndHistory(unittest.TestCase):
    """vr_messages without Qt: say() and the Messages page's list."""

    def setUp(self):
        self.saved = (vr_messages.HISTORY, vr_messages.STATE["reader"], vr_messages.STATE["layer"],
                      list(fission180.RECENT))
        vr_messages.HISTORY = core.History()
        vr_messages.STATE["reader"] = core.RecentReader()
        vr_messages.STATE["layer"] = None

    def tearDown(self):
        vr_messages.HISTORY, vr_messages.STATE["reader"], vr_messages.STATE["layer"], recent = self.saved
        fission180.RECENT[:] = recent

    def test_say_lists_it_and_the_line_takes_it_while_vr_runs(self):
        self.assertFalse(vr_messages.say(REFUSED, core.REFUSAL))  # (VR off: listed only)
        self.assertEqual(vr_messages.HISTORY.newest()[0][1:], (core.REFUSAL, REFUSED))
        layer = vr_messages.STATE["layer"] = FakeLayer()
        self.assertTrue(vr_messages.say("Nothing to redo.", core.REFUSAL))
        self.assertEqual(layer.line.current(0.0)[:2], ("Nothing to redo.", core.REFUSAL))
        self.assertFalse(vr_messages.say("  "))

    def test_the_report_is_read_once_its_warnings_to_the_line(self):
        fission180.RECENT[:] = []
        fission180._remember("info", "Quest mode: VR started")
        vr_messages._read_report(to_line=False)  # (VR's start: what was said before, listed only)
        layer = vr_messages.STATE["layer"] = FakeLayer()
        fission180._remember("WARNING", "VR menus: something broke")
        fission180._remember("info", "VR: 72 frames per second, world 1:1; ok")
        fission180._remember("info", "Fillet: ended")
        texts = [t for _s, _k, t in vr_messages.history()]
        self.assertEqual(texts, ["Fillet: ended", "VR menus: something broke", "Quest mode: VR started"])
        self.assertEqual(layer.line.current(0.0)[:2], ("VR menus: something broke", core.WARNING))
        self.assertEqual(len(layer.line.queue), 1)  # (the notes: the page only)
        self.assertEqual(len(vr_messages.history()), 3)  # (read once)

    def test_a_told_refusal_and_its_report_line_are_one_entry(self):
        fission180.RECENT[:] = []
        vr_messages._read_report(to_line=False)
        vr_messages.say(REFUSED, core.REFUSAL)  # (the tell wrapper) ...
        fission180._remember("info", REFUSED)  # ... and commands.tell's own report line
        entries = vr_messages.history()
        self.assertEqual([(k, t) for _s, k, t in entries], [(core.REFUSAL, REFUSED)])


if __name__ == "__main__":
    unittest.main()
