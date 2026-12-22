# SPDX-License-Identifier: LGPL-2.1-or-later
"""Components moved and not captured: Create Sketch, CONSTRUCT and Combine ask first, as the
joint commands do (Fusion's "position pending" question; docs/fission180/parity/joints.md,
"Capture Position / Revert"). Real input.

A grounded Base and an Arm on a Revolute joint (made by script with the dialogs' functions).

  A  Nothing moved: CONSTRUCT > Offset Plane opens at once; Esc.
  B  The arm dragged, its top face clicked, Create Sketch: the question. Cancel: no sketch, the
     arm stays where it was dragged.
  C  Create Sketch again, Revert: the arm is back and the sketch opens, on that face.
  D  Dragged again, CONSTRUCT > Offset Plane: the question; Capture Position: "Position 1" in the
     timeline, the arm stays, the plane's dialog opens; Esc.
  E  MODIFY > Combine right after: no question any more, its dialog opens; Esc.
"""

import FreeCAD as App
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import book_joints_steps as bj
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import joints_steps as j
from Fission180Tests.gui import timeline_input as t

V = App.Vector
S = {}


def jm():
    return bj.jm()


def setup():
    bj.new_design("PositionQuestion")
    d = bj.doc()
    base = bj.box("Base", (60, 40, 5))
    arm = bj.box("Arm", (30, 6, 4), V(10, 17, 5))
    jm().ground(base)
    body = [o for o in arm.Group if o.TypeId == "PartDesign::Body"][0]
    faces = ["Face%d" % (i + 1) for i in range(len(body.Shape.Faces))]
    top = [f for f in faces if abs(body.Shape.getElement(f).CenterOfMass.z - 9) < 1e-6][0]
    pick = jm().Pick(arm, body, top)
    snap = min(jm().snap_candidates(pick), key=lambda c: (c["point"] - V(10, 20, 9)).Length)
    jm().create_as_built_joint(d, "revolute", arm, base, pick, snap)
    d.recompute()
    from fission180 import joints_ui

    joints_ui.attach_views(d)
    jm().save_baseline(d)
    h.view().viewTop()
    h.fit(iso=False)
    S["home"] = bj.place(bj.part("Arm"))


def arm_now():
    return bj.place(bj.part("Arm"))


def box():
    from fission180 import joints_ui

    found = joints_ui.prompt()
    return found if found is not None and found.isVisible() else None


def answer(text):
    found = box()
    h.check("the question is on screen", found is not None)
    for button in found.buttons() if found is not None else []:
        if button.text().replace("&", "") == text:
            QtTest.QTest.mouseClick(button, QtCore.Qt.LeftButton)
            QtWidgets.QApplication.processEvents()
            return
    h.check("it has %s" % text, False)


def on_arm(x=25.0):
    """A point on the arm's top, `x` mm along from its hinge's end, where it stands now."""
    return jm().global_placement(bj.part("Arm")).multVec(V(10 + x, 20, 9))


def drag_arm():
    h.click_empty()
    h.drag(h.screen_point(on_arm()), h.screen_point(V(25, 40, 9)), steps=12)
    h.settle("the drag to be applied")


# -- A ------------------------------------------------------------------------------------------
def a_plane():
    s.menu("CONSTRUCT", "Offset Plane")


def a_opened():
    h.check("nothing moved: no question", box() is None)
    h.check("Offset Plane is open", t.dialog_open())
    h.press(QtCore.Qt.Key_Escape)


# -- B ------------------------------------------------------------------------------------------
def b_drag():
    drag_arm()


def b_sketch():
    S["dragged"] = arm_now()
    h.check("the arm was dragged", bj.moved(S["dragged"], S["home"]), S["dragged"])
    h.click(on_arm(15))
    h.ribbon("Create Sketch")


def b_asked():
    h.check("no sketch before the answer", h.in_sketch() is None)
    answer("Cancel")


def b_cancelled():
    h.check("Cancel: no sketch", h.in_sketch() is None)
    h.check("the arm stays where it was dragged", not bj.moved(arm_now(), S["dragged"]), arm_now())


# -- C ------------------------------------------------------------------------------------------
def c_sketch():
    h.click_empty()
    h.click(on_arm(15))
    h.ribbon("Create Sketch")


def c_revert():
    answer("Revert")


c_revert.done = lambda: h.in_sketch() is not None
c_revert.done_what = "the sketch to open"


def c_open():
    sk = h.in_sketch()
    h.check("Revert: the arm is back", not bj.moved(arm_now(), S["home"]), arm_now())
    h.check("and the sketch opened", sk is not None)
    z = sk.getGlobalPlacement().Base.z if sk is not None else None
    h.check("on the arm's top face", z is not None and abs(z - 9) < 1e-6, z)
    h.ribbon("Finish Sketch")


# -- D ------------------------------------------------------------------------------------------
def d_drag():
    h.view().viewTop()
    h.fit(iso=False)
    drag_arm()


def d_plane():
    S["dragged"] = arm_now()
    h.check("dragged again", bj.moved(S["dragged"], S["home"]), S["dragged"])
    s.menu("CONSTRUCT", "Offset Plane")


def d_capture():
    answer("Capture Position")


def d_captured():
    h.check("Position 1 in the timeline", "Position 1" in t.titles(), t.titles())
    h.check("the arm stays", not bj.moved(arm_now(), S["dragged"]), arm_now())
    h.check("Offset Plane opened", t.dialog_open())
    h.press(QtCore.Qt.Key_Escape)


# -- E ------------------------------------------------------------------------------------------
def e_combine():
    s.menu("MODIFY", "Combine")


def e_open():
    p = j.panel()
    h.check("captured: no question", box() is None)
    h.check("Combine is open", p is not None and p.title == "Combine", p and p.title)
    j.cancel()


def e_done():
    bj.no_open_step("the end")


steps = [setup, a_plane, a_opened, b_drag, b_sketch, b_asked, b_cancelled]
steps += [c_sketch, c_revert, c_open, d_drag, d_plane, d_capture, d_captured]
steps += [e_combine, e_open, e_done]

h.run("position_question", steps, paced_by="state")
