# SPDX-License-Identifier: LGPL-2.1-or-later
"""Value boxes and arrows in a design in inches (the inch walk, 2026-12-22), real input.

The part: a block 2 x 1 1/2 x 1/2 in (command_sweep's design in inches).

  A  Press Pull on the top, its arrow dragged: the distance is a whole number of thousandths of
     an inch, the one the box shows (it held 0.50039 in behind "0.50 in").
  B  Typed in its box: "3/8" shows "0.375 in" (it showed 0.37); "3 mm" is 3 mm and shows
     "0.118 in"; "1/8" is an eighth again.
  C  OK: the block is 5/8 in high.
  D  Shell with the arrow dragged: a wall of whole thousandths.
  E  The plain box of Auto Constrain's Tolerance and the Isoparametric Curve's Distance
     (length_spin.py): in inches, a fraction and millimetres can be typed (they said mm).
  F  A feedrate of MANUFACTURE: in/min (it said mm/min); the Tool Library opens
     on the inch samples."""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import command_sweep as sweep
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import undo_hunt_steps as uh

V = App.Vector
IN = 25.4


def panel():
    from fission180 import taskui

    return taskui.current()


def block():
    return App.getDocument(sweep.s["doc"]).getObject(sweep.s["body"])


def thousandths(mm):
    return abs(mm / IN * 1000.0 - round(mm / IN * 1000.0)) < 1e-6


def setup():
    Gui.activateWorkbench("Fission180Workbench")
    sweep.s["inch"] = True
    sweep.build()
    h.fit()
    h.click(V(1.5 * IN, 0.75 * IN, 0.5 * IN))


def press_pull():
    h.press("q")


press_pull.done = lambda: panel() is not None and bool(uh.handles())
press_pull.done_what = "Press Pull open with its arrow"


def a_drag():
    h.check("A the arrow dragged", uh.drag_arrow(47))
    h.view_drawn()


def a_value():
    p = panel()
    value = p.field.value()
    h.check("A the arrow moved the face", abs(value) > 0.05 * IN, value)
    h.check("A whole thousandths of an inch", thousandths(value), (value, value / IN))
    text = p.field.widget.text()
    h.check("A the box shows that value", text == "%.3f in" % (value / IN), (text, value / IN))


def typed(text, mm, shown):
    def step():
        p = panel()
        b.type_into(p.field.widget, text)
        p.field.widget.clearFocus()
        h.settle("the box to be read")
        value = p.field.value()
        h.check("B '%s' typed is %.4f mm" % (text, mm), abs(value - mm) < 1e-6, value)
        said = p.field.widget.text()
        h.check("B ... and shows %s" % shown, said == shown, said)

    step.__name__ = "b_%s" % text
    return step


def c_ok():
    h.task_button("OK")


c_ok.done = lambda: panel() is None
c_ok.done_what = "Press Pull closed"


def c_made():
    high = block().Shape.BoundBox.ZLength
    h.check("C the block is 5/8 in high", abs(high - 0.625 * IN) < 1e-6, high / IN)
    Gui.Selection.clearSelection()
    h.click(V(1.5 * IN, 0.75 * IN, 0.625 * IN))


def d_shell():
    h.ribbon("Shell")


d_shell.done = lambda: panel() is not None and bool(uh.handles())
d_shell.done_what = "Shell open with its arrow"


def d_drag():
    p = panel()
    h.check(
        "D Shell starts with 0.04 in", abs(p.inside.value() - 0.04 * IN) < 1e-6, p.inside.value()
    )
    h.check("D the arrow dragged", uh.drag_arrow(9))
    h.view_drawn()


def d_value():
    p = panel()
    value = p.inside.value()
    h.check("D the wall changed", abs(value - 0.04 * IN) > 1e-6, value)
    h.check("D whole thousandths of an inch", thousandths(value), (value, value / IN))
    p.reject()


def e_boxes():
    from fission180 import length_spin

    box = length_spin.LengthSpin()
    box.setObjectName("Fission180InchDragsBox")
    box.setRange(0.0, 1000.0)
    box.setValue(3.175)
    h.check("E 3.175 mm reads 0.125 in", box.text() == "0.125 in", box.text())
    box.show()
    for text, mm in (("5/16", 7.9375), ("3 mm", 3.0), ("1 1/2", 38.1), ("0.25", 6.35)):
        edit = box.findChild(QtWidgets.QLineEdit)
        edit.setText(text)
        box.interpretText()
        h.check("E '%s' is %.4f mm" % (text, mm), abs(box.value() - mm) < 1e-6, box.value())
    edit = box.findChild(QtWidgets.QLineEdit)
    edit.setText("2000 in")
    h.check("E too long is refused in inches", "39.3701 in" in box._understood("2000 in")[1])
    box.hide()
    box.deleteLater()


def f_feed():
    """The feeds of MANUFACTURE: in/min for the person, mm/min for the code."""
    from fission180 import length_spin

    box = length_spin.InchFeedBox()
    box.setRange(1, 100000)
    box.setSingleStep(10)
    box.setValue(1016)
    h.check("F 1016 mm/min reads 40 in/min", box.text() == "40 in/min", box.text())
    box.stepUp()
    h.check("F a click is 1 in/min", abs(box.value() - 41 * IN) < 1e-6, box.value())
    box.show()
    for text, rate in (("12.5", 317.5), ("1000 mm/min", 1000.0), ("30 in/min", 762.0)):
        box.findChild(QtWidgets.QLineEdit).setText(text)
        box.interpretText()
        h.check("F '%s' is %g mm/min" % (text, rate), abs(box.value() - rate) < 1e-6, box.value())
    box.hide()
    box.deleteLater()
    from fission180 import manufacture_tools_ui

    window = manufacture_tools_ui.LibraryDialog(App.getDocument(sweep.s["doc"]))
    key = window.libraries.currentItem().data(QtCore.Qt.UserRole)
    h.check("F the Tool Library opens on the inch samples", key == "sample:in", key)
    window.deleteLater()


h.run(
    "inch_drags",
    [
        setup,
        press_pull,
        a_drag,
        a_value,
        typed("3/8", 9.525, "0.375 in"),
        typed("3 mm", 3.0, "0.118 in"),
        typed("1/8", 3.175, "0.125 in"),
        c_ok,
        c_made,
        d_shell,
        d_drag,
        d_value,
        e_boxes,
        f_feed,
    ],
    paced_by="state",
)
