# SPDX-License-Identifier: LGPL-2.1-or-later
"""A sketch selected in the browser before Loft or Emboss is its areas, as before Extrude (both
commands started with nothing picked). Real mouse and keyboard.

A  Two circles, on XY and 30 above it: both rows clicked (Ctrl), Loft: two profiles, OK.
B  A circle on the loft's top: its row clicked, Emboss: one profile; the top clicked, OK.
"""

import math

from PySide import QtCore

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import exercise_input as e
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import timeline_input as ti

b.beginner()
CONE = math.pi * 30 * (400 + 200 + 100) / 3


def a_sketches():
    b.start("whole")
    b.new_design()
    b.plane("XY")
    e.zoom_out((-25, -25), (25, 25))
    e.circle(0, 0, 40)
    b.finish()
    e.menu("CONSTRUCT", "Offset Plane")
    from Fission180Tests.gui import plane_input as pl

    pl.pick_in_browser("XY_Plane")
    h.settle()
    e.type_over("30\n")
    b.ribbon("Create Sketch")
    h.settle()
    ti.click_row("Plane 1")
    h.settle()
    h.view_still()
    e.circle(0, 0, 20)
    b.finish()


def a_loft():
    ti.click_row("Sketch 1")
    ti.click_row("Sketch 2", QtCore.Qt.ControlModifier)
    h.settle()
    e.menu("CREATE", "Loft")
    h.settle()
    h.check("A two profiles", b.panel() is not None and len(b.panel().profiles) == 2, b.said())
    e.ok()
    h.check("A the loft", b.near(b.volume(), CONE, 0.05), (b.volume(), CONE))


def b_sketch():
    e.eye("Plane 1")
    e.from_above()
    e.sketch_on(0, 0, 30)
    e.circle(0, 0, 10)
    b.finish()
    ti.click_row("Sketch 3")
    h.settle()
    e.menu("CREATE", "Emboss")
    h.settle()
    h.check("B one profile", b.panel() is not None and len(b.panel().profiles) == 1, b.said())
    b.on_part(7, -2, 30)
    h.settle()
    e.ok()
    h.check("B it stands on the top", b.volume() > CONE + 10, (b.volume(), CONE))
    b.say_nothing_wrong("B")


h.run("whole_sketch_picked", [a_sketches, a_loft, b_sketch], paced_by="state")
