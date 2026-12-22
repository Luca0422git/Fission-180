# SPDX-License-Identifier: LGPL-2.1-or-later
"""A stranger draws a slot plate in inches, quickly and carelessly (stranger_input).
Report: hunt-reports/sketch-workflows.md.

A  Units switched to inches in the browser. A plate of 4 x 2 in, sizes typed as plain numbers.
B  A slot 2 in long and 1/2 in wide, both typed ("2", "1/2").
C  A size typed with its own unit ("10 mm") in an inch design.
D  Extrude 1/8: the volume worked out by hand in inches.
"""

import math

from PySide import QtWidgets

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import dialog_input as di
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import stranger_input as p
from Fission180Tests.gui import timeline_input as ti

b.beginner()
s = b.s
IN = 25.4


def a_units():
    from fission180 import browser_ui

    b.start("stranger-inches")
    b.new_design()
    p.begin("Slot plate in inches")
    p.count["clicks"] += 4
    ti.click_row("Units: mm")
    h.settle()
    panel = browser_ui.UnitsPanel.last
    di.choose(panel.form.findChild(QtWidgets.QComboBox, "Fission180UnitType"), "Inch")
    h.task_button("OK")
    h.settle()


def a_plate():
    p.plane("XY")
    p.frame(-20, -20, 130, 70)
    p.key("r")
    p.at(0, 0)
    p.typed("4\t2\n")
    p.key("escape")
    p.state("A")
    p.listed("A")
    xs = [q.x for g in h.in_sketch().Geometry for q in (g.StartPoint, g.EndPoint)]
    ys = [q.y for g in h.in_sketch().Geometry for q in (g.StartPoint, g.EndPoint)]
    size = (max(xs) - min(xs), max(ys) - min(ys))
    h.check("A 4 x 2 in", b.near(size[0], 4 * IN) and b.near(size[1], 2 * IN), size)


def b_slot():
    p.menu("CREATE", "Center to Center Slot")
    p.at(1 * IN, 1 * IN)
    p.typed("2")
    p.at(3 * IN, 1 * IN)
    p.typed("1/2\n")
    p.key("escape")
    p.state("B")
    p.listed("B")
    arcs = [g for g in h.in_sketch().Geometry if g.TypeId == "Part::GeomArcOfCircle"]
    h.check(
        "B the slot is half an inch wide",
        [round(g.Radius, 6) for g in arcs] == [6.35, 6.35],
        arcs,
    )
    if len(arcs) == 2:
        apart = (arcs[0].Center - arcs[1].Center).Length
        h.check("B and two inches between its centres", b.near(apart, 2 * IN), apart)
    h.shot("slot")


def c_mixed():
    p.key("c")
    p.at(0.5 * IN, 1.5 * IN)
    p.typed("10 mm\n")
    p.key("escape")
    r = [g.Radius for g in h.in_sketch().Geometry if g.TypeId == "Part::GeomCircle"]
    h.check("C 10 mm is 10 mm in an inch design", len(r) == 1 and b.near(r[0], 5), r)


def d_part():
    p.finish()
    p.key("e")
    if not b.panel().profiles:
        p.on_part(3.8 * IN, 0.2 * IN, 0)
    b.finish_with("1/8")
    p.end()
    want = 0.125 * (8 - (2 * 0.5 + math.pi / 16)) * IN**3 - 0.125 * IN * math.pi * 25
    h.check("D the plate", b.near(b.volume(), want, 1e-2), (b.volume(), want))
    b.say_nothing_wrong("D")
    h.shot("part")


h.run("stranger_inches", [a_units, a_plate, b_slot, c_mixed, d_part], paced_by="state")
