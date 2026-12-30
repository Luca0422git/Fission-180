# SPDX-License-Identifier: LGPL-2.1-or-later
"""A change of an early step in an AI call: the steps after it are computed a few at a time.

FreeCAD computes all that waits in one call. It looks at the window between the steps, but only each time another
hundredth of the whole design is through, and nothing in that call can end it: after a change of the first step of a
big design the window stood still for seconds at a time, and Stop did nothing until the last step was built
(2026-12-30).

recompute(doc) stands where a tool computes the design. With many steps to compute it has FreeCAD compute them in the
same order, a few in each call (about PIECE_S long), and between two of these is a safe point (progress.step): the
window lives, the line says how far it is, and Stop takes back the whole call. Then FreeCAD's usual recompute of the
design computes what is left, and decides as always:

  * the joints are left to it: each stands on two components, and would be placed once for each of them;
  * a step that fails ends the pieces, and what stands on a red step is not begun: how FreeCAD goes on from there, and
    what Fission 180 mends (timeline_ops.settle), is the same with and without them.

What a step's picks learn from the steps computed before it holds over all pieces (picks.one_recompute), and what looks
at the whole design after a recompute waits for the last one (in_pieces.unfinished).
Without an AI call, without the window, and with few steps to compute, it is doc.recompute().
"""

import time

from .. import in_pieces
from . import progress

FEWEST = 12  # fewer steps than this are computed in one call
FIRST = 4  # steps in the first piece; how many the next one has follows from the time the last one took
PIECE_S = 0.35  # seconds a piece should take
WHAT = "computing the steps after the change"


def waiting(doc):
    """The names of what FreeCAD's next recompute will compute, in its order; without the joints, what stands on
    them, and what stands on a step in error."""
    import FreeCAD as App

    from .. import joints

    found, names, left = [], set(), set()
    for obj in App.getDependentObjects(doc.Objects, 1):
        if obj.Document != doc:
            continue
        uses = [used.Name for used in obj.OutList if used.Document == doc]
        if not obj.isValid() or joints.is_joint(obj) or not left.isdisjoint(uses):
            left.add(obj.Name)
        elif "Touched" in obj.State or obj.MustExecute or not names.isdisjoint(uses):
            names.add(obj.Name)
            found.append(obj.Name)
    return found


def recompute(doc):
    """doc.recompute(), with safe points in a long AI call (the module's docstring). Raises progress.Stopped when a stop
    was asked for: the caller's undo step is taken back then, as when a step fails."""
    names = _many(doc) if progress.can_pump() else ()
    if not names:
        doc.recompute()
        return
    from .. import picks

    with picks.one_recompute(doc):
        _ahead(doc, names)
        doc.recompute()


def _many(doc):
    """What there is to compute, when that is much."""
    try:
        names = waiting(doc)
    except Exception as exc:
        from .. import warn

        warn("AI: all steps are computed in one go: %s" % exc)
        return ()
    return names if len(names) >= FEWEST else ()


def _ahead(doc, names):
    at, size = 0, FIRST
    while at < len(names):
        progress.step(WHAT, at, len(names))
        steps = [obj for obj in map(doc.getObject, names[at : at + size]) if obj is not None]
        at += size
        if not steps:
            continue  # (without a list FreeCAD computes the whole design)
        began = time.monotonic()
        with in_pieces.piece(doc):
            doc.recompute(steps)
        if not all(step.isValid() for step in steps):
            return
        took = max(time.monotonic() - began, 0.001)
        size = max(1, min(4 * size, int(size * PIECE_S / took)))
