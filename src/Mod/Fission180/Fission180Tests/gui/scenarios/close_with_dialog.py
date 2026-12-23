# SPDX-License-Identifier: LGPL-2.1-or-later
"""A design closed while a command is open and a number is being typed (2026-12-23).

FreeCAD crashed (every other open design with it): the closing 3D view takes the keyboard, the
value box beside the arrow lost it and took its number, and the arrow asked the half-deleted view
for its camera. The dialog now goes before the view does (taskui._design_closing).

A  Extrude, Fillet, Chamfer, Press Pull, Offset Face, Hole, Move, Shell, Measure, Section
   Analysis, New Component, Create Sketch, a sketch with a line begun, a form's Box: opened in a
   design of its own, 7 typed where it has a number box (first the one beside the arrow, then the
   dialog's own), the design closed from code (Don't Save, Quest mode as Meta's menu quits it): no
   crash, no dialog left, the other open design as it was.
B  A saved design, Extrude open, 7 typed beside its arrow, the tab's x: the extrusion is in the
   file (it was dropped without a word: the design counted as unchanged).
C  The same with a dialog that cannot be finished (Extrude without a profile): the design closes,
   its file as it was.
"""
import math
import os

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import harness as h

V = App.Vector
S = {}
OPENED = (("Extrude", "sketch"), ("Fillet", "Edge1"), ("Chamfer", "Edge1"), ("PressPull", "Face6"),
          ("OffsetFace", "Face6"), ("Hole", "Face6"), ("Move", "body"), ("Shell", "Face6"), ("Measure", "Face6"),
          ("SectionAnalysis", "Face6"), ("NewComponent", None), ("NewSketch", None), ("sketch", None),
          ("FormBox", None))


def design():
    """A 40 x 30 x 10 box with a circle of radius 5 sketched on its top."""
    before = set(App.listDocuments())
    Gui.runCommand("Fission180_NewDesign")
    h.wait_for(lambda: set(App.listDocuments()) - before, "a new design")
    doc = App.ActiveDocument
    from fission180 import commands

    commands.ensure_body()
    body = doc.findObjects("PartDesign::Body")[0]
    base = body.newObject("Sketcher::SketchObject", "Base")
    corners = [V(0, 0, 0), V(40, 0, 0), V(40, 30, 0), V(0, 30, 0)]
    for i in range(4):
        base.addGeometry(Part.LineSegment(corners[i], corners[(i + 1) % 4]))
    pad = body.newObject("PartDesign::Pad", "Box")
    pad.Profile, pad.Length = base, 10
    doc.recompute()
    base.ViewObject.Visibility = False
    circle = body.newObject("Sketcher::SketchObject", "Ring")
    circle.Placement.Base = V(0, 0, 10)
    circle.addGeometry(Part.Circle(V(20, 15, 0), V(0, 0, 1), 5))
    doc.recompute()
    Gui.SendMsgToActiveView("ViewFit")
    h.settle()
    return doc


def pick(doc, what):
    Gui.Selection.clearSelection()
    body = doc.findObjects("PartDesign::Body")[0]
    if what == "sketch":
        Gui.Selection.addSelection(doc.Name, "Ring")
    elif what == "body":
        Gui.Selection.addSelection(doc.Name, body.Name)
    elif what:
        Gui.Selection.addSelection(doc.Name, body.Name, "Box.%s" % what)


def in_task_panel(widget):
    while widget is not None:
        if widget.metaObject().className() == "Gui::TaskView::TaskView":
            return True
        widget = widget.parentWidget()
    return False


def number_boxes():
    """(those beside the arrows, those of the dialog)."""
    boxes = [w for w in Gui.getMainWindow().findChildren(QtWidgets.QLineEdit)
             if w.isVisible() and w.isEnabled() and not w.isReadOnly()]
    return ([w for w in boxes if w.objectName() == "Fission180ArrowValue"], [w for w in boxes if in_task_panel(w)])


def type_7(first):
    beside, own = number_boxes()
    box = ((beside + own) if first == "beside" else (own + beside) or [None])[:1]
    if not box or box[0] is None:
        return None
    box[0].setFocus(QtCore.Qt.MouseFocusReason)
    box[0].selectAll()
    QtTest.QTest.keyClicks(box[0], "7")
    return box[0]


def keep():
    S["keep"] = design().Name


def opened(name, what, first):
    def step():
        doc = design()
        pick(doc, what)
        if name == "sketch":
            Gui.ActiveDocument.setEdit("Ring")
            h.wait_for(lambda: h.in_sketch() is not None, "the sketch is open")
            Gui.runCommand("Fission180_SketchLine")
        else:
            if name == "FormBox":
                Gui.runCommand("Fission180_CreateForm")
                h.settle()
            Gui.runCommand("Fission180_" + name)
        h.wait_for(Gui.Control.activeDialog, "%s's dialog" % name)
        h.settle()
        if name in ("Extrude", "Fillet", "Chamfer", "PressPull", "OffsetFace"):
            h.wait_for(lambda: number_boxes()[0], "%s's number beside its arrow" % name)
            h.check("A %s: 7 typed" % name, type_7(first) is not None)
        else:
            type_7(first)
        App.closeDocument(doc.Name)
        h.settle()
        h.check("A %s (%s): its design is closed, no dialog left" % (name, first),
                doc_names() == [S["keep"]] and not Gui.Control.activeDialog(),
                (doc_names(), bool(Gui.Control.activeDialog())))
        h.check("A %s: the other design is as it was" % name, abs(volume(App.getDocument(S["keep"])) - 12000) < 1e-6)

    step.__name__ = "a_%s_%s" % (name.lower(), first)
    return step


def doc_names():
    return sorted(App.listDocuments())


def volume(doc):
    return doc.findObjects("PartDesign::Body")[0].Shape.Volume


def saved_then_closed(tag, what, want):
    def step():
        from fission180 import versions_ui

        doc = design()
        path = os.path.join(os.environ.get("FISSION180_SMOKE_OUT") or App.getTempPath(), "close_with_dialog_%s.FCStd" % tag)
        doc.saveAs(path)
        versions_ui.set_modified(doc, False)
        h.settle()
        pick(doc, what)
        Gui.runCommand("Fission180_Extrude")
        h.settle()
        if what:
            h.wait_for(lambda: number_boxes()[0], "Extrude's number beside its arrow")
            type_7("beside")
        name = doc.Name
        Gui.getMainWindow().findChild(QtWidgets.QMdiArea).closeActiveSubWindow()  # (the tab's x)
        h.wait_for(lambda: name not in App.listDocuments(), "the design closed")
        h.settle()
        h.check("%s no dialog left" % tag, not Gui.Control.activeDialog())
        again = App.openDocument(path, True)
        found = volume(again)
        App.closeDocument(again.Name)
        h.check("%s the file holds %.2f mm3" % (tag, want), abs(found - want) < 1e-3, found)

    step.__name__ = "saved_" + tag.lower()
    return step


h.run("close_with_dialog",
      [keep] + [opened(name, what, "beside") for name, what in OPENED]
      + [opened(name, what, "own") for name, what in OPENED[:8]]
      + [saved_then_closed("B", "sketch", 12000 + math.pi * 25 * 7), saved_then_closed("C", None, 12000)],
      paced_by="state")
