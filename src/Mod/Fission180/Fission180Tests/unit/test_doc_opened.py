# SPDX-License-Identifier: LGPL-2.1-or-later
"""When the work after opening a design runs (fission180/doc_opened.py): FreeCAD 1.1.4 calls
no Python slotFinishRestoreDocument, so it is worked out from the signals it does send.
Plain Python."""

import unittest

from fission180.doc_opened import Episode


class Opening(unittest.TestCase):
    def test_an_opened_design_calls_back_when_it_is_activated_after_reading(self):
        e = Episode()
        e.created("A")
        self.assertFalse(e.object_made("A", True))  # filled from its file: not a Revert
        self.assertFalse(e.activated("A", True))  # (activated while still reading: wait)
        self.assertTrue(e.activated("A", False))
        self.assertFalse(e.activated("A", False))  # once: switching back to it is no opening

    def test_a_new_design_calls_back_once_too(self):
        e = Episode()
        e.created("New")
        self.assertTrue(e.activated("New", False))

    def test_a_design_never_made_here_is_no_opening(self):
        self.assertFalse(Episode().activated("Other", False))

    def test_a_revert_calls_back_once_its_reading_ends(self):
        e = Episode()
        e.created("A")
        e.activated("A", False)
        self.assertTrue(e.object_made("A", True))  # the first object read: schedule
        self.assertFalse(e.object_made("A", True))  # (the others: scheduled already)
        self.assertFalse(e.read("A", True))  # still reading: look again later
        self.assertIn("A", e.reading)
        self.assertTrue(e.read("A", False))
        self.assertFalse(e.read("A", False))

    def test_objects_made_outside_a_reading_are_no_revert(self):
        e = Episode()
        e.created("A")
        e.activated("A", False)
        self.assertFalse(e.object_made("A", False))  # a new step, an undo

    def test_a_closed_design_is_forgotten(self):
        e = Episode()
        e.created("A")
        e.deleted("A")
        self.assertFalse(e.activated("A", False))
        e.created("B")
        e.activated("B", False)
        e.object_made("B", True)
        e.deleted("B")
        self.assertFalse(e.read("B", False))


if __name__ == "__main__":
    unittest.main()
