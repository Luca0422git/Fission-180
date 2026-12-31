# SPDX-License-Identifier: LGPL-2.1-or-later
"""The next change after an Undo, after a cancelled dialog and after a Redo, against the same change in a design that
never had one: nothing of what was taken back may be left in the picks."""

import block_designs as designs


def case(number):
    kinds = designs.some(designs.KINDS, 0.6)
    start = designs.value()
    first, second = designs.near(start), designs.near(start)
    third = designs.near(first)
    step = designs.a_step(kinds)
    info = number, kinds, step, start, first, second, third
    for label, end in (("undo", second), ("cancel", second), ("redo", third)):
        designs.close_all()
        a = designs.made(kinds, start, "A%d" % number)
        if a is None:
            return
        never = designs.build(kinds, start, "B%d" % number)
        if label == "cancel":
            designs.dialog(a, step, [first], ok=False)
        else:
            designs.go(a, first)
            designs.undo(a)
        if label == "redo":
            designs.undo(a, "redo")
            designs.go(never, first)
        designs.go(a, end)
        designs.go(never, end)
        designs.compare("after " + label, a, never, info, end, kinds)


if __name__ == "__main__":
    designs.leave(lambda: designs.each_case(case))
