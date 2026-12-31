# SPDX-License-Identifier: LGPL-2.1-or-later
"""Finish Sketch with many steps behind it (sketch_put_back.finish, in_pieces_ui.recompute), real FreeCAD without a
window: the steps are computed a few at a time, and the design is the one FreeCAD's single recompute makes. A Stop,
an Undo after it, and what goes wrong in the middle. The window, its Stop button and what it holds back:
gui/scenarios/sketch_finish_pieces.py. Prints "finish pieces BAD <what>" for every failed check."""

import contextlib

import FreeCAD as App

V = App.Vector
DONE = [0]


def check(name, ok, detail=""):
    DONE[0] += 1
    print("\nfinish pieces %s %s%s" % ("OK" if ok else "BAD", name, "" if ok else ": %s" % (detail,)), flush=True)


def state(doc):
    """Every step: its shape by numbers (volume, area, the mean of its corners), whether it is right, where it is."""
    out = {}
    for obj in doc.Objects:
        shape, facts = getattr(obj, "Shape", None), None
        if shape is not None and not shape.isNull() and shape.Vertexes and shape.Edges:
            at = [v.Point for v in shape.Vertexes]
            mean = tuple(round(sum(c) / len(at), 6) + 0.0 for c in zip(*at))
            facts = len(shape.Faces), len(shape.Edges), round(shape.Volume, 6), round(shape.Area, 6), mean
        out[obj.Name] = facts, obj.isValid(), str(getattr(obj, "Placement", ""))
    return out


def differ(a, b):
    return [(name, a.get(name), b.get(name)) for name in sorted(set(a) | set(b)) if a.get(name) != b.get(name)][:3]


def its_bar():
    """FreeCAD's own progress bar runs in a recompute: it throws away the keys it finds."""
    from fission180 import recompute_keys

    return App.ParamGet(recompute_keys.PARAMS).GetBool(recompute_keys.KEY, True)


class Seen:
    """What is computed, and for each: whether an earlier piece came before it (None: not in a piece)."""

    def __init__(self):
        self.computed, self.later, self.bar = [], [], []

    def slotRecomputedObject(self, obj):
        from fission180 import in_pieces

        self.computed.append(obj.Name)
        self.later.append(in_pieces.later(obj.Document) if in_pieces.unfinished(obj.Document) else None)
        self.bar.append(its_bar())


class Points:
    """In place of the window: what a safe point sees, and what happens at one of them."""

    def __init__(self, doc, seen):
        self.doc, self.seen, self.at, self.do = doc, seen, [], None

    def run(self, doc, names, _words, _undo, _first, _hold):
        from fission180 import in_pieces

        self.names = names
        return in_pieces.ahead(doc, names, self.safe)

    def safe(self, done, total):
        from fission180 import in_pieces, picks

        self.at.append((done, total, in_pieces.going(), doc_step(self.doc), self.doc.Name in picks._ONE))
        if self.do is not None and len(self.at) == 5:
            return self.do()
        return True


class Ticks:
    """In place of the clock: a second goes by each time it is looked at."""

    def __init__(self):
        self.now = 0.0

    def monotonic(self):
        self.now += 1.0
        return self.now


def one_length():
    """The pieces of a recompute take as long as they do together: is it one that Esc must be able to stop?"""
    from fission180 import in_pieces, recompute_keys

    class Design:
        Name = "Long"

    kept, recompute_keys.time, watch = recompute_keys.time, Ticks(), recompute_keys._Watch()
    try:
        for piece in range(4):
            watch.slotBeforeRecomputeDocument(Design)
            with in_pieces.piece(Design) if piece < 3 else contextlib.nullcontext():
                watch.slotRecomputedDocument(Design)
            check("the length of a recompute in pieces", recompute_keys.is_long(Design) is False, "")
        took = list(recompute_keys._took.get("Long", ()))
        check("... is that of all pieces", took == [4.0], took)
    finally:
        recompute_keys.time = kept
        watch.slotDeletedDocument(Design)


