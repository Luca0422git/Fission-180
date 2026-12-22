# SPDX-License-Identifier: LGPL-2.1-or-later
"""The way a Fusion user works all day: pick something, open the command, type the number without
clicking into any box, press Enter. The number goes to the command's first value and Enter is OK.

The part: a 40 x 30 x 10 box (12000 mm3) and a sketch with a circle (r 5) on its top. For each
command: opened from its menu with its thing picked, "3" typed on the keyboard as it is, Enter:
the dialog is closed, the step is made with 3, one Undo takes it back.

And in the box beside the arrow (Extrude, Press Pull, Fillet): 3 typed there shows on the part when
the typing rests, without Enter, as in the dialog's own box; Esc puts the part back.
"""

import math

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtWidgets
from PySide6 import QtCore, QtTest

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import timeline_input as ti

V = App.Vector
s = {}
PART = 12000.0
FILLET = 9 - math.pi * 9 / 4
# menu, entry, what is picked, the part's volume after it (None: only that it changed)
COMMANDS = (
    ("CREATE", "Extrude", "sketch", PART + math.pi * 25 * 3),
    ("MODIFY", "Press Pull", "face", PART + 40 * 30 * 3),
    ("MODIFY", "Offset Face", "face", PART + 40 * 30 * 3),
    ("MODIFY", "Fillet", "edge", PART - 10 * FILLET),
    ("MODIFY", "Chamfer", "edge", PART - 10 * 4.5),
    ("MODIFY", "Shell", "face", PART - 34 * 24 * 7),
    ("MODIFY", "Scale", "face", PART * 27),
)


def panel():
    from fission180 import taskui

    return taskui.current()


def setup():
    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("TypeEnter")
    doc.UndoMode = 1
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 40, 30, 10
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    sketch.Placement = App.Placement(V(0, 0, 10), App.Rotation())
    sketch.addGeometry(Part.Circle(V(20, 15, 0), V(0, 0, 1), 5))
    doc.recompute()
    upright = [
        i
        for i, e in enumerate(box.Shape.Edges, 1)
        if abs(e.Vertexes[0].Z - e.Vertexes[-1].Z) > 9
    ][0]
    top = [i for i, f in enumerate(box.Shape.Faces, 1) if f.CenterOfMass.z > 9.9][0]
    s["pick"] = {
        "sketch": (sketch, "Edge1"),
        "face": (box, "Face%d" % top),
        "edge": (box, "Edge%d" % upright),
    }
    doc.clearUndos()
    h.fit()


def tested(group, label, pick, wanted):
    def start():
        Gui.Selection.clearSelection()
        obj, sub = s["pick"][pick]
        Gui.Selection.addSelection(obj, sub)
        si.menu_item(group, label)

    start.done = lambda: panel() is not None
    start.done_what = "the dialog is open"

    def enter():
        s["focus"] = str(QtWidgets.QApplication.focusWidget())
        for key in (QtCore.Qt.Key_3, QtCore.Qt.Key_Return):
            at = QtWidgets.QApplication.focusWidget() or Gui.getMainWindow()
            QtTest.QTest.keyClick(at, key)

    enter.done = lambda: panel() is None
    enter.done_what = "Enter closed the dialog"

    def after():
        got = h.solid_volume()
        h.check("%s: made with the 3 typed" % label, abs(got - wanted) < 1e-3, (got, wanted, s["focus"]))
        ti.undo()
        got = h.solid_volume()
        h.check("%s: one Undo" % label, abs(got - PART) < 1e-6, got)

    for step, word in ((start, "start"), (enter, "enter"), (after, "after")):
        step.__name__ = "%s_%s" % (label.replace(" ", "_"), word)
    return [start, enter, after]


def beside_the_arrow(group, label, pick, shown):
    def start():
        Gui.Selection.clearSelection()
        obj, sub = s["pick"][pick]
        Gui.Selection.addSelection(obj, sub)
        si.menu_item(group, label)

    start.done = lambda: panel() is not None and box() is not None
    start.done_what = "the dialog and the box beside its arrow"

    def box():
        boxes = getattr(panel(), "value_boxes", None)
        return boxes.current() if boxes is not None else None

    def typed():
        found = box()
        QtTest.QTest.mouseClick(found, QtCore.Qt.LeftButton)
        found.selectAll()
        QtTest.QTest.keyClick(found, QtCore.Qt.Key_3)

    typed.done = lambda: abs(h.solid_volume() - shown) < 1e-3
    typed.done_what = "the part with the 3 typed, without Enter"

    def escape():
        h.check("%s: the box keeps what is typed" % label, box().text() == "3", box().text())
        h.shot(label.replace(" ", "-") + "-typing")
        QtTest.QTest.keyClick(box(), QtCore.Qt.Key_Escape)

    escape.done = lambda: panel() is None
    escape.done_what = "Esc closed the dialog"

    def after():
        got = h.solid_volume()
        h.check("%s: Esc puts the part back" % label, abs(got - PART) < 1e-6, got)

    for step, word in ((start, "open"), (typed, "typed"), (escape, "escape"), (after, "back")):
        step.__name__ = "%s_%s" % (label.replace(" ", "_"), word)
    return [start, typed, escape, after]


steps = [setup]
for entry in COMMANDS:
    steps += tested(*entry)
for entry in (COMMANDS[0], COMMANDS[1], COMMANDS[3]):
    steps += beside_the_arrow(*entry)

h.run("dialog_type_enter", steps, paced_by="state")
