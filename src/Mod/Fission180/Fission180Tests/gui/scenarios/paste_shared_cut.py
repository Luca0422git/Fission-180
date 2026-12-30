# SPDX-License-Identifier: LGPL-2.1-or-later
"""Paste New of a component that a cut of ANOTHER component goes through (found 2026-12-30).

Holder stands turned, away from 0. Its Block (20 x 20 x 10) has a square hole of 6 x 6 cut from its top, and the cut
goes through Lid's plate (20 x 20 x 2) as well: 800 - 72 = 728.
  A  Lid's row: Ctrl+C, Paste New in its menu: Move opens on the copy. It lies where Lid lies and has the hole; no word
     about a difference; no solid is shown that belongs to no component. Z Distance 40, OK.
  B  Compute All: the copy has its hole still, at its new place. Ctrl+Z twice takes it away again.
  C  The same with Paste New told to go wrong (the copy does not remember where Block stood, and is computed): the note
     at the pointer names both components and the body to look at. Esc takes the copy away.
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import component2_steps as c
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import timeline_input as t

V = App.Vector
state = {}


def setup():
    from fission180 import components, timeline_ops

    from Fission180Tests.headless import paste_new_check as made_up

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("SharedCut")
    components.keep_root_origin(doc)
    holder = components.new_component(doc, "Holder")
    holder.Placement = App.Placement(V(0, 70, 5), App.Rotation(V(0, 0, 1), 90))
    block = made_up._box(doc, holder, "Block", (20, 20, 10), (3, 0, 0))
    doc.recompute()
    part = components.new_component(doc, "Lid")
    lid = components.new_body_in(doc, part, "LidBody")
    lid.Placement = block.getGlobalPlacement().multiply(App.Placement(V(0, 0, 10), App.Rotation()))
    plate = lid.newObject("PartDesign::AdditiveBox", "LidBox")
    plate.Length, plate.Width, plate.Height = 20, 20, 2
    doc.recompute()
    made_up._shared("a cut", doc, block, lid)
    timeline_ops.settle(doc)
    components.set_active(None, doc)
    doc.clearUndos()
    state["names"] = {o.Name for o in doc.Objects}
    h.fit()
    h.check("the cut goes through Lid", c.close(c.volume(c.part("Lid")), 728), c.volume(c.part("Lid")))


def select():
    t.click_row("Lid")


def copy():
    h.press(QtCore.Qt.Key_C, QtCore.Qt.ControlModifier)
    state["told"] = QtWidgets.QToolTip.text()


def paste():
    t.row_menu("Lid", "Paste New")


paste.done = lambda: c.component_panel() is not None
paste.done_what = "Move/Copy opened on the paste"


def bounds(part):
    from fission180 import components

    box = [b for b in components.bodies_in(c.doc(), part)][0].Shape.BoundBox
    return [round(v, 4) + 0.0 for v in (box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax)]


def loose():
    """Solids in the view that stand in no component (what is new since the design was made)."""
    from fission180 import bodies, components

    return [
        o.Label
        for o in c.doc().Objects
        if o.Name not in state["names"]
        and getattr(getattr(o, "Shape", None), "Solids", None)
        and o.getParentGeoFeatureGroup() is None
        and o.ViewObject.Visibility
        and not (bodies.is_body(o) or components.is_component(o))
    ]


def a_pasted():
    new = c.part("Lid (1)")
    if not h.check("an independent Lid (1)", new is not None, c.labels()):
        return
    h.check("it has the hole", c.close(c.volume(new), 728), c.volume(new))
    h.check("it lies where Lid lies", bounds(new) == bounds(c.part("Lid")), (bounds(new), bounds(c.part("Lid"))))
    h.check("no solid of nothing is shown", not loose(), loose())
    h.check("no word about a difference", "not the same" not in QtWidgets.QToolTip.text(), QtWidgets.QToolTip.text())
    h.shot("A-pasted")


def a_move():
    c.type_value(c.component_panel(), "dz", "40")


def ok():
    h.task_button("OK")


def b_compute_all():
    h.press(QtCore.Qt.Key_B, QtCore.Qt.ControlModifier)


def b_computed():
    new = c.part("Lid (1)")
    h.check("moved and computed again, it has the hole", c.close(c.volume(new), 728), c.volume(new))
    c.placed("... 40 higher", new, V(0, 0, 40))
    h.check("no step is red", not [o.Label for o in c.doc().Objects if not o.isValid()])
    h.shot("B-computed")


def undo():
    h.press(QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)


def b_gone():
    h.check("Ctrl+Z took the copy away", c.part("Lid (1)") is None, c.labels())
    left = [o.Label for o in c.doc().Objects if o.Name not in state["names"]]
    h.check("nothing of it is left", not left, left)
    h.check("Lid has its hole", c.close(c.volume(c.part("Lid")), 728), c.volume(c.part("Lid")))


def c_go_wrong():
    from fission180 import kept_copies, stood

    # (our own program writes the names on a copy, core patch 53, and does not compute it: what is wrong with it
    # would show with the next Compute All only)
    state["write_names"], kept_copies._names = kept_copies._names, lambda _pairs: set()
    state["note_copies"], stood.note_copies = stood.note_copies, lambda *_args: None


def c_told():
    from fission180 import kept_copies, stood

    stood.note_copies, kept_copies._names = state["note_copies"], state["write_names"]
    said = QtWidgets.QToolTip.text()
    h.check("the copy went wrong", c.close(c.volume(c.part("Lid (1)")), 800), c.volume(c.part("Lid (1)")))
    h.check("the note names both", "Lid (1) is not the same as Lid" in said and "LidBody" in said, said)
    h.check("... and is seen", QtWidgets.QToolTip.isVisible())
    h.shot("C-told")


def c_escape():
    h.press(QtCore.Qt.Key_Escape)


def c_cancelled():
    h.check("Esc takes the copy away", c.part("Lid (1)") is None, c.labels())


h.run(
    "paste_shared_cut",
    t.watched(
        [setup, select, copy, paste, a_pasted, a_move, ok, b_compute_all, b_computed, undo, undo, b_gone]
        + [c_go_wrong, select, copy, paste, c_told, c_escape, c_cancelled]
    ),
    paced_by="state",
)
