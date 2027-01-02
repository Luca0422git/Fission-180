# SPDX-License-Identifier: LGPL-2.1-or-later
"""Undo and Redo without rebuilding the design when FreeCAD already put every shape back.

Fusion recomputes after Undo / Redo, and so does Fission 180 (timeline_ui.after_undo): FreeCAD
restores the properties a step had, but marks the steps it restored "touched", and steps
left touched would be rebuilt by the next recompute anyway. Measured on a design of 1700
faces and one of 120 steps (Fission 180 speed with big designs, 2026-10-21): every Ctrl+Z and
Ctrl+Y rebuilt the edited chain again, 15-23 s, although the shapes FreeCAD restored were
already the right ones. When a dialog's OK recomputes inside its transaction (they all do),
the transaction holds the new shapes as well as the new values, so Undo brings back the old
values together with the old shapes that were built from them.

That is only true when nothing changed outside the transaction, so this module keeps a
ledger per document, from FreeCAD's document signals:

- every property change made outside a transaction (not by Undo / Redo themselves, not while
  a file is read) moves a counter (`seq`);
- when a transaction starts, the counter and whether the design was up to date then (no step
  touched, invalid or in error; an object the transaction itself creates does not count: its
  Undo deletes it) are written down; when it is committed, whether it was up to date at its
  end;
- during an Undo / Redo, the objects whose Shape FreeCAD put back are noted.

An Undo may skip the rebuild when the transaction it undoes started on an up-to-date design
and the counter has not moved since it started; a Redo, when the transaction ended on an
up-to-date design and the counter has not moved since it was undone. And, in both cases,
every object left touched had its Shape put back by that Undo / Redo, or has the one it had all
along (shaped: a linked copy only lost its link as its source was deleted, and the Undo of that built
the whole design; found 2026-12-29), and none is in error (an object without a Shape, a spreadsheet,
a component: rebuilt as before). Anything the
ledger cannot vouch for (a transaction it did not see start, its stack out of step with
FreeCAD's) is rebuilt as before. The touched marks are then cleared (the design is up to
date: nothing for the next recompute to redo).

A sketch the Undo has nothing to do with: FreeCAD (1.1.4) marks every sketch a cancelled
command changed ("solve again when the Undo / Redo is finished", also set by an abort) and
only clears that mark at the end of the next Undo / Redo, whatever that one undoes. The
sketch was then solved again, to the same place, and left touched, and everything built on it
was rebuilt: Ctrl+Z of a joint rebuilt a whole housing (found 2026-12-22). The ledger knows
those sketches (marked) and their touched mark is cleared when they were up to date.

Showing or hiding something in a component marks the component as changed, though nothing is to be
computed for it (FreeCAD's _GroupTouched). So the first Ctrl+Z after an opening, which hides the
helpers again, or after a click on an eye rebuilt the design (found 2026-12-24). The ledger knows the
components marked only for that (shown) and does not count them.

A step in error is no reason to rebuild either, when the same steps were in error before the undo step
and nothing the Undo put back is under them: they stay in error as they are. A design with one red
step was rebuilt at every Ctrl+Z (found 2026-12-28).

Whether a step is in error is not put back by FreeCAD, and it solves some sketches while half of the
design is back, which leaves them in error. Only those steps are computed then, by themselves
(_errors_right), not all that the Undo put back (found 2026-12-29).

When the design has to be built again after all, that is no change made outside an undo step: what is
built is what the values say (rebuilding). It was counted, and once one Ctrl+Z had to build the design,
each one after it did. And each Redo writes down the values and shapes as they are then, so its Undo
starts from there (redone).

A tool of FreeCAD's own in an open sketch solves the sketch after its undo step is closed, and what the solver
writes then (SOLVED) was counted as a change outside a transaction: Ctrl+Z after Finish Sketch built everything
on the sketch again. It belongs to the step that drew: its Undo puts back what was there before the step, its Redo
what was there when it was undone (Ledger._solved_after; found 2026-12-29).

After a Ctrl+Z in an open sketch the sketch is computed alone, outside any undo step, so no later Undo or Redo
holds its shape. It puts back what the sketch is drawn from, and that is all its shape is made of: the sketch is
computed by itself (Ledger.lost), and the steps on it have the shapes that were put back. The first Ctrl+Z after
Finish Sketch built all of them again (found 2026-12-29).

A mesh body has a Mesh where a solid has a Shape: the same holds for it (SHAPES; Ctrl+Y of a
Reduce of a million triangles reduced it again, 25 s, 2026-12-22).

Ledger (the decisions) is pure Python and unit tested (test_undo_fast.py); install() and
the observer need FreeCAD.
"""

import contextlib

from . import built_from, doc_epoch, sketch_tolerance

PROBLEMS = ("Touched", "Invalid", "Error")
SHAPES = ("Shape", "Mesh")  # the property that holds what a step built
# Objects that hold only values (no shape, nothing computed): an Undo / Redo that puts their
# values back leaves them exactly as they were (user parameters).
# A component (App::Part) holds only its placement and what is in it: its own recompute
# computes nothing, and what is built from where it stands (a copy of it, a joint) has its
# Shape put back by the same Undo. Undo of a component's move rebuilt the whole design
# (found 2026-12-17 with the drawings' undo check).
# The hidden assembly and its group only hold the joints (FreeCAD's own solving is off: joints.own_solver_off).
# The origin a new body or component brings along (its planes and axes stand still): Ctrl+Y of a New Body
# built the whole design again for it (found 2026-12-28).
VALUE_ONLY = {"App::VarSet", "App::Part", "Assembly::AssemblyObject", "Assembly::JointGroup",
              "App::Origin", "App::Line", "App::Plane", "App::Point"}  # fmt: skip
# The two that only hold the joints: nothing is built from them, and FreeCAD leaves the assembly marked as
# changed when it is computed on its own. That alone made Ctrl+Z a whole rebuild (found 2026-12-28).
JOINTS_KEPT_IN = ("Assembly::AssemblyObject", "Assembly::JointGroup")
# The same by Fission180Type: an electronics design's texts, and joints (joints.JOINT_TYPES). Where a joint's
# two sides meet is in its own values. A part changed under one, every Ctrl+Z rebuilt the whole design (2026-12-24).
VALUE_ONLY_TYPES = ("ElecDesign", "Joint", "AsBuiltJoint")
# Objects without a Shape that depend on the restored shapes but compute nothing that an Undo
# could have left stale (groups, links, the origin, value holders: what they show is in their
# properties or is the linked shape itself). Every other dependent without a Shape (a drawing
# view keeps its projected lines in memory, an analysis its picture) is recomputed after an
# Undo / Redo that skipped the rebuild.
NOTHING_COMPUTED = {"App::Origin", "App::Line", "App::Plane", "App::Point", "App::VarSet", "Spreadsheet::Sheet"}
NOTHING_COMPUTED_EXTENSIONS = ("App::GroupExtension", "App::LinkBaseExtension")
# Properties that never feed a shape: changed outside a transaction (a dialog shows its
# sketch again after OK, a step is renamed), they leave every shape as it was built.
# (Fission180DimensionNames: the d-names kept for every sketch dimension and step size,
# written after each command outside its undo step, sketch_dimension_names / model_names;
# a name builds no shape. Counted, every Ctrl+Z after a command rebuilt the design: CI
# undo_fast and book_modifyc_knurl, 2026-12-18)
# (FullyConstrained: what the solver says of a sketch; Fission180Stood: stood.py marks what it wants computed)
NOT_GEOMETRY = {"Visibility", "_GroupTouched", "Label", "Label2", "Fission180DimensionNames",
                "Fission180Formulas", "Fission180RolledHidden", "FullyConstrained", "Fission180Stood"}
AREA_NOTE = "Fission180AreaIds"  # on a step: what bounds the sketch areas it is made from (sketch_area_id)
# What the solver of a sketch writes, also after the undo step that drew something is closed.
SOLVED = ("Geometry", "Constraints")


# What a step computes besides its shape.
RESULTS = ("AddSubShape", "SuppressedShape", "Placement")


