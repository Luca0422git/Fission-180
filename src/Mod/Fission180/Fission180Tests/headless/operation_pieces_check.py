# SPDX-License-Identifier: LGPL-2.1-or-later
"""Compute All, a parameter and what the timeline does (a move, Delete, Suppress, Unsuppress, the marker) with many
steps after it (in_pieces_ui.operate), real FreeCAD without a window: the steps are computed a few at a time, and the
design is the one FreeCAD's single recompute makes. Stop leaves the rest waiting, Cancel takes the operation back
without computing the design again. The window and the clicks: gui/scenarios/compute_all_pieces.py and
timeline_pieces.py. Prints "operation pieces BAD <what>" for every failed check."""

import contextlib

import FreeCAD as App

from fission180 import edit_rollback
from Fission180Tests.headless.finish_pieces_check import Seen, differ, state

DONE = [0]
MANY = 10**9


def check(name, ok, detail=""):
    DONE[0] += 1
    print("\noperation pieces %s %s%s" % ("OK" if ok else "BAD", name, "" if ok else ": %s" % (detail,)), flush=True)


def same(name, doc, wanted):
    now = state(doc)
    check(name, now == wanted, differ(wanted, now))


class Job:
    """In place of the window of an operation: what a point between two pieces sees, and its button pressed at one (the
    recompute, the point in it)."""

    made, runs, end_at, at, before_end = 0, 0, None, [], None
    asked_for, end_asked = 0, None  # by timeline_ops, for the steps after one that failed
    looks = 0  # by the work itself, while it does something else than to compute steps

    def __init__(self, _words, _button, _undo, _hold):
        Job.made += 1
        self.window, self.asked, self.ends = self, False, True

    def __enter__(self):
        return self

    def __exit__(self, *_error):
        pass

    def cancelled(self):
        Job.asked_for += 1
        if Job.asked_for == Job.end_asked:
            self._end()
        return self.asked

    def between(self):
        Job.looks += 1

    def _end(self):
        self.asked = True
        if Job.before_end is not None:
            Job.before_end()

    def ahead(self, doc, names, first=None):
        from fission180 import in_pieces, picks

        Job.runs, before = Job.runs + 1, len(Job.at)

        def safe(done, total):
            Job.at.append((done, total, in_pieces.going(), doc.Name in picks._ONE))
            if (Job.runs, len(Job.at) - before) == Job.end_at:
                self._end()
            return not (self.ends and self.asked)

        return in_pieces.ahead(doc, names, safe)


def undo_to(doc, names):
    """Ctrl+Z until these steps are left."""
    from fission180 import undo_fast

    while len(doc.UndoNames) > len(names):
        doc.undo()
        if not undo_fast.settle_without_rebuild(doc):
            doc.recompute()


