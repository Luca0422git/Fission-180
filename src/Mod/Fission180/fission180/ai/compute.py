# SPDX-License-Identifier: LGPL-2.1-or-later
"""A change of an early step in an AI call: the steps after it are computed a few at a time (in_pieces.py).

recompute(doc) stands where a tool computes the design. With many steps to compute there is a safe point between the
pieces (progress.step): the window lives, the line says how far it is, and Stop takes back the whole call. Without an
AI call it is what in_pieces_ui.operate() makes of it for a person's operation; else, without the window, and with few
steps to compute, it is doc.recompute().

What a step's picks learn from the steps computed before it holds over all pieces (picks.one_recompute), and what looks
at the whole design after a recompute waits for the last one (in_pieces.unfinished)."""

from .. import in_pieces, in_pieces_ui
from . import progress

WHAT = "computing the steps after the change"


def recompute(doc):
    """doc.recompute(), with safe points in a long AI call (the module's docstring). Raises progress.Stopped when a stop
    was asked for: the caller's undo step is taken back then, as when a step fails."""
    names = in_pieces.many(doc) if progress.can_pump() else ()
    if not names:
        in_pieces_ui.compute(doc)
        return
    from .. import picks

    with picks.one_recompute(doc):
        in_pieces.ahead(doc, names, lambda done, total: progress.step(WHAT, done, total))
        doc.recompute()
