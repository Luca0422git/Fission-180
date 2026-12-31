# SPDX-License-Identifier: LGPL-2.1-or-later
"""A design worked with in the window and closed leaves none of its shapes behind (fission180/let_go.py), and none of our parts
of its objects: one kept face holds the names of the whole design (2026-12-30).

A made-up design (two parts with rounds, copies, joints) is saved, closed and opened; dialogs are opened on it and cancelled,
the pointer goes over it, it is computed again, undone, the workspaces are entered and left; closed. Whoever still keeps one
of its shapes is named, by module and list: to be named in let_go.py then."""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests import left_alive
from Fission180Tests.gui import harness as h
from Fission180Tests.headless import closed_design_check as made

S = {}
DIALOGS = (("Fillet", "Edge1"), ("Chamfer", "Edge2"), ("Shell", "Face6"), ("Draft", "Face1"), ("PressPull", "Face6"),
           ("OffsetFace", "Face6"), ("Hole", "Face6"), ("Move", None), ("Measure", "Face6"), ("SectionAnalysis", "Face6"),
           ("SplitBody", "Face6"), ("Combine", None), ("Interference", None))  # fmt: skip


def body():
    return App.ActiveDocument.findObjects("PartDesign::Body")[0]


def make():
    S["frees"] = made.frees_what_it_reads()
    S["path"] = os.path.join(tempfile.mkdtemp(), "closed.FCStd")
    S["before"] = left_alive.shapes()
    doc = made.made_up()
    doc.saveAs(S["path"])
    App.closeDocument(doc.Name)


def open_it():
    h.check("made, saved and closed: none of its shapes is kept", *none_left())
    App.openDocument(S["path"])
    h.settle()
    Gui.SendMsgToActiveView("ViewFit")
    h.settle()
    S["sizes"] = sizes()


def sizes():
    return {b.Name: round(b.Shape.Volume, 6) for b in App.ActiveDocument.findObjects("PartDesign::Body") if not b.Shape.isNull()}


def none_left():
    left = left_alive.left(S["before"])
    return not left, left


def dialog(name, element):
    def step():
        Gui.Selection.clearSelection()
        one = body()
        Gui.Selection.addSelection(App.ActiveDocument.Name, one.Name, "%s.%s" % (one.Tip.Name, element) if element else "")
        Gui.runCommand("Fission180_" + name)
        h.settle()
        h.check("%s: its dialog" % name, bool(Gui.Control.activeDialog()))
        if Gui.Control.activeDialog():
            Gui.Control.activeTaskDialog().reject()
        h.settle()
        h.check("%s cancelled: every body as it was" % name, sizes() == S["sizes"], (sizes(), S["sizes"]))

    step.__name__ = "dialog_%s" % name.lower()
    return step


def changed():
    doc = App.ActiveDocument
    made.used(doc)
    h.settle()


def close_it():
    parts = left_alive.Proxies(App.ActiveDocument)
    h.check("the open design has parts of ours", len(parts.refs) > 6, len(parts.refs))
    S["parts"] = parts
    App.closeDocument(App.ActiveDocument.Name)
    h.settle()


def look():
    h.check("worked with and closed: none of its shapes is kept", *none_left())
    if S["frees"]:
        h.check("worked with and closed: none of our parts is kept", not S["parts"].left(), S["parts"].left())


h.run("closed_design_leaves_nothing", [make, open_it] + [dialog(*one) for one in DIALOGS] + [changed, close_it, look], paced_by="state")