class Trial:
    """One operation, done in one go, in pieces, and stopped or cancelled on the way."""

    def __init__(self, doc, seen):
        self.doc, self.seen = doc, seen

    def did(self, work, few, end_at=None, **how):
        """How it went: the design after it, what was computed, the points."""
        from fission180 import in_pieces, in_pieces_ui

        del self.seen.computed[:], self.seen.later[:], self.seen.bar[:], Job.at[:]
        in_pieces.FEWEST, Job.made, Job.runs, Job.asked_for = few, 0, 0, 0
        Job.end_at, Job.end_asked = (None, end_at[1]) if end_at and end_at[0] == "after it" else (end_at, None)
        self.back = in_pieces_ui.operate(self.doc, "Working", work, **how)
        return state(self.doc), list(self.seen.computed), list(Job.at)

    def as_in_one_go(self, name, work, few, fails=(), least=7, **how):
        """The operation in one go and in pieces. Returns the design it makes. `fails`: these are tried once more."""
        from fission180 import in_pieces

        doc = self.doc
        undo, start = list(doc.UndoNames), state(doc)
        whole, computed, points = self.did(work, MANY, **how)
        check("%s changes the design" % name, whole != start, "")
        check("... in one go: no window", not points and not Job.made, points)
        steps = list(doc.UndoNames)
        undo_to(doc, undo)
        same("... Undo: as before", doc, start)
        cut, again, points = self.did(work, few, **how)
        check("%s in pieces: the same design" % name, cut == whole, differ(whole, cut))
        check("... with a point between the steps", len(points) >= least and Job.made == 1, (len(points), Job.made))
        check("... each says that it goes on", all(at[2] and at[3] for at in points), points)
        more = [n for n in set(again) if again.count(n) > computed.count(n) + (n in fails)]
        check("... no step is computed more often", not more, (more, computed, again))
        check("... one undo step, as before", list(doc.UndoNames) == steps, (steps, list(doc.UndoNames)))
        check("... none is open, and it is over", not doc.HasPendingTransaction and not in_pieces.going(), "")
        undo_to(doc, undo)
        same("... Undo of it: as before", doc, start)
        return whole

    def cancelled(self, name, work, few, end_at=(1, 5), failed=()):
        """`failed`: these had failed when it was cancelled, and are computed for it."""
        from fission180 import analysis, in_pieces, picks, timeline_ops

        doc = self.doc
        undo, start, waited = list(doc.UndoNames), state(doc), in_pieces.waiting(doc)
        stopped = in_pieces.stopped(doc)
        shown = {o.Name for o in analysis.of_kind(doc, analysis.INTERFERENCE_KIND)}  # (it is read again)
        row = [(i.name, i.status, i.state) for i in timeline_ops.timeline(doc, deps=False).items]
        there = []
        Job.before_end = lambda: there.append(len(self.seen.computed))
        now, computed, points = self.did(work, few, end_at, button="Cancel", cancelled="cancelled")
        Job.before_end = None
        ended = self.back == "cancelled" and there and len(points) <= 5
        check("%s cancelled: it says so" % name, ended, (self.back, points))
        check("... the design is as before", now == start, differ(start, now))
        again = [(i.name, i.status, i.state) for i in timeline_ops.timeline(doc, deps=False).items]
        check("... the timeline too", again == row, [p for p in zip(row, again) if p[0] != p[1]][:3])
        after = [n for n in computed[there[0] :] if n not in shown and n not in failed]
        check("... nothing is computed for it", not after, after)
        check("... no undo step more", list(doc.UndoNames) == undo and not doc.HasPendingTransaction, doc.UndoNames)
        now = in_pieces.waiting(doc)
        # (a plane of an Origin that was only marked has nothing to put back)
        lost = [n for n in waited if n not in now and not doc.getObject(n).TypeId.startswith("App::")]
        check("... what waited waits, nothing else", bool(now) == bool(waited) and not lost, (lost, len(waited), now))
        check("... a Stop before it still holds", in_pieces.stopped(doc) == stopped, stopped)
        check("... it is over", not in_pieces.going() and doc.Name not in picks._ONE and not timeline_ops._JOINED, "")

    def stopped(self, name, work, few, whole):
        """What mends the design by the way (the linked copies of mesh bodies, circles that changed places) must not
        have it computed."""
        from fission180 import in_pieces, mesh_copies, sketch_rings

        doc, kept = self.doc, (mesh_copies.sync, sketch_rings.keep_order)
        mesh_copies.sync = sketch_rings.keep_order = lambda *_some: True
        try:
            self._stopped(name, work, few, whole)
        finally:
            mesh_copies.sync, sketch_rings.keep_order = kept
        doc.recompute()
        same("... the next recompute builds it", doc, whole)
        check("... and nothing waits", not in_pieces.stopped(doc), in_pieces.waiting(doc))

    def _stopped(self, name, work, few, whole):
        from fission180 import in_pieces

        doc = self.doc
        start = state(doc)
        now, computed, _points = self.did(work, few, (1, 5))
        late = [n for n in in_pieces.waiting(doc) if n not in computed]
        check("%s stopped: the rest waits" % name, len(late) > 6 and in_pieces.stopped(doc), late)
        check("... with the shapes it had", all(now[n] == start[n] for n in late), differ(start, now))


def _slot_after(doc, name):
    from fission180 import timeline_ops

    items = timeline_ops.timeline(doc, deps=False).items
    return next(i.index for i in items if i.name == name) + 1


class _Asks:
    """A step in whose computing the marker is asked for again, as Qt may do between two steps."""

    asks = None

    def __init__(self, obj):
        obj.Proxy = self

    def execute(self, obj):
        import Part

        base, own = obj.BaseFeature, Part.makeBox(10, 10, 10, App.Vector(12 * int(obj.Name[4:]), 0, 0))
        obj.Shape = Part.makeCompound([base.Shape, own]) if base is not None else own
        if _Asks.asks == obj.Name:
            edit_rollback._TIMERS[-1].timeout.emit()


