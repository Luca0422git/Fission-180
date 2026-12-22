# SPDX-License-Identifier: LGPL-2.1-or-later
"""Finish Sketch does not move away from under the mouse, real mouse and keyboard.

While a polygon (rectangle, circle...) is drawn the Sketch Palette shows its types, and its Finish
Sketch button is further down. After Esc the types went up to 0.3 s later (the palette's timer): a
quick click on Finish Sketch hit nothing, the sketch stayed open, and E right after it closed the sketch
and put the view back where it was before (replay_solid_wrench on GitHub's machines, 2026-12-22).
The palette's timer is stopped here: what still changes, changes at once.
"""

import FreeCADGui as Gui
from PySide import QtWidgets

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import exercise_input as e
from Fission180Tests.gui import harness as h

b.beginner()
s = b.s


def place():
    button = b.buttons()["Finish Sketch"]
    return button.mapToGlobal(button.rect().center()).y()


def a_tools():
    b.start("finish")
    b.new_design()
    b.plane("XY")
    palette = Gui.getMainWindow().findChild(QtWidgets.QFrame, "Fission180SketchPalette")
    palette._mode_timer.stop()
    at = place()
    for tool in ("Circumscribed Polygon", "Center Rectangle"):
        e.menu("CREATE", tool)
        h.check("%s: its types show at once" % tool, place() > at + 20, (at, place()))
        b.at(0, 0)
        h.settle()
        b.end_tool()
        h.check("%s ended: Finish Sketch is back at once" % tool, place() == at, (at, place()))
    b.key("c")
    h.settle()
    b.at(0, 0)
    h.settle()
    b.type_text("20\n")
    h.settle()
    b.end_tool()
    h.check("Circle ended: the same", place() == at, (at, place()))
    b.finish()
    h.check("the sketch is finished", h.in_sketch() is None)


h.run("sketch_finish_stays", [a_tools], paced_by="state")
