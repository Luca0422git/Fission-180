# SPDX-License-Identifier: LGPL-2.1-or-later
"""A stranger draws one sketch and extrudes three things from it, quickly and carelessly
(stranger_input). Report: hunt-reports/sketch-workflows.md.

A  A base of 80 x 50, a boss circle of 30 in it, a hole of 10 in that.
B  E three times on the same sketch: base and all 5, the ring 15, the hole through as a cut.
C  The boss' size changed in the sketch after the three steps: all three follow.
"""

import math

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import stranger_input as p

b.beginner()
s = b.s


def a_sketch():
    b.start("stranger-shared")
    b.new_design()
    p.begin("One profile, three extrudes")
    p.plane("XY")
    p.frame(-50, -35, 50, 35)
    p.menu("CREATE", "Center Rectangle")
    p.at(0, 0)
    p.typed("80\t50\n")
    p.key("c")
    p.at(0, 0)
    p.typed("30\n")
    p.at(0, 0)
    p.typed("10\n")
    p.key("escape")
    p.state("A")
    p.finish()


def b_first():
    p.key("e")
    for spot in ((30, 0), (10, 0)):
        p.on_part(*spot, 0)
    p.note("B areas %d" % len(b.panel().profiles))
    b.finish_with("5")
    want = 5 * (4000 - math.pi * 25)
    h.check("B the base", b.near(b.volume(), want, 1e-2), (b.volume(), want))
    p.note("sketch shown after: %s" % [o.Label for o in _sketches() if o.ViewObject.Visibility])


def _sketches():
    import FreeCAD as App

    return [o for o in App.ActiveDocument.Objects if o.isDerivedFrom("Sketcher::SketchObject")]


def b_second():
    """The sketch is hidden by the first Extrude (Fusion hides it too): its eye in the browser."""
    from Fission180Tests.gui import timeline_input as ti

    p.count["clicks"] += 1
    ti.click_eye("Sketch 1")
    h.settle()
    p.note("shown now: %s" % [o.Label for o in _sketches() if o.ViewObject.Visibility])
    p.key("e")
    p.note("E again, areas %d, said %s" % (len(b.panel().profiles), b.said()))
    h.shot("second")


h.run("stranger_shared", [a_sketch, b_first, b_second], paced_by="state")
