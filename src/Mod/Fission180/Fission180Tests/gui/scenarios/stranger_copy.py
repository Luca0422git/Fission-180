# SPDX-License-Identifier: LGPL-2.1-or-later
"""A stranger copies a sketch to another plane, quickly and carelessly (stranger_input).
Report: hunt-reports/sketch-workflows.md.

A  A dimensioned bracket outline on XY.
B  A box round all of it, Ctrl+C, Finish; a new sketch on YZ, Ctrl+V, Enter: the same curves
   with the same sizes, loose as a whole.
C  The copy extruded; a size changed in the first does not change it (a copy, not a link).
"""

import math

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import stranger_input as p

b.beginner()
s = b.s


def a_first():
    b.start("stranger-copy")
    b.new_design()
    p.begin("Sketch copied to another plane")
    p.plane("XY")
    p.frame(-10, -10, 70, 50)
    p.key("r")
    p.at(0, 0)
    p.typed("50\t30\n")
    p.key("c")
    p.at(20, 10)
    p.typed("12\n")
    p.key("escape")
    p.state("A")
    s["first"] = len(h.in_sketch().Geometry), len(b.sizes())


def b_copy():
    import FreeCADGui as Gui

    p.drag((-6, -6), (62, 42))
    picked = [n for x in Gui.Selection.getSelectionEx() for n in x.SubElementNames]
    p.note("B box picked %d" % len(picked))
    p.key("c", "ctrl")
    p.finish()
    p.plane("YZ")
    p.key("v", "ctrl")
    p.note("B " + b.said())
    p.key("enter")
    p.state("B")
    p.listed("B")
    found = len(h.in_sketch().Geometry), len(b.sizes())
    h.check("B the same curves and sizes", found == s["first"], (found, s["first"]))
    h.shot("pasted")
    p.finish()
    b.say_nothing_wrong("B")


def c_both():
    p.key("e")
    p.note("C " + b.said())
    if not b.panel().profiles:
        p.on_part(0, 40, 20)
    b.finish_with("5")
    area = 1500 - math.pi * 36
    h.check("C the copy", b.near(b.volume(), 5 * area, 1e-2), (b.volume(), 5 * area))
    p.end()
    b.step("Sketch 1", twice=True)
    h.settle()
    b.change_size(50, 70)
    b.finish()
    h.check(
        "C the first one's size is its own",
        b.near(b.volume(), 5 * area, 1e-2),
        b.volume(),
    )
    b.say_nothing_wrong("C")
    h.shot("part")


h.run("stranger_copy", [a_first, b_copy, c_both], paced_by="state")
