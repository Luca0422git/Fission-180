# SPDX-License-Identifier: LGPL-2.1-or-later
"""A stranger writes along an arc and embosses it, quickly and carelessly (stranger_input).
Report: hunt-reports/sketch-workflows.md.
"""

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


def c_part():
    p.finish()
    p.key("e")
    p.note("C " + b.said())
    if not b.panel().profiles:
        p.on_part(0, -20, 0)
    p.note("C areas %d" % len(b.panel().profiles))
    b.finish_with("3")
    p.note("C volume %.2f" % b.volume())
    p.end()
    h.shot("part")
    b.say_nothing_wrong("C")


h.run("stranger_text", [a_disc, b_text, c_part], paced_by="state")
