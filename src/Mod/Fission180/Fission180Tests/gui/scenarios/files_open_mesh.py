# SPDX-License-Identifier: LGPL-2.1-or-later
"""Open an STL, OBJ or 3MF file from Home or File > Open (insert / export hunt, 2026-12-18).
Fusion opens an uploaded STL or OBJ as a design holding the mesh; Fission 180 refused them
("Fission 180 opens designs (.FCStd), STEP (.step, .stp) and IGES (.iges, .igs) files, not
.stl"). Now each opens as a new, unsaved design named after the file, with one mesh body,
made as Insert Mesh makes it: one "Insert Mesh" step in the timeline.

Fixtures: box_20x10x5.stl / .obj (a 20 x 10 x 5 box, 1000 mm3, 12 triangles), and a 3MF of
the same box written by Fission 180's own Export in inches (it says unit="inch").
The system's Open dialog is the only stand-in (exchange_ui.OPEN_PICKER). Real input:

A  Home > Open... with the STL: a new design "box_20x10x5", not saved, one mesh body of 12
   triangles, 20 x 10 x 5 mm, the timeline shows one step, Insert Mesh 1 (shown by the
   body's name, as after Insert Mesh); no pop-up.
B  Double-click "Insert Mesh 1" in the timeline: the Insert Mesh dialog edits it (Unit Type
   Millimeter); Cancel.
C  Ctrl+O with the OBJ: another new design, its mesh body 20 x 10 x 5.
D  Ctrl+O with the inch 3MF: Unit Type Inch, the body back at 20 x 10 x 5 mm.
E  Ctrl+O with a text file: refused, saying which files are taken; no new design.
"""

import os
import shutil

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import exchange_steps as x
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import insert_steps as i
from Fission180Tests.gui import widget_input as w

OUT = os.path.join(i.OUT, "files_open_mesh")
s = {}


def mesh_bodies():
    from fission180 import insert

    doc = App.ActiveDocument
    return insert.mesh_bodies(doc) if doc is not None else []


def size_of(obj):
    box = obj.Mesh.BoundBox
    return (round(box.XLength, 3), round(box.YLength, 3), round(box.ZLength, 3))


def opened(before):
    def done():
        new = set(App.listDocuments()) - before
        return bool(new) and App.ActiveDocument is not None and App.ActiveDocument.Name in new

    return done


def setup():
    from fission180 import export, home_ui, insert

    os.makedirs(OUT, exist_ok=True)
    for name in os.listdir(OUT):
        os.remove(os.path.join(OUT, name))
    for ext in ("stl", "obj"):
        shutil.copyfile(i.fixture("box_20x10x5.%s" % ext), os.path.join(OUT, "box_20x10x5.%s" % ext))
    # an inch 3MF of the same box, written by Fission 180's Export
    tmp = App.newDocument("MakeInch")
    obj = insert.make_mesh_body(tmp, insert.read_mesh(i.fixture("box_20x10x5.stl")), "")
    tmp.recompute()
    s["3mf"] = export.export_mesh_files(
        tmp, [obj], "3MF", os.path.join(OUT, "inch_box.3mf"), unit="Inch"
    )[0][0]
    App.closeDocument(tmp.Name)
    with open(os.path.join(OUT, "notes.txt"), "w") as handle:
        handle.write("not a design")
    Gui.activateWorkbench("Fission180Workbench")
    home_ui.show()
    h.check("set-up: an inch 3MF", insert.mesh_file_unit(s["3mf"]) == "Inch")


setup.done = lambda: __import__("fission180.home_ui").home_ui.view() is not None
setup.done_what = "Home to show"


# -- A --------------------------------------------------------------------------------------------
def a_open():
    from fission180 import home_ui

    x.use_open_file(os.path.join(OUT, "box_20x10x5.stl"))
    s["before"] = set(App.listDocuments())
    a_open.done = opened(s["before"])
    w.click(home_ui.view().open_button)


a_open.done_what = "a new design from the STL"


