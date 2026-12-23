# SPDX-License-Identifier: LGPL-2.1-or-later
"""A design is not closed in the middle of a long piece of work (2026-12-23: FreeCAD crashed).

The progress window keeps the desktop's clicks away; VR's own menus and the Quest's Quit (Meta's menu)
do not come through Qt. A lattice of fine cells is worked out; as its progress window comes up:
A  VR's menu is asked to close the design: refused in words, the design stays, the work goes on.
B  The Quest asks Fission to quit: the work is stopped first (the dialog says so, nothing is made),
   and only then may the designs go."""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import insert_steps as i
from Fission180Tests.gui import mesh_steps

S = {}


def box():
    from fission180 import commands

    commands.ensure_body()
    doc = App.ActiveDocument
    body = doc.findObjects("PartDesign::Body")[0]
    cube = body.newObject("PartDesign::AdditiveBox", "Cube")
    cube.Length = cube.Width = cube.Height = 60
    doc.recompute()
    Gui.Selection.addSelection(doc.Name, body.Name)
    Gui.runCommand("Fission180_VolumetricLattice")


def dialog():
    from fission180 import taskui

    return taskui.current()


box.done = lambda: dialog() is not None
box.done_what = "the lattice dialog"


def cells():
    mesh_steps.type_field(dialog().numbers["size"], "4")


def ok_and(ask):
    """OK, and ask() once, as the progress window is up."""
    asked = []
    timer = QtCore.QTimer()
    timer.setInterval(10)

    def look():
        up = any(isinstance(w, QtWidgets.QProgressDialog) and w.isVisible() for w in QtWidgets.QApplication.topLevelWidgets())
        if up and not asked:
            asked.append(True)
            S["answer"] = ask()

    timer.timeout.connect(look)
    timer.start()
    S["ok"] = dialog().accept()
    timer.stop()
    h.check("asked in the middle of the work", asked == [True], asked)


def b_quit():
    from fission180 import progress_window, quest_mode

    S["undo"] = App.ActiveDocument.UndoCount
    ok_and(quest_mode._still_working)
    h.check("B the Quest's Quit waits for the work it stops", S["answer"] is True and not progress_window.working()
            and not quest_mode._still_working())
    h.check("B nothing was made, the dialog is still there", not S["ok"] and dialog() is not None, S["ok"])


def a_menu():
    from fission180 import commands, vr_menus

    said, tell = [], commands.tell
    name = App.ActiveDocument.Name
    commands.tell = lambda text: said.append(text)
    try:
        ok_and(lambda: vr_menus._later("close the document", App.closeDocument, name))
    finally:
        commands.tell = tell
    h.settle()
    h.check("A VR's menu says that Fission is still working", any("still working" in text for text in said), said)
    h.check("A the design is there, its lattice made", name in App.listDocuments() and S["ok"] and any(
        o.TypeId.startswith("Mesh::") and o.Mesh.CountFacets > 10000 for o in App.ActiveDocument.Objects), S["ok"])


h.run("close_while_working", [i.new_design("Working"), box, cells, b_quit, a_menu], paced_by="state")
