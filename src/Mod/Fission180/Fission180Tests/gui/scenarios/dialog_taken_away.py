# SPDX-License-Identifier: LGPL-2.1-or-later
"""FreeCAD or a script takes an open dialog away (Gui.Control.closeDialog()) without its OK or Cancel.

The dialog's window was gone and the dialog still listened: each click in the 3D view after it warned "Internal C++ object
(QLabel) already deleted" (Extrude, Fillet), and its undo step stayed open. It now ends as with Cancel.

Extrude, Fillet, Chamfer, Press Pull, Shell, Hole: opened on a box with a circle sketched on its top, taken away, then the
circle, an edge and a face clicked: no warning, the box as it was, no undo step open, and the same command opens again."""

import FreeCAD as App
import FreeCADGui as Gui
import Part

from Fission180Tests.gui import harness as h

V = App.Vector
S = {}
COMMANDS = (("Extrude", None), ("Fillet", "Edge1"), ("Chamfer", "Edge1"), ("PressPull", "Face6"), ("Shell", "Face6"), ("Hole", "Face6"))


def design():
    """A 40 x 30 x 10 box with a circle of radius 5 sketched on its top."""
    Gui.runCommand("Fission180_NewDesign")
    h.settle()
    S["doc"] = doc = App.ActiveDocument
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
    Gui.ActiveDocument.ActiveView.viewIsometric()
    Gui.SendMsgToActiveView("ViewFit")
    h.settle()
    S["steps"] = doc.UndoCount


def begin(name, what):
    doc = S["doc"]
    Gui.Selection.clearSelection()
    if what:
        Gui.Selection.addSelection(doc.Name, doc.findObjects("PartDesign::Body")[0].Name, "Box." + what)
    else:
        Gui.Selection.addSelection(doc.Name, "Ring")
    Gui.runCommand("Fission180_" + name)
    h.wait_for(Gui.Control.activeDialog, "%s's dialog" % name)
    h.settle()


def taken_away(name, what):
    def step():
        doc = S["doc"]
        begin(name, what)
        Gui.Control.closeDialog()
        h.settle()
        for spot in (V(20, 15, 10), V(20, 0, 10), V(5, 5, 10)):
            h.click(spot)
            h.settle()
        volume = doc.findObjects("PartDesign::Body")[0].Shape.Volume
        h.check("%s: the box is as it was" % name, abs(volume - 12000) < 1e-6, volume)
        h.check("%s: no undo step is open, none was made" % name, not App.getActiveTransaction() and doc.UndoCount == S["steps"],
                (App.getActiveTransaction(), doc.UndoCount, S["steps"]))

    def again():
        begin(name, what)
        h.check("%s: it opens again" % name, cancel())

    step.__name__, again.__name__ = name.lower(), name.lower() + "_again"
    return [step, again]


def cancel():
    from fission180 import taskui

    done = taskui.press_dialog_button("reject")
    h.wait_for(lambda: not Gui.Control.activeDialog(), "the dialog closed")
    return done


h.run("dialog_taken_away", [design] + [step for one in COMMANDS for step in taken_away(*one)], paced_by="state")
