# SPDX-License-Identifier: LGPL-2.1-or-later
"""A shell that a change before it breaks is red in the timeline, and its dialog says why. Only real input, but for the
part and the change.

A box 60 x 40 x 30 with a round foot below it, FreeCAD's own Shell step on it, open at the top, 2 mm. The foot moved to
the side of the box: the step is red (it was "up to date", its faces crossing each other, and nothing said so). A double
click opens it: OK stays open and says why, Esc leaves it. Ctrl+Z: sound and not red. Ctrl+Y: red. Ctrl+Z again.
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import limit_race_steps as r
from Fission180Tests.gui import shell_draft_steps as sd
from Fission180Tests.gui import timeline_input as tl

V = App.Vector
s = {}


def new_part():
    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("ShellBroken")
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 60, 40, 30
    s["foot"] = foot = body.newObject("PartDesign::AdditiveCylinder", "Foot")
    foot.Radius, foot.Height = 5, 30
    foot.Placement = App.Placement(V(30, 20, -20), App.Rotation())
    body.Tip = foot
    doc.recompute()
    h.fit()


def shell():
    Gui.Selection.clearSelection()
    h.ribbon("Shell")


def top():
    h.click(V(30, 20, 30))


def two():
    p = sd.shell_panel()
    if h.check("the Shell dialog, the top taken away", p is not None and len(p.names()) == 1):
        sd.type_into(p.inside.widget, "2")
    h.task_button("OK")


def step():
    return sd.shells()[0]


def is_red():
    return tl.item("Shell 1").status == "error"


def move_the_foot():
    from fission180 import shelling

    h.check(
        "FreeCAD's own step, a sound shell",
        step().TypeId == shelling.NATIVE and step().Shape.isValid(),
    )
    h.check("not red", not is_red())
    doc = App.ActiveDocument
    doc.openTransaction("Move the foot")
    s["foot"].Placement = App.Placement(V(4, 20, -20), App.Rotation())
    doc.recompute()
    doc.commitTransaction()


def said():
    h.check("up to date for FreeCAD", "Invalid" not in step().State, step().State)
    h.check("it is red in the timeline", is_red(), tl.states())
    h.shot("shell-broken-by-edit")
    tl.double_click("Shell 1")


def ok():
    h.check("a double click opens it", sd.shell_panel() is not None)
    h.task_button("OK")


def why():
    p = sd.shell_panel()
    if h.check("OK stays open", p is not None):
        h.check("and says why", "no wall thickness works here" in r.red(p), r.red(p))
        h.shot("shell-broken-dialog")
    h.press(QtCore.Qt.Key_Escape)


def left():
    h.check("Esc closes it", sd.shell_panel() is None)
    h.check("still red", is_red())
    tl.undo()


def undone():
    h.check("Ctrl+Z: a sound shell, not red", step().Shape.isValid() and not is_red())
    tl.redo()


def redone():
    h.check("Ctrl+Y: red again", is_red() and not step().Shape.isValid())
    tl.undo()


def sound():
    h.check("Ctrl+Z: sound", step().Shape.isValid() and not is_red())


h.run(
    "shell_broken_by_edit",
    [new_part, shell, top, two, move_the_foot, said, ok, why, left, undone, redone, sound],
    paced_by="state",
)