class Ledger:
    """One document's bookkeeping. Transactions are kept as a stack mirroring FreeCAD's undo
    stack (and one for redo); `count` arguments are FreeCAD's UndoCount after the event, to
    check the two stacks are still in step."""

    def __init__(self):
        self.seq = 0  # property changes made outside a transaction
        self.pending = None  # the transaction being recorded
        self.undo = []  # entries, oldest first
        self.redo = []  # entries undone, the next to redo last
        self.restored = set()  # objects whose Shape the running Undo / Redo put back
        self.stale_before = set()  # those out of date when it began
        self.noted, self.valued_now = set(), set()  # ... those with a change in NOT_GEOMETRY / another one
        self.areas_now = set()  # ... those with one in what says which areas of a sketch they are made from
        self.decision = None  # {"ok", "seq", "restored"} of the last Undo / Redo, until it is settled
        self.settled_at = None  # the counter when it was, and nothing had to be built again
        # FreeCAD applies an Undo / Redo, then lets some objects finish it before it signals
        # the Undo / Redo (SketchObject::onUndoRedoFinished solves the sketch again), with
        # its "undoing" flag already cleared: those changes are part of the Undo / Redo.
        self.applying = False  # an Undo / Redo (or an abort) is being applied
        self.follow_up = 0  # sketch changes since, not counted (yet) as outside changes
        self.marked = set()  # sketches cancelled commands changed: the next Undo solves them
        self.sketches = set()  # sketches the running Undo / Redo / abort changed itself
        self.rested = set()  # of `marked`, those up to date when the running one began
        self.shown = set()  # components marked only because something in them was shown or hidden
        self.valued = set()  # components one of whose values changed since they were computed
        self.told = {}  # steps marked only because the open sketch was computed alone: {step: that sketch}
        self.waiting = set()  # components a recompute that was stopped, or a step in error, left marked
        self.began = None  # how the design was when the running Undo / Redo began (begins)

    # -- recording
    def outside_change(self, sketch=False, solved=None):
        """A change made outside a transaction. `sketch`: a sketch's own change, which right
        after an Undo / Redo was applied is FreeCAD finishing it (the sketch solved again).
        `solved`: (sketch, property) where the solver writes that one (SOLVED)."""
        if sketch and self.applying:
            self.follow_up += 1
            return
        if solved and self._solved_after(*solved):
            return
        self.seq += 1
        self.restored = set()  # (an Undo / Redo is one block of changes)

    def sketch_change(self, name, prop):
        """The transaction being recorded holds what `prop` of the sketch `name` was before it."""
        if self.pending is not None:
            self.pending["drawn"].add((name, prop))

    def _solved_after(self, name, prop):
        """True when the change of `prop` of the sketch `name`, made after the newest transaction, belongs to it or
        to one before it: that one holds the property as it was, nothing was counted since, and in all those after
        it (the constraints added to what was drawn) the sketch waited to be computed from the start, as it is after
        their Undo. It waits to be computed now, and after the Redo of each of them."""
        if self.pending is not None or self.redo or self.decision is not None:
            return False
        at, passed = self.seq, []
        for entry in reversed(self.undo):
            if entry["end"] != at:
                return False
            passed.append(entry)
            if (name, prop) in entry["drawn"]:
                for one in passed:
                    one["clean_end"] = False
                    one["dirty_end"].add(name)
                return True
            if name not in entry["dirty"]:
                return False
            at = entry["start"]
        return False

    def late_change(self, name):
        """`name` was computed after the last transaction, as part of it (timeline_ops: FreeCAD had left it out
        beside a step in error). No Undo or Redo puts that back: then it is computed again."""
        if self.undo:
            self.undo[-1].setdefault("late", set()).add(name)

    def shape_changed(self, name, inside):
        """The shape of `name` changed, `inside` the transaction being recorded or after the last one, however it came
        about. (An Undo that puts back no shape of an object is right only where there was none to put back.)"""
        for entry in [self.pending] if inside and self.pending is not None else self.undo + self.redo:
            entry["shaped"].add(name)
        if self.decision:  # (an Undo / Redo not settled yet)
            self.decision.setdefault("shaped", set()).add(name)

    def component_change(self, name, only_eyes):
        """A component was marked as changed: `only_eyes`, something in it was shown or hidden; else a
        value of its own (where it stands)."""
        if only_eyes:
            if name not in self.valued:
                self.shown.add(name)
        else:
            self.valued.add(name)
            self.shown.discard(name)

    def component_computed(self, name):
        self.shown.discard(name)
        self.valued.discard(name)

    def put_back(self, name, builds, areas=False):
        """The running Undo / Redo changed a property of `name`; `builds`: one a shape can depend on; `areas`: one that
        says which areas of a sketch it is made from."""
        (self.areas_now if areas else self.valued_now if builds else self.noted).add(name)

    def begins(self, up_to_date, dirty=(), failed=()):
        """An Undo / Redo (or an abort) is about to be applied. `up_to_date(name)`: asked
        for the sketches earlier cancelled commands left marked. `dirty`: the names of the objects
        out of date now: they still are after it, and are computed then; `failed`: of those in error."""
        self.began = {"clean": not dirty and self.decision is None, "failed": set(failed), "stood": _stood(failed)}
        self.noted, self.valued_now, self.areas_now = set(), set(), set()
        self.stale_before = set(dirty)
        self.sketches = set()
        self.rested = {name for name in self.marked if up_to_date(name)}

    def brought_back(self, name):
        """The running Undo / Redo brought the object `name` back. It may be the first thing FreeCAD tells of,
        and the object is there by then, marked as changed: it was not out of date before, it was not there."""
        self.stale_before.discard(name)

    def transacting_change(self, sketch=None):
        """FreeCAD changed a property while it applies an Undo / Redo (or an abort).
        `sketch`: the name of the sketch it belongs to, if it is one's."""
        self.applying = True
        if sketch:
            self.sketches.add(sketch)

    def only_solved(self):
        """The sketches the Undo / Redo just signalled solved again though it did not change
        them, and which were up to date before it: they still are (once)."""
        out, self.rested = self.rested - self.sketches, set()
        self.marked, self.sketches = set(), set()  # (FreeCAD clears every mark)
        return out

    def shape_restored(self, name):
        self.applying = True
        self.restored.add(name)

    def _end_applying(self, finished):
        """The Undo / Redo was signalled (`finished`: its follow-up changes were part of it),
        or something else came first (they count as outside changes, the safe side)."""
        if not finished:
            self.seq += self.follow_up
        self.applying, self.follow_up = False, 0

    def opened(self, clean, dirty=(), failed=()):
        """A transaction started; `clean`: the design was up to date then, `dirty`: the names
        of the objects that were not (see created), `failed`: the names of those in error."""
        self._end_applying(False)
        self.decision = None  # (one not settled: what it left out of date is in `dirty`)
        self.pending = {
            "start": self.seq, "clean_start": bool(clean), "dirty": set(dirty), "failed_start": set(failed),
            "stood_start": _stood(failed), "shaped": set(), "drawn": set(),
        }  # fmt: skip
        self.restored = set()

    def created(self, name):
        """An object was created inside the transaction being recorded. FreeCAD opens a
        transaction at its first change, and when that change is a new object (a dialog's or
        the AI's new step) the object is already there, touched, when the transaction is
        opened: the Undo deletes it, so it never made the start "not up to date"."""
        p = self.pending
        if p is None or p["clean_start"] or name not in p.get("dirty", ()):
            return
        p["dirty"].discard(name)
        if not p["dirty"]:
            p["clean_start"] = True

    def committed(self, clean, count, failed=(), dirty=()):
        """`dirty`: the names of the objects not up to date now, when `clean` is False."""
        self._end_applying(False)
        entry, self.pending = self.pending, None
        self.redo = []  # FreeCAD drops its redo stack on a new transaction
        if entry is None:  # (it did not see it start)
            entry, clean, dirty = self._unseen(), False, ()
        entry["clean_end"], entry["failed_end"], entry["dirty_end"] = bool(clean), set(failed), set(dirty)
        entry["stood_end"] = _stood(failed)
        entry["end"] = self.seq
        self.undo.append(entry)
        if count is not None:
            if len(self.undo) < count:  # (out of step: nothing is vouched for but this one and those that follow)
                self.undo = [self._unseen() for _ in range(count - 1)] + [entry]
            else:
                del self.undo[: len(self.undo) - count]  # FreeCAD forgot its oldest

    def _unseen(self):
        """A transaction in FreeCAD's list that nobody recorded: not up to date at its start nor at its end, without a
        word of what was not, so its Undo and its Redo build the design. It keeps the newer ones in their places."""
        return {
            "start": self.seq, "clean_start": False, "dirty": set(), "failed_start": set(), "shaped": set(),
            "drawn": set(), "end": self.seq, "clean_end": False, "dirty_end": set(), "failed_end": set(),
        }  # fmt: skip

    def aborted(self, failed=()):
        """The transaction was given up and what it changed put back: the same as its Undo."""
        entry, start = self.pending, self.seq
        self._end_applying(False)
        self.marked |= self.sketches
        self.sketches, self.rested = set(), set()
        restored, self.restored, self.pending, self.began = self.restored, set(), None, None
        if entry is None:
            return
        self.decision = None
        # (what waits for a compute now waits for one of the change that was just given up)
        self.stale_before = self.stale_before & entry["dirty"]
        self._put_back(entry, start, restored, failed)
        self.decision["cancel"] = True

    def forget(self):
        self._end_applying(False)
        self.undo, self.redo, self.pending = [], [], None
        self.decision = None

    # -- Undo / Redo
    def undone(self, count, failed=()):
        """FreeCAD undid its newest transaction (`count`: UndoCount after it, `failed`: the names of
        the objects in error now)."""
        self._end_applying(True)
        restored, self.restored, self.began = self.restored, set(), None
        if not self.undo or len(self.undo) - 1 != count:
            why = "the ledger is out of step with FreeCAD's undo stack (%d, %s)" % (len(self.undo), count)  # no-tr
            self.forget()
            self.decision = {"ok": False, "seq": self.seq, "restored": restored, "why": why}
            return self.decision
        entry = self.undo.pop()
        entry["undone_at"] = self.seq
        self.redo.append(entry)
        self._put_back(entry, self.seq, restored, failed)
        # (what waited to be computed as it was undone waits for it after the Redo too, which puts back
        # the shapes there were)
        entry["waited"] = set(self.decision["before"])
        return self.decision

    def _put_back(self, entry, seq, restored, failed):
        """What transaction `entry` changed was put back, with the counter at `seq`."""
        # (a few objects out of date then: the file was saved with them so. They are out of date again,
        # they and what is built on them are computed; the rest is as it was built)
        again = set() if entry.get("clean_start", False) else set(entry.get("dirty") or ())
        if not entry.get("clean_start", False) and not again:
            why = "the design was not up to date when the transaction started"  # no-tr
        elif entry.get("start") != seq:
            why = "%d changes outside a transaction since it started" % (seq - entry["start"])  # no-tr
        else:
            why = ""
        errors = entry.get("failed_start", set()), set(failed)
        self._decided(why, restored, again | entry.get("late", set()), errors, entry["shaped"])
        self.decision["stood"] = entry.get("stood_start", {})
        return self.decision

    def _decided(self, why, restored, again, errors, shaped):
        """The Undo / Redo judged, together with those made just before it that are not settled yet (one
        Ctrl+Z of a sketch's change is two undos: FreeCAD's compute at Finish Sketch, then the change).
        `errors`: the names of the steps in error in the design as it was put back, and of those now;
        `shaped`: of the objects whose shape changed in it or since."""
        before, noted, valued, areas = self.stale_before, self.noted, self.valued_now, self.areas_now
        first = self.decision
        if first:
            before = first["before"] | (before - first["restored"] - first["changed"])
            restored, shaped = restored | first["restored"], shaped | first["shaped"]
            noted, areas = noted | first["noted"], areas | first["areas"]
            valued = valued | (first["changed"] - first["noted"] - first["areas"])
        self.decision = {
            "ok": not why, "seq": self.seq, "restored": restored, "why": why, "again": again | before,
            "before": before, "noted": noted - valued - areas, "areas": areas - valued,
            "changed": noted | valued | areas,
            "failed": errors[0], "errors": errors[0] ^ errors[1], "shaped": set(shaped),
        }  # fmt: skip
        self.settled_at = None
        return self.decision

    def redone(self, count, failed=()):
        """FreeCAD redid the transaction undone last (`count`: UndoCount after it, `failed`: as undone)."""
        self._end_applying(True)
        restored, self.restored = self.restored, set()
        began, self.began = self.began, None
        if not self.redo or len(self.undo) + 1 != count:
            why = "the ledger is out of step with FreeCAD's redo stack (%d, %s)" % (len(self.undo), count)  # no-tr
            self.forget()
            self.decision = {"ok": False, "seq": self.seq, "restored": restored, "why": why}
            return self.decision
        entry = self.redo.pop()
        self.undo.append(entry)  # (redone, it can be undone again)
        again = set() if entry.get("clean_end", False) else set(entry.get("dirty_end") or ())
        if not entry.get("clean_end", False) and not again:
            why = "the design was not up to date when the transaction ended"  # no-tr
        elif entry.get("undone_at") != self.seq:
            why = "%d changes outside a transaction since the undo" % (self.seq - entry["undone_at"])  # no-tr
        else:
            why = ""
        if began and began["clean"]:  # (what its Undo puts back is what was there a moment ago)
            entry["start"], entry["failed_start"], entry["stood_start"] = self.seq, began["failed"], began["stood"]
        self.stale_before = self.stale_before | entry.pop("waited", set())
        errors = entry.get("failed_end", set()), set(failed)
        self._decided(why, restored, again | entry.get("late", set()), errors, entry["shaped"])
        self.decision["stood"] = entry.get("stood_end", {})
        return self.decision

    def built_again(self, seq, undo, redo):
        """The design was built after an Undo / Redo that began with the counter at `seq` and so many entries
        in the two stacks, and is up to date: no change of its own, unless something else came in between."""
        if self.pending is None and (undo, redo) == (len(self.undo), len(self.redo)):
            self._end_applying(True)
            self.seq = seq

    def may_skip(self, touched):
        """True when the last Undo / Redo left the design as built: its decision holds, the
        counter has not moved since, and every touched object (name, has a Shape, in
        error) had its Shape put back."""
        return not self.why_not(touched)

    def lost(self, touched):
        """Of the objects `touched` (as in may_skip), the names of those whose values the last Undo / Redo put
        back and whose shape it did not: that was computed outside any transaction since."""
        d = self.decision
        if not d or not d["ok"] or d.get("cancel"):
            return set()
        names = {name for name, has_shape, broken in touched if has_shape and not broken}
        return (names & d["shaped"]) - d["restored"] - d["errors"] - d["again"] - d["noted"]

    def only_areas(self, touched):
        """Of those that are lost(), the names of the steps whose areas alone the last Undo / Redo changed."""
        return self.lost(touched) & (self.decision or {}).get("areas", set())

    def why_not(self, touched, by_itself=()):
        """Why the design must be rebuilt after the last Undo / Redo ("" when it need not). `by_itself`: the names
        of those whose shape is made of their own values alone and is computed again when it is lost."""
        d = self.decision
        if not d:
            if self.settled_at == self.seq and all(broken for _name, _shape, broken in touched):
                return ""  # (settled already: only steps in error, as before)
            return "no Undo / Redo seen"  # no-tr
        if not d["ok"]:
            return d.get("why") or "cannot vouch for the shapes"  # no-tr
        if d["seq"] != self.seq:
            return "changed outside a transaction since the Undo / Redo"  # no-tr
        for name, has_shape, broken in touched:
            if name in d["errors"]:
                continue  # (computed by itself: _errors_right)
            if broken:
                return "%s is in error" % name  # no-tr
            if name in d.get("again", ()):
                continue  # (computed again: settle_without_rebuild)
            if name in d.get("noted", ()):
                continue  # (marked for a note about it, a name or that it is hidden: nothing to build)
            if not has_shape:
                return "%s has no shape to put back" % name  # no-tr
            if name not in d["restored"] and name in d["shaped"] and name not in by_itself and not d.get("cancel"):
                return "the shape of %s was not put back" % name  # no-tr
            # (a cancelled dialog: nothing was put back because nothing changed it, as with a step after the
            # marker, which only waits. It is right as it was at the start; what was not is in `again`)
        return ""


