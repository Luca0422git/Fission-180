# SPDX-License-Identifier: LGPL-2.1-or-later
"""A toolpath generated again is the one that is simulated, however soon after the last one:
real FreeCAD, no window; run by Fission180Tests/unit/test_manufacture_moves_freecad.py. Prints
"moves check BAD <what>" for every failed check and "moves check done <n>" at the end.

An operation's moves were remembered by when its toolpath was generated (to the second) and by
how long its text is. The Face of a plate cut 1 mm deep and generated again in the same second
2 mm deep has a text of the same length: the simulation, the time and the stock left for the next
setup were the old toolpath's (headless cam_setup on CI, now and then: 104 x 64 x 11 mm of
stock for 10, 2026-12-21).
"""

import FreeCAD as App

_count = [0]


def _print(ok, what, detail=""):
    _count[0] += 1
    print(
        "\nmoves check %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail), flush=True
    )


class _Op:
    """An operation with a toolpath, as manufacture.segments reads it."""

    Document = type("Doc", (), {"Name": "Moves"})
    Name = "Face1"


def main():
    from fission180 import manufacture

    text = {"now": ""}
    kept = manufacture.toolpath, manufacture.result
    manufacture.toolpath = lambda _op: text["now"]
    manufacture.result = lambda _op: {"generated": 1797882631}
    try:
        lowest = []
        for depth in (1, 2):
            text["now"] = "G0 X0 Y0 Z5\nG1 X0 Y0 Z-%d F100\nG1 X50 Y0 Z-%d\n" % (depth, depth)
            moves = manufacture.segments(_Op)
            lowest.append(min(_z(m) for m in moves))
        _print(lowest == [-1.0, -2.0], "the moves are the new toolpath's", lowest)
        again = manufacture.segments(_Op)
        _print(again is moves, "the same toolpath is read once")
    finally:
        manufacture.toolpath, manufacture.result = kept
    print("\nmoves check done %d" % _count[0], flush=True)


def _z(move):
    return min(p[2] for p in move["points"])
