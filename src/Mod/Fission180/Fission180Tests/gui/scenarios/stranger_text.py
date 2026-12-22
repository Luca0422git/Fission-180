# SPDX-License-Identifier: LGPL-2.1-or-later
"""A stranger writes along an arc and embosses it, quickly and carelessly (stranger_input).
Report: hunt-reports/sketch-workflows.md.

A  A disc of 80 and an arc in it.
B  Text On Path: the arc clicked, the words typed: they stand along the arc.
C  The disc extruded 3, then the words 5: the letters stand up from the disc.
"""

import math

from PySide import QtCore
from PySide6 import QtTest

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import stranger_input as p
from Fission180Tests.gui import text_input as ti

b.beginner()
s = b.s


def a_disc():
    b.start("stranger-text")
    b.new_design()
    p.begin("Text along an arc")
    p.plane("XY")
    p.frame(-45, -45, 45, 45)
    p.key("c")
    p.at(0, 0)
    p.typed("80\n")
    p.key("escape")
    p.menu("CREATE", "3-Point Arc")
    p.at(-28, 5)
    p.at(28, 5)
    p.at(0, 28)
    p.key("escape")
    p.state("A")
    p.listed("A")


def b_text():
    arc = [g for g in h.in_sketch().Geometry if g.TypeId == "Part::GeomArcOfCircle"][0]
    p.count["clicks"] += 4
    ti.open_text_tool()
    h.settle()
    d = ti.dialog()
    d.type_box.setFocus()
    QtTest.QTest.keyClick(d.type_box, QtCore.Qt.Key_Down)
    h.settle()
    p.note("B hint: " + d.hint.text())
    top = arc.Center.y + arc.Radius
    p.at(arc.Center.x, top)
    p.note("B path box: %s" % d.path_button.text())
    ti.type_text("FISSION 180")
    ti.type_field(d.height, "6")
    ti.press_button(d.h_buttons["center"])
    h.settle()
    h.shot("text")
    ti.ok()
    h.settle()
    found = ti.texts(h.in_sketch())
    h.check("B the text is there", len(found) == 1, found)
    p.state("B")


def letter():
    """A spot in the ink of the first letter."""
    import FreeCAD as App

    from fission180 import text

    sk = [o for o in App.ActiveDocument.Objects if o.isDerivedFrom("Sketcher::SketchObject")][0]
    from fission180 import sketch_regions

    face = max(text.texts_of(sk)[0].Shape.Faces, key=lambda f: f.Area)
    return sketch_regions.inner_point(face)


def c_part():
    p.finish()
    p.key("e")
    p.note("C " + b.said())
    if not b.panel().profiles:
        p.on_part(0, -20, 0)
    p.note("C areas %d" % len(b.panel().profiles))
    b.finish_with("3")
    disc = b.volume()
    h.check("C the disc", b.near(disc, 3 * math.pi * 1600, 1e-1), disc)
    from Fission180Tests.gui import timeline_input as tl

    p.count["clicks"] += 1
    tl.click_eye("Sketch 1")
    h.settle()
    p.key("e")
    spot = letter()
    p.on_part(spot.x, spot.y, 0)
    p.note("C text: %d picked, %s" % (len(b.panel().profiles), b.said()))
    h.shot("picked")
    p.operation("Join")
    b.finish_with("5")
    p.note("C volume %.2f, bodies %d" % (b.volume(), len(b.solids())))
    p.end()
    h.check("C the letters stand 2 above the disc", b.volume() > disc + 50, b.volume())
    h.shot("part")
    b.say_nothing_wrong("C")


h.run("stranger_text", [a_disc, b_text, c_part], paced_by="state")