# -- FreeCAD ----------------------------------------------------------------------------------
import os as _os

_DEBUG = bool(_os.environ.get("FISSION180_UNDO_DEBUG"))
_ledgers = {}
_observer = {"app": None}
_quiet = set()  # (document, object) whose changes are Fission 180's own refresh (not counted)
_late = set()  # (document, object) that is computed now because a recompute had left it out (late)
_alone = set()  # designs whose open sketch is being computed alone after an Undo / Redo (sketch_alone)
_laid = set()  # designs whose sketches are being laid on their faces: a step's Profile is noted again then
stats = {"skipped": 0, "rebuilt": 0}  # Undo / Redo settled without / with a rebuild (tests)


@contextlib.contextmanager
def late(*objs):
    """`objs` are computed in this block because the recompute before had left them out."""
    keys = {(obj.Document.Name, obj.Name) for obj in objs if obj is not None} - _late
    _late.update(keys)
    try:
        yield
    finally:
        _late.difference_update(keys)


@contextlib.contextmanager
def uncounted(obj):
    """What changes of `obj` in this block leaves its shape as it is."""
    key = (obj.Document.Name, obj.Name)
    if key in _quiet:
        yield
        return
    _quiet.add(key)
    try:
        yield
    finally:
        _quiet.discard(key)


