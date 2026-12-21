# SPDX-License-Identifier: LGPL-2.1-or-later
"""The window's thread collects garbage generation by generation, as Python would have
(fission180/gc_main_thread.py: a worker thread's collection deadlocked FreeCAD with Qt)."""

import gc
import threading
import types
import unittest
import weakref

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


class LongWorkTest(unittest.TestCase):
    """A long step on the window's thread keeps the timer waiting: the work looks itself."""

    def setUp(self):
        self._saved = dict(gmt._state)
        self._time = gmt.time
        self.now = 100.0
        gmt.time = types.SimpleNamespace(monotonic=lambda: self.now)
        gmt._state.update(
            timer=object(), thread=threading.get_ident(), last=100.0, threshold=(700, 10, 10)
        )
        self._was = gc.isenabled()
        gc.disable()

    def tearDown(self):
        gmt.time = self._time
        gmt._state.clear()
        gmt._state.update(self._saved)
        if self._was:
            gc.enable()

    def test_a_second_apart(self):
        self.now = 100.5
        self.assertFalse(gmt.during_long_work())
        self.now = 101.0
        self.assertTrue(gmt.during_long_work())
        self.assertFalse(gmt.during_long_work())

    def test_never_on_another_thread(self):
        self.now = 200.0
        said = []
        worker = threading.Thread(target=lambda: said.append(gmt.during_long_work()))
        worker.start()
        worker.join()
        self.assertEqual(said, [False])

    def test_nothing_while_python_collects_by_itself(self):
        gmt._state["timer"] = None
        self.now = 200.0
        self.assertFalse(gmt.during_long_work())

    def test_a_search_does_not_keep_every_refused_size(self):
        from fission180 import value_limits

        alive = weakref.WeakSet()
        most = []

        class Loop:
            pass

        def works(value):
            self.now += 2.0  # (a slow part: the timer would have ticked)
            for _ in range(800):  # (past the youngest generation's threshold)
                a = Loop()
                a.me = a
                alive.add(a)
            most.append(len(alive))
            return value < 3.0

        limit, _exact = value_limits.search(works, 0.0, 10.0, 0.01, budget=1e9)
        self.assertAlmostEqual(limit, 2.99, places=2)
        self.assertGreater(len(most), 5)
        self.assertLessEqual(max(most), 2 * 800, most)


if __name__ == "__main__":
    unittest.main()
