# SPDX-License-Identifier: LGPL-2.1-or-later
"""A chain of three arms dragged by its end, and Fusion's Lock on one of its joints, with real
input (docs/fission180/parity/joints.md, "Dragging a mechanism", "Lock").

A grounded base and three arms of 60 mm, each on a Revolute joint at the end of the one before
(the parts and these joints are made by script with the dialogs' own functions).

  A  The end of the last arm is dragged in the top view: it stays under the mouse, all three
     joints turn, nothing comes apart; one undo step; Ctrl+Z puts every arm back, Ctrl+Y again.
  B  Right-click Revolute 2 > Lock: its menu then says Unlock. The same drag now turns the other
     two joints only.
  C  Drive Joints and Animate Joint on it are refused and say why; saved, closed, opened: still
     locked.
  D  Unlock: Drive Joints moves it again.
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
NAMES = ("Arm 1", "Arm 2", "Arm 3")
GOAL = V(95, 110, 15)


def jm():
    return bj.jm()


def setup():
    bj.new_design("JointsChainLock")
    d = bj.doc()
    base = bj.cylinder("Base", 12, 5, V(0, 0, -5))
    jm().ground(base)
    last = base
    for i, name in enumerate(NAMES):
        arm = bj.box(name, (60, 10, 5), V(60 * i, -5, 5 * i))
        body = [o for o in arm.Group if o.TypeId == "PartDesign::Body"][0]
        faces = ["Face%d" % (k + 1) for k in range(len(body.Shape.Faces))]
        under = [f for f in faces if abs(body.Shape.getElement(f).CenterOfMass.z - 5 * i) < 1e-6]
        pick = jm().Pick(arm, body, under[0])
        # (the hinge: the middle of the arm's short end)
        end = V(60 * i, 0, 5 * i)
        snap = min(jm().snap_candidates(pick), key=lambda c: (c["point"] - end).Length)
        jm().create_as_built_joint(d, "revolute", arm, last, pick, snap)
        last = arm
    d.recompute()
    from fission180 import joints_ui

    joints_ui.attach_views(d)
    jm().solve(d)
    jm().save_baseline(d)
    h.view().viewTop()
    h.fit(iso=False)
    S["start"] = places()


def places():
    return [bj.place(bj.part(n)) for n in NAMES]


def values():
    return [jm().value(bj.joint("Revolute %d" % i))[0] for i in (1, 2, 3)]


def grab():
    return jm().global_placement(bj.part("Arm 3")).multVec(V(175, 0, 15))


def drag_end():
    h.drag(h.screen_point(grab()), h.screen_point(GOAL), steps=16)
    h.settle("the drag to be applied")


def under_the_mouse(where):
    off = math.hypot(grab().x - GOAL.x, grab().y - GOAL.y)
    h.check("%s: the end is under the mouse" % where, off < 1.0, (off, grab()))
    h.check("%s: every joint holds" % where, not jm().broken_joints(bj.doc()))


# -- A ------------------------------------------------------------------------------------------
def a_drag():
    h.check("three joints", bj.labels() == ["Revolute 1", "Revolute 2", "Revolute 3"], bj.labels())
    S["undos"] = bj.doc().UndoCount
    drag_end()


def a_dragged():
    from fission180 import joints_drag

    under_the_mouse("dragged")
    h.check("all three joints turned", min(abs(v) for v in values()) > 3, values())
    h.check("a whole mechanism", (joints_drag.last() or {}).get("kind") == "mechanism")
    h.check("one undo step", bj.doc().UndoCount == S["undos"] + 1, bj.doc().UndoCount)
    bj.no_open_step("the drag")
    S["dragged"] = places()
    h.shot("A-chain")
    s.undo()


def a_undone():
    back = not any(bj.moved(a, c) for a, c in zip(places(), S["start"]))
    h.check("Ctrl+Z: every arm is back", back, places())
    s.redo()


def a_redone():
    again = not any(bj.moved(a, c) for a, c in zip(places(), S["dragged"]))
    h.check("Ctrl+Y: every arm moved again", again, places())
    s.undo()


# -- B ------------------------------------------------------------------------------------------
def b_lock():
    j.browser_menu("Revolute 2", "Lock")


def b_locked():
    h.check("Revolute 2 is locked", jm().is_locked(bj.joint("Revolute 2")))
    entries = [e[0] for e in t.row_menu_entries("Revolute 2")]
    h.check("its menu says Unlock", "Unlock" in entries and "Lock" not in entries, entries)
    entries = [e[0] for e in t.row_menu_entries("Revolute 1")]
    h.check("the others' say Lock", "Lock" in entries and "Unlock" not in entries, entries)
    drag_end()


def b_dragged():
    under_the_mouse("locked, dragged")
    got = values()
    h.check("the locked joint did not turn", abs(got[1]) < 1e-3, got)
    h.check("the other two did", abs(got[0]) > 3 and abs(got[2]) > 3, got)
    s.undo()


# -- C ------------------------------------------------------------------------------------------
def c_drive():
    h.check("Ctrl+Z: still locked", jm().is_locked(bj.joint("Revolute 2")))
    j.browser_menu("Revolute 2", "Drive Joints")


def c_refused():
    p = j.panel()
    h.check("Drive Joints says it is locked", "is locked" in p.message.text(), p.message.text())
    h.check("...and does not take it", p.joint is None, p.joint)
    j.cancel()


def c_animate():
    j.browser_menu("Revolute 2", "Animate Joint")


def c_not_played():
    h.check("Animate Joint does not play", bj.standalone_animator() is None)
    h.check("...and says why", "is locked" in bj.told(), bj.told())
    S["path"] = os.path.join(tempfile.mkdtemp(), "joints_chain_lock.FCStd")
    bj.doc().saveAs(S["path"])
    App.closeDocument(bj.doc().Name)


def c_open():
    App.openDocument(S["path"])
    h.fit()


# -- D ------------------------------------------------------------------------------------------
def d_unlock():
    h.check("opened again: still locked", jm().is_locked(bj.joint("Revolute 2")))
    j.browser_menu("Revolute 2", "Unlock")


def d_drive():
    h.check("unlocked", not jm().is_locked(bj.joint("Revolute 2")))
    j.browser_menu("Revolute 2", "Drive Joints")


def d_type():
    s.type_value(j.panel().angle.widget, "30")


def d_driven():
    h.check("it turns again", abs(values()[1] - 30) < 1e-3, values())
    j.cancel()


def d_done():
    j.no_dialog("Drive Joints Cancel")
    bj.no_open_step("the end")


steps = [setup, a_drag, a_dragged, a_undone, a_redone, b_lock, b_locked, b_dragged]
steps += [c_drive, c_refused, c_animate, c_not_played, c_open]
steps += [d_unlock, d_drive, d_type, d_driven, d_done]

h.run("joints_chain_lock", steps, paced_by="state")
