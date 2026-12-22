# SPDX-License-Identifier: LGPL-2.1-or-later
"""CONSTRUCT > User Coordinate System, with real input. It opened FreeCAD's attachment dialog
("Attachment mode", "Reference2"...), and "Active Body Required" where no body was the active one.

  A  a new, empty design: the dialog opens; Esc leaves the design as empty as it was; again, a
     click on the origin's dot, OK: UCS1 stands there.
  B  a design with a 40 x 30 x 10 block, no body active (as a base feature leaves it): a corner
     clicked, then the right side for the Z axis; 5 typed for Offset Z, Enter: the origin is 5
     beside the block, Z points away from it. Opened from the timeline: the picks and the 5 are
     there; Esc. Undo takes it away, Redo brings it back.
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import book_components_steps as k
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import inspect_steps as ic

V = App.Vector
s = {}


def systems():
    return [o for o in App.ActiveDocument.Objects if o.TypeId == "PartDesign::CoordinateSystem"]


def is_open():
    return ic.construct_panel() is not None


def open_ucs():
    s["before"] = sorted(o.Name for o in App.ActiveDocument.Objects)
    ic.menu("CONSTRUCT", "User Coordinate System")


open_ucs.done = is_open
open_ucs.done_what = "the User Coordinate System dialog"


def escape():
    h.check("no window of FreeCAD's own", not h.popups(), h.popups())
    h.press(QtCore.Qt.Key_Escape)


escape.done = lambda: not Gui.Control.activeDialog()
escape.done_what = "the dialog closed"


def ok():
    h.task_button("OK")


ok.done = escape.done
ok.done_what = escape.done_what


def empty_design():
    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("UcsEmpty")


def a_after():
    now = sorted(o.Name for o in App.ActiveDocument.Objects)
    h.check("A: Esc leaves nothing behind", now == s["before"], now)
    h.check("A: no undo step stays open", not App.ActiveDocument.HasPendingTransaction)


def a_origin():
    h.fit()
    h.click(V(0, 0, 0))


a_origin.done = lambda: len(systems()) == 1
a_origin.done_what = "the coordinate system to show"


def a_there():
    found = systems()
    h.check("A: UCS1", [o.Label for o in found] == ["UCS1"], [o.Label for o in found])
    h.check("A: at the origin", found[0].getGlobalPlacement().isIdentity(1e-9))


def b_design():
    App.newDocument("UcsBlock")
    k.add_box(None, (0, 0, 40, 30), 10)
    k.settle_design()
    Gui.ActiveDocument.ActiveView.setActiveObject("pdbody", None)
    h.check("no body is active", Gui.ActiveDocument.ActiveView.getActiveObject("pdbody") is None)


def b_corner():
    h.fit()
    ic.click_vertex(V(40, 0, 10))


b_corner.done = lambda: len(systems()) == 1
b_corner.done_what = "the coordinate system at the corner"


def b_side():
    panel = ic.construct_panel()
    h.check("B: the Z Axis box waits", panel.active == 1, panel.active)
    h.click(V(40, 18, 4))  # the right side


b_side.done = lambda: ic.construct_panel().picks[1] is not None
b_side.done_what = "the right side in the Z Axis box"


def b_type():
    h.shot("B-dialog")
    ic.type_enter(ic.construct_panel().sizes["offset_z"].widget, "5")


b_type.done = escape.done
b_type.done_what = "Enter closed the dialog"


def b_there():
    place = systems()[0].getGlobalPlacement()
    h.check("B: 5 beside the corner", (place.Base - V(45, 0, 10)).Length < 1e-6, place)
    z = place.Rotation.multVec(V(0, 0, 1))
    h.check("B: Z points away from the block", (z - V(1, 0, 0)).Length < 1e-6, z)
    h.shot("B-made")


def b_edit():
    ic.double_click_timeline(systems()[0])


b_edit.done = is_open
b_edit.done_what = "its dialog from the timeline"


def b_read():
    panel = ic.construct_panel()
    h.check("B: both picks are there", [p is not None for p in panel.picks] == [True, True, False])
    h.check("B: and the 5", abs(panel.sizes["offset_z"].value() - 5) < 1e-9)


def b_undo():
    ic.undo()
    h.check("B: Undo", not systems(), systems())
    ic.redo()
    h.check("B: Redo", len(systems()) == 1, systems())


def again(fn, name):
    def step():
        fn()

    step.__name__ = name
    step.done, step.done_what = fn.done, fn.done_what
    return step


h.run(
    "ucs_no_body",
    [
        empty_design,
        open_ucs,
        escape,
        a_after,
        again(open_ucs, "a_open_again"),
        a_origin,
        ok,
        a_there,
        b_design,
        again(open_ucs, "b_open"),
        b_corner,
        b_side,
        b_type,
        b_there,
        b_edit,
        b_read,
        again(escape, "b_escape"),
        b_undo,
    ],
    paced_by="state",
)
