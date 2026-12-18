# SPDX-License-Identifier: LGPL-2.1-or-later
"""A part inside a pasted copy of a subassembly moves on its own (0.1.0-beta.4.5.1). Only
real input for what is tested.

Fusion: every occurrence of a subassembly is flexible: a part inside one copy can be moved
without the others. Before this, Fission 180 refused ("move Bolt in the original").

Setup (through the modules, as book_components2_structure): "Stator" holds "Housing" (a
40 x 30 x 10 block) and "Bolt" (a cylinder, radius 3, height 15, at x 10, y 10).

  The Stator's row, Ctrl+C, Ctrl+V: Move/Copy opens on "Stator:2"; X 100, OK.
  M, Move Object Components, a click on the copy's bolt: the copy's Bolt is picked (no
  refusal); Y 20, OK: only the copy's Bolt moved (the original's Bolt and the copy's
  Housing stayed). Ctrl+Z: back; Ctrl+Y: moved again. The original's Bolt moved 5 mm
  along Y (its Placement): the copy's Bolt follows, keeping its own 20 mm. Saved, closed,
  opened: the copy's Bolt is where it was.
"""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import book_components_steps as k
from Fission180Tests.gui import component2_steps as c
from Fission180Tests.gui import harness as h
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
    App.newDocument("ComponentCopyPartMove")
    stator = k.new_component("Stator")
    housing = k.new_component("Housing", parent=stator)
    k.add_box(housing, (0, 0, 40, 30), 10)
    bolt = k.new_component("Bolt", parent=stator)
    k.add_cylinder(bolt, (10, 10), 3, 15)
    state["bolt"] = bolt.Name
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


def pasted():
    k.box_is("the copy's Bolt stands 100 mm along X", copy_row("Bolt"), COPY_BOLT)
    k.box_is("the copy's Housing", copy_row("Housing"), COPY_HOUSING)
    h.click_empty()
    h.fit()
    h.press("m")


pasted.done = lambda: c.panel() is not None
pasted.done_what = "the Move dialog is open"


def move_components():
    p = c.panel()
    if p is not None and getattr(p, "object_type", "") != "components":
        c.choose(p.move_object, "Components", closes=True)


move_components.done = lambda: c.component_panel() is not None
move_components.done_what = "Move Object reads Components"


def click_copy_bolt():
    h.click(V(110, 10, 15))  # the copy's bolt, its top


click_copy_bolt.done = lambda: bool(
    c.component_panel() is not None and c.component_panel().options.get("components")
)
click_copy_bolt.done_what = "a component is picked"


def picked():
    p = c.component_panel()
    if not h.check("component Move open", p is not None):
        return
    got = list(p.options.get("components") or [])
    h.check("the copy's Bolt is picked", got == [copy_row("Bolt")], [x.Label for x in got])
    text = p.message.text() + " " + p.info.text()
    h.check("no refusal", "in the original" not in text, text)
    c.type_value(p, "dy", "20")


def move_ok():
    p = c.component_panel()
    if p is not None:
        h.caught_up(p)
    h.task_button("OK")


move_ok.done = lambda: c.panel() is None
move_ok.done_what = "Move closed on OK"


def moved():
    k.box_is("the copy's Bolt moved 20 mm along Y", copy_row("Bolt"), MOVED_BOLT)
    k.box_is("the original's Bolt stayed", k.part("Bolt"), ORIGINAL_BOLT)
    k.box_is("the copy's Housing stayed", copy_row("Housing"), COPY_HOUSING)
    t.undo()


moved.done = lambda: near_box(copy_row("Bolt"), COPY_BOLT)
moved.done_what = "Ctrl+Z put the copy's Bolt back"


def undone():
    k.box_is("Ctrl+Z: the copy's Bolt back", copy_row("Bolt"), COPY_BOLT)
    t.redo()


undone.done = lambda: near_box(copy_row("Bolt"), MOVED_BOLT)
undone.done_what = "Ctrl+Y moved it again"


def original_moves():
    k.box_is("Ctrl+Y: moved again", copy_row("Bolt"), MOVED_BOLT)
    bolt = k.doc().getObject(state["bolt"])
    bolt.Placement = App.Placement(V(0, 5, 0), App.Rotation())
    k.doc().recompute()


def followed():
    k.box_is("the original's Bolt moved 5 mm", k.part("Bolt"), [7, 12, 0, 13, 18, 15])
    k.box_is("the copy's Bolt follows, keeping its own move", copy_row("Bolt"),
             [107, 32, 0, 113, 38, 15])
    k.box_is("the copy's Housing still stayed", copy_row("Housing"), COPY_HOUSING)
    state["path"] = os.path.join(tempfile.mkdtemp(), "component_copy_part_move.FCStd")
    k.doc().saveAs(state["path"])
    App.closeDocument(k.doc().Name)


followed.done = lambda: App.ActiveDocument is None
followed.done_what = "the design closed"


def reopen():
    App.openDocument(state["path"])
    Gui.activateWorkbench("Fission180Workbench")
    h.fit()


reopen.done = lambda: copy_row("Bolt") is not None
reopen.done_what = "the design opened again"


def reopened():
    k.box_is("reopened: the copy's Bolt where it was", copy_row("Bolt"),
             [107, 32, 0, 113, 38, 15])
    k.box_is("reopened: the original's Bolt", k.part("Bolt"), [7, 12, 0, 13, 18, 15])
    k.no_empty_invalid_bodies()


steps = [
    new_design,
    select_stator,
    copy_it,
    paste_it,
    paste_along_x,
    paste_ok,
    pasted,
    move_components,
    click_copy_bolt,
    picked,
    move_ok,
    moved,
    undone,
    original_moves,
    followed,
    reopen,
    reopened,
]

h.run("component_copy_part_move", steps, paced_by="state")