def marker_after_an_edit():
    """The marker goes back after an edit (edit_rollback.back_later), and not in the middle of a recompute: the one it
    asks for is refused there."""
    from fission180 import in_pieces

    doc = App.newDocument("MarkerAfterAnEdit")
    try:
        body = doc.addObject("PartDesign::Body", "Body")
        for number in range(4):
            step = body.newObject("PartDesign::FeaturePython", "Step%d" % number)
            _Asks(step)
            body.Tip = step
        doc.recompute()
        timers = len(edit_rollback._TIMERS)
        edit_rollback.back_later(doc.Name, *edit_rollback.roll_to(doc.Step1))
        doc.Step0.touch()
        _Asks.asks = "Step1"
        doc.recompute()
        _Asks.asks = None
        there = body.Tip.Name, len(edit_rollback._TIMERS) - timers
        check("the marker stays in the middle of a recompute", there == ("Step1", 1), there)
        in_pieces._now[doc.Name] = True
        edit_rollback._TIMERS[-1].timeout.emit()
        in_pieces._now.pop(doc.Name)
        check("... and between two pieces of one", body.Tip.Name == "Step1", body.Tip.Name)
        edit_rollback._TIMERS[-1].timeout.emit()
        there = body.Tip.Name, len(edit_rollback._TIMERS) - timers, len(body.Shape.Solids)
        check("... and is back after it", there == ("Step3", 0, 4), there)
    finally:
        _Asks.asks = None
        App.closeDocument(doc.Name)


