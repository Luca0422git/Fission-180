# SPDX-License-Identifier: LGPL-2.1-or-later
"""All that hangs on the step of an open dialog, computed a little at a time.

A value typed in Hole, Extrude, Revolve... is worked out in turns of the event loop: the step itself, then what is left
of each other body it cuts. The bodies, their copies in other components and the steps after them came behind that in
one recompute: on a big design the window stood still for half a second with every number typed (2026-12-30).

ahead() has FreeCAD compute the same steps in the same order, one or a few in each call, and stops between two calls.
FreeCAD's usual recompute of the design comes after it. That computes what is left (the joints, what stands on a step
in error) and decides as always; mostly nothing is.

Between two calls the person's next key comes in. A value typed then drops the rest: the next preview computes
everything that hangs on the step again. For the picks all calls of one preview are ONE recompute (Whole)."""

import time

from . import in_pieces, picks

PIECE_S = 0.08  # seconds a call should take; a single step may take longer
FEWEST = 6  # steps: with fewer to compute, and no other body to cut, all of it is done in one call
MOST = 4  # steps in one call: how long the next ones take is not known


class Whole:
    """The calls of one preview are the pieces of ONE recompute for what follows the picks (picks.one_recompute): a
    chamfer computed in a later call is told which edges were numbered anew in an earlier one."""

    def __init__(self):
        self._block = None

    def begin(self, doc):
        if self._block is None:
            block = picks.one_recompute(doc)
            block.__enter__()
            self._block = block

    def end(self):
        block, self._block = self._block, None
        if block is not None:
            block.__exit__(None, None, None)


def waiting(doc):
    """The names of the steps the next recompute of `doc` will compute, in its order, but for those that stand after the
    history marker while a step is edited (preview.hold), and for the joints."""
    from . import preview

    late = preview._waiting(doc) or ()
    return [name for name in _all(doc) if name not in late]


def _all(doc):
    ask = getattr(in_pieces, "waiting", None)
    if ask is None:
        from .ai import compute

        ask = compute.waiting
    return ask(doc)


def alone(doc, step):
    """`step` computed now, what it is made of first (an extrusion's profile), and nothing that hangs on it. False:
    something it is made of waits further back, or a step failed (the recompute of the design tells it all)."""
    made_of = [obj for obj in step.OutListRecursive if obj.Document == doc]
    names = {obj.Name for obj in made_of}
    if not _computed(doc, [name for name in waiting(doc) if name in names]):
        return False
    return not any("Touched" in obj.State for obj in made_of) and _computed(doc, [step.Name])


def ahead(doc):
    """What hangs on the steps computed last: a generator, a call of FreeCAD at each step of it. A step that fails ends
    it: the recompute after it goes on from there."""
    names, size = waiting(doc), 1
    while names:
        began = time.perf_counter()
        some, names = names[:size], names[size:]
        if not _computed(doc, some):
            return
        took = max(time.perf_counter() - began, 0.001)
        size = max(1, min(2 * size, MOST, int(size * PIECE_S / took)))
        yield


def _computed(doc, names):
    from . import preview

    steps = [step for step in map(doc.getObject, names) if step is not None]
    if steps:  # (without a list FreeCAD computes the whole design)
        with in_pieces.piece(doc), preview.quiet(), preview.keys_wait(doc):
            doc.recompute(steps)
    return all(step.isValid() for step in steps)