@contextlib.contextmanager
def sketch_alone(sketch):
    """The open `sketch` is computed in this block, from what an Undo / Redo put back; what is made from it waits."""
    doc = sketch.Document
    waited = {obj.Name for obj in doc.Objects if "Touched" in obj.State}
    _alone.add(doc.Name)
    try:
        with uncounted(sketch):
            yield
    finally:
        _alone.discard(doc.Name)
    # (FreeCAD marks what is made from it: these wait for the sketch, not for a change of their own, see _dirty)
    now = {obj.Name for obj in sketch.InListRecursive if obj.Document is doc and _only_touched(obj)}
    ledger(doc.Name).told.update({name: sketch.Name for name in now - waited})


def _takes_areas_with(obj):
    """The name of the property the step `obj` takes areas of a sketch with, None for anything else."""
    from . import sketch_same_areas

    return sketch_same_areas.profile(obj)


def _joint(obj):
    """True for a joint between components. No shape is built from it: the parts it moves tell their own
    move, and after an Undo it finds its faces again as after any change (joints_ui's watch)."""
    return obj.TypeId == "App::FeaturePython" and "JointType" in obj.PropertiesList


def _nothing(self, obj):
    pass


def _nothing_said(self, obj):
    """A text, and nothing done."""


_EMPTY = {f.__code__.co_code for f in (_nothing, _nothing_said)}


def _computes_nothing(obj):
    """True for an object of ours whose `execute` does nothing, or that has none: a motion study, a contact set, a
    rigid group, the stores that hold a text (Partdown's files, appearances). A motion study or an update from Partdown
    in the design, and every Undo and Redo of a deleted component built it all again (2026-12-29)."""
    if obj.TypeId != "App::FeaturePython" or obj.hasExtension("App::LinkBaseExtension"):
        return False
    run = getattr(getattr(obj, "Proxy", None), "execute", None)
    return run is None or getattr(getattr(run, "__code__", None), "co_code", None) in _EMPTY


def only_values(obj):
    """True for an object that holds values and builds nothing (VALUE_ONLY, VALUE_ONLY_TYPES, _computes_nothing)."""
    if obj.TypeId in VALUE_ONLY or getattr(obj, "Fission180Type", "") in VALUE_ONLY_TYPES:
        return True
    # (a ground: a link, no more; the design's settings, where the marker stands: direct.DesignSettings)
    has = obj.PropertiesList if obj.TypeId == "App::FeaturePython" else ()
    return "ObjectToGround" in has or "CaptureHistory" in has or _computes_nothing(obj)


def ledger(doc_name):
    if doc_name not in _ledgers:
        _ledgers[doc_name] = Ledger()
    return _ledgers[doc_name]


def derived(obj):
    """True for what only shows the design: a drawing's sheets, views, balloons, notes,
    tables and template (TechDraw), and the hidden copies a drawing draws from (an exploded
    view's, a breakout's: Fission180Type "DrawingDepth"). No shape of the design is built
    from them, and the drawing brings them up to date after every change and every Undo
    (drawing.refresh): changed outside a transaction (a balloon's arrow following its part,
    a centre mark following its hole) or left out of date, they say nothing about whether
    the design's shapes are the right ones. They were counted, and every Undo in a design
    with such a drawing rebuilt the whole design (known issue found 2026-12-17)."""
    try:
        if obj.TypeId.startswith("TechDraw::"):
            return True
        return getattr(obj, "Fission180Type", "") == "DrawingDepth"
    except Exception:
        return False


def failed(doc):
    """The design's objects in error: {name: (why, whether what stands on it was computed without it)}, or None for
    one with a change that was not computed yet (failed_steps.standing, timeline_ops.passed_on)."""
    from . import failed_steps, timeline_ops

    red = {o.Name: o for o in doc.Objects if not o.isValid() and not derived(o)}
    return {
        name: None if why is None else (why, timeline_ops.passed_on(red[name]))
        for name, why in failed_steps.standing(doc, red).items()
    }


def _stood(failed):
    """Of failed(), those that failed with all they hold."""
    return {name: why for name, why in failed.items() if why is not None} if isinstance(failed, dict) else {}


_unsettled = set()  # designs whose last Undo / Redo the timeline has not looked at yet


def expect_settling(doc_name):
    """An Undo / Redo was made; the timeline settles it a moment later (timeline_ui.after_undo)."""
    _unsettled.add(doc_name)


def settled():
    _unsettled.clear()


def unsettled(doc_name):
    """True between an Undo / Redo and its settling: a recompute now would build everything again whose
    shapes were just put back right (the joints' look did, before the timeline's came round)."""
    return doc_name in _unsettled


def _only_touched(obj):
    """Marked as changed and not in error. (`State` also says "Expanded" while the object is open in FreeCAD's tree.)"""
    state = obj.State
    return "Touched" in state and not any(s in state for s in ("Invalid", "Error"))


def _only_shown(obj):
    """True for a component marked as changed only because something in it was shown or hidden."""
    led = _ledgers.get(obj.Document.Name)
    if led is None or obj.Name not in led.shown:
        return False
    return not any(s in obj.State for s in ("Invalid", "Error"))


def _read_whole(part, seen=None):
    """True when something may be built from all that shows in the component `part`, or in one around it: a drawing
    view, a binder or a link that takes a component as one shape follows its eyes. What only asks where a component
    stands does not: joints, grounds, the copies in linked components."""
    from . import instances

    seen = {part.Name} if seen is None else seen
    for user in part.InList:
        if user.TypeId == "App::Part":
            if user.Name not in seen:
                seen.add(user.Name)
                if _read_whole(user, seen):
                    return True
        elif not (user.TypeId in JOINTS_KEPT_IN or _joint(user) or instances.is_copy_feature(user)
                  or (user.TypeId == "App::FeaturePython" and "ObjectToGround" in user.PropertiesList)):  # fmt: skip
            return True
    return False


def let_eyes_rest(doc, but=()):
    """The components marked only because something in them was shown or hidden are up to date: they compute nothing,
    but FreeCAD then computes all that hangs on them (every joint and all on it after Isolate, 2026-12-29).
    `but`: names left as they are. How many."""
    led = _ledgers.get(doc.Name)
    if led is None or not led.shown:
        return 0
    parts = [doc.getObject(name) for name in led.shown - led.waiting - set(but)]
    parts = [obj for obj in parts if obj is not None and "Touched" in obj.State and _only_shown(obj)]
    return _rest(led, [obj for obj in parts if not _read_whole(obj)])


