# SPDX-License-Identifier: LGPL-2.1-or-later
"""Features of a design without history (gap G-64), only real input. A block 40 x 30 x 20, history
turned off from the design's menu. A fillet (3) on the top front edge and a hole (6, 8 deep) in the
top are baked into the body, and the browser's Features folder lists them.

A  "Fillet 1", "Hole 1" are listed under Features; a click on the fillet's row picks its face.
B  A double-click opens the Fillet dialog with 3 mm; 5 typed, OK: the body has the bigger round, one
   step, the list is as before. One undo, redo.
C  Edit Feature from the right-click menu, 8 typed, Cancel: nothing changed, nothing left behind.
D  The hole edited: 10 wide.  E  Delete on the fillet's row: the edge is sharp again, the row gone.
F  The block's own row has no Edit Feature; Dissolve takes it off the list, the body stays.

By hand: a round of radius r along 40 takes 40 r^2 (1 - pi / 4); a flat hole pi d^2 / 4 x 8."""

import math

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import direct_steps as d
from Fission180Tests.gui import extrudeface_steps as x
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import hole_steps as hs
from Fission180Tests.gui import timeline_input as t

V = App.Vector
s = {}


def round_(r):
    return 40 * r * r * (1 - math.pi / 4)


def bore(w):
    return math.pi * w * w / 4 * 8


def vol():
    return h.solid_volume()


def near(a, c, tol=1e-4):
    return abs(a - c) < tol


def steps():
    return [o.TypeId for o in d.solid_steps(h.body())]


def history_off():
    d.design_menu("Do Not Capture Design History")


def answer():
    d.answer_history(remove=True)


def fillet():
    d.wait_timeline()
    h.check("no history", d.is_direct())
    h.click_empty()
    h.fit()
    h.press("f")


def fillet_edge():
    h.click(V(20, 0, 20))


def fillet_three():
    p = b.blend_panel()
    if h.check("Fillet with the edge", p is not None and len(p.refs) == 1):
        b.type_into(p.radius.widget, "3")
    h.task_button("OK")


def hole():
    h.check("a round of 3", near(vol(), 24000 - round_(3)), vol())
    h.click_empty()
    h.fit()
    h.ribbon("Hole")


def hole_place():
    h.click(V(20, 18, 20))


def hole_sizes():
    p = hs.hole_panel()
    if h.check("Hole placed", p is not None and p.target is not None):
        b.choose(p.tap_type, "Simple")
        b.choose(p.drill_point, "Flat")
        hs.type_into(p.diameter.widget, "6")
        hs.type_into(p.depth.widget, "8")
    h.task_button("OK")


def a_listed():
    s["v"] = 24000 - round_(3) - bore(6)
    h.check("the part", near(vol(), s["v"]), (vol(), s["v"]))
    h.check("one frozen step", steps() == ["PartDesign::FeatureBase"], steps())
    names = t.labels()
    h.check("a Features folder", "Features" in names, names)


def a_click():
    names = t.children("Features")
    h.check("it lists the steps", names[-2:] == ["Fillet 1", "Hole 1"], names)
    s["block"] = names[0]
    t.click_row("Fillet 1")


def a_picked():
    picked = [(o.Object, list(o.SubElementNames)) for o in Gui.Selection.getSelectionEx()]
    face = picked[0][0].Shape.getElement(picked[0][1][0]) if picked and picked[0][1] else None
    kind = face.Surface.TypeId if face is not None else None
    h.check("a click picks the round's face", kind == "Part::GeomCylinder", picked)
    h.shot("A-features")
    t.double_click_row("Fillet 1")


def b_open():
    p = b.blend_panel()
    if not h.check("a double-click opens the Fillet dialog", p is not None):
        return
    h.check("with its radius and edge", near(p.radius.value(), 3) and len(p.refs) == 1, p.refs)
    b.type_into(p.radius.widget, "5")


def b_typed():
    h.check("the preview follows", near(vol(), 24000 - round_(5) - bore(6)), vol())
    h.task_button("OK")


def b_done():
    h.check("5 mm now", near(vol(), 24000 - round_(5) - bore(6)), vol())
    h.check("still one frozen step", steps() == ["PartDesign::FeatureBase"], steps())
    h.check("the list as before", t.children("Features")[-2:] == ["Fillet 1", "Hole 1"])
    t.undo()


def b_undone():
    h.check("one undo: 3 mm", near(vol(), s["v"]) and len(steps()) == 1, (vol(), steps()))
    t.redo()


def b_redone():
    s["v"] = 24000 - round_(5) - bore(6)
    h.check("redo: 5 mm", near(vol(), s["v"]), vol())


def c_menu():
    entries = [text for text, _on in t.row_menu_entries("Fillet 1")]
    h.check("its menu", entries[0] == "Edit Feature" and "Dissolve" in entries, entries)


def c_edit():
    t.row_menu("Fillet 1", "Edit Feature")


def c_type():
    p = b.blend_panel()
    if h.check("Edit Feature opens it", p is not None):
        b.type_into(p.radius.widget, "8")


def c_cancel():
    h.check("8 shows", near(vol(), 24000 - round_(8) - bore(6)), vol())
    h.task_button("Cancel")


def c_done():
    h.check("Cancel: as it was", near(vol(), s["v"]) and len(steps()) == 1, (vol(), steps()))
    left = [o.Name for o in App.ActiveDocument.Objects if "DeleteFace" in o.Name]
    h.check("nothing left behind", not left and not Gui.Control.activeDialog(), left)
    t.double_click_row("Hole 1")


def d_open():
    p = hs.hole_panel()
    if h.check("the hole's dialog", p is not None and near(p.diameter.value(), 6), p):
        hs.type_into(p.diameter.widget, "10")
    h.task_button("OK")


def d_done():
    s["v"] = 24000 - round_(5) - bore(10)
    h.check("the hole is 10 wide", near(vol(), s["v"]), (vol(), s["v"]))


def e_delete():
    t.row_menu("Fillet 1", "Delete")


def e_done():
    s["v"] = 24000 - bore(10)
    h.check("Delete: the edge is sharp again", near(vol(), s["v"]), (vol(), s["v"]))
    h.check("its row is gone", "Fillet 1" not in t.children("Features"), t.children("Features"))


def f_menu():
    entries = [text for text, _on in t.row_menu_entries(s["block"])]
    h.check("the block cannot be edited", "Edit Feature" not in entries, entries)


def f_dissolve():
    t.row_menu(s["block"], "Dissolve")


def f_done():
    names = t.children("Features")
    h.check("dissolved: off the list, the body stays", names == ["Hole 1"], names)
    h.check("same body", near(vol(), s["v"]), vol())


h.run(
    "direct_features_edit",
    [
        x.new_design("DirectFeatures"),
        *x.xy_block("block", (0, 0, 40, 30), 20, 24000.0, click=V(-12, -12, 0)),
        history_off,
        answer,
        fillet,
        fillet_edge,
        fillet_three,
        hole,
        hole_place,
        hole_sizes,
        a_listed,
        a_click,
        a_picked,
        b_open,
        b_typed,
        b_done,
        b_undone,
        b_redone,
        c_menu,
        c_edit,
        c_type,
        c_cancel,
        c_done,
        d_open,
        d_done,
        e_delete,
        e_done,
        f_menu,
        f_dissolve,
        f_done,
    ],
    paced_by="state",
)
