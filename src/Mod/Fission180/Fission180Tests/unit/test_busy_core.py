# SPDX-License-Identifier: LGPL-2.1-or-later
"""When the "it is working" line shows, what it says, and the memory the window and the small
program beside it share (fission180/busy_core.py). Runs without FreeCAD; the clock is the test's."""

import mmap
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import busy_core as core  # noqa: E402

LOOK = 0.1  # the program looks so often
BEAT = 0.2  # the window's timer


class Run:
    """The window's thread and the program beside it on one made-up clock."""

    def __init__(self):
        self.now = 1000.0
        self.beat = self.now
        self.facts = {}
        self.watch = core.Watch()
        self.seen = []  # (when, what the line says)

    def go(self, seconds, alive=False, **facts):
        """So many seconds pass; the window's thread is alive or stands still."""
        self.facts.update(facts)
        end = self.now + seconds
        while self.now < end - 1e-9:
            self.now += LOOK
            if alive and self.now - self.beat >= BEAT - 1e-9:
                self.beat = self.now
            due = self.watch.look(self.now, self.beat, self.facts)
            self.seen.append(due and (core.line(due[0], due[2], due[1]), due[3]))
        return self.seen[-1]

    def work(self, text, seconds, detail="", **more):
        """One piece of work that holds the window's thread, then the thread comes round."""
        found = self.go(seconds, text=text, detail=detail, since=self.now, **more)
        self.facts.update(text="", detail="", hint=text)
        self.beat = self.now
        return found

    def shown(self):
        return [words for words in self.seen if words]


class When(unittest.TestCase):
    def test_nothing_while_the_window_lives(self):
        run = Run()
        run.go(30, alive=True)
        self.assertEqual(run.shown(), [])

    def test_quick_work_never_flashes(self):
        run = Run()
        for _ in range(40):
            run.work("Extrude", 0.5)
            run.go(0.4, alive=True)
        self.assertEqual(run.shown(), [])

    def test_long_work_is_said_with_its_seconds(self):
        run = Run()
        run.go(1, alive=True)
        last = run.work("Opening Drone", 12.0, "reading the file, 40 %")
        self.assertEqual(last, ("Opening Drone (12 s): reading the file, 40 %", False))
        first = next(i for i, words in enumerate(run.seen[10:]) if words)
        self.assertLess(first * LOOK, 1.0)
        run.go(1.0, alive=True)
        self.assertIsNone(run.seen[-1])

    def test_work_that_lets_the_window_live_now_and_then_is_one_line(self):
        run = Run()
        run.facts.update(text="Rebuilding the design", detail="", since=run.now)
        for step in range(20):
            run.go(0.5, detail="step %d of 20" % (step + 1))
            run.go(0.2, alive=True)
        gaps = [words for words in run.seen[8:] if words is None]
        self.assertEqual(gaps, [])

    def test_a_freeze_nobody_announced_is_said_too(self):
        run = Run()
        run.go(1, alive=True)
        self.assertEqual(run.go(3)[0], "%s (3 s)" % core.WORKING)

    def test_a_slow_drawing_is_no_news(self):
        run = Run()
        for _ in range(20):
            run.go(1.3)
            run.go(0.4, alive=True)
        self.assertEqual(run.shown(), [])

    def test_what_follows_at_once_keeps_the_words(self):
        """After the work comes the picture: a second freeze, without a word from anybody."""
        run = Run()
        run.work("Finishing the sketch", 5.0)
        run.go(0.1, alive=True)
        self.assertTrue(run.go(2.0)[0].startswith("Finishing the sketch ("))
        run.go(5.0, alive=True, hint="")
        self.assertTrue(run.go(2.0)[0].startswith(core.WORKING))

    def test_the_opening_of_a_dialog_does_not_flash(self):
        """0.4 s of a command and 0.4 s of drawing after it: "Appearance (0 s)" came and went at once."""
        run = Run()
        run.go(0.9, text="Appearance", since=run.now, command=True)
        run.go(0.4, text="", hint="Appearance", command=True)
        run.go(2, alive=True, hint="Appearance", command=True)
        self.assertEqual(run.shown(), [])

    def test_a_command_that_takes_long_is_said(self):
        run = Run()
        since = run.now
        self.assertEqual(run.go(3, text="Appearance", since=since, command=True)[0], "Appearance (3 s)")

    def test_work_a_command_starts_is_said_as_soon_as_any(self):
        run = Run()
        since = run.now
        self.assertIsNone(run.go(0.3, text="Finish Sketch", since=since, command=True))
        own = run.now
        run.go(0.6, text="Finishing the sketch", since=since, command=True, own_since=own)
        self.assertEqual(run.shown(), [])
        self.assertIsNotNone(run.go(0.3, text="Finishing the sketch", since=since, command=True, own_since=own))

    def test_a_question_the_work_asks_takes_the_line_away(self):
        run = Run()
        run.go(3, alive=True, text="Export", since=run.now)
        self.assertIsNotNone(run.seen[-1])
        self.assertIsNone(run.go(1, alive=True, asks=True))

    def test_a_window_with_cancel_says_it_alone(self):
        run = Run()
        self.assertIsNone(run.go(20, text="Emboss", since=run.now, window=True))
        self.assertEqual(run.shown(), [])

    def test_the_ai_line_only_when_it_stands_still(self):
        run = Run()
        bar = [100, 100, 500, 32, 400]
        run.go(5, alive=True, text="AI: working on loft", since=run.now, bar=bar)
        self.assertEqual(run.shown(), [])
        words, on_bar = run.go(2)
        self.assertTrue(on_bar)
        self.assertEqual(words, "AI: working on loft (7 s)")
        self.assertIsNone(run.go(0.4, alive=True))

    def test_words_for_what_comes_after(self):
        """FreeCAD's bar stands at 98 % for half a minute while the design is put on the screen."""
        run = Run()
        since = run.now
        run.go(2, text="Opening Drone", since=since, detail="98 %", then="getting it ready", said=run.now + 2)
        self.assertIn("98 %", run.seen[-1][0])
        self.assertTrue(run.go(3)[0].endswith("getting it ready"))

    def test_a_computer_that_slept_shows_nothing(self):
        run = Run()
        run.go(1, alive=True)
        run.now += 3600
        self.assertIsNone(run.go(0.5))
        run.go(1, alive=True)
        self.assertEqual(run.shown(), [])


