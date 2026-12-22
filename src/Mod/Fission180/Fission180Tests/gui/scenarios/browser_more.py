# SPDX-License-Identifier: LGPL-2.1-or-later
"""The right-click entries of the browser, the timeline and the 3D view that came with the
parity round of 2026-12-22. Only real input: right-click menus, clicks in the 3D view, keys.

A component Wall (a tall block at x 100) and, at the root, a plate with a round post on it.
  C1 Right-click the plate's body > Cut, right-click Wall > Paste: the body is in Wall, where it
     stood. Undo puts it back.
  R1 Right-click the post's sketch > Redefine Sketch Plane: the dialog waits; a click on the
     plate's side puts the sketch there and the post follows, one undo step; Undo: back on top.
  R2 The same from the sketch's step in the timeline; Esc: nothing changed, no undo step.
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import book_components_steps as k
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import timeline_input as t

s = {}


def near(a, b, tol=1e-4):
    return abs(a - b) < tol


def undo_count():
    return k.doc().UndoCount


def setup():
    Gui.runCommand("Std_New")
    doc = App.ActiveDocument
    doc.openTransaction("setup")
    wall = k.new_component("Wall", at=(100, 0, 0))
    k.add_box(wall, (0, 0, 10, 30), 50).Label = "Tall"
    plate = k.add_box(None, (0, 0, 40, 30), 10)
    plate.Label = "Plate"
    top = plate.Tip
    from fission180 import extrude, sketch_ui

    face = [
        "Face%d" % n
        for n, f in enumerate(top.Shape.Faces, 1)
        if near(f.BoundBox.ZMin, 10) and near(f.BoundBox.ZMax, 10)
    ][0]
    sketch = sketch_ui.create_sketch(plate, (top, face))
    import Part

    sketch.Label = "Round"
    sketch.addGeometry(Part.Circle(App.Vector(20, 15, 0), App.Vector(0, 0, 1), 4))
    doc.recompute()
    spot = sketch.Placement.multVec(App.Vector(20, 15, 0))
    areas = [n for n, f in extrude.regions(sketch) if f.isInside(spot, 1e-6, True)]
    extrude.make(plate, [(sketch, areas[0])], {"distance": 6.0, "operation": "join"})
    doc.recompute()
    doc.commitTransaction()
    k.settle_design()
    s["plate"], s["round"] = plate.Name, sketch.Name
    h.fit()


def plate():
    return k.doc().getObject(s["plate"])


def round_sketch():
    return k.doc().getObject(s["round"])


# -- Cut ---------------------------------------------------------------------------------------
def c1_cut():
    s["undo"] = undo_count()
    s["box"] = str(k.box(plate()))
    t.row_menu("Plate", "Cut")


def c1_paste():
    h.check("C1 cut alone changes nothing", undo_count() == s["undo"])
    t.row_menu("Wall", "Paste")


def c1_done():
    h.check("C1 the body is in Wall", k.container_label(plate()) == "Wall", k.container_label(plate()))
    h.check("C1 it stands where it stood", str(k.box(plate())) == s["box"], k.box(plate()))
    h.check("C1 one undo step", undo_count() == s["undo"] + 1, (s["undo"], undo_count()))
    entries = [e for e, _ok in t.row_menu_entries("Wall")]
    h.check("C1 a cut pastes once", "Paste" not in entries, entries)
    t.undo()


def c1_undone():
    h.check("C1 Undo: back at the root", k.container_label(plate()) != "Wall")


# -- Redefine Sketch Plane ---------------------------------------------------------------------
def r1_menu():
    s["undo"] = undo_count()
    t.row_menu("Round", "Redefine Sketch Plane")


def r1_click():
    h.check("R1 the dialog waits for a plane", t.dialog_open())
    h.shot("R1-waiting")
    h.click(k.face_point(plate(), (1, 0, 0)))


def r1_done():
    box = plate().Shape.BoundBox
    h.check("R1 the post stands on the side", near(box.XMax, 46), box)
    h.check("R1 ... and is gone from the top", box.ZMax < 19.01, box)  # (15 up the side, r 4)
    h.check("R1 the dialog closed", not t.dialog_open())
    h.check("R1 one undo step", undo_count() == s["undo"] + 1, (s["undo"], undo_count()))
    h.shot("R1-on-the-side")
    t.undo()


def r1_undone():
    h.check("R1 Undo: on the top again", near(plate().Shape.BoundBox.ZMax, 16))


def r2_timeline():
    s["undo"] = undo_count()
    t.menu("Round", "Redefine Sketch Plane")


def r2_escape():
    h.check("R2 the timeline's menu starts it too", t.dialog_open())
    h.keyboard(QtCore.Qt.Key_Escape)


def r2_done():
    h.check("R2 Esc: the dialog closed", not t.dialog_open())
    h.check("R2 Esc: no undo step", undo_count() == s["undo"], (s["undo"], undo_count()))
    h.check("R2 Esc: the post still on top", near(plate().Shape.BoundBox.ZMax, 16))
    t.no_popups("R2")


STEPS = [
    setup,
    c1_cut,
    c1_paste,
    c1_done,
    c1_undone,
    r1_menu,
    r1_click,
    r1_done,
    r1_undone,
    r2_timeline,
    r2_escape,
    r2_done,
]

h.run("browser_more", STEPS, paced_by="state")
