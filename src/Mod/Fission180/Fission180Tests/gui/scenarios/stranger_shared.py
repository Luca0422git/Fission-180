# SPDX-License-Identifier: LGPL-2.1-or-later
"""A stranger draws one sketch and extrudes three things from it, quickly and carelessly
(stranger_input). Report: hunt-reports/sketch-workflows.md.

A  A base of 80 x 50, a boss circle of 30 in it, a hole of 10 in that.
B  E three times on the same sketch: the base 5, the ring 15 joined to it, the outside 4
   down as a second body.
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
    """The first Extrude hid the sketch (Fusion does): its eye in the browser, then E again."""
    from Fission180Tests.gui import timeline_input as ti

    p.count["clicks"] += 1
    ti.click_eye("Sketch 1")
    h.settle()
    h.check("B the eye shows the sketch again", _sketches()[0].ViewObject.Visibility)
    p.key("e")
    p.on_part(10, 0, 5)  # (the ring, seen through the plate's top)
    p.note(
        "B second: %d areas, proposed: %s"
        % (len(b.panel().profiles), b.panel().operation.currentText())
    )
    p.operation("Join")
    b.finish_with("15")
    p.note("B volume %.3f, bodies %d" % (b.volume(), len(b.solids())))
    want = 5 * (4000 - math.pi * 25) + 10 * math.pi * (225 - 25)
    h.check("B the boss stands on it", b.near(b.volume(), want, 1e-2), (b.volume(), want))
    h.shot("second")


def b_third():
    from Fission180Tests.gui import timeline_input as ti

    if not _sketches()[0].ViewObject.Visibility:
        p.count["clicks"] += 1
        ti.click_eye("Sketch 1")
        h.settle()
    p.key("e")
    p.on_part(34, 0, 5)
    p.note("B third: proposed %s" % b.panel().operation.currentText())
    p.operation("New Body")
    b.finish_with("-4")
    h.check("B a second body under it", len(b.solids()) == 2, b.solids())
    under = min(x[1] for x in b.solids())
    want = 4 * (4000 - math.pi * 225)
    h.check("B with a hole for the boss", b.near(under, want, 1e-2), (under, want))
    p.end()
    h.shot("third")


def c_edit():
    b.step("Sketch 1", twice=True)
    h.settle()
    b.change_size(30, 36)
    b.finish()
    want = 5 * (4000 - math.pi * 25) + 10 * math.pi * (324 - 25) + 4 * (4000 - math.pi * 324)
    h.check("C all three follow", b.near(b.volume(), want, 1e-2), (b.volume(), want))
    b.say_nothing_wrong("C")
    h.shot("edited")


h.run("stranger_shared", [a_sketch, b_first, b_second, b_third, c_edit], paced_by="state")