def main():
    from fission180 import in_pieces, in_pieces_ui, parameters, picks, shell_rescue
    from fission180 import timeline_core, timeline_ops, undo_fast
    from Fission180Tests.headless.look_cost_check import _stacked

    undo_fast.install()
    shell_rescue.install()  # (as with the window)
    picks.install()
    timeline_ops.install_guard()
    kept = in_pieces_ui._can, in_pieces_ui._window, in_pieces.PIECE_S, in_pieces.FEWEST
    doc, first, joint = _stacked(16)
    seen = Seen()
    App.addDocumentObserver(seen)
    in_pieces_ui._can = lambda _doc: not in_pieces.going()  # (as with a window)
    in_pieces_ui._window, in_pieces.PIECE_S = Job, 0.0  # (each step a piece, however quick the machine is)
    trial, few = Trial(doc, seen), kept[3]
    timeline_ops.remember_references(doc)
    try:

        def touch_all():
            for obj in doc.Objects:
                obj.touch()
            timeline_ops.recompute(doc)

        said = []

        def typed(height):
            """In a dialog, which has an undo step open."""

            def change():
                first.Length = height

            doc.openTransaction("Change Parameters")
            try:
                said.append(parameters.change_checked(doc, first, "Length", change, "height = %g mm" % height))
            finally:
                doc.commitTransaction()

        def thinner():
            typed(8.0)

        # Compute All, and Stop in it
        start, _all, _points = trial.did(touch_all, MANY)
        cut, _all, points = trial.did(touch_all, few)
        check("Compute All in pieces: the same design", cut == start, differ(start, cut))
        check("... with a point between the steps", len(points) > 20, len(points))
        trial.stopped("Compute All", touch_all, few, start)

        # a parameter, and Stop in it
        thin, undo = trial.as_in_one_go("A parameter", thinner, few), list(doc.UndoNames)
        trial.stopped("A parameter", thinner, few, thin)
        check("... it stands", said == [""] * 3 and first.Length.Value == 8.0, (said, first.Length))
        undo_to(doc, undo)
        same("... Undo of it: as before", doc, start)

        Job.looks = 0
        trial.did(thinner, few)
        check("... looked at while the later steps are measured", Job.looks > 12, Job.looks)
        undo_to(doc, undo)

        # a value that is refused (the chamfer does not fit) and put back, and Stop while that is computed
        for end_at in (None, (2, 5)):
            del said[:]
            trial.did(lambda: typed(2.0), few, end_at)
            check("A refused parameter: it says why", "Foot" in said[0] or "Chamfer" in said[0], said)
            check("... with one window for both recomputes", (Job.made, Job.runs) == (1, 2), (Job.made, Job.runs))
            check("... the value is the old one", first.Length.Value == 10.0, first.Length)
            check("... Stop leaves the rest waiting", in_pieces.stopped(doc) == (end_at is not None), end_at)
            doc.recompute()
            same("... the design as before", doc, start)
            undo_to(doc, undo)

        # a step that fails: what does not stand on it is computed in pieces all the same, and the design is that of
        # one go
        def foot_too_big():
            doc.openTransaction("Too big")
            first.Length = 2.0
            timeline_ops.recompute(doc)
            doc.commitTransaction()

        trial.as_in_one_go("A step that fails", foot_too_big, few, fails=("Foot",))

        # what the timeline does, and Cancel in it
        after, order = _slot_after(doc, "Stud3"), [i.name for i in timeline_ops.timeline(doc, deps=False).items]

        def deleted_together():
            with timeline_ops.joined(doc, "Delete two"):
                timeline_ops.delete(doc, ["Stud1"])
                timeline_ops.delete(doc, ["Stud2"])

        operations = [
            ("A move", lambda: timeline_ops.move(doc, "Stud0", after)),
            ("Delete", lambda: timeline_ops.delete(doc, ["Stud0"])),
            ("Delete of several", deleted_together),
            ("Suppress", lambda: timeline_ops.toggle_suppress(doc, "Stud0")),
        ]
        for name, work in operations:
            trial.as_in_one_go(name, work, few, button="Cancel")
            trial.cancelled(name, work, few)

        # the extrude fails without its sketch, and what comes after it is computed one by one on what was before it
        def delete_its_sketch():
            timeline_ops.delete(doc, ["Stud0Sketch"])

        trial.as_in_one_go("Delete of a sketch", delete_its_sketch, few, fails=("Stud0",), least=1, button="Cancel")
        trial.cancelled("Delete of a sketch", delete_its_sketch, few, ("after it", 5), failed=("Stud0",))
        check("the order is the first one again", [i.name for i in timeline_ops.timeline(doc).items] == order, "")
        timeline_ops.toggle_suppress(doc, "Stud0")
        trial.as_in_one_go("Unsuppress", operations[-1][1], few, button="Cancel")
        trial.cancelled("Unsuppress", operations[-1][1], few)

        # once all is computed, each later step is asked whether it still has the edges and faces it picked
        undo, looked, put_back = list(doc.UndoNames), [], picks.put_back

        def counted(design):
            before = Job.looks
            try:
                return put_back(design)
            finally:
                looked.append(Job.looks - before)

        picks.put_back = counted
        try:
            trial.did(operations[-1][1], few, button="Cancel")
        finally:
            picks.put_back = put_back
        check("... looked at while the picks are compared", looked and min(looked) > 12, looked)
        undo_to(doc, undo)
        timeline_ops.toggle_suppress(doc, "Stud0")
        same("... all there again", doc, start)

        # the marker moved on, over steps that wait since a Stop
        tl = timeline_ops.timeline(doc)
        tips, before = timeline_core.marker_for_slot(tl, _slot_after(doc, "Stud0"))
        timeline_ops.roll(doc, tips, "Back", before)

        def higher():
            doc.openTransaction("Higher")
            first.Length = 9.0
            timeline_ops.recompute(doc)
            doc.commitTransaction()

        trial.did(higher, few, (1, 1))
        check("Stop at once: all waits", in_pieces.stopped(doc) and "Base" in in_pieces.waiting(doc), "")
        trial.cancelled("The marker", lambda: timeline_ops.roll_to_end(doc), few)
        now, _computed, points = trial.did(lambda: timeline_ops.roll_to_end(doc), few, button="Cancel")
        check("The marker moved on: all is built", now["Base"] != start["Base"] and len(points) > 8, len(points))
        for obj in doc.Objects:
            obj.touch()
        doc.recompute()
        check("... as FreeCAD builds it in one go", now == state(doc), differ(now, state(doc)))
        check("... the joint holds", joint.isValid(), joint.State)

        # after a Stop that left only later steps: the one that failed in what is cancelled is right again
        def higher_still():
            doc.openTransaction("Higher still")
            first.Length = 11.0
            timeline_ops.recompute(doc)
            doc.commitTransaction()

        trial.did(higher_still, few, (1, 12))
        waits = in_pieces.waiting(doc)
        check("Stop later: some wait", in_pieces.stopped(doc) and "Stud0" not in waits and len(waits) > 6, waits)
        trial.cancelled("Delete of a sketch then", delete_its_sketch, few, ("after it", 5), failed=("Stud0",))
        doc.recompute()

        # inside another's undo step it cannot be cancelled: what is open is not its own
        doc.openTransaction("Somebody's")
        _now, _computed, points = trial.did(touch_all, few, (1, 5), button="Cancel")
        check("in another's undo step: to the end", trial.back is None and len(points) > 20, len(points))
        check("... which stays open", doc.HasPendingTransaction and doc.UndoNames[0] == "Somebody's", doc.UndoNames)
        doc.commitTransaction()

        # what goes wrong in the work is the caller's, and nothing stays standing
        def fails():
            touch_all()
            raise ValueError("in the work")

        with contextlib.suppress(ValueError):
            trial.did(fails, few)
            check("an error in the work comes through", False, "")
        check("... and nothing goes on", not in_pieces.going() and not in_pieces_ui._OPERATION, in_pieces_ui._OPERATION)
        marker_after_an_edit()
    except Exception as exc:
        import traceback

        traceback.print_exc()
        check("to the end", False, repr(exc))
    finally:
        in_pieces_ui._can, in_pieces_ui._window, in_pieces.PIECE_S, in_pieces.FEWEST = kept
        App.removeDocumentObserver(seen)
    print("\noperation pieces done %d" % DONE[0], flush=True)


if __name__ == "__main__":
    main()
