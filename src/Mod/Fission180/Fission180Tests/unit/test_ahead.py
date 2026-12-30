# SPDX-License-Identifier: LGPL-2.1-or-later
"""ahead.Queue and on_time: what is read of an opened design while nobody waits for it, a moment at a time."""

import pathlib
import re
import unittest

from fission180 import ahead


class TestQueue(unittest.TestCase):
    def setUp(self):
        self.now, self.read, self.closed = 0.0, [], []
        self.queue = ahead.Queue()

    def job(self, name, steps, fails_at=None):
        try:
            for i in range(steps):
                self.now += 1.0
                self.read.append("%s%d" % (name, i))
                if i == fails_at:
                    raise ValueError("cannot be read")
                yield
        finally:
            self.closed.append(name)

    def work(self, name, seconds):
        self.read = []
        self.queue.work(name, seconds, clock=lambda: self.now)
        return self.read

    def test_a_moment_at_a_time(self):
        self.queue.opened("A", [self.job("a", 3), self.job("b", 2)])
        self.assertEqual(self.work("A", 2), ["a0", "a1"])
        self.assertEqual(self.work("A", 2), ["a2", "b0"])
        self.assertEqual(self.queue.first(), "A")
        self.assertEqual(self.work("A", 2), ["b1"])
        self.assertIsNone(self.queue.first())

    def test_one_that_fails_does_not_stop_the_next(self):
        self.queue.opened("A", [self.job("a", 3, fails_at=1), self.job("b", 1)])
        self.assertEqual(self.work("A", 100), ["a0", "a1", "b0"])

    def test_a_closed_design_takes_its_own_with_it(self):
        self.queue.opened("A", [self.job("a", 3)])
        self.queue.opened("B", [self.job("b", 3)])
        self.work("A", 1)
        self.queue.closed("A")
        self.assertEqual((self.closed, self.queue.first()), (["a"], "B"))

    def test_read_again_from_its_file_begins_anew(self):
        self.queue.opened("A", [self.job("a", 3)])
        self.work("A", 1)
        self.queue.opened("A", [self.job("a", 1)])
        self.assertEqual(self.work("A", 100), ["a0"])


class TestOnTime(unittest.TestCase):
    def test_pictures_that_come_as_they_should(self):
        self.assertTrue(ahead.on_time([i / 72.0 for i in range(20)]))

    def test_the_last_one_late(self):
        self.assertFalse(ahead.on_time([i / 72.0 for i in range(20)] + [21 / 72.0]))

    def test_all_of_them_late(self):
        self.assertFalse(ahead.on_time([i / 36.0 for i in range(20)]))

    def test_none_yet(self):
        self.assertFalse(ahead.on_time([]))


class TestWaits(unittest.TestCase):
    def test_a_dialog_that_stays_open_is_no_work_to_come(self):
        """The window tests wait for every timer that is shorter than this: with a dialog open they waited for ever."""
        harness = pathlib.Path(__file__).parents[1] / "gui" / "harness.py"
        counted = re.search(r"^HORIZON_MS = (\d+)$", harness.read_text(encoding="utf-8"), re.M)
        self.assertGreater(ahead.LOOK_MS, int(counted.group(1)))


if __name__ == "__main__":
    unittest.main()
