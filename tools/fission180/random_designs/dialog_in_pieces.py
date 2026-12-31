# SPDX-License-Identifier: LGPL-2.1-or-later
"""A dialog whose steps are computed in pieces: typed and OK at once, Stop, then OK, another value, Cancel or Undo, and
a preview in turns that is given up for the next value; always against the same change in one go.

WAYS="stop_ok stop_cancel": only these. PIECE=1 or 2: how many steps a piece has (computing_in_pieces.py)."""

import os

import block_designs as designs
import computing_in_pieces as pieces

from fission180 import in_pieces, preview, transactions

# What each way does, and which value it ends with (0: the one from the start). "put 2": the second value is typed;
# "stop 1", "turns 1": a Stop, or a preview given up, after the first of the two numbers of pieces drawn for the case;
# "close": the undo step is closed with the design stopped; "held": the design is held at the step, as FreeCAD's own
# dialogs have it
WAYS = {
    "at_once": ("put 1, compute, ok", 1),
    "stop_ok": ("put 1, stop 1, compute, ok", 1),
    "stop_twice": ("put 1, stop 1, stop 2, compute, ok", 1),
    "stop_new": ("put 1, stop 1, put 2, compute, ok", 2),
    "stop_cancel": ("put 1, stop 1, cancel", 0),
    "stop_ok_undo": ("put 1, stop 1, compute, ok, ctrl_z", 0),
    "stop_close_undo": ("put 1, stop 1, close, ctrl_z", 0),
    "stop_close_go": ("put 1, stop 1, close, go 2", 2),
    "given_up": ("put 1, turns 1, put 2, preview, ok", 2),
    "given_up_ok": ("put 1, turns 1, put 2, turns 2, put 3, compute, ok", 3),
    "given_up_cancel": ("put 1, turns 1, cancel", 0),
    "given_up_stop_cancel": ("put 1, turns 1, put 2, stop 2, cancel", 0),
    "held_turns": ("held, put 1, turns 1, put 2, turns 2, put 3, compute, ok", 3),
    "held_turns_cancel": ("held, put 1, turns 1, put 2, turns 2, cancel", 0),
    "stop_stop_undo": ("put 1, stop 1, close, open, put 2, stop 2, close, undo, settle", 1),
    "stop_stop_undo_redo": ("put 1, stop 1, close, open, put 2, stop 2, close, undo, redo, settle", 2),
    "given_up_stop_undo_redo": ("put 1, turns 1, put 2, stop 2, close, undo, redo, settle", 2),
    "ok_ok_undo": ("put 1, compute, ok, open, put 2, compute, ok, undo, settle", 1),
    "ok_ok_undo_redo": ("put 1, compute, ok, open, put 2, compute, ok, undo, settle, redo, settle", 2),
    "ok_undo_redo": ("put 1, compute, ok, undo, settle, redo, settle", 1),
}
CHOSEN = os.environ.get("WAYS", " ".join(WAYS)).split()
rnd = designs.rnd


def walk(doc, way, step, values, stops):
    does = [part.split() for part in WAYS[way][0].split(", ")]
    if does[0] == ["held"]:
        designs.dialog_open(doc, step)
        del does[0]
    else:
        preview.dialog_opened(doc)
        doc.openTransaction("Edit")
    for what, *which in does:
        which = int(which[0]) if which else None
        if what == "put":
            designs.put(doc, values[which])
        elif what == "go":
            designs.go(doc, values[which])
        elif what == "stop":
            pieces.compute(doc, stops[which - 1])
        elif what == "turns":
            pieces.turns(doc, stops[which - 1])
        elif what == "compute":
            pieces.compute(doc)
        elif what == "preview":
            preview.recompute(doc)
        elif what == "ok":
            designs.dialog_ok(doc)
        elif what == "cancel":
            pieces.cancel(doc)
        elif what == "close":
            transactions.close(doc)
        elif what == "open":
            if not in_pieces.stopped(doc):
                designs.settled(doc)
            doc.openTransaction("Two")
        elif what == "settle":
            designs.settled(doc)
        elif what == "ctrl_z":
            pieces.ctrl_z(doc)
        else:
            pieces.redone(doc, what)


def case(number):
    kinds = designs.some(designs.KINDS + ["far"], 0.65)
    start = designs.value()
    first = designs.near(start)
    values = [start, first, designs.near(first), designs.near(start)]
    stops = rnd.randint(1, 9), rnd.randint(1, 5)
    way = CHOSEN[number % len(CHOSEN)]
    step = designs.a_step(kinds)
    if "open" in WAYS[way][0] and values[1] == values[2]:
        designs.note("twice the same value")  # (FreeCAD keeps no second undo step then)
        return
    a = designs.made(kinds, start, "A%d" % number)
    if a is None:
        return
    b = designs.build(kinds, start, "B%d" % number)
    before, end = designs.state(a), values[WAYS[way][1]]
    info = number, way, kinds, step, values, stops
    walk(a, way, step, values, stops)
    if WAYS[way][1] == 0:
        designs.unchanged(way, a, before, info)
    else:
        designs.go(b, end)
        designs.compare(way, a, b, info, end, kinds)
    last = designs.near(end)
    for doc in (a, b):
        designs.go(doc, last)
    designs.compare(way + ", next change", a, b, info + (last,), last, kinds)


def main():
    designs.redrawn[0] = False
    designs.each_case(case)
    designs.say(pieces.made[0], "computations were in pieces")


if __name__ == "__main__":
    designs.leave(main)
