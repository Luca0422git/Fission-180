# SPDX-License-Identifier: LGPL-2.1-or-later
"""A design that is computed a few steps at a time.

FreeCAD computes all that waits in one call. It looks at the window between the steps, but only each time another
hundredth of the whole design is through, and nothing in that call can end it well: after a change of the first step of
a big design the window stood still for seconds at a time (2026-12-30). steps() has it compute the same steps in the
same order, a few in each call (about PIECE_S of work), with a safe point between. FreeCAD's usual recompute of the
design comes after it, computes what is left and decides as always:

  * the joints are left to it: each stands on two components, and would be placed once for each of them. So are the
    analyses (interference, center of mass): a joint moves what they look at, and each would be worked out twice;
  * so is what stands on a step that fails: FreeCAD does not begin it, and what Fission 180 mends then
    (timeline_ops.settle) is the same with and without the pieces. A red step is begun when something it is made from
    waits, or it changed itself: a value that broke it was put back, and all behind it is to be computed again.

Who has it run says what a safe point is: an AI's call (ai/compute.py) or the window of a person (in_pieces_ui.py).

FreeCAD tells the end of every piece as the end of a recompute, but only after the last one is the design as it will
be. What mends or judges the whole design asks unfinished(doc) first, and does its work then."""

import contextlib
import itertools
import time

FEWEST = 12  # fewer steps than this are computed in one call
FIRST = 4  # steps in the first piece; how many the next one has follows from the time the last one took
PIECE_S = 0.7  # seconds of work a piece should take (each costs some hundredths by itself, whatever is in it)
CLOCK_S = 1.5  # ... or so many on the clock, where the computer is busy with other things

_now = {}  # designs with a piece being computed that is not the last: True when one came before it
_run = []  # one entry while a person's design is computed so, from before the first piece to after the last
_stopped = {}  # designs a person stopped computing -> which Stop it was
_stops = itertools.count(1)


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
    """True in every piece but the first: what is done once for all the steps that wait, before them, is done."""
    return _now.get(doc.Name, False)


def stop(doc):
    """The person stopped it: the steps that were not computed wait for the next recompute they start."""
    _stopped[doc.Name] = next(_stops)


def forget_stop(doc):
    """An Undo or a Redo brought the design as it was, or it is closed."""
    _stopped.pop(doc.Name, None)


class Watch:
    """Document observer, there from the first Stop on (in_pieces_ui)."""

    slotUndoDocument = slotRedoDocument = slotDeletedDocument = staticmethod(forget_stop)


def asked_to_stop(doc):
    """The person stopped a recompute of it, whether or not something waits still: the number of the last Stop, or 0."""
    return _stopped.get(doc.Name, 0)


def stopped(doc):
    """True from a Stop until nothing waits any more: what mends the design by itself lets it be until then."""
    if doc.Name not in _stopped:
        return False
    if doc.Recomputing or waiting(doc):
        return True
    _stopped.pop(doc.Name, None)
    return False


def in_error(doc):
    """The names of what failed when it was computed last."""
    return {obj.Name for obj in doc.Objects if not obj.isValid()}


def left(doc):
    """What an operation finds that begins after a Stop, for when it is taken back (undo_fast.wait_again): (what is in
    error, what waits). None: nothing waits since a Stop."""
    return (in_error(doc), set(waiting(doc))) if stopped(doc) else None


def waiting(doc):
    """The names of what FreeCAD's next recompute will compute, in its order; without the joints and the analyses, the
    steps in error that would fail as they did, and what stands on all these."""
    import FreeCAD as App

    from . import analysis, failed_steps, joints

    found, names = [], set()
    left = {o.Name for kind in (analysis.INTERFERENCE_KIND, analysis.COM_KIND) for o in analysis.of_kind(doc, kind)}
    for obj in App.getDependentObjects(doc.Objects, 1):
        if obj.Document != doc:
            continue
        uses = [used.Name for used in obj.OutList if used.Document == doc]
        new = not names.isdisjoint(uses)  # (made from something that waits)
        fails = not new and not obj.isValid() and failed_steps.was_tried(obj)
        if obj.Name in left or fails or joints.is_joint(obj) or not left.isdisjoint(uses):
            left.add(obj.Name)
        elif new or "Touched" in obj.State or obj.MustExecute:
            names.add(obj.Name)
            found.append(obj.Name)
    return found


def many(doc, fewest=None):
    """waiting(doc) when that is much (`fewest` steps or more, else FEWEST), else ()."""
    try:
        names = waiting(doc)
    except Exception as exc:
        from . import warn

        warn("all steps are computed in one go: %s" % exc)
        return ()
    return names if len(names) >= (fewest or FEWEST) and names else ()


def ahead(doc, names, safe):
    """steps() with safe(done, total) before each piece: False from it ends them, and is what comes back then."""
    return all(safe(done, total) is not False for done, total in steps(doc, names))


def steps(doc, names, first=None, piece_s=None):
    """A generator that computes the steps `names` a few at a time; it yields (done, total) before each piece. The
    caller has picks.one_recompute(doc) round it and the usual recompute after it. `first` steps in the first piece
    (else FIRST), and about `piece_s` seconds in each (else PIECE_S).

    For the preview of a dialog too, which takes one piece in each turn of Qt's own loop. Between two of them nothing
    here says that the design is half built (unfinished() holds in a piece, going() for in_pieces_ui): it has to."""
    at, size, begun = 0, first or FIRST, False
    while at < len(names):
        yield at, len(names)
        those = [obj for obj in map(doc.getObject, names[at : at + size]) if obj is not None]
        at += size
        if not those:
            continue  # (without a list FreeCAD computes the whole design)
        work, clock = time.thread_time(), time.monotonic()
        with piece(doc, begun):
            doc.recompute(those)
        begun = True
        failed = [step for step in those if not step.isValid()]
        if failed:
            on_them = {other.Name for step in failed for other in step.InListRecursive}
            names = names[:at] + [name for name in names[at:] if name not in on_them]
        size = next_size(size, time.thread_time() - work, time.monotonic() - clock, piece_s)


def next_size(size, work, clock, piece_s=None):
    """How many steps the next piece has, after one of `size` steps that took `work` seconds of this thread's time and
    `clock` seconds in all: at most twice as many."""
    return max(1, min(2 * size, int(size / share(work, clock, piece_s))))


def share(work, clock, piece_s=None):
    """How much of what a piece should take that is: 1.0 a whole one."""
    most = CLOCK_S if piece_s is None else 2 * piece_s
    return max((work + 1e-6) / max(PIECE_S if piece_s is None else piece_s, 1e-9), clock / max(most, 1e-9))
