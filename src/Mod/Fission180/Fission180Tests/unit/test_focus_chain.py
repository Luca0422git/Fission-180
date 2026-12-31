# SPDX-License-Identifier: LGPL-2.1-or-later
"""focus_chain: the one place that asks PySide for the Tab order (the repair itself: QH9 of quest_hunt_steps)."""

import pathlib
import unittest

from fission180 import focus_chain

FISSION = pathlib.Path(focus_chain.__file__).parent


class Widget:
    def __init__(self, name, ring):
        self.name, self.ring = name, ring
        ring.append(self)

    def _beside(self, by):
        return self.ring[(self.ring.index(self) + by) % len(self.ring)]

    def nextInFocusChain(self):
        return self._beside(1)

    def previousInFocusChain(self):
        return self._beside(-1)

    def window(self):
        return self.ring[0]


class Along(unittest.TestCase):
    def setUp(self):
        self.repaired, self.old = [], focus_chain._family
        focus_chain._family = self.repaired.append
        self.window, self.a, self.b, self.c = (Widget(n, ring) for ring in [[]] for n in ("window", "a", "b", "c"))

    def tearDown(self):
        focus_chain._family = self.old

    def seen(self, start, **how):
        names = []
        self.assertIsNone(focus_chain.along(start, lambda w: names.append(w.name), **how))
        return names

    def test_once_round_through_the_window(self):
        self.assertEqual(self.seen(self.b), ["c", "window", "a"])
        self.assertEqual(self.seen(self.b, back=True), ["a", "window", "c"])
        self.assertEqual(self.repaired, [self.window, self.window])

    def test_the_first_answer(self):
        self.assertEqual(focus_chain.along(self.a, lambda w: w.name if w.name in "bc" else None), "b")
        self.assertEqual(self.repaired, [self.window])

    def test_repaired_whatever_happens(self):
        with self.assertRaises(RuntimeError):
            focus_chain.along(self.a, lambda w: (_ for _ in ()).throw(RuntimeError("gone")))
        self.assertEqual(self.repaired, [self.window])

    def test_nobody_else_asks_for_the_chain(self):
        asking = [p.name for p in FISSION.glob("*.py") if "InFocusChain(" in p.read_text(encoding="utf-8")]
        self.assertEqual(asking, ["focus_chain.py"])


if __name__ == "__main__":
    unittest.main()