def let_left_out_rest(doc, red):
    """The components around the steps in error `red`, once these and all that FreeCAD left out behind them are
    settled: it leaves the components out as well, and they stayed marked as changed for good. Each recompute then
    computed all that hangs on them once more, and an Undo did so too, as each step began in a design not up to date.
    Their steps, bodies and copies are marked themselves where they wait, and a joint follows its parts; one that was
    moved, or that something takes as one shape, stays marked: what hangs on it waits for it. How many."""
    led = ledger(doc.Name)
    around = {up.Name: up for obj in red for up in obj.InListRecursive if up.TypeId == "App::Part"}
    parts = [obj for obj in around.values() if _only_touched(obj) and obj.Name not in led.valued]
    parts = [obj for obj in parts if not _read_whole(obj)]
    led.waiting -= {obj.Name for obj in parts}
    return _rest(led, parts)


def _rest(led, parts):
    """The components `parts` are up to date as they are. How many."""
    around = {obj.Name: obj for obj in parts}
    for obj in parts:  # (computed, each would tell the ones around it to forget the shape FreeCAD keeps of them)
        around.update((up.Name, up) for up in obj.InListRecursive if "_Part_ShapeCache" in up.PropertiesList)
    for name in set(around) - {obj.Name for obj in parts}:
        _forget_kept_shape(led, around[name])
    for obj in parts:
        obj.purgeTouched()
        led.component_computed(obj.Name)
    return len(parts)


def _forget_kept_shape(led, up):
    """FreeCAD puts the shape together anew that it keeps of the component `up`, or of a link to one, when it is asked
    for next. `up` is as up to date as it was."""
    stood, shown = "Touched" in up.State, up.Name in led.shown
    up.touch("_GroupTouched" if "_GroupTouched" in up.PropertiesList else "_LinkTouched")
    if not stood:
        up.purgeTouched()
    if not shown:
        led.shown.discard(up.Name)


def forget_whole_shapes(objs):
    """The bodies `objs` have another shape and the components they are in are not computed for it: made alone
    (edit_marker), put back by an Undo. FreeCAD keeps the shape a component has as a whole, once it was asked for,
    until something in it is computed, hidden or shown: a binder on the component was made from the old solid."""
    seen, todo = set(), list(objs)
    while todo:
        for up in todo.pop().InList:
            if up.Name in seen or not (up.TypeId == "App::Part" or up.hasExtension("App::LinkBaseExtension")):
                continue
            seen.add(up.Name)
            todo.append(up)
            if "_Part_ShapeCache" in up.PropertiesList:
                _forget_kept_shape(ledger(up.Document.Name), up)


def _up_to_date(doc, name):
    try:
        obj = doc.getObject(name)
        return obj is not None and not any(s in obj.State for s in PROBLEMS)
    except Exception:
        return False


def _dirty(doc):
    """Names of the design's objects not up to date (None when they cannot be read). For the steps that wait only for
    the open sketch, computed alone after an Undo in it, that sketch: once it is closed and there is another Undo, it
    is asked which of them have to be built (_sketches_first). Named themselves, all of them and all on them were."""
    try:
        found = [doc.getObject(name) for name, _shape, broken in touched(doc) if not broken]
        names = [
            obj.Name
            for obj in found
            if not derived(obj) and not _only_shown(obj) and obj.TypeId not in JOINTS_KEPT_IN
            and not sketch_tolerance.mending(obj)
        ]
        led = _ledgers.get(doc.Name)
        if led is None or not led.told:
            return names
        led.told = {name: by for name, by in led.told.items() if name in names and doc.getObject(by) is not None}
        wait_for = {led.told[name] for name in names if name in led.told}
        return [name for name in names if name not in led.told] + sorted(wait_for - set(names))
    except Exception:
        return None


class _Watch:
    """Document observer feeding the ledgers. Never raises."""

    quietWhileRestoring = True  # (core patch 88: FreeCAD does not even call it for each value read from a file)

    def __init__(self):
        self.set_now = set()  # (design, object, property) FreeCAD said it is about to change (TOLD)

    TOLD = ("Shape",) + SOLVED

    def slotChangedObject(self, obj, prop):
        try:
            if doc_epoch.reading(obj):
                return
            doc = obj.Document
            sets = True
            if prop in self.TOLD:
                key = (doc.Name, obj.Name, prop)
                sets = key in self.set_now  # (else FreeCAD only marked it: it keeps no value of it for the Undo)
                self.set_now.discard(key)
            if doc.Transacting:
                led = self._begins(doc)
                sketch = obj.Name if obj.isDerivedFrom("Sketcher::SketchObject") else None
                areas = prop == AREA_NOTE or prop in RESULTS or prop == _takes_areas_with(obj)
                led.put_back(obj.Name, prop not in NOT_GEOMETRY, areas and _takes_areas_with(obj) is not None)
                if prop in SHAPES or only_values(obj):
                    led.shape_restored(obj.Name)
                    built_from.put_back(doc.Name, obj.Name)
                if sketch or prop not in SHAPES:
                    led.transacting_change(sketch)
                return
            if prop == "Shape" and not sets:
                return  # (FreeCAD marks the shape before it computes a new one: the same shape still)
            if prop in SHAPES:
                ledger(doc.Name).shape_changed(obj.Name, doc.HasPendingTransaction)
            if obj.TypeId == "App::Part" and (prop == "_GroupTouched" or prop not in NOT_GEOMETRY):
                ledger(doc.Name).component_change(obj.Name, prop == "_GroupTouched")
            if (doc.Name, obj.Name) in _quiet or doc.Name in _laid or derived(obj):
                return
            if doc.Name in _alone and not doc.HasPendingTransaction and prop in (AREA_NOTE, _takes_areas_with(obj)):
                return  # (worked out from the sketch, as its shape is: the note, and the numbers its areas have. An
                # Undo that gives the sketch other values has it computed again, and them with it, or puts back all:
                # they changed in one transaction)
            if prop not in NOT_GEOMETRY and doc.Name in _ledgers:
                ledger(doc.Name).told.pop(obj.Name, None)  # (it waits for a change of its own now)
            if sketch_tolerance.mending(obj):
                return  # (computed only to be exact again: the same sketch)
            if (doc.Name, obj.Name) in _late and not doc.HasPendingTransaction:
                ledger(doc.Name).late_change(obj.Name)
                return
            if prop in RESULTS and not obj.isValid() and obj.TypeId.startswith("PartDesign::"):
                return  # (a failed step adds nothing: timeline_ops.settle takes it away, now or a moment later)
            if _joint(obj):
                ledger(doc.Name).shape_changed(obj.Name, doc.HasPendingTransaction)  # (its values are its shape)
                return
            if doc.HasPendingTransaction:
                if prop in SOLVED and sets:
                    ledger(doc.Name).sketch_change(obj.Name, prop)
            elif prop not in NOT_GEOMETRY:
                solved = (obj.Name, prop) if prop in SOLVED and sets else None
                ledger(doc.Name).outside_change(obj.isDerivedFrom("Sketcher::SketchObject"), solved)
                if _DEBUG:
                    print("[Fission 180] undo ledger: outside change %s.%s" % (obj.Name, prop), flush=True)
        except Exception:
            pass

    def slotBeforeChangeObject(self, obj, prop):
        try:
            if doc_epoch.reading(obj):
                return
            doc = obj.Document
            if prop in self.TOLD:
                self.set_now.add((doc.Name, obj.Name, prop))
            if doc.Transacting:
                self._begins(doc).applying = True  # (before anything is marked as changed)
            if prop in built_from.AREAS and obj.TypeId.startswith("Sketcher::"):
                built_from.before_change(obj, prop)
            elif prop in built_from.TAKES:
                built_from.before_other_areas(obj, prop)
        except Exception:
            pass

    def slotBeforeRecomputeDocument(self, doc):
        try:
            let_eyes_rest(doc)
        except Exception:
            pass

    def slotRecomputedDocument(self, doc):
        try:
            parts = doc.findObjects("App::Part")
            waiting = {obj.Name for obj in parts if "Touched" in obj.State or "Invalid" in obj.State}
            if waiting or doc.Name in _ledgers:
                ledger(doc.Name).waiting = waiting
        except Exception:
            pass

    def slotRecomputedObject(self, obj):
        try:
            built_from.computed(obj.Document.Name, obj.Name)
            if obj.Document.Name in _ledgers:
                ledger(obj.Document.Name).told.pop(obj.Name, None)
            if obj.TypeId == "App::Part":
                ledger(obj.Document.Name).component_computed(obj.Name)
        except Exception:
            pass

    @staticmethod
    def _begins(doc):
        led = ledger(doc.Name)
        if not led.applying:
            led.begins(lambda name: _up_to_date(doc, name), _dirty(doc) or (), failed(doc))
        return led

    def slotCreatedObject(self, obj):
        try:
            doc = obj.Document
            if doc.HasPendingTransaction and not doc.Transacting and not doc.Restoring:
                ledger(doc.Name).created(obj.Name)
            elif doc.Transacting and not doc.Restoring:
                # An Undo / Redo brings back an object its transaction had taken out (the
                # Redo of a step's making, the Undo of its deletion): FreeCAD keeps the
                # object itself, so it comes back with the shape it had, though no Shape
                # change is signalled for it and it is marked touched. Without this every
                # Ctrl+Y of a new step built the step again (the book's 25 times knurl:
                # 40 s for each Redo; wave 7, modify-c).
                led = self._begins(doc)
                led.brought_back(obj.Name)
                led.shape_restored(obj.Name)
        except Exception:
            pass
        self._structure(obj)

    def slotDeletedObject(self, obj):
        try:
            if obj.Document.Transacting and not obj.Document.Restoring:
                self._begins(obj.Document).transacting_change()
        except Exception:
            pass
        self._structure(obj)

    def _structure(self, obj):
        try:
            doc = obj.Document
            if not doc.Restoring and not doc.Transacting and not doc.HasPendingTransaction:
                ledger(doc.Name).outside_change()
        except Exception:
            pass

    def slotOpenTransaction(self, doc, _name):
        try:
            dirty = _dirty(doc)
            if _DEBUG:
                print("[Fission 180] undo ledger: open %s not up to date: %s" % (_name, dirty), flush=True)
            if dirty is None:
                ledger(doc.Name).opened(False)
            else:
                ledger(doc.Name).opened(not dirty, dirty, failed(doc))
        except Exception:
            pass

    def slotCommitTransaction(self, doc):
        self.set_now.clear()
        try:
            dirty = _dirty(doc)
            if _DEBUG:
                print("[Fission 180] undo ledger: commit not up to date: %s" % dirty, flush=True)
            ledger(doc.Name).committed(dirty == [], doc.UndoCount, failed(doc), dirty or ())
        except Exception:
            pass
        _lying(doc)

    def slotAbortTransaction(self, doc):
        try:
            ledger(doc.Name).aborted(failed(doc))
            lie_on_support(doc)
        except Exception:
            pass

    def slotUndoDocument(self, doc):
        try:
            ledger(doc.Name).undone(doc.UndoCount, failed(doc))
            lie_on_support(doc)
            self._keep_rested(doc)
        except Exception:
            pass

    def slotRedoDocument(self, doc):
        try:
            ledger(doc.Name).redone(doc.UndoCount, failed(doc))
            lie_on_support(doc)
            self._keep_rested(doc)
        except Exception:
            pass

    def _keep_rested(self, doc):
        """The sketches FreeCAD only solved again are not out of date (see the module)."""
        for name in ledger(doc.Name).only_solved():
            obj = doc.getObject(name)
            if obj is not None and "Invalid" not in obj.State:
                obj.purgeTouched()
                if _DEBUG:
                    print("[Fission 180] undo ledger: %s was only solved again" % name, flush=True)

    def slotDeletedDocument(self, doc):
        try:
            _ledgers.pop(doc.Name, None)
            built_from.forget(doc.Name)
            _LAY.pop(doc.Name, None)
        except Exception:
            pass


