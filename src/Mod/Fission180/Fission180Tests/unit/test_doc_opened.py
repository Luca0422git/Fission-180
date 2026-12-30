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

    def _watch(self):
        """A watch that has a design being read, and what it does instead of the real work."""
        from types import SimpleNamespace
        from unittest import mock

        from fission180 import doc_opened

        did = {"run": [], "later": [], "opening": True, "turns": {}}
        doc = SimpleNamespace(Name="A", Label="A", Restoring=False)
        patches = {
            "_doc": lambda name: doc,
            "_run": lambda d, copies=None: did["run"].append(d.Name if copies is None else (d.Name, copies)),
            "_run_untracked": lambda d, work=None: did["run"].append((d.Name, work)),
            "_later": did["later"].append,
            "_window": lambda: True,
            "_picture": lambda d: did["run"].append("picture of %s" % d.Name),
            "_shown": [],
            "turns": SimpleNamespace(soon=lambda fn, key, doc: did["turns"].__setitem__(key, fn)),
        }
        for name, instead in patches.items():
            patch = mock.patch.object(doc_opened, name, instead)
            patch.start()
            self.addCleanup(patch.stop)
        patch = mock.patch.object(doc_opened.doc_epoch, "opening", lambda: did["opening"])
        patch.start()
        self.addCleanup(patch.stop)
        return doc_opened._Watch(), doc, did

    def test_the_work_after_opening_waits_for_the_end_of_it(self):
        from fission180 import doc_opened

        # (FreeCAD handles events once more after Restoring went off and before the file is open: steps were computed)
        watch, doc, did = self._watch()
        watch.episode.reading.add("A")
        watch.waits.add("A")
        watch._reverted("A")
        self.assertEqual(did["run"], [])
        self.assertIn("A", watch.waits)
        did["opening"] = False
        did["later"].pop()()
        self.assertEqual(did["run"], ["A", "picture of A"])
        self._turns(watch, did)
        self.assertEqual(did["run"], ["A", "picture of A", ("A", doc_opened._compute_what_waits)])
        self.assertEqual((did["later"], watch.waits), ([], set()))

    def _turns(self, watch, did):
        """What was asked for in turns of its own; the design counts as worked on until the last is done."""
        turns, did["turns"] = list(did["turns"].values()), {}
        for turn in turns:
            self.assertIn("A", watch.waits)
            turn()

    def test_what_takes_a_while_comes_after_the_first_picture(self):
        # (a design that was open already stood there with its window frozen while some of its steps were computed)
        from fission180 import doc_opened

        watch, doc, did = self._watch()
        did["opening"] = False
        doc_opened._shown.append("names")
        watch.episode.created("A")
        watch.slotActivateDocument(doc)
        did["later"].pop()()
        self.assertEqual(did["run"], [("A", None), "A", "picture of A"])
        first = list(did["turns"])
        watch.episode.reading.add("A")
        watch._reverted("A")  # a Revert before that is done: all of it once
        self.assertEqual(list(did["turns"]), first)
        self._turns(watch, did)
        self.assertEqual(did["run"][5:], [("A", doc_opened._compute_what_waits), ("A", "names")])
        self.assertEqual(watch.waits, set())

    def test_a_design_opened_with_others_is_not_forgotten(self):
        # (its turn came while the next file was read: what waited in it was never computed)
        watch, doc, did = self._watch()
        watch.episode.created("A")
        watch.slotActivateDocument(doc)
        self.assertEqual(did["run"], [("A", None)])  # at its activation
        did["later"].pop()()
        self.assertEqual(len(did["run"]), 1)
        self.assertIn("A", watch.waits)
        did["opening"] = False
        did["later"].pop()()
        self.assertEqual(did["run"], [("A", None), "A", "picture of A"])
        self._turns(watch, did)
        self.assertEqual((did["later"], watch.waits), ([], set()))

    def test_copies_are_no_revert(self):
        # (FreeCAD says of a design that it is being read while it makes copies in it: every paste was taken for a
        # Revert, and each Ctrl+Z after it built the whole design again, 2026-12-29)
        from types import SimpleNamespace

        watch, doc, did = self._watch()
        did["opening"] = False
        made = {name: SimpleNamespace(Name=name, Document=doc, State=[]) for name in ("Box", "Box001", "Gone")}
        doc.getObject = lambda name: made.get(name)
        doc.Restoring = doc.Importing = True
        for obj in made.values():
            watch.slotCreatedObject(obj)
        self.assertEqual((len(did["later"]), watch.waits), (1, {"A"}))
        did["later"].pop()()  # (in the middle of it: the window is kept alive)
        self.assertEqual(did["run"], [])
        doc.Restoring = doc.Importing = False
        del made["Gone"]
        did["later"].pop()()
        self.assertEqual(did["run"], [("A", [made["Box"], made["Box001"]])])  # once, and nothing as after opening
        self.assertEqual((did["later"], watch.waits, watch.copies), ([], set(), {}))
        doc.Restoring = True  # a Revert is one still
        watch.slotCreatedObject(made["Box"])
        doc.Restoring = False
        did["later"].pop()()
        self.assertEqual(did["run"][1], "A")
        self.assertIn("A", watch.waits)  # (and what comes after its picture)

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
