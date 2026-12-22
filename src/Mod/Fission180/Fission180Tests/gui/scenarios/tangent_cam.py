# SPDX-License-Identifier: LGPL-2.1-or-later
"""ASSEMBLE > Tangent Relationship with real input: a follower that rides on a cam
(docs/fission180/parity/joints.md, "Tangent Relationship").

The cam is a disc of radius 10 that turns about a point 4 mm beside its centre, so its flat
follower stands at y = 10 + 4 sin(angle) whatever the cam does. Cam and follower have their
joints (a Revolute, a Slider along Y; made by script with the dialogs' own functions).

  A  Tangent Relationship from the menu: an edge and a second face of one component are
     refused; the follower's underside, then the cam's round face: the follower comes down to
     y = 10 at once; OK is one step, "Tangent Relationship 1" in the timeline and in the Joints folder;
     Ctrl+Z, Ctrl+Y.
  B  Drive Joints on the cam, 90 degrees: the follower stands at 14; Cancel.
  C  The cam dragged in the top view: the follower goes along; the follower pulled: the cam turns.
  D  Edit from the timeline: both faces shown; Flip puts the follower on the other side; Cancel.
  E  Suppress from the browser: the follower stays where it is; Unsuppress: it touches again.
  F  Save, close, open: it still rides on the cam. Delete from the browser: it no longer does.
"""

import math
import os
import tempfile

import FreeCAD as App

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import book_joints_steps as bj
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import joints_steps as j
from Fission180Tests.gui import timeline_input as t

V = App.Vector
S = {}


def jm():
    return bj.jm()


def tangents():
    from fission180 import tangent

    return tangent.tangents(bj.doc())


def position_on(part, test, at):
    """The dialog's pick and snap on `part`: the snap nearest `at` of the elements `test` takes."""
    body = [o for o in part.Group if o.TypeId == "PartDesign::Body"][0]
    shape, best = body.Shape, None
    for name in ["Face%d" % (i + 1) for i in range(len(shape.Faces))]:
        if not test(shape.getElement(name)):
            continue
        pick = jm().Pick(part, body, name)
        for snap in jm().snap_candidates(pick):
            d = (snap["point"] - at).Length
            if best is None or d < best[0]:
                best = (d, pick, snap)
    return best[1], best[2]


def setup():
    bj.new_design("TangentCam")
    axle = bj.cylinder("Axle", 3, 4, V(0, 0, -4))
    frame = bj.box("Frame", (80, 10, 6), V(-40, -40, 0))
    cam = bj.cylinder("Cam", 10, 6, V(4, 0, 0))
    follower = bj.box("Follower", (60, 10, 6), V(-30, 25, 0))
    d = bj.doc()
    jm().ground(axle)
    jm().ground(frame)
    top = position_on(axle, lambda f: abs(f.CenterOfMass.z) < 1e-6, V())
    jm().create_as_built_joint(d, "revolute", cam, axle, *top)
    back = position_on(frame, lambda f: abs(f.CenterOfMass.y + 30) < 1e-6, V(0, -30, 3))
    jm().create_as_built_joint(d, "slider", follower, frame, *back)
    d.recompute()
    from fission180 import joints_ui

    joints_ui.attach_views(d)
    jm().solve(d)
    jm().save_baseline(d)
    h.fit()


def angle():
    """The way from the axle to the cam's centre, in degrees."""
    x = jm().global_placement(bj.part("Cam")).Rotation.multVec(V(1, 0, 0))
    return math.degrees(math.atan2(x.y, x.x))


def low():
    return jm().part_shape(bj.part("Follower")).BoundBox.YMin


def rides(where):
    want = 10 + 4 * math.sin(math.radians(angle()))
    h.check("%s: the follower stands on the cam" % where, abs(low() - want) < 2e-3, (low(), want))


# -- A ------------------------------------------------------------------------------------------
def a_command():
    h.check("two joints to start with", len(bj.labels()) == 2, bj.labels())
    S["undos"] = bj.doc().UndoCount
    j.menu("Tangent Relationship")


def a_first():
    p = j.panel()
    h.check("the dialog is open", p is not None and p.title == "Tangent Relationship", p and p.title)
    h.click(V(-15, 25, 3))


def a_same():
    p = j.panel()
    h.check("the follower's face is taken", p.picks["comp1"] is not None, p.message.text())
    h.check("the second box waits", p.active == "comp2", p.active)
    h.click(V(-15, 30, 6))


def a_second():
    p = j.panel()
    h.check("a second face of it is refused", "another component" in p.message.text())
    h.check("nothing moved yet", abs(low() - 25) < 1e-6, low())
    h.click(V(4 + 10 * math.cos(math.radians(-45)), 10 * math.sin(math.radians(-45)), 3))


def a_preview():
    p = j.panel()
    h.check("the cam's round face is taken", p.picks["comp2"] is not None, p.message.text())
    h.check("no complaint", not p.message.text(), p.message.text())
    rides("preview")
    h.check("the cam did not turn", abs(angle()) < 1e-3, angle())
    h.shot("A-follower-on-cam")
    j.ok()


def a_done():
    j.no_dialog("Tangent Relationship OK")
    h.check("the relationship is made", [x.Label for x in tangents()] == ["Tangent Relationship 1"], tangents())
    h.check("it is in the timeline", "Tangent Relationship 1" in t.titles(), t.titles())
    h.check("and in the browser's Joints folder", "Tangent Relationship 1" in (t.children("Joints") or []))
    h.check("one undo step", bj.doc().UndoCount == S["undos"] + 1, bj.doc().UndoCount)
    bj.no_open_step("Tangent Relationship OK")
    s.undo()


