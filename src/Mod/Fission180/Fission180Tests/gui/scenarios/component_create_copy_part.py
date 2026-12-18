# SPDX-License-Identifier: LGPL-2.1-or-later
"""A part inside a copy of a subassembly made with Move/Copy > Create Copy (not pasted) is
moved and jointed on its own, as in Fusion where every occurrence of a subassembly is flexible
(bug hunt round 7, 2026-12-18). Create Copy and Duplicate With Joints make the copy the way a
paste does (instances.make_instance with no pattern), so round 6's rule covers them; this
scenario proves it for Create Copy with real input. Before round 6 a click on the copy's part
in the Joint dialog took the whole copy.

Setup (through the modules): "Stator" holds "Housing" (a 40 x 30 x 10 block) and "Bolt" (a
cylinder, radius 3, height 15, at x 10, y 10); "Plate" (40 x 40 x 5 at x 0..40, y 60..100).

  The Stator's row, M, Create Copy ticked, X 100, OK: "Stator:2" at x 100, the Stator stayed.
  M, a click on the copy's Bolt: the copy's Bolt is picked (no refusal); Y 20, OK: only it
  moved. Ctrl+Z.
  J, a click on the copy's Bolt top, a click on the Plate's top centre: the copy's Bolt lands
  upside down on the Plate; the copy's Housing and the original's Bolt stay. OK: one joint,
  its first part the copy's Bolt. Ctrl+Z / Ctrl+Y. Saved, closed, opened: the same.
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
    App.newDocument("ComponentCreateCopyPart")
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


def move_it():
    h.press("m")


move_it.done = lambda: c.panel() is not None
move_it.done_what = "the Move dialog is open"


def move_components():
    p = c.panel()
    if p is not None and getattr(p, "object_type", "") != "components":
        c.choose(p.move_object, "Components", closes=True)


move_components.done = lambda: c.component_panel() is not None
move_components.done_what = "Move Object reads Components"


def create_copy():
    from Fission180Tests.gui import bodies_steps as bs

    p = c.component_panel()
    h.check("the Stator is picked", p is not None and list(p.options.get("components") or []) == [k.part("Stator")],
            p and [x.Label for x in p.options.get("components") or []])
    if p is not None and not p.copy.isChecked():
        bs.toggle(p.copy)


def copy_along_x():
    p = c.component_panel()
    h.check("Create Copy on", p is not None and p.copy.isChecked())
    c.type_value(p, "dx", "100")


def copy_ok():
    p = c.component_panel()
    if p is not None:
        h.caught_up(p)
    h.task_button("OK")


copy_ok.done = lambda: c.panel() is None
copy_ok.done_what = "Move closed"


def copied():
    h.check("a copy Stator:2", k.part("Stator:2") is not None, k.labels())
    k.box_is("the copy's Bolt stands 100 mm along X", copy_row("Bolt"), COPY_BOLT)
    k.box_is("the Stator's Bolt stayed", k.part("Bolt"), ORIGINAL_BOLT)
    h.click_empty()
    h.fit()
    h.press("m")


copied.done = lambda: c.panel() is not None
copied.done_what = "the Move dialog is open"


def click_copy_bolt():
    h.click(V(110, 10, 15))


click_copy_bolt.done = lambda: bool(
    c.component_panel() is not None and c.component_panel().options.get("components")
)
click_copy_bolt.done_what = "a component is picked"


def bolt_picked():
    p = c.component_panel()
    got = list(p.options.get("components") or []) if p is not None else []
    h.check("the copy's Bolt is picked on its own", got == [copy_row("Bolt")], [x.Label for x in got])
    text = (p.message.text() + " " + p.info.text()) if p is not None else ""
    h.check("no refusal", "in the original" not in text, text)
    c.type_value(p, "dy", "20")


def bolt_ok():
    p = c.component_panel()
    if p is not None:
        h.caught_up(p)
    h.task_button("OK")


bolt_ok.done = lambda: c.panel() is None
bolt_ok.done_what = "Move closed"


def bolt_moved():
    k.box_is("only the copy's Bolt moved 20 along Y", copy_row("Bolt"), [107, 27, 0, 113, 33, 15])
    k.box_is("the copy's Housing stayed", copy_row("Housing"), COPY_HOUSING)
    k.box_is("the Stator's Bolt stayed", k.part("Bolt"), ORIGINAL_BOLT)
    t.ctrl("z")


def bolt_back():
    h.wait_for(lambda: near_box(copy_row("Bolt"), COPY_BOLT, 1e-3), "the copy's Bolt back")
    j.press_j()


ON_PLATE = [17, 77, 5, 23, 83, 20]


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
    path = os.path.join(tempfile.mkdtemp(), "create_copy_part.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    App.openDocument(path)
    App.ActiveDocument.recompute()


def reopened():
    h.check("reopened: the joint", len(j.joint_list()) == 1, j.joint_list())
    k.box_is("reopened: the copy's Bolt on the Plate", copy_row("Bolt"), ON_PLATE, 1e-3)
    k.box_is("reopened: the original's Bolt", k.part("Bolt"), ORIGINAL_BOLT, 1e-3)


steps = [new_design, select_stator, move_it, move_components, create_copy, copy_along_x, copy_ok,
         copied, move_components, click_copy_bolt, bolt_picked, bolt_ok, bolt_moved, bolt_back,
         pick_copy_bolt, pick_plate, landed, made, undone, redone, reopen, reopened]
h.run("component_create_copy_part", steps, paced_by="state")
