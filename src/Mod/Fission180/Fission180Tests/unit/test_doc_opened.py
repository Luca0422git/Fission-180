# SPDX-License-Identifier: LGPL-2.1-or-later
"""When the work after opening a design runs (fission180/doc_opened.py): FreeCAD 1.1.4 calls
no Python slotFinishRestoreDocument, so it is worked out from the signals it does send.
Plain Python; what it leaves of the undo list runs in FreeCAD (headless/doc_opened_check.py)."""

import os
import re
import shlex
import subprocess
import unittest

from fission180.doc_opened import Episode

MODULE = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
COMMAND = shlex.split(os.environ.get("FISSION180_FC_CMD", ""))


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

    def test_undo_steps_are_never_lost(self):
        """Switching UndoMode off empties the list: only a design without undo steps is treated so."""
        from fission180 import doc_opened

        class Doc:
            Name, UndoMode = "Nowhere", 1

            def __init__(self, steps):
                self.UndoNames, self.RedoNames, self.HasPendingTransaction = ["Step"] * steps, [], False
                self.seen = []

            def __setattr__(self, name, value):
                if name == "UndoMode":
                    self.seen.append(value)
                object.__setattr__(self, name, value)

        used, empty = Doc(2), Doc(0)
        doc_opened._run_untracked(used)
        doc_opened._run_untracked(empty)
        self.assertEqual((used.seen, empty.seen[:1]), ([], [0]))


@unittest.skipUnless(COMMAND, "FreeCAD not given (FISSION180_FC_CMD)")
class UndoListInFreeCAD(unittest.TestCase):
    def test_every_step_stays_in_the_undo_list(self):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from Fission180Tests.headless import doc_opened_check as c; c.main()" % MODULE
        )
        run = subprocess.run(COMMAND + ["-c", code], capture_output=True, text=True, timeout=300)
        output = (run.stdout + run.stderr).replace("\r", "\n")
        done = re.search(r"opened done (\d+)", output)
        self.assertIsNotNone(done, output[-2000:])
        self.assertEqual(re.findall(r"opened BAD (.*)", output), [])
        self.assertGreaterEqual(int(done.group(1)), 9, output[-2000:])


if __name__ == "__main__":
    unittest.main()
