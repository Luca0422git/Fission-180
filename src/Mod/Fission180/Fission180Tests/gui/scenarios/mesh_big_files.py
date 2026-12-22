# SPDX-License-Identifier: LGPL-2.1-or-later
"""Big mesh files (export_big_core, insert._reading_window): never a frozen window.

A  A sphere of 250,000 triangles written as 3MF with the pieces made slow (the clock of the
   progress window is the test's): the window shows; Esc stops the export: it says so, no file
   and no half file is left.
B  Written again without a stop, as 3MF, OBJ and STL: read back, the same triangles and volume.
C  Reading a big file shows a window that says so, and it is gone afterwards.
"""

import os

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore
from PySide6 import QtTest

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import mesh_steps as m

s = {"time": 0.0, "shown": []}


def folder():
    path = os.path.join(m.OUT, "big_files")
    os.makedirs(path, exist_ok=True)
    return path


def setup():
    import Mesh

    from fission180 import export_big_core

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("Big")
    obj = doc.addObject("Mesh::Feature", "Ball")
    obj.Mesh = Mesh.createSphere(20.0, 355)
    s["body"] = obj
    count = obj.Mesh.CountFacets
    h.check("setup: big enough to be written in pieces", count >= export_big_core.BIG, count)


def a_stopped():
    from fission180 import export, mesh_progress

    path = os.path.join(folder(), "stopped.3mf")
    clock = mesh_progress.clock

    def slow():
        s["time"] += 0.6
        return s["time"]

    def show(dialog):
        s["shown"].append(dialog.labelText())
        QtCore.QTimer.singleShot(0, lambda: QtTest.QTest.keyClick(dialog, QtCore.Qt.Key_Escape))

    mesh_progress.clock, mesh_progress.ON_SHOW = slow, show
    text = ""
    try:
        export.export_mesh_files(App.ActiveDocument, [s["body"]], "3MF", path)
    except export.ExportError as exc:
        text = str(exc)
    finally:
        mesh_progress.clock, mesh_progress.ON_SHOW = clock, None
    h.check("A: the window says what it does", s["shown"] and "Writing" in s["shown"][0], s["shown"])
    h.check("A: Esc stops it, in words", "stopped" in text, text)
    h.check("A: no file, no half file", os.listdir(folder()) == [], os.listdir(folder()))


def b_written():
    from fission180 import export, insert

    want = s["body"].Mesh
    for fmt, name in (("3MF", "a.3mf"), ("OBJ", "a.obj"), ("STL (Binary)", "a.stl")):
        path = os.path.join(folder(), name)
        export.export_mesh_files(App.ActiveDocument, [s["body"]], fmt, path)
        back = insert.read_mesh(path)
        h.check(
            "B: %s read back" % fmt,
            back.CountFacets == want.CountFacets
            and back.isSolid()
            and abs(back.Volume - want.Volume) < 1e-4 * want.Volume,
            (back.CountFacets, want.CountFacets, back.Volume, want.Volume),
        )


def c_reading():
    from fission180 import insert, progress_window

    made = []
    plain = progress_window.ProgressWindow

    class Seen(plain):
        def __init__(self, text, *args, **kwargs):
            super().__init__(text, *args, **kwargs)
            made.append((text, self))

    before, insert.READING_FROM = insert.READING_FROM, 1 << 20
    progress_window.ProgressWindow = Seen
    try:
        insert.read_mesh(os.path.join(folder(), "a.stl"))
    finally:
        insert.READING_FROM, progress_window.ProgressWindow = before, plain
    h.check("C: the window says the file is read", made and "Reading a.stl" in made[0][0], made)


def end():
    from PySide import QtWidgets

    left = [w.objectName() for w in QtWidgets.QApplication.topLevelWidgets()
            if w.isVisible() and "Fission180Reading" in w.objectName()]
    h.check("C: and is gone", not left, left)
    h.expect_no_errors("big mesh files")


h.run("mesh_big_files", [setup, a_stopped, b_written, c_reading, end], paced_by="state")