def _lies(obj):
    """True for a sketch or plane that is where its face has it. (Placed there once more, FreeCAD
    also reads the steps' links to the sketch's areas again and can lose some: the step was
    computed again after each Redo, and all that is built on it.)"""
    try:
        import Part

        engine = Part.AttachEngine(_ENGINES[obj.AttacherEngine])
        engine.References, engine.Mode = obj.AttachmentSupport, obj.MapMode
        engine.Reverse, engine.Parameter = obj.MapReversed, obj.MapPathParameter
        engine.AttachmentOffset = obj.AttachmentOffset
        return engine.calculateAttachedPlacement(obj.Placement).isSame(obj.Placement, 1e-9)
    except Exception:
        return False  # (not known: placed by FreeCAD as ever)


_ENGINES = {"Engine 3D": "Attacher::AttachEngine3D", "Engine Plane": "Attacher::AttachEnginePlane",
            "Engine Line": "Attacher::AttachEngineLine", "Engine Point": "Attacher::AttachEnginePoint"}  # fmt: skip


def lie_on_support(doc):
    """After an Undo / Redo: every sketch and plane lies on the face it is on. FreeCAD places one when
    its face is put back, on the part as it is at that moment: before the part itself is put back, the
    face of that number can be another one, and the sketch stayed there, "up to date", on the far side
    of the box (found 2026-12-23). What is not computed or was touched stays touched."""
    from . import change_log

    # (only those FreeCAD can have placed since the last undo step was closed: all the sketches of
    # an assembly took 0.4 s at each undo, though one part had changed)
    names = change_log.since(doc, _LAY.get(doc.Name))
    for obj in doc.Objects if names is None else [doc.getObject(n) for n in names]:
        if not getattr(obj, "AttachmentSupport", None) or getattr(obj, "MapMode", "") == "Deactivated":
            continue
        state = obj.State
        if "Invalid" in state or _lies(obj):
            continue
        key = (doc.Name, obj.Name)
        _quiet.add(key)
        _laid.add(doc.Name)
        try:
            obj.positionBySupport()
        except Exception:
            pass  # (its face is gone: it stays where it was, and says so)
        finally:
            _quiet.discard(key)
            _laid.discard(doc.Name)
        if "Touched" not in state:
            obj.purgeTouched()
    _lying(doc)


_LAY = {}  # design -> change_log's number when all its sketches lay on their faces


def _lying(doc):
    try:
        from . import change_log

        _LAY[doc.Name] = change_log.mark(doc)
    except Exception:
        _LAY.clear()


def _opened(doc):
    # (it comes twice, and the helpers of a design are hidden again before the second time)
    old, new = _ledgers.get(doc.Name), Ledger()
    if old is not None and old.undo and (len(old.undo), len(old.redo)) == (doc.UndoCount, doc.RedoCount):
        return  # (a new design one comes back to from another one: no file was read, its steps can be undone. With an
        # empty ledger every Undo in it built the whole design, until it was closed)
    if old is not None:
        new.shown, new.valued = old.shown, old.valued
    _ledgers[doc.Name] = new


def _info(text):
    try:
        from . import _remember

        _remember("info", text)
        import os

        if os.environ.get("FISSION180_UNDO_DEBUG"):
            print("[Fission 180] %s" % text, flush=True)
    except Exception:
        pass


def install():
    """Watch every document (once). Never raises."""
    try:
        import FreeCAD as App

        if _observer["app"] is None:
            _observer["app"] = _Watch()
            App.addDocumentObserver(_observer["app"])
            if App.GuiUp:
                from . import doc_opened

                # a design opened or read again from its file (Revert) starts a fresh
                # ledger: FreeCAD's undo stack starts empty (a slotFinishRestoreDocument
                # here was never called: FreeCAD has no such Python slot)
                doc_opened.on_opened(_opened)
    except Exception as exc:
        _info("undo ledger: %s" % exc)  # no-tr


def _holds_shape(obj):
    properties = obj.PropertiesList
    return any(name in properties for name in SHAPES)


