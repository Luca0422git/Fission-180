# SPDX-License-Identifier: LGPL-2.1-or-later
"""Long work in pieces, with the window alive between them.

A function that computes for half a minute is written as a generator: it says `yield` between two calls of
OpenCASCADE, and `yield from other.pieces(...)` where it uses another one of its kind. With `in_pieces` above it, it is
called as before and runs through at once (a step of the timeline, a script, OK); a dialog takes f.pieces(...) and
does a little in each turn of the event loop (value_limits.Background). Same calls, same order, same result; no
second thread and no loop inside a loop: between two pieces the program is simply idle.

Not in a program beside this one (tries_outside): a solid that comes back from there has lost the names by which later
steps hold on to its faces, and the Quest has no such program.

Pure Python: Fission180Tests/unit/test_piecewise.py."""

import functools
import time

TURN_S = 0.03  # work in one turn; one call of OpenCASCADE may take longer than that
BETWEEN = []  # the last of these functions is called at every stop of work that runs through at once: the window of a
# long job that such work is part of (in_pieces_ui.py) is drawn then. It must not raise, nor touch the design.


def in_pieces(function):
    """`function`, a generator function, called as if it were none; its .pieces is the generator function."""

    @functools.wraps(function)
    def at_once(*args, **kwargs):
        return finish(function(*args, **kwargs))

    at_once.pieces = function
    return at_once


def finish(pieces):
    """What the generator `pieces` returns, all that is left of it done now."""
    while True:
        try:
            next(pieces)
        except StopIteration as end:
            return end.value
        if BETWEEN:
            BETWEEN[-1]()


def in_turns(pieces, turn=TURN_S, clock=time.perf_counter, first=None):
    """`pieces` with a stop only after `turn` seconds: for whoever does one step in each turn of the event loop.
    `first`: the first turn may take this long, so that short work is not cut up (the window is drawn again after
    every turn, which costs about as much as a turn does)."""
    began = clock()
    if first is not None:
        began += first - turn
    while True:
        try:
            next(pieces)
        except StopIteration as end:
            return end.value
        if clock() - began >= turn:
            yield
            began = clock()
