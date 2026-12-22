# SPDX-License-Identifier: LGPL-2.1-or-later
"""Several designs inserted at once from the Data Panel (docs/fission180/parity/versions.md).

A project folder with Gear.FCStd (10 x 10 x 10), Shaft.FCStd (30 x 5 x 5) and the open, saved
design Machine. Both cards are selected (click, Ctrl+click), right-click > Insert into Current
Design: two components, each linked to its file, side by side with room between them, and the Move
dialog on both. Esc leaves them there; one Ctrl+Z takes both out again, Ctrl+Y brings them back.
"""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore
from PySide6 import QtTest

from Fission180Tests.gui import bodies_steps as b
from Fission180Tests.gui import component2_steps as c
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import polish2_steps as p2

s = {}


def setup():
    Gui.activateWorkbench("Fission180Workbench")
    s["project"] = tempfile.mkdtemp(prefix="fission180-project-")
    p2.set_project(s["project"])
    for name, size in (("Gear", (10, 10, 10)), ("Shaft", (30, 5, 5))):
        doc = App.newDocument(name)
        p2.make_box(doc, "Body", *size)
        p2.save_new(doc, os.path.join(s["project"], name + ".FCStd"))
        App.closeDocument(doc.Name)
    machine = App.newDocument("Machine")
    p2.save_new(machine, os.path.join(s["project"], "Machine.FCStd"))
    s["machine"] = machine.Name


def doc():
    return App.getDocument(s["machine"])


def tops():
    from fission180 import components

    return components.list_components(doc())


def panel():
    Gui.runCommand("Fission180_DataPanel")


def select():
    for name, keys in (("Gear", QtCore.Qt.NoModifier), ("Shaft", QtCore.Qt.ControlModifier)):
        cards, item = p2.panel_item(name)
        if h.check("the Data Panel shows %s" % name, item is not None):
            at = cards.visualItemRect(item).center()
            QtTest.QTest.mouseClick(cards.viewport(), QtCore.Qt.LeftButton, keys, at)
    s["undos"] = doc().UndoCount


def insert():
    h.check("Insert into Current Design", p2.panel_menu("Shaft", "Insert into Current Design"))


insert.done = lambda: c.component_panel() is not None
insert.done_what = "the Move dialog"


def inserted():
    from fission180 import design_insert

    names = sorted(x.Label for x in tops())
    h.check("both designs are in", len(names) == 2 and names[0][:4] == "Gear", names)
    h.check("Move holds both", len(c.component_panel()._moving()) == 2)
    boxes = sorted((x.Shape.BoundBox.XMin, x.Shape.BoundBox.XMax) for x in bodies_())
    good = len(boxes) == 2 and boxes[1][0] > boxes[0][1]
    h.check("side by side, room between them", good, boxes)
    linked = [design_insert.source_path(x) for x in tops()]
    h.check("each is linked to its file", all(linked) and len(set(linked)) == 2, linked)
    h.press(QtCore.Qt.Key_Escape)


def bodies_():
    from fission180 import bodies, components

    class Placed:
        def __init__(self, body):
            self.Shape = bodies.global_shape(body)

    return [Placed(x) for t in tops() for x in components.bodies_in(doc(), t)]


def kept():
    h.check("Esc: they stay", len(tops()) == 2, [x.Label for x in tops()])
    h.check("one undo step", doc().UndoCount == s["undos"] + 1, doc().UndoCount - s["undos"])
    b.undo()


def undone():
    h.check("Ctrl+Z: both are gone", not tops(), [x.Label for x in tops()])
    b.redo()


def redone():
    h.check("Ctrl+Y: both are back", len(tops()) == 2, [x.Label for x in tops()])


h.run(
    "insert_designs_together",
    [setup, panel, select, insert, inserted, kept, undone, redone],
    paced_by="state",
)
