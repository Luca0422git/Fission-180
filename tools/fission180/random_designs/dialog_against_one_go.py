# SPDX-License-Identifier: LGPL-2.1-or-later
"""A dialog with several values and OK (at times one with Cancel first) against the same change in one go; then one more
change, Undo and Redo in both designs. MARKER=1: with the marker behind the step meanwhile."""

import os

import block_designs as designs

MARKER = bool(os.environ.get("MARKER"))
rnd = designs.rnd


def case(number):
    kinds = designs.some(designs.KINDS, 0.6)
    start = designs.value()
    values = [start]
    for _ in range(rnd.choice([1, 1, 2, 3])):
        values.append(designs.near(values[-1]))
    step = designs.a_step(kinds)
    cancel = designs.near(start) if rnd.random() < 0.3 else None
    last = designs.near(values[-1])
    end, info = values[-1], (number, kinds, step, values, "cancelled first: %s" % cancel)
    a = designs.made(kinds, start, "A%d" % number)
    if a is None:
        return
    b = designs.build(kinds, start, "B%d" % number)
    first = designs.state(a)
    if cancel:
        designs.dialog(a, step, [cancel], ok=False)
        designs.unchanged("cancel", a, first, info)
    if MARKER:
        for doc in (a, b):
            designs.marker_at(doc, step)
        designs.compare("marker behind the step", a, b, info)
    designs.dialog(a, step, values[1:])
    designs.go(b, end)
    designs.compare("ok", a, b, info, *(() if MARKER else (end, kinds)))
    if MARKER:
        for doc in (a, b):
            designs.marker_at(doc, None)
        designs.compare("marker at the end", a, b, info, end, kinds)
    if designs.state(a) != designs.state(b) or last == end:
        return
    steps = a.UndoCount, b.UndoCount
    for doc in (a, b):
        designs.go(doc, last)
    designs.compare("next change", a, b, info + (last,), last, kinds)
    if (a.UndoCount, b.UndoCount) == (steps[0] + 1, steps[1] + 1):
        for how, now in (("undo", end), ("redo", last)):
            for doc in (a, b):
                designs.undo(doc, how)
            designs.compare(how, a, b, info + (last,), now, kinds)


if __name__ == "__main__":
    designs.leave(lambda: designs.each_case(case))
