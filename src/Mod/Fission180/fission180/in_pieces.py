# SPDX-License-Identifier: LGPL-2.1-or-later
"""A design that is computed a few steps at a time.

FreeCAD computes all that waits in one call. It looks at the window between the steps, but only each time another
hundredth of the whole design is through, and nothing in that call can end it well: after a change of the first step of
a big design the window stood still for seconds at a time (2026-12-30). ahead() has it compute the same steps in the
same order, a few in each call (about PIECE_S long), with a safe point between. FreeCAD's usual recompute of the design
comes after it, computes what is left and decides as always:

  * the joints are left to it: each stands on two components, and would be placed once for each of them. So are the
    analyses (interference, center of mass): a joint moves what they look at, and each would be worked out twice;
  * a step that fails ends the pieces, and what stands on a red step is not begun: how FreeCAD goes on from there, and
    what Fission 180 mends (timeline_ops.settle), is the same with and without them.

Who has it run says what a safe point is: an AI's call (ai/compute.py) or the window of a person (in_pieces_ui.py).

FreeCAD tells the end of every piece as the end of a recompute, but only after the last one is the design as it will
be. What mends or judges the whole design asks unfinished(doc) first, and does its work then."""

import contextlib
import time

FEWEST = 12  # fewer steps than this are computed in one call
FIRST = 4  # steps in the first piece; how many the next one has follows from the time the last one took
PIECE_S = 0.7  # seconds a piece should take (each costs some hundredths by itself, whatever is in it)

_now = {}  # designs with a piece being computed that is not the last: True when one came before it
_run = []  # one entry while a person's design is computed so, from before the first piece to after the last
_stopped = set()  # designs a person stopped computing


@contextlib.contextmanager
def piece(doc, later=False):
    """`later`: another piece of the same steps came before it."""
    name = doc.Name
    _now[name] = later
    try:
        yield
    finally:
        _now.pop(name, None)


@contextlib.contextmanager
def run():
    _run.append(True)
    try:
        yield
    finally:
        _run.pop()


def going():
    """True during and between the pieces of a person's change: nothing else may work on a design now. (In an AI's call
    ai.progress.working() says so.)"""
    return bool(_run)


def unfinished(doc):
    """True in a recompute that is only a piece: another one of the whole design follows (or all is taken back)."""
    return doc.Name in _now


def later(doc):
    """True in every piece but the first: what is done for all the steps that wait, before they are computed, is done."""
    return _now.get(doc.Name, False)


def stop(doc):
    """The person stopped it: the steps that were not computed wait for the next recompute they start."""
    _stopped.add(doc.Name)


def forget_stop(doc):
    """An Undo or a Redo brought the design as it was, or it is closed."""
    _stopped.discard(doc.Name)


class Watch:
    """Document observer, there from the first Stop on (in_pieces_ui)."""

    slotUndoDocument = slotRedoDocument = slotDeletedDocument = staticmethod(forget_stop)


def stopped(doc):
    """True from a Stop until nothing waits any more: what mends the design by itself lets it be until then."""
    if doc.Name not in _stopped:
        return False
    if doc.Recomputing or waiting(doc):
        return True
    _stopped.discard(doc.Name)
    return False


def waiting(doc):
    """The names of what FreeCAD's next recompute will compute, in its order; without the joints and the analyses, what
    stands on them, and what stands on a step in error."""
    import FreeCAD as App

    from . import analysis, joints

    found, names = [], set()
    left = {o.Name for kind in (analysis.INTERFERENCE_KIND, analysis.COM_KIND) for o in analysis.of_kind(doc, kind)}
    for obj in App.getDependentObjects(doc.Objects, 1):
        if obj.Document != doc:
            continue
        uses = [used.Name for used in obj.OutList if used.Document == doc]
        if obj.Name in left or not obj.isValid() or joints.is_joint(obj) or not left.isdisjoint(uses):
            left.add(obj.Name)
        elif "Touched" in obj.State or obj.MustExecute or not names.isdisjoint(uses):
            names.add(obj.Name)
            found.append(obj.Name)
    return found


def many(doc):
    """waiting(doc) when that is much, else ()."""
    try:
        names = waiting(doc)
    except Exception as exc:
        from . import warn

        warn("all steps are computed in one go: %s" % exc)
        return ()
    return names if len(names) >= FEWEST else ()


def ahead(doc, names, safe):
    """Computes the steps `names` a few at a time; safe(done, total) before each piece: False from it ends them. The
    caller has picks.one_recompute(doc) round this and the usual recompute after it. False when `safe` ended them."""
    at, size, begun = 0, FIRST, False
    while at < len(names):
        if safe(at, len(names)) is False:
            return False
        steps = [obj for obj in map(doc.getObject, names[at : at + size]) if obj is not None]
        at += size
        if not steps:
            continue  # (without a list FreeCAD computes the whole design)
        began = time.monotonic()
        with piece(doc, begun):
            doc.recompute(steps)
        begun = True
        if not all(step.isValid() for step in steps):
            break
        took = max(time.monotonic() - began, 0.001)
        size = max(1, min(2 * size, int(size * PIECE_S / took)))
    return True