def a_undone():
    h.check("Ctrl+Z: it is gone and the follower is back", not tangents() and abs(low() - 25) < 1e-6)
    s.redo()


def a_redone():
    h.check("Ctrl+Y: it is back", len(tangents()) == 1)
    rides("Ctrl+Y")


# -- B ------------------------------------------------------------------------------------------
def b_drive():
    j.browser_menu("Revolute 1", "Drive Joints")


def b_type():
    s.type_value(j.panel().angle.widget, "90")


def b_driven():
    h.check("the cam turned a quarter", abs(abs(angle()) - 90) < 1e-3, angle())
    rides("driven")
    S["driven"] = low()
    h.check("...at one of its two ends", min(abs(low() - 14), abs(low() - 6)) < 2e-3, low())
    j.cancel()


def b_cancelled():
    j.no_dialog("Drive Joints Cancel")
    h.check("Cancel: the cam is back", abs(angle()) < 1e-3, angle())
    rides("Cancel")


# -- C ------------------------------------------------------------------------------------------
def c_drag():
    h.view().viewTop()
    h.fit(iso=False)
    S["undos"] = bj.doc().UndoCount
    a = math.radians(70)
    h.drag(
        h.screen_point(V(10, 0, 6)), h.screen_point(V(10 * math.cos(a), 10 * math.sin(a), 6)), 16
    )
    h.settle("the drag to be applied")


def c_dragged():
    h.check("the cam turned with the mouse", abs(angle() - 70) < 1.5, angle())
    rides("dragged")
    h.check("one undo step", bj.doc().UndoCount == S["undos"] + 1, bj.doc().UndoCount)
    S["low"] = low()
    h.drag(h.screen_point(V(-20, low() + 5, 6)), h.screen_point(V(-20, low() + 2.5, 6)), 12)
    h.settle("the drag to be applied")


def c_pulled():
    h.check("the follower pushed down 2.5 mm", abs(low() - S["low"] + 2.5) < 0.15, low())
    rides("the follower pushed: the cam turned")
    s.undo()


# -- D ------------------------------------------------------------------------------------------
def d_edit():
    h.check("Ctrl+Z: up again", abs(low() - S["low"]) < 1e-6, low())
    h.fit()
    t.double_click("Tangent Relationship 1")


def d_flip():
    p = j.panel()
    h.check("Edit Tangent Relationship", p is not None and p.editing, p and p.title)
    texts = [p.fields[k].button.text() for k in ("comp1", "comp2")]
    h.check(
        "both faces are shown", "Follower" in texts[0] and "Cam" in texts[1], texts
    )
    h.check("opening it moved nothing", abs(low() - S["low"]) < 1e-6, low())
    s.toggle(p.flip)


def d_flipped():
    want = 4 * math.sin(math.radians(angle())) - 10
    h.check("Flip: at the cam's other side", abs(low() - want) < 2e-3, (low(), want))
    j.cancel()


def d_cancelled():
    j.no_dialog("Edit Tangent Relationship Cancel")
    h.check("Cancel: as it was", abs(low() - S["low"]) < 1e-6 and not tangents()[0].Flip, low())
    bj.no_open_step("Edit Tangent Relationship Cancel")


# -- E ------------------------------------------------------------------------------------------
def e_suppress():
    j.browser_menu("Tangent Relationship 1", "Suppress")


def e_drive():
    h.check("suppressed", bool(tangents()[0].Suppressed))
    j.browser_menu("Revolute 1", "Drive Joints")


def e_type():
    s.type_value(j.panel().angle.widget, "0")


def e_driven():
    h.check("the follower stays where it is", abs(low() - S["low"]) < 1e-6, low())
    j.ok()


def e_unsuppress():
    j.no_dialog("Drive Joints OK")
    j.browser_menu("Tangent Relationship 1", "Unsuppress")


def e_back():
    rides("unsuppressed")


# -- F ------------------------------------------------------------------------------------------
def f_save():
    S["path"] = os.path.join(tempfile.mkdtemp(), "tangent_cam.FCStd")
    bj.doc().saveAs(S["path"])
    App.closeDocument(bj.doc().Name)


def f_open():
    App.openDocument(S["path"])
    h.fit()


def f_drive():
    rides("opened again")
    j.browser_menu("Revolute 1", "Drive Joints")


def f_type():
    s.type_value(j.panel().angle.widget, "200")


def f_driven():
    h.check("driven to 200 degrees", abs(abs(angle()) - 160) < 1e-3, angle())
    rides("opened again and driven")
    j.cancel()


def f_delete():
    j.no_dialog("Drive Joints Cancel")
    j.browser_menu("Tangent Relationship 1", "Delete")


def f_deleted():
    h.check("deleted", not tangents())
    h.check("the joints stay", len(bj.labels()) == 2, bj.labels())


steps = [setup]
steps += [a_command, a_first, a_same, a_second, a_preview, a_done, a_undone, a_redone]
steps += [b_drive, b_type, b_driven, b_cancelled]
steps += [c_drag, c_dragged, c_pulled]
steps += [d_edit, d_flip, d_flipped, d_cancelled]
steps += [e_suppress, e_drive, e_type, e_driven, e_unsuppress, e_back]
steps += [f_save, f_open, f_drive, f_type, f_driven, f_delete, f_deleted]

h.run("tangent_cam", steps, paced_by="state")
