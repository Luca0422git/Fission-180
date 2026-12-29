# SPDX-License-Identifier: LGPL-2.1-or-later
"""When Undo / Redo may skip the rebuild (fission180/undo_fast.py, Ledger): only when every
shape FreeCAD put back is the one built from the values it restored. Runs without FreeCAD."""

import os
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180 import undo_fast  # noqa: E402
from fission180.undo_fast import Ledger  # noqa: E402

TOUCHED = [("Pad", True, False), ("Fillet", True, False), ("Body", True, False)]


def edit(led, clean_start=True, clean_end=True, shaped=("Pad", "Fillet", "Body", "Box", "Lid")):
    """A dialog's OK: a transaction with the recompute inside it, which gives `shaped` another shape."""
    led.opened(clean_start)
    for name in shaped:
        led.shape_changed(name, True)
    led.committed(clean_end, len(led.undo) + 1)


def undo(led, restored=("Pad", "Fillet", "Body")):
    for name in restored:
        led.shape_restored(name)
    return led.undone(len(led.undo) - 1)


def redo(led, restored=("Pad", "Fillet", "Body")):
    for name in restored:
        led.shape_restored(name)
    return led.redone(len(led.undo) + 1)


class LedgerTest(unittest.TestCase):
    def test_undo_and_redo_of_a_clean_edit(self):
        led = Ledger()
        edit(led)
        undo(led)
        self.assertEqual(led.why_not(TOUCHED), "")
        redo(led)
        self.assertTrue(led.may_skip(TOUCHED))

    def test_outside_change_after_the_edit(self):
        led = Ledger()
        edit(led)
        led.outside_change()  # a recompute after the commit, a script
        undo(led)
        self.assertIn("outside a transaction", led.why_not(TOUCHED))

    def test_a_step_in_error_all_along_is_no_reason(self):
        led = Ledger()
        led.opened(True, failed=["Pipe"])
        led.committed(True, 1, ["Pipe"])
        self.assertTrue(led.undone(0, ["Pipe"])["ok"])
        self.assertTrue(led.redone(1, ["Pipe"])["ok"])

    def test_a_step_in_error_only_now_or_only_then_is_computed_alone(self):
        """Whether a step is in error is not put back, and FreeCAD's solving of a sketch in the middle of it can
        leave that in error: no reason to compute all that was put back (95 steps, 11 s; 2026-12-29)."""
        for start, end, now in (([], ["Pipe"], ["Pipe"]), (["Pipe"], [], [])):
            led = Ledger()
            led.opened(True, failed=start)
            led.committed(True, 1, end)
            self.assertEqual(led.undone(0, now)["errors"], {"Pipe"})
            self.assertEqual(led.why_not([("Pipe", True, bool(now))]), "")
        self.assertIn("Lid is in error", led.why_not([("Lid", True, True)]))
        led = Ledger()
        led.opened(True)
        led.committed(True, 1, ["Pipe"])
        led.undone(0)
        self.assertEqual(led.redone(1)["errors"], {"Pipe"})
        self.assertEqual(led.decision["failed"], {"Pipe"})

    def test_building_after_an_undo_is_no_change_of_its_own(self):
        """Once one Ctrl+Z had to build the design, each Undo and Redo after it did (2026-12-29)."""
        led = Ledger()
        edit(led)
        edit(led)
        led.outside_change()
        undo(led)
        self.assertIn("outside a transaction", led.why_not(TOUCHED))
        led.decision = None
        was = led.seq, len(led.undo), len(led.redo)
        for _ in range(5):
            led.outside_change()  # (the build)
        led.built_again(*was)
        for way in (redo, undo, redo):
            led.begins(lambda name: True)
            way(led)
            self.assertEqual(led.why_not(TOUCHED), "", way)
            led.decision = None
        led.outside_change()
        led.begins(lambda name: True)
        undo(led)
        self.assertIn("outside a transaction", led.why_not(TOUCHED))
        led.decision = None
        led.begins(lambda name: True)
        undo(led)  # (the edit before it: the change came after it all the same)
        self.assertIn("outside a transaction", led.why_not(TOUCHED))

    def test_a_build_with_something_else_in_between_counts(self):
        led = Ledger()
        edit(led)
        undo(led)
        led.decision = None
        was = led.seq, len(led.undo), len(led.redo)
        led.outside_change()
        edit(led)  # (an edit came in between)
        led.built_again(*was)
        self.assertNotEqual(led.seq, was[0])

    def test_what_waited_when_it_was_undone_is_computed_after_the_redo(self):
        """A script moved a sketch and computed nothing; Ctrl+Z built the design with it; the shapes Ctrl+Y puts
        back are those made before the sketch moved."""
        led = Ledger()
        edit(led)
        led.outside_change()
        led.begins(lambda name: True, ["Hole"])
        undo(led)
        led.decision = None
        led.built_again(led.seq, 0, 1)
        led.begins(lambda name: True)
        redo(led)
        self.assertEqual(led.why_not(TOUCHED), "")
        self.assertEqual(led.decision["again"], {"Hole"})
        led.decision = None
        led.begins(lambda name: True)
        undo(led)
        self.assertEqual(led.why_not(TOUCHED), "")
        self.assertEqual(led.decision["again"], set())

    def test_a_redo_from_a_design_out_of_date_vouches_for_nothing_more(self):
        led = Ledger()
        edit(led)
        led.outside_change()
        undo(led)
        led.decision = None
        led.begins(lambda name: True, ["Lid"])
        redo(led)
        led.decision = None
        led.begins(lambda name: True)
        undo(led)
        self.assertIn("outside a transaction", led.why_not(TOUCHED))

    def test_outside_change_after_the_undo_blocks_the_redo(self):
        led = Ledger()
        edit(led)
        undo(led)
        led.outside_change()
        redo(led)
        self.assertFalse(led.may_skip(TOUCHED))

    def test_outside_change_after_the_undo_blocks_its_settling(self):
        led = Ledger()
        edit(led)
        undo(led)
        led.outside_change()  # before after_undo ran
        self.assertIn("since the Undo", led.why_not(TOUCHED))

    def test_stale_design_at_the_start(self):
        led = Ledger()
        edit(led, clean_start=False)
        undo(led)
        self.assertIn("not up to date when the transaction started", led.why_not(TOUCHED))

    def test_stale_design_at_the_end_blocks_redo(self):
        led = Ledger()
        edit(led, clean_end=False)  # e.g. the recompute came after the commit
        undo(led)
        redo(led)
        self.assertIn("not up to date when the transaction ended", led.why_not(TOUCHED))

    def test_what_was_out_of_date_at_the_end_is_computed_after_the_redo(self):
        led = Ledger()
        led.opened(True)
        led.committed(False, 1, dirty=["Lid"])
        undo(led)
        led.restored = {"Pad", "Fillet", "Body"}
        self.assertEqual(led.redone(1)["again"], {"Lid"})
        self.assertEqual(led.why_not(TOUCHED + [("Lid", False, False)]), "")

    def test_two_undos_before_the_design_is_looked_at_are_judged_together(self):
        led = Ledger()  # (a sketch's dimension, then FreeCAD's compute as the sketch closes)
        led.opened(True)
        led.committed(False, 1, dirty=["Sketch"])
        led.opened(False, ["Sketch"])
        led.committed(True, 2)
        led.begins(lambda name: True)
        undo(led, restored=("Pad", "Fillet", "Sketch"))
        self.assertEqual(led.decision["again"], {"Sketch"})
        led.begins(lambda name: True, ["Pad", "Fillet", "Sketch", "Lid"])
        undo(led, restored=("Sketch", "Body"))
        self.assertEqual(led.why_not(TOUCHED + [("Sketch", True, False)]), "")
        self.assertEqual(led.decision["again"], {"Lid"})
        led.decision = None
        led.begins(lambda name: True)
        redo(led, restored=("Sketch",))
        led.begins(lambda name: True, ["Sketch"])
        redo(led, restored=("Pad", "Fillet", "Body"))
        self.assertEqual(led.why_not(TOUCHED + [("Sketch", True, False)]), "")
        self.assertEqual(led.decision["again"], {"Lid"})  # (computed after the undos: no Redo puts that back)

    def test_a_cancelled_dialog_is_as_good_as_an_undo(self):
        led = Ledger()
        led.opened(True)
        for name in ("Pad", "Fillet", "Body"):
            led.shape_restored(name)
        led.aborted()
        self.assertTrue(led.decision["cancel"])
        self.assertEqual(led.why_not(TOUCHED), "")
        self.assertEqual(led.why_not(TOUCHED + [("Waiting", True, False)]), "")  # (never computed in the dialog)
        self.assertIn("in error", led.why_not([("Waiting", True, True)]))
        led.opened(False, ["Old"])
        led.begins(lambda name: True, ["Old", "Waiting"])
        led.aborted()
        self.assertEqual(led.decision["again"], {"Old"})
        led.opened(True)
        led.outside_change()  # (counted when it was not made in the step)
        led.aborted()
        self.assertIn("outside a transaction", led.why_not([]))
        led.opened(False)
        led.aborted()
        self.assertIn("not up to date", led.why_not([]))
        led.decision = None
        led.aborted()  # (one it did not see start)
        self.assertIsNone(led.decision)

    def test_a_change_after_an_undo_nobody_looked_at(self):
        led = Ledger()
        edit(led)
        undo(led)
        led.opened(False, ["Pad"])
        self.assertIn("no Undo / Redo seen", led.why_not(TOUCHED))

    def test_what_was_out_of_date_just_before_is_computed_after(self):
        led = Ledger()
        edit(led)
        for way in (undo, redo):
            led.begins(lambda name: True, ["Lid"])  # (marked since by something that changed no value)
            way(led)
            self.assertEqual(led.decision["again"], {"Lid"})
            self.assertEqual(led.why_not(TOUCHED + [("Lid", True, False)]), "")
            led.decision = None
        led.begins(lambda name: True)
        undo(led)
        self.assertIn("Lid was not put back", led.why_not(TOUCHED + [("Lid", True, False)]))

    def test_a_step_brought_back_was_not_out_of_date_before(self):
        """FreeCAD's first word of a Redo of a new step can be the step itself, there again and marked as
        changed: it was computed again though it is back as it was built (a knurl: 36 s)."""
        led = Ledger()
        edit(led)
        undo(led)
        led.decision = None
        led.begins(lambda name: True, ["Pattern", "Lid"])
        led.brought_back("Pattern")
        redo(led, ("Pattern", "Body"))
        self.assertEqual(led.decision["again"], {"Lid"})

    def test_what_was_computed_a_moment_after_an_edit_is_computed_after_its_undo(self):
        """Beside a step in error FreeCAD leaves out what the timeline then computes, outside the undo step."""
        led = Ledger()
        led.late_change("Copy")  # (nothing to undo yet: nothing to note)
        edit(led)
        edit(led)
        led.late_change("Copy")
        for way in (undo, redo, undo):
            way(led)
            self.assertEqual(led.decision["again"], {"Copy"})
            self.assertEqual(led.why_not(TOUCHED + [("Copy", True, False)]), "")
            led.decision = None
        undo(led)  # the edit before it: Copy was right then
        self.assertEqual(led.decision["again"], set())
        self.assertEqual(led.why_not(TOUCHED), "")

    def test_a_note_about_an_object_needs_no_shape_put_back(self):
        led = Ledger()
        edit(led)
        led.begins(lambda name: True)
        led.put_back("Sketch", False)  # (that it was hidden)
        led.put_back("Box", False)
        led.put_back("Box", True)
        undo(led)
        self.assertEqual(led.why_not(TOUCHED + [("Sketch", True, False)]), "")
        self.assertIn("Box was not put back", led.why_not(TOUCHED + [("Box", True, False)]))

    def test_a_touched_object_whose_shape_was_not_put_back(self):
        led = Ledger()
        edit(led)
        undo(led, restored=("Pad", "Body"))
        self.assertIn("Fillet was not put back", led.why_not(TOUCHED))

    def test_an_object_that_had_the_same_shape_all_along(self):
        """The body a linked copy repeats is deleted: the copy loses its link, is computed and keeps its shape. The
        Undo puts the link back, and no shape: there is none to put back (the whole design was built; 2026-12-29)."""
        copy = [("Copy", True, False)]
        led = Ledger()
        edit(led)
        undo(led)
        self.assertEqual(led.why_not(TOUCHED + copy), "")
        redo(led)
        self.assertEqual(led.why_not(TOUCHED + copy), "")
        # its shape changed since, however quietly: the Undo of any earlier step does not have it any more
        edit(led)
        led.shape_changed("Copy", False)
        for _step in (2, 1):
            led.decision = None
            undo(led)
            self.assertIn("Copy was not put back", led.why_not(TOUCHED + copy))
        for _step in (1, 2):
            led.decision = None
            redo(led)
            self.assertIn("Copy was not put back", led.why_not(TOUCHED + copy))

    def test_a_sketch_computed_outside_the_undo_steps_is_computed_by_itself(self):
        """After a Ctrl+Z in the open sketch: an Undo puts back what it is drawn from, but not its shape."""
        led = Ledger()
        edit(led, shaped=("Sketch", "Pad"))
        led.shape_changed("Sketch", False)
        both = TOUCHED + [("Sketch", True, False)]
        for step in (undo, redo):
            led.decision = None
            step(led)
            self.assertEqual(led.lost(both), {"Sketch"})
            self.assertIn("Sketch was not put back", led.why_not(both))
            self.assertEqual(led.why_not(both, {"Sketch"}), "")
            self.assertIn("Copy was not put back", self._also_lost(led, both))
        led.outside_change()  # (and nothing is vouched for once something else changed)
        self.assertIn("changed outside", led.why_not(both, {"Sketch"}))

    @staticmethod
    def _also_lost(led, both):
        led.decision["shaped"].add("Copy")
        return led.why_not(both + [("Copy", True, False)], {"Sketch"})

    def test_a_shape_changed_after_the_undo_nobody_looked_at(self):
        led = Ledger()
        edit(led)
        undo(led)
        led.shape_changed("Copy", False)
        self.assertIn("Copy was not put back", led.why_not(TOUCHED + [("Copy", True, False)]))

    def test_two_undos_of_an_object_with_one_shape_change(self):
        led = Ledger()
        edit(led, shaped=("Pad", "Copy"))
        edit(led, shaped=("Pad",))
        undo(led)  # (not looked at yet)
        undo(led)
        self.assertIn("Copy was not put back", led.why_not(TOUCHED + [("Copy", True, False)]))
        led = Ledger()
        edit(led, shaped=("Pad", "Copy"))
        edit(led, shaped=("Pad",))
        undo(led)
        undo(led, restored=("Pad", "Copy", "Fillet", "Body"))
        self.assertEqual(led.why_not(TOUCHED + [("Copy", True, False)]), "")

    def test_objects_without_a_shape_or_in_error(self):
        led = Ledger()
        edit(led)
        undo(led)
        self.assertIn("no shape", led.why_not([("Sheet", False, False)]))
        self.assertIn("in error", led.why_not([("Pad", True, True)]))

    def test_a_component_with_something_shown_or_hidden_in_it(self):
        led = Ledger()
        led.component_change("Lid", True)
        self.assertEqual(led.shown, {"Lid"})
        led.component_change("Lid", False)  # (moved as well: that counts)
        self.assertEqual(led.shown, set())
        led.component_change("Lid", True)
        self.assertEqual(led.shown, set())
        led.component_computed("Lid")
        led.component_change("Lid", True)
        self.assertEqual(led.shown, {"Lid"})

    def test_two_undos_in_a_row(self):
        led = Ledger()
        edit(led)
        edit(led)
        undo(led)
        self.assertTrue(led.may_skip(TOUCHED))
        led.decision = None  # (settled)
        undo(led)
        self.assertTrue(led.may_skip(TOUCHED))

    def test_outside_change_between_two_edits(self):
        led = Ledger()
        edit(led)
        led.outside_change()
        edit(led)
        undo(led)
        self.assertTrue(led.may_skip(TOUCHED))  # the second started after the change
        undo(led)
        self.assertFalse(led.may_skip(TOUCHED))  # the first did not

    def test_out_of_step_with_freecad(self):
        led = Ledger()
        edit(led)
        decision = led.undone(5)  # FreeCAD's stack is not what the ledger saw
        self.assertFalse(decision["ok"])
        self.assertIn("out of step", led.why_not(TOUCHED))
        self.assertEqual(led.undo, [])

    def test_a_step_it_did_not_see_begin_is_vouched_for_by_nobody(self):
        led = Ledger()
        edit(led)
        led.committed(True, 2)  # a commit whose start it did not see
        edit(led)
        undo(led)
        self.assertTrue(led.may_skip(TOUCHED))  # the one after it
        led.decision = None  # (settled)
        undo(led)
        self.assertFalse(led.may_skip(TOUCHED))  # that one: all is built
        led.decision = None
        redo(led)
        self.assertFalse(led.may_skip(TOUCHED))  # nor its Redo

    def test_a_ledger_out_of_step_counts_again_from_the_next_step_on(self):
        led = Ledger()  # (FreeCAD has three steps by now, nobody recorded them)
        led.opened(True)
        led.shape_changed("Pad", True)
        led.committed(True, 4)
        self.assertEqual(len(led.undo), 4)
        undo(led)
        self.assertTrue(led.may_skip(TOUCHED))
        led.decision = None
        undo(led)
        self.assertFalse(led.may_skip(TOUCHED))

    def test_what_was_recorded_before_it_was_out_of_step_does_not_stand_for_another(self):
        led = Ledger()
        edit(led)  # FreeCAD's first of three: the second was missed
        led.opened(True)
        led.committed(True, 3)
        undo(led)
        led.decision = None
        undo(led)  # the missed one
        self.assertFalse(led.may_skip(TOUCHED))

    def test_freecad_forgets_its_oldest(self):
        led = Ledger()
        for _ in range(3):
            edit(led)
        led.opened(True)
        led.committed(True, 3)  # FreeCAD keeps 3: the oldest went
        self.assertEqual(len(led.undo), 3)
        undo(led)
        self.assertTrue(led.may_skip(TOUCHED))

    def test_new_edit_drops_the_redo_stack(self):
        led = Ledger()
        edit(led)
        undo(led)
        edit(led)
        self.assertEqual(led.redo, [])

    def test_abort_and_outside_changes_clear_the_restored_set(self):
        led = Ledger()
        led.shape_restored("Pad")
        led.aborted()
        self.assertEqual(led.restored, set())
        led.shape_restored("Pad")
        led.outside_change()
        self.assertEqual(led.restored, set())

    # FreeCAD solves a sketch again after it applied an Undo / Redo and before it signals it
    # (SketchObject::onUndoRedoFinished), with its "undoing" flag cleared (review F3)
    def test_sketch_solved_while_freecad_finishes_the_undo(self):
        led = Ledger()
        edit(led)
        edit(led)
        for name in ("Pad", "Fillet", "Body"):
            led.shape_restored(name)
        for _ in range(4):
            led.outside_change(sketch=True)  # Constraints, Geometry, FullyConstrained...
        led.undone(len(led.undo) - 1)
        self.assertEqual(led.why_not(TOUCHED), "")
        led.decision = None
        led.transacting_change()  # (a sketch property put back, no Shape among them yet)
        led.shape_restored("Pad")
        led.shape_restored("Fillet")
        led.shape_restored("Body")
        led.outside_change(sketch=True)
        led.undone(len(led.undo) - 1)
        self.assertEqual(led.why_not(TOUCHED), "")  # the next undo too: the counter held
        led.decision = None
        led.shape_restored("Body")
        led.outside_change(sketch=True)
        led.redone(len(led.undo) + 1)
        self.assertEqual(led.why_not([("Body", True, False)]), "")

    # A tool of FreeCAD's own closes its undo step, then solves the sketch: what the solver writes then is part of
    # what was drawn (Ctrl+Z after Finish Sketch built everything on the sketch again, 2026-12-29)
    def drawn(self, led):
        """The tool: what is drawn, the constraints added to it, the solver after both."""
        led.opened(True)
        led.sketch_change("Sketch", "Geometry")
        led.sketch_change("Sketch", "Constraints")
        led.committed(False, len(led.undo) + 1, dirty=["Sketch"])
        led.opened(False, ["Sketch"])
        led.sketch_change("Sketch", "Constraints")
        led.committed(False, len(led.undo) + 1, dirty=["Sketch"])

    def solved(self, led, name="Sketch", prop="Geometry"):
        before = led.seq
        led.outside_change(sketch=True, solved=(name, prop))
        return led.seq == before

    def finished(self, led):
        led.opened(False, ["Sketch"])
        for name in ("Sketch", "Pad", "Fillet", "Body"):
            led.shape_changed(name, True)
        led.committed(True, len(led.undo) + 1)

    def test_what_the_solver_writes_after_the_step_is_part_of_it(self):
        led = Ledger()
        edit(led)
        self.drawn(led)
        self.assertTrue(self.solved(led, prop="Constraints"))
        self.assertTrue(self.solved(led))  # (the step before the newest one drew it)
        self.finished(led)
        touched = TOUCHED + [("Sketch", True, False)]
        for _again in range(2):
            for _step in range(3):  # (Ctrl+Z takes them back together)
                undo(led, ("Sketch", "Pad", "Fillet", "Body") if _step == 0 else ())
            self.assertEqual(led.why_not(touched), "")
            self.assertNotIn("Sketch", led.decision["again"])
            led.decision = None
            for _step in range(3):
                redo(led, ("Sketch", "Pad", "Fillet", "Body") if _step == 2 else ())
            self.assertEqual(led.why_not(touched), "")
            led.decision = None

    def test_the_sketch_is_out_of_date_after_the_redo_of_such_a_step(self):
        led = Ledger()
        led.opened(True)
        led.sketch_change("Sketch", "Geometry")
        led.committed(True, 1)  # (up to date as it was closed, solved only then)
        self.assertTrue(self.solved(led))
        undo(led)
        led.decision = None
        redo(led)
        self.assertEqual(led.decision["again"], {"Sketch"})

    def test_what_no_step_holds_still_counts(self):
        led = Ledger()
        self.assertFalse(self.solved(led), "no undo step at all")
        self.drawn(led)
        self.assertFalse(self.solved(led, name="Other"), "another sketch")
        led = Ledger()
        led.opened(True)
        led.sketch_change("Sketch", "Constraints")
        led.committed(False, 1, dirty=["Sketch"])
        self.assertFalse(self.solved(led), "a property the step did not change")
        led = Ledger()
        self.drawn(led)
        led.outside_change()
        self.assertFalse(self.solved(led), "after a change that was counted")
        led = Ledger()
        self.drawn(led)
        self.finished(led)
        undo(led)
        led.decision = None
        self.assertFalse(self.solved(led), "with something to redo, which would not have it")
        led = Ledger()
        led.opened(True)
        led.sketch_change("Sketch", "Geometry")
        led.committed(True, 1)
        undo(led)
        led.decision = None
        redo(led)
        self.assertFalse(self.solved(led), "after a Redo that is not settled")
        led = Ledger()
        self.drawn(led)
        self.finished(led)
        edit(led)  # (the sketch was up to date as this began, so its Undo leaves it as solved now)
        self.assertFalse(self.solved(led), "a step that began with the sketch up to date")

    def test_sketch_change_outside_an_undo_counts(self):
        led = Ledger()
        edit(led)
        led.outside_change(sketch=True)  # a script solving the sketch: not part of an Undo
        undo(led)
        self.assertIn("outside a transaction", led.why_not(TOUCHED))

    def test_sketch_change_after_the_undo_signal_counts(self):
        led = Ledger()
        edit(led)
        undo(led)
        led.outside_change(sketch=True)
        self.assertIn("since the Undo", led.why_not(TOUCHED))

    def test_sketch_change_after_an_abort_counts(self):
        led = Ledger()
        edit(led)
        led.opened(True)
        led.transacting_change()  # the abort puts the values back
        led.outside_change(sketch=True)
        led.aborted()
        undo(led)
        self.assertIn("outside a transaction", led.why_not(TOUCHED))

    def test_other_changes_while_freecad_finishes_the_undo_count(self):
        led = Ledger()
        edit(led)
        led.shape_restored("Pad")
        led.outside_change()  # not a sketch: counted as before
        undo(led)
        self.assertIn("outside a transaction", led.why_not(TOUCHED))

    def test_a_new_step_touched_when_the_transaction_opens(self):
        # FreeCAD opens the transaction at its first change: a new step is already there,
        # touched; the Undo deletes it, so the start was up to date (review X1)
        led = Ledger()
        led.opened(False, ["Fillet"])
        led.created("Fillet")
        led.committed(True, 1)
        undo(led, restored=("Body",))
        self.assertEqual(led.why_not([("Body", True, False)]), "")

    def test_an_object_touched_before_the_transaction_still_counts(self):
        led = Ledger()
        led.opened(False, ["Body", "Fillet"])  # a Body left touched, then the new step
        led.created("Fillet")
        led.created("Body001")  # (not touched at the start: changes nothing)
        led.committed(True, 1)
        undo(led)
        self.assertEqual(led.decision["again"], {"Body"})  # (it alone is computed again)

    def test_created_without_the_names_changes_nothing(self):
        led = Ledger()
        led.opened(False)
        led.created("Fillet")
        self.assertFalse(led.pending["clean_start"])
        led.aborted()
        led.created("Fillet")  # no transaction: ignored
        self.assertIsNone(led.pending)

    # FreeCAD marks a sketch a cancelled command changed, and solves it at the end of the next
    # Undo / Redo, whatever that one undoes: it is left touched though nothing changed
    def cancelled(self, led, *sketches):
        led.begins(lambda name: True)
        for name in sketches:
            led.transacting_change(name)
        led.aborted()

    def test_a_sketch_only_solved_again_is_up_to_date(self):
        led = Ledger()
        self.cancelled(led, "Sketch")
        edit(led)
        led.begins(lambda name: True)
        led.shape_restored("Body")
        led.outside_change(sketch=True)  # (FreeCAD solves it)
        led.undone(0)
        self.assertEqual(led.only_solved(), {"Sketch"})
        self.assertEqual(led.why_not([("Body", True, False)]), "")
        self.assertEqual(led.only_solved(), set())  # once

    def test_a_sketch_the_undo_changed_is_not(self):
        led = Ledger()
        self.cancelled(led, "Sketch", "Other")
        edit(led)
        led.begins(lambda name: True)
        led.transacting_change("Sketch")
        led.undone(0)
        self.assertEqual(led.only_solved(), {"Other"})

    def test_a_sketch_out_of_date_before_the_undo_is_not(self):
        led = Ledger()
        self.cancelled(led, "Sketch")
        edit(led)
        led.begins(lambda name: False)
        led.shape_restored("Body")
        led.undone(0)
        self.assertEqual(led.only_solved(), set())

    def test_the_undo_after_that_starts_afresh(self):
        led = Ledger()
        self.cancelled(led, "Sketch")
        edit(led)
        edit(led)
        for left in (1, 0):
            led.begins(lambda name: True)
            led.shape_restored("Body")
            led.undone(left)
            self.assertEqual(led.only_solved(), {"Sketch"} if left else set())

    def test_no_undo_seen(self):
        self.assertIn("no Undo", Ledger().why_not(TOUCHED))



