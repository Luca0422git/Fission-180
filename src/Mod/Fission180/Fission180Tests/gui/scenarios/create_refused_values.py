# SPDX-License-Identifier: LGPL-2.1-or-later
"""What is no value, typed in a CREATE dialog (the bug hunt of 2026-12-21, features-create).

Rib (its boxes keep no formulas) and Pipe, Extrude (theirs do):
R1 "abc" in Rib's Thickness: the dialog says why, also after the preview was rebuilt (it only
   showed for a moment next to the mouse).
R2 "abc" and Enter at once: the rib is not made with the thickness from before; "3" and Enter
   makes it, 3 mm thick.
R3 Pipe, Hollow: a thickness that is too big, "abc", the same too big one again: the words about
   "abc" go (they stayed, although the box held a value).
R4 Thin Extrude: "-2" for the wall says it must be more than zero (the box dropped the 2, and
   the dialog said "'-' is not a value").
R5 "10/0" for the distance is refused and the extrude stays 10 mm (it was taken as infinite:
   OpenCASCADE never came back and Fission had to be killed)."""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore
from PySide6 import QtTest

from Fission180Tests.gui import dialog_input as ui
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sweep_loft_steps as st

V = App.Vector
FRONT = App.Rotation(V(1, 0, 0), 90)


def dialog():
    from fission180 import taskui

    return taskui.current()


def words():
    p = dialog()
    return p.message.text() if p is not None else "<no dialog>"


def type_and_enter(widget, text):
    widget.setFocus()
    QtTest.QTest.keyClick(widget, QtCore.Qt.Key_A, QtCore.Qt.ControlModifier)
    QtTest.QTest.keyClicks(widget, text)
    QtTest.QTest.keyClick(widget, QtCore.Qt.Key_Return)


def new_sketch(points, rotation=None, closed=True):
    from fission180 import commands

    sketch = commands.ensure_body().newObject("Sketcher::SketchObject", "Sketch")
    sketch.Placement = App.Placement(V(0, 0, 0), rotation or App.Rotation())
    st.add_lines(sketch, points, closed)
    return sketch


def start(command, sketch, sub):
    Gui.Selection.clearSelection()
    if sub:
        Gui.Selection.addSelection(sketch.Document.Name, sketch.Name, sub)
    else:
        Gui.Selection.addSelection(sketch)
    Gui.runCommand("Fission180_" + command)


def rib_open():
    from fission180 import extrude

    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("RefusedRib")
    corner = new_sketch([(0, 0), (60, 0), (60, 5), (5, 5), (5, 40), (0, 40)], FRONT)
    extrude.make(
        corner.getParentGeoFeatureGroup(), corner, {"distance": 20, "direction": "symmetric"}
    )
    corner.ViewObject.Visibility = False
    App.ActiveDocument.recompute()
    start("Rib", new_sketch([(5, 30), (40, 5)], FRONT, closed=False), "Edge1")


def r1_abc():
    ui.type_into(dialog().thickness.widget, "abc")


def r1_said():
    h.check("R1 the dialog says why 'abc' is no thickness", "'abc'" in words(), words())
    h.check("R1 the box shows 2 mm again", dialog().thickness.value() == 2.0)
    ui.type_into(dialog().thickness.widget, "2")


def r1_gone():
    h.check("R1 a value typed: the words go", words() == "", words())
    type_and_enter(dialog().thickness.widget, "abc")


def r2_open():
    h.check("R2 'abc' and Enter: the dialog stays", st.panel("rib") is not None)
    h.check("R2 ...and says why", "'abc'" in words(), words())
    if dialog() is not None:
        type_and_enter(dialog().thickness.widget, "3")


def r2_made():
    h.check("R2 '3' and Enter makes the rib", st.panel("rib") is None)
    want = 9500.0 + 0.5 * 35 * 25 * 3
    h.check("R2 3 mm thick", st.near(st.volume(), want), (st.volume(), want))


def pipe_open():
    App.newDocument("RefusedPipe")
    start("Pipe", new_sketch([(0, 0), (0, 40)], FRONT, closed=False), "Edge1")


def pipe_hollow():
    from Fission180Tests.gui import primitive_input as pi

    pi.tick(dialog().hollow)


def r3_too_big():
    ui.type_into(dialog().thickness.widget, "100")


def r3_abc():
    h.check("R3 100 mm is limited, no warning", words() == "", words())
    ui.type_into(dialog().thickness.widget, "abc")


def r3_again():
    h.check("R3 'abc' is refused", "'abc'" in words(), words())
    ui.type_into(dialog().thickness.widget, "100")


def r3_gone():
    h.check("R3 the words about 'abc' are gone", words() == "", words())
    h.task_button("OK")


def extrude_open():
    h.check("R3 OK makes the pipe", dialog() is None)
    App.newDocument("RefusedExtrude")
    start("Extrude", new_sketch([(0, 0), (40, 0), (40, 30), (0, 30)]), "")


def ten():
    ui.type_into(dialog().distance.widget, "10")


def thin():
    h.check("10 mm of 40 x 30", st.near(st.volume(), 12000.0), st.volume())
    ui.choose(dialog().kind, "Thin Extrude")


def r4_negative():
    ui.type_into(dialog().wall_thickness.widget, "-2")


def r4_said():
    h.check("R4 -2 must be more than zero", "more than zero" in words(), words())
    ui.type_into(dialog().wall_thickness.widget, "2")


def r4_good():
    h.check("R4 2 mm is fine", words() == "", words())
    ui.choose(dialog().kind, "Extrude")


def r5_divide():
    ui.type_into(dialog().distance.widget, "10/0")


def r5_said():
    h.check("R5 10/0 is refused", "divides by zero" in words(), words())
    h.check("R5 the distance is 10 again", dialog().distance.value() == 10.0)
    h.check("R5 the part is as it was", st.near(st.volume(), 12000.0), st.volume())
    ui.type_into(dialog().distance.widget, "12")


def r5_good():
    h.check("R5 12 is taken", words() == "" and st.near(st.volume(), 14400.0), st.volume())
    h.task_button("OK")


def end():
    h.check("the extrude is made", dialog() is None and st.near(st.volume(), 14400.0))


h.run(
    "create_refused_values",
    [
        rib_open,
        r1_abc,
        r1_said,
        r1_gone,
        r2_open,
        r2_made,
        pipe_open,
        pipe_hollow,
        r3_too_big,
        r3_abc,
        r3_again,
        r3_gone,
        extrude_open,
        ten,
        thin,
        r4_negative,
        r4_said,
        r4_good,
        r5_divide,
        r5_said,
        r5_good,
        end,
    ],
    paced_by="state",
)