def touched(doc):
    """[(name, has a Shape (or holds only values), in error)] of the objects not up to date."""
    out = []
    for obj in doc.Objects:
        state = obj.State
        if "Touched" in state or "Invalid" in state or "Error" in state:
            out.append(
                (
                    obj.Name,
                    _holds_shape(obj) or only_values(obj),
                    "Invalid" in state or "Error" in state,
                )
            )
    return out


def _repeats_components(obj):
    """A step that repeats or mirrors components: all it works out are the places in its own properties. Computed
    after an Undo of a change in that component, it marked its copies, and the design was never up to date again."""
    return type(getattr(obj, "Proxy", None)).__name__ == "ComponentPatternFeature"


def _computes_outside_properties(obj):
    """True for an object without a Shape that computes something an Undo cannot put back
    (a drawing view's projected lines, an analysis), see NOTHING_COMPUTED."""
    if _holds_shape(obj) or obj.TypeId in NOTHING_COMPUTED or only_values(obj) or _repeats_components(obj):
        return False
    for ext in NOTHING_COMPUTED_EXTENSIONS:
        try:
            if obj.hasExtension(ext):
                return False
        except Exception:
            pass
    return True


def stale_dependents(doc, names):
    """The objects (in any open document) that depend on the objects `names` of `doc` and
    keep what they computed outside their properties: an Undo / Redo restored the shapes
    they were made from but not what they made from them (review finding F1, 2026-10-22: a
    drawing still showed the edited part after Ctrl+Z, and its dimensions the edited values)."""
    import FreeCAD as App

    from . import change_log

    wanted = {(doc.Name, name) for name in names}
    out = []
    if not wanted:
        return out
    for other in App.listDocuments().values():
        for obj in change_log.listed(
            other, "outside", lambda other=other: [o for o in other.Objects if _computes_outside_properties(o)]
        ):
            try:
                if any((dep.Document.Name, dep.Name) in wanted for dep in obj.OutListRecursive):
                    out.append(obj)
            except Exception:
                continue
    return out


def _with_what_is_on_them(doc, names):
    """The objects `names` of the design and everything of it built on them."""
    found = {}
    for obj in filter(None, map(doc.getObject, names)):
        for one in [obj] + list(obj.InListRecursive):
            if one.Document is doc or one.Document.Name == doc.Name:
                found[one.Name] = one
    return list(found.values())


def _made_from(sketch):
    """The names of `sketch` and of everything in its design that is built on it."""
    return {sketch.Name} | {one.Name for one in sketch.InListRecursive if one.Document.Name == sketch.Document.Name}


def _refresh(objs):
    """Recompute `objs` only (the shapes they depend on are up to date), document by
    document. Their own changes are not counted as outside changes: they feed no shape. One that fails
    says so in the timeline, as after any recompute (FreeCAD's own words stay out of the Report view)."""
    from . import timeline_ops

    by_doc = {}
    for obj in objs:
        by_doc.setdefault(obj.Document.Name, (obj.Document, []))[1].append(obj)
    for other, group in by_doc.values():
        keys = {(other.Name, obj.Name) for obj in group}
        _quiet.update(keys)
        try:
            for obj in group:
                obj.touch()
            with timeline_ops.quiet():
                other.recompute(group)
        finally:
            _quiet.difference_update(keys)


def _compute_again(doc, dependents, again, in_error):
    """`dependents` computed; the steps in error among and beside those out of date before (`again`) pass
    the shape before them on now rather than a moment later: it belongs to this, it is no new change
    (counted, the next Redo built the whole design again)."""
    from . import preview, timeline_ops

    keys = {(doc.Name, obj.Name) for obj in again} | {(doc.Name, name) for name in in_error}
    keys -= _quiet
    _quiet.update(keys)
    try:
        _refresh(dependents)
        for obj in again:  # (computing the parts in a component marks the component once more)
            if _only_touched(obj):
                obj.purgeTouched()
        if again and not preview.holding(doc):
            _quiet.update(keys)  # (_refresh ended it for those it computed)
            timeline_ops.settle(doc)
    finally:
        _quiet.difference_update(keys)


def _errors_right(doc, names, wanted):
    """After an Undo / Redo: each of the steps `names` in error, or not, as the design was then (`wanted`: the
    names of those that were), by computing it alone. Returns the names of those that came out as another
    shape or not as wanted: what is built on them is computed as well."""
    from . import failed_steps, timeline_ops

    out = set()
    objs = sorted(filter(None, map(doc.getObject, names)), key=lambda o: len(o.OutListRecursive))
    for obj in objs:
        key, before = (doc.Name, obj.Name), getattr(obj, "Shape", None)
        mine = key not in _quiet
        _quiet.add(key)
        try:
            with timeline_ops.quiet():
                obj.recompute()
            after = getattr(obj, "Shape", None)
            if obj.isValid() == (obj.Name in wanted) or not _same_shape(before, after):
                out.add(obj.Name)
            elif obj.isValid():
                obj.purgeTouched()
            elif obj.TypeId == "PartDesign::Body":
                timeline_ops.rest_empty_body(obj)
            else:
                failed_steps.tried(obj)
        finally:
            if mine:
                _quiet.discard(key)
    return out


def _sketches_first(doc, again, lost):
    """`again`: the names of what is out of date after an Undo / Redo; `lost`: of the sketches whose values it put
    back and whose shape it did not. The sketches are computed by themselves first, and what was built from areas
    that came out as they are now (built_from) stays as it is: the names of what is left to compute with all on it.

    A change in a sketch that stood between two others was never built, so no undo step holds its shape. Lines drawn
    beside the areas in use, Finish Sketch, and each Ctrl+Z built every step on the sketch again (2026-12-30). The
    hidden copy a sketch keeps of an edge of another component (components.is_reference) waits with it, and is
    computed before it."""
    from . import built_from, components, timeline_ops

    led = ledger(doc.Name)
    left, seen, counted = again | lost, set(), led.seq
    waiting = {obj.Name for obj in doc.Objects if "Touched" in obj.State}
    while True:
        todo = [one for one in map(doc.getObject, left - seen) if one is not None]
        todo = [one for one in todo if one.isDerivedFrom("Sketcher::SketchObject") or components.is_reference(one)]
        if not todo:
            break
        first = min(todo, key=lambda o: len(o.OutListRecursive))
        seen.add(first.Name)
        if any(one.Name in left for one in first.OutListRecursive):
            continue  # (what it is drawn on is built first)
        with sketch_alone(first), timeline_ops.quiet():
            first.recompute()
        if not first.isValid():
            continue
        # (a lost one is as it was when the shapes there are now were built, or they are in `again`)
        found, read = first.Name in lost - again, {}
        for step in _taken_from(first):
            if built_from.lost_its_area(step, first) or not (found or built_from.same(step, first, read)):
                left.add(step.Name)
        left.discard(first.Name)
        first.purgeTouched()
        for obj in first.InListRecursive:  # (told of the new shape, or of the number its area has now)
            if obj.Document is doc and obj.Name not in waiting and _only_touched(obj):
                obj.purgeTouched()
                led.told.pop(obj.Name, None)
    led.seq = counted  # (all of it follows from the sketches as the Undo / Redo left them)
    return left


def _taken_from(obj):
    """What is made directly from `obj`: not the body, components and groups that only hold it, nor what shows it."""
    from . import sketch_same_areas

    for user in obj.InList:
        if user.Document is not obj.Document or derived(user):
            continue
        props = user.PropertiesList
        links = [p for p in props if p != "Group" and "Link" in user.getTypeIdOfProperty(p)] if "Group" in props else ()
        if "Group" not in props or any(sketch_same_areas._uses(getattr(user, p), obj) for p in links):
            yield user


