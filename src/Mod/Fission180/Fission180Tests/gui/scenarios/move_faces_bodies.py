# SPDX-License-Identifier: LGPL-2.1-or-later
"""Move/Copy with Move Object Faces on two bodies at once (gap G-48), only real input.

Two blocks 20 x 20 x 10, bodies of their own, 30 apart. M, Faces, the top of each: "2 faces of 2
bodies". Z 5: both 15 high (6000 each). OK. One undo takes both back, redo. The step of either body
opens the dialog with both faces; the second block's face clicked away: its step goes, only the first
stays moved. Cancel puts it back. A value set in Change Parameters goes to both. Saved and opened."""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import bodies_steps as bs
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import modify2_steps as m
from Fission180Tests.gui import shell_draft_steps as sd

V = App.Vector
s = {}


def panel():
    from fission180 import move_ui

    p = bs.panel()
    return p if isinstance(p, move_ui.MovePanel) and not p._closed else None


def volumes():
    found = [o for o in App.ActiveDocument.Objects if o.TypeId == "PartDesign::Body"]
    return [round(o.Shape.Volume, 4) for o in found]


def moves():
    return m.objects(kind="MoveFace")


def new_design():
    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("TwoBlocks")
    for i in range(2):
        body = doc.addObject("PartDesign::Body", "Body%d" % (i + 1))
        box = body.newObject("PartDesign::AdditiveBox", "Block%d" % (i + 1))
        box.Length = box.Width = 20
        box.Height = 10
        body.Placement = App.Placement(V(30 * i, 0, 0), App.Rotation())
    doc.recompute()
    doc.UndoMode = 1
    h.fit()


def press_m():
    h.click_empty()
    h.fit()
    h.press("m")


def faces():
    p = panel()
    if h.check("Move/Copy", p is not None):
        b.choose(p.move_object, "Faces")


def first():
    h.click(V(10, 10, 10))


def second():
    p = panel()
    h.check("1 face", p.fields["objects"].button.text() == "1 face")
    p.activate("objects")
    h.click(V(40, 10, 10))


def both():
    p = panel()
    text = p.fields["objects"].button.text()
    h.check("the box says 2 faces of 2 bodies", text == "2 faces of 2 bodies", text)
    middle = p.triad.center if p.triad is not None else None
    h.check("the manipulator between them", middle and (middle - V(25, 10, 10)).Length < 1e-6, middle)
    bs.type_value(p.distance_fields[2].widget, "5")


def moved():
    h.check("both are 15 high", volumes() == [6000.0, 6000.0], volumes())
    h.shot("1-both")
    h.task_button("OK")


def done():
    h.check("a step in each body", len(moves()) == 2 and m.no_dialog(), moves())
    m.undo()


def undone():
    h.check("one undo takes both back", volumes() == [4000.0, 4000.0] and not moves(), volumes())
    m.redo()


def redone():
    h.check("redo", volumes() == [6000.0, 6000.0], volumes())
    sd.timeline_double_click(bs.timeline_title_of(moves()[1]))


def opened():
    p = panel()
    if not h.check("the second body's step opens the dialog", p is not None):
        return
    text = p.fields["objects"].button.text()
    h.check("with both faces and the value", text == "2 faces of 2 bodies", text)
    h.check("Z 5", abs(p.distance_fields[2].value() - 5) < 1e-9)
    p.activate("objects")
    h.fit()
    h.click(V(40, 10, 15))


def dropped():
    h.check("a face clicked away: its body as it was", volumes() == [6000.0, 4000.0], volumes())
    h.task_button("Cancel")


def cancelled():
    h.check("Cancel puts it back", volumes() == [6000.0, 6000.0] and len(moves()) == 2, volumes())


def parameter():
    from fission180 import parameters

    siblings = parameters._move_siblings(moves()[0], "Movement")
    h.check("a value set on one is set on both", siblings == [moves()[1]], siblings)
    path = os.path.join(tempfile.mkdtemp(prefix="fission180-faces-"), "two.FCStd")
    App.ActiveDocument.saveAs(path)
    App.closeDocument(App.ActiveDocument.Name)
    App.openDocument(path)


def reopened():
    App.ActiveDocument.recompute(None, True)
    h.check("the same after opening", volumes() == [6000.0, 6000.0], volumes())
    from fission180 import move_face

    options, steps = move_face.read_all(moves()[0])
    h.check("still one Move", len(steps) == 2 and len(move_face.groups(options)) == 2)


h.run(
    "move_faces_bodies",
    [
        new_design,
        press_m,
        faces,
        first,
        second,
        both,
        moved,
        done,
        undone,
        redone,
        opened,
        dropped,
        cancelled,
        parameter,
        reopened,
    ],
    paced_by="state",
)
