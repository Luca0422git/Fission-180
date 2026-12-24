# SPDX-License-Identifier: LGPL-2.1-or-later
"""What an AI built in one call (run_steps) is one Undo and one Redo, however many steps it is
(fission180/undo_groups.py). No FreeCAD."""

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from fission180 import undo_groups  # noqa: E402


class Doc:
    """FreeCAD's undo list: newest first; a new step empties the redo list."""

    Name = "D"

    def __init__(self, limit=100):
        self.done, self.taken, self.limit, self.watch = [], [], limit, None

    UndoNames = property(lambda self: self.done[::-1])
    RedoNames = property(lambda self: self.taken[::-1])

    def do(self, *names):
        self.done = (self.done + list(names))[-self.limit :]
        self.taken = []

    def undo(self):
        self.taken.append(self.done.pop())
        if self.watch:
            self.watch(self, True)

    def redo(self):
        self.done.append(self.taken.pop())
        if self.watch:
            self.watch(self, False)


class Groups(unittest.TestCase):
    def setUp(self):
        undo_groups.forget("D")
        self.doc = Doc()

    def test_who_builds_after_an_undo_waits_for_its_last_step(self):
        self.assertFalse(undo_groups.unfinished("D"))
        undo_groups.more_coming("D")
        self.assertTrue(undo_groups.unfinished("D"))
        self.assertFalse(undo_groups.unfinished("E"))
        undo_groups.more_coming("D", False)
        undo_groups.more_coming("D", False)  # (told twice: no harm)
        self.assertFalse(undo_groups.unfinished("D"))

    def test_a_group_goes_and_comes_back_as_one(self):
        doc = self.doc
        doc.do("box", "sketch", "extrude", "hole")
        undo_groups.note("D", ["sketch", "extrude", "hole"], "AI: Plate")
        self.assertEqual(undo_groups.step(doc, True), ("AI: Plate", 3))
        self.assertEqual(doc.done, ["box"])
        self.assertEqual(undo_groups.step(doc, False), ("AI: Plate", 3))
        self.assertEqual(doc.done, ["box", "sketch", "extrude", "hole"])
        undo_groups.step(doc, True)
        self.assertEqual(undo_groups.step(doc, True), ("box", 1))
        self.assertEqual(undo_groups.step(doc, True), (None, 0))

    def test_the_same_steps_made_one_by_one_afterwards_are_no_group(self):
        doc = self.doc
        doc.do("sketch", "extrude")
        undo_groups.note("D", ["sketch", "extrude"], "AI: Plate")
        undo_groups.step(doc, True)
        doc.do("sketch", "extrude")  # (the retry, two calls)
        self.assertEqual(undo_groups.step(doc, True), ("extrude", 1))
        self.assertEqual(doc.done, ["sketch"])

    def test_two_runs_with_the_same_names_are_two(self):
        doc = self.doc
        for _run in range(2):
            doc.do("sketch", "extrude")
            undo_groups.note("D", ["sketch", "extrude"], "AI: Pin")
        undo_groups.step(doc, True)
        self.assertEqual(doc.done, ["sketch", "extrude"])
        undo_groups.step(doc, True)
        self.assertEqual(doc.done, [])

    def test_a_later_step_goes_by_itself_first(self):
        doc = self.doc
        doc.do("sketch", "extrude")
        undo_groups.note("D", ["sketch", "extrude"], "AI: Plate")
        doc.do("fillet")
        self.assertEqual(undo_groups.step(doc, True), ("fillet", 1))
        self.assertEqual(undo_groups.step(doc, True), ("AI: Plate", 2))

    def test_a_list_freecad_shortened(self):
        doc = self.doc = Doc(limit=3)
        names = ["a", "b", "c", "d", "e"]
        doc.do(*names)
        undo_groups.note("D", names, "AI: Long")
        self.assertEqual(undo_groups.step(doc, True), ("AI: Long", 3))
        self.assertEqual(doc.done, [])

    def test_the_persons_undo_takes_the_rest_along(self):
        """sketch_mode's observer: FreeCAD's Undo command undoes one step, the rest follows."""
        doc = self.doc
        doc.do("box", "sketch", "extrude", "hole")
        undo_groups.note("D", ["sketch", "extrude", "hole"], "AI: Plate")

        def watch(doc, undo):
            more = undo_groups.rest(doc, undo)
            if more:
                undo_groups.run_rest(doc, undo, more)

        doc.watch = watch
        doc.undo()
        self.assertEqual(doc.done, ["box"])
        doc.redo()
        self.assertEqual(doc.done, ["box", "sketch", "extrude", "hole"])
        undo_groups.step(doc, True)  # (the AI's own undo: the observer keeps out of it)
        self.assertEqual(doc.done, ["box"])
        doc.undo()
        self.assertEqual(doc.done, [])

    def test_one_step_is_no_group(self):
        self.doc.do("sketch", "extrude")
        undo_groups.note("D", ["extrude"], "AI: One")
        self.assertEqual(undo_groups.size("D", self.doc.UndoNames), 1)
        self.assertIsNone(undo_groups.title("D", self.doc.UndoNames))


if __name__ == "__main__":
    unittest.main()
