# SPDX-License-Identifier: LGPL-2.1-or-later
"""Convert Mesh on a sculpted body of about 10,000 triangles, in its dialog.

A  The mesh body picked: the progress window shows; Esc in it: the dialog says it was stopped,
   the solid is not there. Cancel of the dialog: nothing is left, the mesh body shows.
B  Again without a stop: one flat face per triangle, and the dialog offers Organic.
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import mesh_steps as m

s = {"pressed": 0}


def setup():
    from Fission180Tests.headless import mesh_fit_check

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("Sculpted")
    body = doc.addObject("Mesh::Feature", "Head")
    body.Mesh = mesh_fit_check.sculpted(size=70)
    doc.recompute()
    s["body"] = body
    s["names"] = sorted(o.Name for o in doc.Objects)
    h.check("setup: big enough for the window", body.Mesh.CountFacets >= 8000, body.Mesh.CountFacets)
    h.fit()
    m.mesh_tab()


def look():
    """Esc into the progress window as soon as it shows."""
    for w in QtWidgets.QApplication.topLevelWidgets():
        if w.objectName() == "Fission180ConvertMeshProgress" and w.isVisible():
            s["pressed"] += 1
            QtTest.QTest.keyClick(w, QtCore.Qt.Key_Escape)
            s["timer"].stop()


def a_open():
    Gui.Selection.clearSelection()
    s["timer"] = QtCore.QTimer()
    s["timer"].timeout.connect(look)
    s["timer"].start(20)
    Gui.Selection.addSelection(s["body"])
    Gui.runCommand("Fission180_ConvertMesh")


def a_stopped():
    h.wait_for(lambda: s["pressed"], "the progress window")
    h.wait_for(lambda: "Stopped" in m.panel().message.text(), "the dialog to say so")
    h.check("A: the dialog says it was stopped", "Stopped" in m.panel().message.text())
    shape = m.panel().step.Shape
    h.check("A: no solid", shape.isNull() or not shape.Solids)
    h.press(QtCore.Qt.Key_Escape)


def a_nothing():
    names = sorted(o.Name for o in App.ActiveDocument.Objects)
    h.check("A: nothing is left", names == s["names"], names)
    h.check("A: the mesh body shows", m.shown(s["body"]))
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(s["body"])
    Gui.runCommand("Fission180_ConvertMesh")


a_nothing.timeout_s = 90  # (the whole conversion runs in it: 24 s with the machine busy)


def b_made():
    h.wait_for(
        lambda: m.panel() is not None and m.panel().step is not None
        and not m.panel().step.Shape.isNull(),
        "the solid", 60,
    )
    h.check("B: one face per triangle",
            len(m.panel().step.Shape.Faces) == s["body"].Mesh.CountFacets)
    h.check("B: Organic is offered", "Organic" in m.panel().info.text(), m.panel().info.text())
    h.task_button("Cancel")


b_made.timeout_s = 90


def end():
    h.expect_no_errors("Convert Mesh stopped")


h.run("mesh_convert_stop", [setup, a_open, a_stopped, a_nothing, b_made, end], paced_by="state")
