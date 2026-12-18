# SPDX-License-Identifier: LGPL-2.1-or-later
"""A step made with component A active on a body of component B is A's step (assembly
context, 0.1.0-beta.4.5.1). Only real input for what is tested.

Fusion makes every feature in the ACTIVE component's timeline, also one that changes a body
of another component; the body keeps its place. Before this, Fission 180 listed such a step
in B's timeline (A's did not show it) and a note on OK said so.

Setup (through the modules): A holds a 20 x 20 x 10 block, B (40 mm along X) a 30 x 30 x 10
block (9000 mm3). A is made active with its ring.

  F, click B's front top edge (the dialog moves to B's body), 1 mm, OK: A stays active, the
  fillet shows in A's timeline, no note; B's block is rounded; B's ring: the fillet is not
  in B's timeline; A's ring: it is back. The marker dragged before the fillet: B's block is
  whole again; to the end: rounded. Double-click the fillet: A stays active while it is
  edited, 2 mm, OK: still in A's timeline. Ctrl+Z: 1 mm again. Suppress Features from its
  menu: B whole; Unsuppress. Saved, closed, opened: A's ring shows it in A's timeline, B's
  not. Delete from its menu: gone, B whole; Ctrl+Z: back in A's timeline.
"""

import math
import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtWidgets

from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import book_components_steps as k
from Fission180Tests.gui import component_steps as cs
from Fission180Tests.gui import direct_steps as d
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import timeline_input as t

V = App.Vector
state = {}
B_BOX = 9000.0
FRONT_EDGE = V(55, -15, 10)
R1 = B_BOX - 30 * (1 - math.pi / 4)
R2 = B_BOX - 30 * 4 * (1 - math.pi / 4)


def panel():
    from fission180 import taskui

    return taskui.current()


def vol_b():
    return k.volume(k.doc().getObject(state["b"]))


def fillet():
    return k.doc().getObject(state["fillet"]) if state.get("fillet") else None


def fillet_title():
    f = fillet()
    if f is None:
        return None
    for item in t.tl().items():
        if item.name == f.Name:
            return item.display
    return None


def shown_titles():
    return t.titles()


def new_design():
    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("ComponentTimelineOwner")
    a = k.new_component("A")
    state["a"] = k.add_box(a, (0, -10, 20, 10), 10).Name
    part_b = k.new_component("B", at=(40, 0, 0))
    state["b"] = k.add_box(part_b, (0, -15, 30, 15), 10).Name
    k.settle_design()


def activate_a():
    h.check("B's block 9000", k.close(vol_b(), B_BOX), vol_b())
    cs.click_radio("A")


activate_a.done = lambda: k.active_label() == "A"
activate_a.done_what = "A is the active component"


def fillet_start():
    from fission180 import commands

    commands._TOLD["msg"] = None
    state["before"] = [o.Name for o in k.doc().Objects]
    Gui.Selection.clearSelection()
    h.fit()
    h.press("f")


fillet_start.done = lambda: panel() is not None
fillet_start.done_what = "the Fillet dialog is open"


def fillet_pick():
    h.click_edge(FRONT_EDGE)


def fillet_value():
    p = b.blend_panel()
    if h.check("the edge of B's block is picked (the dialog moved to B's body)", bool(p.refs)):
        h.check("on B's body", p.body is k.doc().getObject(state["b"]), p.body and p.body.Label)
        b.type_into(p.radius.widget, "1")


def fillet_ok():
    p = panel()
    if h.check("Fillet dialog open", p is not None):
        h.caught_up(p)
        h.check("A is active while the dialog is open", k.active_label() == "A", k.active_label())
        h.task_button("OK")


fillet_ok.done = lambda: panel() is None
fillet_ok.done_what = "the Fillet dialog closed"


def fillet_made():
    from fission180 import components

    new = [o for o in k.doc().Objects if o.Name not in state["before"]
           and o.TypeId == "PartDesign::Fillet"]
    if not h.check("one new fillet", len(new) == 1, [o.Name for o in new]):
        return
    state["fillet"] = new[0].Name
    f = fillet()
    h.check("B's block rounded 1 mm", k.close(vol_b(), R1), vol_b())
    h.check("the fillet is in B's body", f in k.doc().getObject(state["b"]).Group)
    h.check("A is still the active component", k.active_label() == "A", k.active_label())
    title = fillet_title()
    state["title"] = title
    h.check("the fillet shows in A's timeline", title in shown_titles(), (title, shown_titles()))
    h.check("listed under A", components.step_home(f) is k.part("A"),
            getattr(f, components.OWNER, ""))
    h.check("no note about another timeline", "not in the active component" not in d.told(),
            d.told())
    cs.click_radio("B")


fillet_made.done = lambda: k.active_label() == "B"
fillet_made.done_what = "B is the active component"


def b_hides_it():
    h.check("B's timeline does not show A's fillet", state["title"] not in shown_titles(),
            shown_titles())
    h.check("it is still in the whole design's list", state["title"] in t.tl().all_titles())
    note = cs.hidden_note()
    h.check("the note counts the steps B hides", bool(note), note)
    cs.click_radio("A")


b_hides_it.done = lambda: k.active_label() == "A"
b_hides_it.done_what = "A is the active component again"