class Words(unittest.TestCase):
    @staticmethod
    def job(text, detail="", since=5.0, **more):
        return dict(text=text, detail=detail, since=since, **more)

    def test_nothing(self):
        self.assertEqual(core.words_of([]), ("", "", 0.0))

    def test_a_command_gives_way_to_better_words(self):
        command = self.job("Finish Sketch", since=1.0, weak=True)
        self.assertEqual(core.words_of([command]), ("Finish Sketch", "", 1.0))
        jobs = [command, self.job("Finishing the sketch", since=2.0)]
        self.assertEqual(core.words_of(jobs), ("Finishing the sketch", "", 1.0))

    def test_only_a_command(self):
        command = self.job("Finish Sketch", since=1.0, weak=True)
        own = self.job("Finishing the sketch", since=2.0)
        self.assertTrue(core.only_a_command([command]))
        self.assertFalse(core.only_a_command([command, own]) or core.only_a_command([]))
        self.assertEqual((core.said_since([command]), core.said_since([command, own])), (0.0, 2.0))

    def test_a_rebuild_inside_says_only_its_step(self):
        jobs = [self.job("Extrude", weak=True), self.job("Rebuilding the design", "step 3 of 9", quiet_name=True)]
        self.assertEqual(core.words_of(jobs)[:2], ("Extrude", "step 3 of 9"))
        self.assertEqual(core.words_of(jobs[1:])[:2], ("Rebuilding the design", "step 3 of 9"))

    def test_work_inside_work(self):
        jobs = [self.job("Exporting everything"), self.job("Exporting cap.step", "body 2 of 3")]
        self.assertEqual(core.words_of(jobs)[:2], ("Exporting everything", "Exporting cap.step, body 2 of 3"))

    def test_nothing_is_said_twice(self):
        """A save's window says the same words and the folder."""
        jobs = [self.job("Saving Cap"), self.job("Saving Cap to S:/Designs")]
        self.assertEqual(core.words_of(jobs)[:2], ("Saving Cap", ""))

    def test_a_quiet_rebuild_keeps_what_was_said(self):
        jobs = [self.job("Export", "writing"), self.job("Rebuilding the design", quiet_name=True)]
        self.assertEqual(core.words_of(jobs)[:2], ("Export", "writing"))

    def test_seconds(self):
        words = [core.seconds_words(s) for s in (0.4, 12.9, 60, 220)]
        self.assertEqual(words, ["0 s", "12 s", "1 min", "3 min 40 s"])


class Memory(unittest.TestCase):
    def setUp(self):
        self.memory = mmap.mmap(-1, core.SIZE)

    def test_the_clocks(self):
        core.put_beat(self.memory, 12.5)
        core.put_there(self.memory, 13.5)
        self.assertEqual((core.beat(self.memory), core.there(self.memory)), (12.5, 13.5))

    def test_words_are_read_once_and_whole(self):
        self.assertIsNone(core.get(self.memory))
        facts = {"text": "Opening M\u00fchle \u2013 1"}
        self.assertTrue(core.put(self.memory, facts, 1))
        number, read = core.get(self.memory)
        self.assertEqual(read, facts)
        self.assertIsNone(core.get(self.memory, number))
        core.put(self.memory, {}, 2)
        self.assertEqual(core.get(self.memory, number)[1], {})

    def test_words_being_written_are_left_alone(self):
        core.put(self.memory, {"text": "a"}, 1)
        self.memory[core.HEAD] = 3  # (odd: the writer is in the middle)
        self.assertIsNone(core.get(self.memory))

    def test_too_long_words_are_refused(self):
        self.assertFalse(core.put(self.memory, {"text": "x" * core.SIZE}, 1))
        self.assertIsNone(core.get(self.memory))


if __name__ == "__main__":
    unittest.main()