class StateTest(unittest.TestCase):
    def test_an_object_open_in_the_tree_waits_like_any_other(self):
        for state, waits in (
            (["Touched"], True), (["Touched", "Expanded"], True), (["Up-to-date", "Expanded"], False),
            (["Touched", "Invalid"], False), (["Touched", "Error"], False),
        ):  # fmt: skip
            self.assertEqual(undo_fast._only_touched(types.SimpleNamespace(State=state)), waits, state)

    def test_an_object_open_in_the_tree_is_up_to_date_like_any_other(self):
        for state, right in ((["Up-to-date", "Expanded"], True), (["Touched", "Expanded"], False)):
            doc = types.SimpleNamespace(getObject=lambda name, state=state: types.SimpleNamespace(State=state))
            self.assertEqual(undo_fast._up_to_date(doc, "Body"), right, state)


class OpenedTest(unittest.TestCase):
    """A design is taken for opened a second time: a new one, when one comes back to it from another design."""

    def setUp(self):
        self.addCleanup(undo_fast._ledgers.pop, "Design", None)
        self.led = undo_fast.ledger("Design")
        edit(self.led)
        edit(self.led)

    def opened(self, undo, redo):
        undo_fast._opened(types.SimpleNamespace(Name="Design", UndoCount=undo, RedoCount=redo))
        return undo_fast.ledger("Design")

    def test_its_steps_can_still_be_undone(self):
        self.assertIs(self.opened(2, 0), self.led)
        undo(self.led)
        self.assertIs(self.opened(1, 1), self.led)

    def test_a_file_that_was_read_starts_afresh(self):
        self.assertIsNot(self.opened(0, 0), self.led)  # (FreeCAD's list is empty then)

    def test_a_ledger_out_of_step_is_not_kept(self):
        self.assertIsNot(self.opened(3, 0), self.led)


if __name__ == "__main__":
    unittest.main()