def doc_step(doc):
    return bool(doc.HasPendingTransaction)


def change(sketch, by):
    """The plate gets narrower: its right side goes in."""
    doc = sketch.Document
    doc.openTransaction("Move line")
    sketch.moveGeometry(1, 0, V(-by, 0, 0), True)
    doc.commitTransaction()


def undo_all(doc, names):
    while len(doc.UndoNames) > len(names):
        doc.undo()
    doc.recompute()


def main():
    from fission180 import edit_rollback, in_pieces, in_pieces_ui, picks, sketch_put_back, timeline_core, timeline_ops
    from Fission180Tests.headless.look_cost_check import _stacked

    doc, _first, joint = _stacked(16)
    sketch, seen = doc.getObject("BaseSketch"), Seen()
    App.addDocumentObserver(seen)
    points = Points(doc, seen)
    kept = in_pieces_ui._can, in_pieces_ui._with_window, in_pieces.PIECE_S, in_pieces.FEWEST
    in_pieces_ui._can = lambda _doc: not in_pieces.going()  # (as with a window)
    in_pieces_ui._with_window, in_pieces.PIECE_S = points.run, 0.0  # (each step a piece, however quick the machine is)

    def finish(few=kept[3]):
        del seen.computed[:], seen.later[:], seen.bar[:], points.at[:]
        in_pieces.FEWEST = few
        change(sketch, 3.0)
        whole = sketch_put_back.finish(sketch)
        with sketch_put_back.left_waiting(doc, stopped=not whole):
            doc.openTransaction(sketch_put_back.RECOMPUTE_STEP)
            doc.recompute()  # (FreeCAD's own, as the sketch closes)
            doc.commitTransaction()
        return whole

    one_length()
    try:
        undo, start = list(doc.UndoNames), state(doc)

        # in one go, and in pieces
        whole = finish(10**9), state(doc), sorted(seen.computed), list(doc.UndoNames), list(seen.computed)
        check("the plate is another one", differ(start, whole[1]) and whole[1]["Stud15"] != start["Stud15"], "")
        undo_all(doc, undo)
        check("Undo: the design as before", state(doc) == start, differ(state(doc), start))
        cut = finish(), state(doc), sorted(seen.computed), list(doc.UndoNames), list(seen.computed)
        check("in pieces: the same design", cut[1] == whole[1], differ(whole[1], cut[1]))
        check("... the joint holds", joint.isValid(), joint.State)
        again = [name for name in set(cut[2]) if cut[2].count(name) > whole[2].count(name)]
        check("... no step is computed more often", not again, (again, whole[4], cut[4]))
        check("... with a safe point between the steps", len(points.at) > 10, points.at)
        check("... each says that it goes on", all(at[2] for at in points.at), points.at)
        check("... in one open undo step", all(at[3] for at in points.at[1:]), points.at)
        check("... and what the picks learn lasts", all(at[4] for at in points.at), points.at)
        check("... as many undo steps", len(cut[3]) == len(whole[3]) and not doc.HasPendingTransaction, (whole[3], cut[3]))
        later = [at for at in seen.later if at is not None]
        check("... each piece but the first knows of the one before", later == sorted(later) and len(set(later)) == 2, later)
        bars = {bar for bar, at in zip(seen.bar, seen.later) if at is not None}
        check("... FreeCAD's own progress bar rests in them", bars == {False} and its_bar(), (bars, its_bar()))
        check("... and it is over", not in_pieces.going() and not in_pieces.stopped(doc), "")
        undo_all(doc, undo)
        check("Undo of it: the design as before", state(doc) == start, differ(state(doc), start))

        # few steps: FreeCAD's recompute alone
        check("a change of nothing goes through", sketch_put_back.finish(sketch), "")
        in_pieces.FEWEST = 10**9
        del points.at[:]
        check("few steps: no window", in_pieces_ui.recompute(doc, "x") and not points.at, points.at)

        # Stop
        points.do = lambda: False
        check("Stop: finish says so", finish() is False, "")
        late = [name for name in points.names if name not in seen.computed]
        waiting = in_pieces.waiting(doc)
        check("... what was not computed waits", len(late) > 8 and set(late) <= set(waiting), (late, waiting))
        check("... marked as changed", all("Touched" in doc.getObject(n).State for n in late[:1]), late[:1])
        check("... and has its old shape", all(state(doc)[n] == start[n] for n in late), "")
        check("... the design knows it", in_pieces.stopped(doc) and not in_pieces.going(), "")
        check("... no undo step is open", not doc.HasPendingTransaction and not doc.RecomputesFrozen, "")
        del seen.computed[:]
        timeline_ops.settle(doc)
        check("... what mends a design lets it be", not seen.computed and in_pieces.stopped(doc), seen.computed)
        timeline = timeline_ops.timeline(doc, deps=False)
        count = timeline_core.active_count(timeline)
        edit_rollback._marker_again(doc, timeline, (count - 3, timeline.before))
        now = timeline_core.active_count(timeline_ops.timeline(doc, deps=False))
        check("... the marker on its way back too", now == count - 3 and not seen.computed, (now, seen.computed))
        check("... it still waits", in_pieces.stopped(doc) and set(late) <= set(in_pieces.waiting(doc)), "")
        timeline_ops.roll_to_end(doc)
        check("... until the marker is moved by hand", state(doc) == whole[1], differ(whole[1], state(doc)))
        undo_all(doc, undo)
        check("... Undo of it: the design as before", state(doc) == start, differ(state(doc), start))

        # Stop, then the next change
        check("Stop again", finish() is False and in_pieces.stopped(doc), "")
        doc.recompute()
        check("the next recompute builds the rest", state(doc) == whole[1], differ(whole[1], state(doc)))
        check("... and nothing waits", not in_pieces.stopped(doc) and not in_pieces.waiting(doc), in_pieces.waiting(doc))
        undo_all(doc, undo)
        check("... Undo of it: the design as before", state(doc) == start, differ(state(doc), start))

        # Stop, then Undo at once
        in_pieces_ui._watch or in_pieces_ui._after_stop(doc, False)
        in_pieces.forget_stop(doc)
        check("Stop once more", finish() is False and in_pieces.stopped(doc), "")
        doc.undo()
        check("Undo after a Stop: it is forgotten", doc.Name not in in_pieces._stopped, "")
        undo_all(doc, undo)
        check("... the design as before", state(doc) == start, differ(state(doc), start))

        # what goes wrong in the middle leaves nothing behind (no recovery copy would be written ever after)
        def fails():
            raise RuntimeError("in the middle")

        points.do = fails
        check("an error in the middle: the sketch closes", finish() is True, "")
        check("... the design is computed all the same", state(doc) == whole[1], differ(whole[1], state(doc)))
        check("... and nothing goes on", not in_pieces.going() and not in_pieces.unfinished(doc), "")
        check("... no undo step is open", not doc.HasPendingTransaction, "")
        check("... no notes of the picks are left", doc.Name not in picks._ONE, picks._ONE)
        check("... and FreeCAD's own progress bar is as before", its_bar(), "")
        undo_all(doc, undo)

        other = App.newDocument("Beside")
        points.do = lambda: App.closeDocument(doc.Name)
        change(sketch, 3.0)
        name = doc.Name
        try:
            in_pieces_ui.recompute(doc, "x")
        except Exception:
            pass
        check("a design closed in the middle: nothing goes on", not in_pieces.going() and name not in in_pieces._now, "")
        check("... and nothing of it is kept", name not in in_pieces._stopped and name not in picks._ONE, "")
        App.closeDocument(other.Name)
    except Exception as exc:
        import traceback

        traceback.print_exc()
        check("to the end", False, repr(exc))
    finally:
        in_pieces_ui._can, in_pieces_ui._with_window, in_pieces.PIECE_S, in_pieces.FEWEST = kept
        App.removeDocumentObserver(seen)
    print("\nfinish pieces done %d" % DONE[0], flush=True)