def a_shows_it():
    h.check("A's timeline shows the fillet again", state["title"] in shown_titles(),
            shown_titles())
    t.drag_marker(before_title=state["title"])


a_shows_it.done = lambda: k.close(vol_b(), B_BOX)
a_shows_it.done_what = "the marker before the fillet (B's block whole)"


def rolled_back():
    h.check("marker before the fillet: B's block whole", k.close(vol_b(), B_BOX), vol_b())
    t.drag_marker(to_end=True)


rolled_back.done = lambda: k.close(vol_b(), R1)
rolled_back.done_what = "the marker at the end (B's block rounded)"


def edit_start():
    h.check("marker at the end: rounded again", k.close(vol_b(), R1), vol_b())
    t.double_click(state["title"])


edit_start.done = lambda: panel() is not None
edit_start.done_what = "the fillet is open for editing"


def edit_value():
    p = b.blend_panel()
    h.check("A stays active while A's step is edited", k.active_label() == "A", k.active_label())
    if h.check("editing the fillet", p is not None and p.body is k.doc().getObject(state["b"])):
        b.type_into(p.radius.widget, "2")


def edit_ok():
    p = panel()
    if h.check("edit dialog open", p is not None):
        h.caught_up(p)
        h.task_button("OK")


edit_ok.done = lambda: panel() is None
edit_ok.done_what = "the edit closed"


def edited():
    h.check("B's block rounded 2 mm", k.close(vol_b(), R2), vol_b())
    h.check("A is still active after the edit", k.active_label() == "A", k.active_label())
    h.check("still in A's timeline", state["title"] in shown_titles(), shown_titles())
    t.undo()


edited.done = lambda: k.close(vol_b(), R1)
edited.done_what = "Ctrl+Z undid the edit"


def undone_edit():
    h.check("Ctrl+Z: 1 mm again", k.close(vol_b(), R1), vol_b())
    h.check("Ctrl+Z: still in A's timeline", state["title"] in shown_titles(), shown_titles())
    t.menu(state["title"], "Suppress Features")


undone_edit.done = lambda: k.close(vol_b(), B_BOX)
undone_edit.done_what = "the fillet suppressed (B's block whole)"


def suppressed():
    h.check("suppressed: B's block whole", k.close(vol_b(), B_BOX), vol_b())
    h.check("suppressed: still in A's timeline", state["title"] in shown_titles())
    t.menu(state["title"], "Unsuppress Features")


suppressed.done = lambda: k.close(vol_b(), R1)
suppressed.done_what = "the fillet unsuppressed"


def save_close():
    h.check("unsuppressed: rounded", k.close(vol_b(), R1), vol_b())
    doc = k.doc()
    state["path"] = os.path.join(tempfile.mkdtemp(), "component_timeline_owner.FCStd")
    doc.saveAs(state["path"])
    App.closeDocument(doc.Name)


save_close.done = lambda: App.ActiveDocument is None or not any(
    d_.FileName == state.get("path") for d_ in App.listDocuments().values()
)
save_close.done_what = "the design closed"


def reopen():
    App.openDocument(state["path"])
    QtWidgets.QApplication.processEvents()


reopen.done = lambda: k.part("A") is not None and fillet() is not None
reopen.done_what = "the design opened again"


def reopened_a():
    h.check("reopened: B's block rounded", k.close(vol_b(), R1), vol_b())
    cs.click_radio("A")


reopened_a.done = lambda: k.active_label() == "A"
reopened_a.done_what = "A active after reopening"


def reopened_shows():
    state["title"] = fillet_title()
    h.check("reopened: A's timeline shows the fillet", state["title"] in shown_titles(),
            (state["title"], shown_titles()))
    cs.click_radio("B")


reopened_shows.done = lambda: k.active_label() == "B"
reopened_shows.done_what = "B active after reopening"


def reopened_b():
    h.check("reopened: B's timeline does not", state["title"] not in shown_titles(),
            shown_titles())
    cs.click_radio("A")


reopened_b.done = lambda: k.active_label() == "A"
reopened_b.done_what = "A active again"


def delete_it():
    t.menu(state["title"], "Delete")


delete_it.done = lambda: fillet() is None
delete_it.done_what = "the fillet deleted"


def deleted():
    h.check("deleted: B's block whole", k.close(vol_b(), B_BOX), vol_b())
    h.check("deleted: gone from the timeline", state["title"] not in t.tl().all_titles())
    t.undo()


deleted.done = lambda: fillet() is not None
deleted.done_what = "Ctrl+Z brought the fillet back"


def delete_undone():
    h.check("Ctrl+Z: rounded again", k.close(vol_b(), R1), vol_b())
    h.check("Ctrl+Z: back in A's timeline", fillet_title() in shown_titles(), shown_titles())
    k.no_empty_invalid_bodies()


steps = [
    new_design,
    activate_a,
    fillet_start,
    fillet_pick,
    fillet_value,
    fillet_ok,
    fillet_made,
    b_hides_it,
    a_shows_it,
    rolled_back,
    edit_start,
    edit_value,
    edit_ok,
    edited,
    undone_edit,
    suppressed,
    save_close,
    reopen,
    reopened_a,
    reopened_shows,
    reopened_b,
    delete_it,
    deleted,
    delete_undone,
]

h.run("component_timeline_owner", steps, paced_by="state")
