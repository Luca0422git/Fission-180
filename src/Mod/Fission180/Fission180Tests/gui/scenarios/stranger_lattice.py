# SPDX-License-Identifier: LGPL-2.1-or-later
"""A stranger draws a lattice plate: one hole and one small square, both repeated with
patterns, quickly and carelessly (stranger_input). Report: hunt-reports/sketch-workflows.md.

A  A plate of 100 x 60 from the centre.
B  A hole of 8 near a corner, Rectangular Pattern 5 x 3, 20 apart: fifteen holes.
C  One of them dragged: the others go along, the plate stays.
D  Extrude 3; the hole's size changed later: all fifteen follow.
"""

import math

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import stranger_input as p

b.beginner()
s = b.s


def circles():
    return [g for g in h.in_sketch().Geometry if g.TypeId == "Part::GeomCircle"]


def a_plate():
    b.start("stranger-lattice")
    b.new_design()
    p.begin("Lattice plate")
    p.plane("XY")
    p.frame(-60, -40, 60, 40)
    p.menu("CREATE", "Center Rectangle")
    p.at(0, 0)
    p.typed("100\t60\n")
    p.key("escape")
    p.state("A")


def b_holes():
    from Fission180Tests.gui import pattern_panel_input as pp

    p.key("c")
    p.at(-40, -20)
    p.typed("8\n")
    p.key("escape")
    p.menu("CREATE", "Rectangular Pattern")
    p.at(-36, -20)
    pp.fill(p, across=(5, 20), up=(3, 20))
    p.state("B")
    h.check("B fifteen holes", len(circles()) == 15, len(circles()))
    h.shot("holes")


def c_drag():
    first = circles()[0].Center
    far = max(circles(), key=lambda g: g.Center.x + g.Center.y).Center
    p.drag((first.x, first.y), (first.x + 2, first.y + 2))
    p.state("C")
    moved = circles()[0].Center - first
    far_moved = max(circles(), key=lambda g: g.Center.x + g.Center.y).Center - far
    h.check("C the hole moved", moved.Length > 1, moved)
    h.check("C the last one with it", (moved - far_moved).Length < 1e-3, (moved, far_moved))
    p.key("z", "ctrl")


def want(d):
    return 3 * (6000 - 15 * math.pi * d * d / 4)


def d_part():
    p.finish()
    p.key("e")
    if not b.panel().profiles:
        p.on_part(-48, 0, 0)
    b.finish_with("3")
    p.end()
    h.check("D the plate", b.near(b.volume(), want(8), 1e-2), (b.volume(), want(8)))
    b.step("Sketch 1", twice=True)
    h.settle()
    b.change_size(8, 10)
    b.finish()
    h.check(
        "D all fifteen are 10",
        b.near(b.volume(), want(10), 1e-2),
        (b.volume(), want(10)),
    )
    b.say_nothing_wrong("D")
    h.shot("part")


h.run("stranger_lattice", [a_plate, b_holes, c_drag, d_part], paced_by="state")
