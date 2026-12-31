# SPDX-License-Identifier: LGPL-2.1-or-later
"""What the program's window does around a computation in pieces (fission180/in_pieces.py), without a window: OK, Stop,
Cancel, a preview in turns that is given up, Undo and Redo. Every step is a piece of its own here, so that a Stop can
come after any of them. TELL=1 says how the design stands after each of these."""

import os

import block_designs as designs

from fission180 import in_pieces, in_pieces_ui, picks, preview, rest_in_turns, timeline_ops, undo_fast

settled = designs.settled
made = [0]  # so many computations were in pieces
_stop = [None]

in_pieces.FEWEST = in_pieces.FIRST = 1
in_pieces.PIECE_S = in_pieces.CLOCK_S = 1e-6
in_pieces_ui._can = lambda doc: not in_pieces.going()
if os.environ.get("PIECE"):  # PIECE=1: always one step, PIECE=2: one, two, four, eight
    _grows = os.environ["PIECE"] == "2"
    in_pieces.next_size = lambda size, *_a, **_k: min(8, 2 * size) if _grows else 1


def _window(doc, names, _words, _undo, _first, _hold):
    made[0] += 1
    return in_pieces.ahead(doc, names, lambda done, _total: _stop[0] is None or done < _stop[0])


in_pieces_ui._with_window = _window


def tell(what, doc):
    if not designs.TELL:
        return
    touched = [obj.Name + ("!" if "Invalid" in obj.State else "") for obj in doc.Objects if "Touched" in obj.State]
    words = "undo", doc.UndoNames, "redo", doc.RedoNames, "stopped", in_pieces.stopped(doc)
    designs.say("  ", what, doc.Name, *words, "waits", in_pieces.waiting(doc), "touched (! in error)", touched)


def compute(doc, stop=None):
    """The dialog's values are computed at its OK; with Stop after `stop` pieces."""
    _stop[0] = stop
    try:
        if preview._waiting(doc) or not in_pieces.many(doc):
            preview.recompute(doc)
        else:
            with preview.quiet():
                in_pieces_ui.recompute(doc, "x", None, lambda _undo: None)
    finally:
        _stop[0] = None
    tell("computed" if stop is None else "stopped after %d" % stop, doc)


class _Picture:
    """In place of the 3D view, which goes on showing the last whole preview."""

    def hold(self, *_a, **_k):
        pass

    release = hold


def turns(doc, stop):
    """A preview in turns; the next value comes after `stop` pieces and it is given up (rest_in_turns.Whole)."""
    whole = rest_in_turns.Whole()
    whole.picture = _Picture()
    names = rest_in_turns.waiting(doc)
    whole.begin(doc)
    pieces = rest_in_turns._pieces(doc, names)
    done = any(next(pieces, 1) == 1 for _ in range(stop))
    if done:
        whole.last()
        preview.recompute(doc)
    whole.end(shown=done)
    tell("a preview in turns, %s" % ("shown" if done else "given up"), doc)


def cancel(doc):
    designs.dialog_cancel(doc)
    settled(doc)
    tell("cancelled", doc)


def ctrl_z(doc):
    """Undo of a design that waits for nothing."""
    doc.undo()
    if not undo_fast.settle_without_rebuild(doc):
        doc.recompute()
    settled(doc)
    tell("undone", doc)


def redone(doc, how):
    """Undo or Redo ("undo", "redo") as the program does it, also of a design that was stopped."""
    if not in_pieces.stopped(doc):
        settled(doc)
    getattr(doc, how)()
    if undo_fast.touched(doc) and not undo_fast.settle_without_rebuild(doc) or picks.waiting(doc):
        timeline_ops.recompute_kept(doc)
    timeline_ops.remember_references(doc)
    tell(how, doc)