def a_check():
    doc = App.ActiveDocument
    h.check("A named after the file", doc is not None and doc.Label == "box_20x10x5", doc and doc.Label)
    h.check("A not saved yet (Ctrl+S asks where)", doc is not None and not doc.FileName)
    found = mesh_bodies()
    h.check("A one mesh body", len(found) == 1, [o.Label for o in found])
    if found:
        h.check("A 12 triangles", found[0].Mesh.CountFacets == 12, found[0].Mesh.CountFacets)
        h.check("A 20 x 10 x 5 mm", size_of(found[0]) == (20.0, 10.0, 5.0), size_of(found[0]))
    titles = i.timeline_titles()
    h.check("A the timeline: one step (named after the body)", titles == ["box_20x10x5"], titles)
    if found:
        kind = i.timeline_kind_title(found[0])
        h.check("A it is Insert Mesh 1", kind == "Insert Mesh 1", kind)
    h.check("A no pop-up", not h.popups(), h.popups())
    h.fit()
    h.shot("A-stl")


# -- B --------------------------------------------------------------------------------------------
def b_edit():
    from Fission180Tests.gui import bodies_steps as bs

    found = mesh_bodies()
    if h.check("B a mesh body to edit", len(found) == 1):
        bs.timeline_double_click(found[0])


b_edit.done = lambda: i.panel() is not None
b_edit.done_what = "the Insert Mesh dialog"


def b_check():
    p = i.panel()
    h.check("B the Insert Mesh dialog edits it", p is not None and getattr(p, "editing", False), p)
    if p is not None:
        h.check("B Unit Type Millimeter", p.unit.currentText() == "Millimeter", p.unit.currentText())


def b_cancel():
    h.task_button("Cancel")


b_cancel.done = lambda: i.panel() is None
b_cancel.done_what = "the dialog closed"


# -- C / D ----------------------------------------------------------------------------------------
def ctrl_o(path, key):
    def step():
        x.use_open_file(path)
        s[key] = set(App.listDocuments())
        step.done = opened(s[key])
        h.press(QtCore.Qt.Key_O, QtCore.Qt.ControlModifier)

    step.done_what = "a new design from %s" % os.path.basename(path)
    return step


def c_check():
    found = mesh_bodies()
    doc = App.ActiveDocument
    h.check("C a new design from the OBJ", doc is not None and doc.Label == "box_20x10x5", doc and doc.Label)
    h.check(
        "C its mesh body 20 x 10 x 5",
        len(found) == 1 and size_of(found[0]) == (20.0, 10.0, 5.0),
        [size_of(o) for o in found],
    )


def d_check():
    found = mesh_bodies()
    doc = App.ActiveDocument
    h.check("D a new design from the 3MF", doc is not None and doc.Label == "inch_box", doc and doc.Label)
    h.check(
        "D Unit Type Inch (the 3MF says so)",
        len(found) == 1 and found[0].UnitType == "Inch",
        [getattr(o, "UnitType", None) for o in found],
    )
    h.check(
        "D back at 20 x 10 x 5 mm",
        len(found) == 1 and size_of(found[0]) == (20.0, 10.0, 5.0),
        [size_of(o) for o in found],
    )
    h.shot("D-3mf")


# -- E --------------------------------------------------------------------------------------------
def e_open():
    x.use_open_file(os.path.join(OUT, "notes.txt"))
    s["e"] = set(App.listDocuments())
    h.press(QtCore.Qt.Key_O, QtCore.Qt.ControlModifier)


e_open.done = lambda: ".txt" in x.told()
e_open.done_what = "the refusal"


def e_check():
    h.check("E no new design", set(App.listDocuments()) == s["e"], set(App.listDocuments()) - s["e"])
    h.check("E it says meshes are taken", ".stl" in x.told() and "STEP" in x.told(), x.told())
    x.use_open_file(None)


h.run(
    "files_open_mesh",
    [
        setup,
        a_open,
        a_check,
        b_edit,
        b_check,
        b_cancel,
        ctrl_o(os.path.join(OUT, "box_20x10x5.obj"), "c"),
        c_check,
        ctrl_o(os.path.join(OUT, "inch_box.3mf"), "d"),
        d_check,
        e_open,
        e_check,
    ],
    paced_by="state",
)