def _by_their_areas(doc, led, stale):
    """{step: its sketch}, by name: the steps out of date of which an Undo / Redo put back no shape, only what areas of
    the sketch they are made from, and nothing else they are made from. The shape such a step has was right until
    then, so it still is where it was built from the areas it takes now (_sketches_first compares them).

    Finish Sketch leaves a step alone whose areas stay, but for its note: no shape of it is in that undo step. An Undo
    of something before it had the step built, and the Redo then built the whole design (2026-12-30)."""
    found, only = {}, led.only_areas(stale)
    if not only:
        return found
    d = led.decision
    other_now = d["restored"] | (d["changed"] - d["noted"] - d["areas"])
    for name in only:
        step, takes = doc.getObject(name), None
        if step is not None:
            takes = _takes_areas_with(step)
        if takes is None:
            continue
        sketches = {obj.Name: obj for obj in step.OutList if obj.isDerivedFrom("Sketcher::SketchObject")}
        others = {obj.Name for obj in step.OutList} - set(sketches)
        if len(sketches) != 1 or others & other_now:
            continue
        ((of, sketch),) = sketches.items()
        if sketch.Document is doc and sketch.isValid():
            found[name] = of
    return found


def _same_shape(a, b):
    from . import timeline_ops

    if a is None or b is None or a.isNull() or b.isNull():
        return (a is None or a.isNull()) and (b is None or b.isNull())
    return timeline_ops._same_geometry(a, b)


@contextlib.contextmanager
def rebuilding(doc):
    """The block builds the design after an Undo / Redo that settle_without_rebuild did not vouch for."""
    led = _ledgers.get(doc.Name)
    was = (led.seq, len(led.undo), len(led.redo)) if led is not None else None
    yield
    try:
        if was and not doc.HasPendingTransaction and _ledgers.get(doc.Name) is led and _dirty(doc) == []:
            led.built_again(*was)
    except Exception as exc:
        _info("after Undo / Redo, %s built: %s" % (doc.Label, exc))  # no-tr


def after_cancel(doc):
    """A dialog was cancelled and is about to compute the design again: True when that is not needed,
    as after an Undo."""
    led = _ledgers.get(doc.Name)
    if led is None or not (led.decision or {}).get("cancel"):
        return False
    counted = dict(stats)
    done = settle_without_rebuild(doc)
    stats.update(counted)  # (they count Undo and Redo)
    return done


def wait_again(doc, red, waited):
    """An operation was taken back that began with steps that waited since a Stop, `waited`, and with `red` in error:
    these wait again. FreeCAD puts the shapes back and not who failed: a step that did in the operation, or works
    since, is computed by itself, but one that waits (that comes with the next recompute)."""
    from . import in_pieces

    in_pieces.stop(doc)
    for name in _errors_right(doc, (in_pieces.in_error(doc) ^ red) - waited, red):
        for user in doc.getObject(name).InList:
            user.touch()  # (it came out as another shape: what stands on it waits too)


def settle_without_rebuild(doc, sketch=None):
    """After an Undo / Redo: True (and the touched marks cleared) when every shape FreeCAD
    put back is already the right one, so no recompute is needed; False to recompute.
    `sketch`: the one open for editing. What is made from it waits until it closes, as after anything drawn in
    it: when nothing else is out of date it is False, and the sketch alone is to be computed."""
    if _observer["app"] is None:
        return False
    try:
        from . import failed_steps, instances, moved_parts, timeline_ops

        led = _ledgers.get(doc.Name)
        if moved_parts.settle_history(doc):  # (components were put back, nothing more)
            if led is not None:
                led.decision = None
            stats["skipped"] += 1
            return True
        stale, shown, still, holders = [], [], [], []
        for entry in touched(doc):
            # (a drawing's objects out of date are drawn again below, with what depends on
            # the shapes put back: they are no reason to rebuild the design)
            obj = doc.getObject(entry[0])
            if obj is not None and _only_shown(obj):
                continue
            if obj is not None and not entry[2] and obj.TypeId in JOINTS_KEPT_IN:
                holders.append(obj)  # (nothing to compute, nor anything built from them)
                continue
            if entry[2] and obj is not None and not derived(obj):
                still.append(entry[0])  # (in error before as well, or the ledger says no)
                continue
            (shown if obj is not None and derived(obj) and not entry[2] else stale).append(entry)
        # (the ledger agrees only when the steps in error are those that were in error then, `still`:
        # they are made from what they were made from then, and fail the same way)
        kinds = {name: doc.getObject(name) for name, _shape, _broken in stale}
        drawn = {name for name, obj in kinds.items() if obj.isDerivedFrom("Sketcher::SketchObject")}
        # (a body has the shape of its last step: lost, it is computed again after that)
        bodies = {name for name, obj in kinds.items() if obj.TypeId == "PartDesign::Body"}
        taken = _by_their_areas(doc, led, stale) if led is not None else {}
        why = "no ledger" if led is None else led.why_not(stale, drawn | bodies | set(taken))  # no-tr
        if not why and led.decision is None:
            let_eyes_rest(doc)
            return True  # (settled a moment ago)
        if why:
            if led is not None:
                led.decision = None
            stats["rebuilt"] += 1
            _info("after Undo / Redo, %s rebuilt: %s" % (doc.Label, why))  # no-tr
            return False
        restored = set(led.decision.get("restored") or ())
        again = set(led.decision.get("again") or ())
        errors, wanted = led.decision["errors"] - again, led.decision["failed"]
        stood = led.decision.get("stood") or {}
        lost = led.lost(stale) - set(taken)
        again |= set(taken.values())  # (that sketch by itself, and what is on it that is made from other areas now)
        for obj in map(doc.getObject, lost):  # (what is made from it and was computed since as well is built again)
            again |= (_made_from(obj) & led.decision["shaped"]) - restored - lost
        again, lost = again | (lost & bodies), lost - bodies
        for name, _has_shape, _broken in stale:
            restored.add(name)
            obj = doc.getObject(name)
            if obj is not None:
                obj.purgeTouched()
        for obj in holders:
            obj.purgeTouched()
        led.decision = None  # once
        try:
            tried = set()  # (computed just now, and in error or not as they were then)
            if errors:
                wrong = _errors_right(doc, errors, wanted)
                again, tried = again | wrong, errors - wrong
            if sketch is not None and (again or lost) and again | lost <= _made_from(sketch):
                # (computed here, each Ctrl+Z of a line with a constraint of its own built all that is made from the
                # sketch: every step in an open sketch but the first starts with the sketch out of date)
                for name in again | lost:
                    doc.getObject(name).touch()
                    led.told.pop(name, None)
                led.settled_at = led.seq
                return False
            again = _with_what_is_on_them(doc, _sketches_first(doc, again, lost))
            # what depends on the shapes put back but computed something from them that the
            # Undo / Redo could not put back (a drawing view): recomputed, nothing else
            # (a decal that lost its face was tried twice at Ctrl+Y, 2026-12-29)
            dependents = stale_dependents(doc, restored)
            dependents = [o for o in dependents if o.Document.Name != doc.Name or o.Name not in tried]
            dependents.extend(o for o in again if o not in dependents)
            known = tried | {o.Name for o in dependents}
            for name, _has_shape, _broken in shown:
                obj = doc.getObject(name)
                if obj is not None and obj.Name not in known:
                    dependents.append(obj)
            if dependents:
                _compute_again(doc, dependents, again, still)
                if _DEBUG:
                    _info("after Undo / Redo, recomputed %s" % ", ".join(o.Name for o in dependents))  # no-tr
        except Exception as exc:
            _info("after Undo / Redo, refreshing what depends on %s: %s" % (doc.Label, exc))  # no-tr
            for name, _has_shape, _broken in stale:
                obj = doc.getObject(name)
                if obj is not None:
                    obj.touch()  # (the caller's recompute rebuilds the design as before)
            stats["rebuilt"] += 1
            return False
        for name in set(still) & wanted & set(stood) - known:
            reason, passed = stood[name]
            failed_steps.stood(doc.getObject(name), reason)
            if passed:
                timeline_ops.passed_then(doc.getObject(name))
        put_back = [obj for obj in map(doc.getObject, restored) if obj is not None and obj.TypeId == "PartDesign::Body"]
        forget_whole_shapes(put_back)
        instances.note_put_back(doc, restored)
        let_eyes_rest(doc)  # (what the Undo hides or shows again marked the components around it: nothing is computed
        led.settled_at = led.seq  # now that would take the marks away. A linked copy stayed so, 2026-12-29)
        built_from.settled(doc.Name)
        stats["skipped"] += 1
        return True
    except Exception:
        stats["rebuilt"] += 1
        return False
