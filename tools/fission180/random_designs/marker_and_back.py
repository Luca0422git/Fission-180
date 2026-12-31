# SPDX-License-Identifier: LGPL-2.1-or-later
"""The marker behind an early step and to the end again, which has to change nothing; then the same with a change while
it is there, against that change with the marker at the end all the time."""

import block_designs as designs

rnd = designs.rnd


def case(number):
    kinds = designs.some(designs.KINDS, 0.7)
    start = designs.value()
    new = designs.near(start)
    step = rnd.choice(["Pocket", "Pad", "Block"])
    info = number, kinds, step, start, new
    a = designs.made(kinds, start, "A%d" % number)
    if a is None:
        return
    b = designs.build(kinds, start, "B%d" % number)
    before = designs.state(a)
    designs.marker_at(a, step)
    designs.marker_at(a, None)
    if not designs.unchanged("marker there and back", a, before, info):
        return
    designs.marker_at(a, step)
    designs.go(a, new)
    designs.marker_at(a, None)
    designs.go(b, new)
    designs.compare("changed at the marker", a, b, info, new, kinds)


if __name__ == "__main__":
    designs.leave(lambda: designs.each_case(case))
