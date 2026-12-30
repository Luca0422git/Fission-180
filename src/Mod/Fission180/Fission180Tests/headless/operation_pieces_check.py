# SPDX-License-Identifier: LGPL-2.1-or-later
"""Compute All and a parameter with many steps after it (in_pieces_ui.operate), real FreeCAD without a window: the steps
are computed a few at a time, and the design is the one FreeCAD's single recompute makes. Stop leaves the rest waiting.
The window and the clicks: gui/scenarios/compute_all_pieces.py. Prints "operation pieces BAD <what>" for every failed
check."""

import contextlib

import FreeCAD as App

from Fission180Tests.headless.finish_pieces_check import Seen, differ, state

DONE = [0]
MANY = 10**9


def check(name, ok, detail=""):
    DONE[0] += 1
    print("\noperation pieces %s %s%s" % ("OK" if ok else "BAD", name, "" if ok else ": %s" % (detail,)), flush=True)


class Job:
    """In place of the window of an operation: what a point between two pieces sees, and Stop at one (the recompute,
    the point in it)."""

    made, runs, end_at, at = 0, 0, None, []

    def __init__(self, _words, _undo, _hold):
        Job.made += 1

    def __enter__(self):
        return self

    def __exit__(self, *_error):
        pass

    def ahead(self, doc, names, first=None):
        from fission180 import in_pieces, picks

        Job.runs, before = Job.runs + 1, len(Job.at)

        def safe(done, total):
            Job.at.append((done, total, in_pieces.going(), doc.Name in picks._ONE))
            return (Job.runs, len(Job.at) - before) != Job.end_at

        return in_pieces.ahead(doc, names, safe)


def undo_to(doc, names):
    """Ctrl+Z until these steps are left."""
    from fission180 import undo_fast

    while len(doc.UndoNames) > len(names):
        doc.undo()
        if not undo_fast.settle_without_rebuild(doc):
            doc.recompute()


class Trial:
    """One operation, done in one go, in pieces, and stopped on the way."""

    def __init__(self, doc, seen):
        self.doc, self.seen = doc, seen

    def did(self, work, few, end_at=None):
        """How it went: the design after it, what was computed, the points."""
        from fission180 import in_pieces, in_pieces_ui

        del self.seen.computed[:], self.seen.later[:], self.seen.bar[:], Job.at[:]
        in_pieces.FEWEST, Job.made, Job.runs, Job.end_at = few, 0, 0, end_at
        in_pieces_ui.operate(self.doc, "Working", work)
        return state(self.doc), list(self.seen.computed), list(Job.at)

    def as_in_one_go(self, name, work, few):
        """The operation in one go and in pieces. Returns the design it makes."""
        from fission180 import in_pieces

        doc = self.doc
        undo, start = list(doc.UndoNames), state(doc)
        whole, computed, points = self.did(work, MANY)
        check("%s changes the design" % name, whole != start, "")
        check("... in one go: no window", not points and not Job.made, points)
        steps = list(doc.UndoNames)
        undo_to(doc, undo)
        check("... Undo: as before", state(doc) == start, differ(start, state(doc)))
        cut, again, points = self.did(work, few)
        check("%s in pieces: the same design" % name, cut == whole, differ(whole, cut))
        check("... with a point between the steps", len(points) > 8 and Job.made == 1, (len(points), Job.made))
        check("... each says that it goes on", all(at[2] and at[3] for at in points), points)
        more = [n for n in set(again) if again.count(n) > computed.count(n)]
        check("... no step is computed more often", not more, (more, computed, again))
        check("... one undo step, as before", list(doc.UndoNames) == steps, (steps, list(doc.UndoNames)))
        check("... none is open, and it is over", not doc.HasPendingTransaction and not in_pieces.going(), "")
        undo_to(doc, undo)
        check("... Undo of it: as before", state(doc) == start, differ(start, state(doc)))
        return whole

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
        check("... the next recompute builds it", state(doc) == whole, differ(whole, state(doc)))
        check("... and nothing waits", not in_pieces.stopped(doc), in_pieces.waiting(doc))

    def _stopped(self, name, work, few, whole):
        from fission180 import in_pieces

        doc = self.doc
        start = state(doc)
        now, computed, _points = self.did(work, few, (1, 5))
        late = [n for n in in_pieces.waiting(doc) if n not in computed]
        check("%s stopped: the rest waits" % name, len(late) > 6 and in_pieces.stopped(doc), late)
        check("... with the shapes it had", all(now[n] == start[n] for n in late), differ(start, now))


def main():
    from fission180 import in_pieces, in_pieces_ui, parameters, shell_rescue, timeline_ops, undo_fast
    from Fission180Tests.headless.look_cost_check import _stacked

    undo_fast.install()
    shell_rescue.install()  # (as with the window)
    kept = in_pieces_ui._can, in_pieces_ui._window, in_pieces.PIECE_S, in_pieces.FEWEST
    doc, first, _joint = _stacked(16)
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
        check("... Undo of it: as before", state(doc) == start, differ(start, state(doc)))

        # a value that is refused (the chamfer does not fit) and put back, and Stop while that is computed
        for end_at in (None, (2, 3)):
            del said[:]
            trial.did(lambda: typed(2.0), 4, end_at)  # (what stands on the step in error is not in the pieces)
            check("A refused parameter: it says why", "Foot" in said[0] or "Chamfer" in said[0], said)
            check("... with one window for both recomputes", (Job.made, Job.runs) == (1, 2), (Job.made, Job.runs))
            check("... the value is the old one", first.Length.Value == 10.0, first.Length)
            check("... Stop leaves the rest waiting", in_pieces.stopped(doc) == (end_at is not None), end_at)
            doc.recompute()
            check("... the design as before", state(doc) == start, differ(start, state(doc)))
            undo_to(doc, undo)

        # what goes wrong in the work is the caller's, and nothing stays standing
        def fails():
            touch_all()
            raise ValueError("in the work")

        with contextlib.suppress(ValueError):
            trial.did(fails, few)
            check("an error in the work comes through", False, "")
        check("... and nothing goes on", not in_pieces.going() and not in_pieces_ui._OPERATION, in_pieces_ui._OPERATION)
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
