# SPDX-License-Identifier: LGPL-2.1-or-later
"""The window's thread collects garbage generation by generation, as Python would have
(fission180/gc_main_thread.py: a worker thread's collection deadlocked FreeCAD with Qt)."""

import unittest

from fission180 import gc_main_thread as gmt


class FakeGC:
    def __init__(self, counts, threshold=(700, 10, 10), enabled=False):
        self.counts, self.threshold, self.enabled = counts, threshold, enabled
        self.collected = []

    def isenabled(self):
        return self.enabled

    def disable(self):
        self.enabled = False

    def get_threshold(self):
        return self.threshold

    def get_count(self):
        return self.counts

    def collect(self, generation=2):
        self.collected.append(generation)
        return 0


class CheckTest(unittest.TestCase):
    def setUp(self):
        self._saved = dict(gmt._state)
        gmt._state["threshold"] = None

    def tearDown(self):
        gmt._state.clear()
        gmt._state.update(self._saved)

    def test_nothing_below_the_thresholds(self):
        fake = FakeGC((500, 3, 1))
        self.assertEqual(gmt.check(fake), [])
        self.assertEqual(fake.collected, [])

    def test_youngest_generation(self):
        fake = FakeGC((701, 3, 1))
        self.assertEqual(gmt.check(fake), [0])
        self.assertEqual(fake.collected, [0])

    def test_older_generations_once_theirs_are_past(self):
        fake = FakeGC((701, 11, 11))
        self.assertEqual(gmt.check(fake), [0, 1, 2])
        self.assertEqual(fake.collected, [2])  # (one collection takes the younger ones too)

    def test_an_older_count_alone_waits_for_the_younger(self):
        fake = FakeGC((10, 50, 50))
        self.assertEqual(gmt.check(fake), [])

    def test_turned_on_again_is_turned_off(self):
        fake = FakeGC((0, 0, 0), enabled=True)
        gmt.check(fake)
        self.assertFalse(fake.enabled)

    def test_the_thresholds_from_before_install(self):
        gmt._state["threshold"] = (5, 10, 10)
        fake = FakeGC((6, 0, 0), threshold=(0, 0, 0))  # (as gc.disable leaves them)
        self.assertEqual(gmt.check(fake), [0])


if __name__ == "__main__":
    unittest.main()
