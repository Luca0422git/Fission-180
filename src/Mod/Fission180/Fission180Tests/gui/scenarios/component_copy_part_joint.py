# SPDX-License-Identifier: LGPL-2.1-or-later
"""A part inside a pasted copy of a subassembly is jointed on its own (bug hunt round 6,
2026-12-18; known-issues "Components": it could be moved on its own, not jointed). Only real
input for what is tested.

Fusion: every occurrence of a subassembly is flexible: a part inside one copy can be moved
without the others. Before this, Fission 180 refused ("move Bolt in the original").

Fusion: every occurrence of a subassembly is flexible: a part inside one copy is a part of
its own, for Move and for joints. Before this a click on it in the Joint dialog took the
whole copy.

Setup (through the modules, as component_copy_part_move): "Stator" holds "Housing" (a
40 x 30 x 10 block) and "Bolt" (a cylinder, radius 3, height 15, at x 10, y 10); "Plate"
(40 x 40 x 5 at x 0..40, y 60..100) at the root.

  The Stator's row, Ctrl+C, Ctrl+V, X 100, OK: "Stator:2".
  J, a click on the copy's Bolt top, a click on the Plate's top centre: the copy's Bolt (not
  the whole copy) lands upside down on the Plate, centred on (20, 80); the copy's Housing and
  the original's Bolt stay. OK: one joint, its first part the copy's Bolt.
  Ctrl+Z: the copy's Bolt back in the copy, no joint; Ctrl+Y: back on the Plate.
  Saved, closed, opened: the joint and the copy's Bolt on the Plate.
"""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import book_components_steps as k
from Fission180Tests.gui import component2_steps as c
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import joints_steps as j
from Fission180Tests.gui import timeline_input as t

V = App.Vector
state = {}
ORIGINAL_BOLT = [7, 7, 0, 13, 13, 15]
COPY_BOLT = [107, 7, 0, 113, 13, 15]
MOVED_BOLT = [107, 27, 0, 113, 33, 15]
COPY_HOUSING = [100, 0, 0, 140, 30, 10]


def rows(part):
    from fission180 import components

    return {x.Label: x for x in part.Group if components.is_component(x)}


def copy_row(label):
    copy = k.part("Stator:2")
    return rows(copy).get(label) if copy is not None else None


def near_box(obj, want, tol=1e-4):
    if obj is None:
        return False
    got = k.box(obj)
    return all(abs(a - b) <= tol for a, b in zip(got, want))


def new_design():
    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("ComponentCopyPartJoint")
    stator = k.new_component("Stator")
    housing = k.new_component("Housing", parent=stator)
    k.add_box(housing, (0, 0, 40, 30), 10)
    bolt = k.new_component("Bolt", parent=stator)
    k.add_cylinder(bolt, (10, 10), 3, 15)
    state["bolt"] = bolt.Name
    plate = k.new_component("Plate")
    k.add_box(plate, (0, 60, 40, 100), 5)
    k.settle_design()


def select_stator():
    h.click_empty()
    t.click_row("Stator")


def copy_it():
    t.ctrl("c")


def paste_it():
    t.ctrl("v")


paste_it.done = lambda: c.component_panel() is not None
paste_it.done_what = "Move/Copy opened on the paste"


def paste_along_x():
    p = c.component_panel()
    if h.check("Move/Copy open on Stator:2", p is not None and k.part("Stator:2") is not None,
               k.labels()):
        c.type_value(p, "dx", "100")


def paste_ok():
    p = c.component_panel()
    if p is not None:
        h.caught_up(p)
    h.task_button("OK")


paste_ok.done = lambda: c.panel() is None
paste_ok.done_what = "Move/Copy closed"


ON_PLATE = [17, 77, 5, 23, 83, 20]


def pasted():
    k.box_is("the copy's Bolt stands 100 mm along X", copy_row("Bolt"), COPY_BOLT)
    j.press_j()


def pick_copy_bolt():
    h.click(V(110, 10, 15))  # the copy's bolt, its top


def pick_plate():
    h.click(V(20, 80, 5))  # the plate's top, its centre


def landed():
    h.wait_for(lambda: near_box(copy_row("Bolt"), ON_PLATE, 1e-3), "the copy's Bolt on the Plate")
    k.box_is("the copy's Bolt lands on the Plate", copy_row("Bolt"), ON_PLATE, 1e-3)
    k.box_is("the copy's Housing stayed", copy_row("Housing"), COPY_HOUSING)
    k.box_is("the original's Bolt stayed", k.part("Bolt"), ORIGINAL_BOLT)
    s_count = len(j.joint_list())
    state["joints"] = s_count
    j.ok()


def made():
    js = j.joint_list()
    h.check("one joint", len(js) == 1, [x.Label for x in js])
    if js:
        h.check("its first part is the copy's Bolt", j.joints_module().part1(js[0]) is copy_row("Bolt"),
                getattr(j.joints_module().part1(js[0]), "Label", None))
    state["undo"] = len(App.ActiveDocument.UndoNames)
    t.ctrl("z")


def undone():
    h.wait_for(lambda: near_box(copy_row("Bolt"), COPY_BOLT, 1e-3), "the copy's Bolt back")
    h.check("Ctrl+Z: no joint", j.joint_list() == [], j.joint_list())
    k.box_is("Ctrl+Z: the copy's Bolt back in the copy", copy_row("Bolt"), COPY_BOLT, 1e-3)
    t.ctrl("y")


def redone():
    h.wait_for(lambda: near_box(copy_row("Bolt"), ON_PLATE, 1e-3), "the copy's Bolt on the Plate again")
    h.check("Ctrl+Y: the joint is back", len(j.joint_list()) == 1)


def reopen():
    doc = App.ActiveDocument
    path = os.path.join(tempfile.mkdtemp(), "copy_part_joint.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    App.openDocument(path)
    App.ActiveDocument.recompute()


def reopened():
    h.check("reopened: the joint", len(j.joint_list()) == 1, j.joint_list())
    k.box_is("reopened: the copy's Bolt on the Plate", copy_row("Bolt"), ON_PLATE, 1e-3)
    k.box_is("reopened: the original's Bolt", k.part("Bolt"), ORIGINAL_BOLT, 1e-3)


steps = [new_design, select_stator, copy_it, paste_it, paste_along_x, paste_ok, pasted,
         pick_copy_bolt, pick_plate, landed, made, undone, redone, reopen, reopened]
h.run("component_copy_part_joint", steps, paced_by="state")
