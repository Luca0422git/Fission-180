# SPDX-License-Identifier: LGPL-2.1-or-later
"""Contact that pushes, with the real mouse (docs/fission180/parity/joints.md, "Contact that
pushes"): two blocks of 20 mm that slide on one wall along X, 20 mm between them.

  A  Without contact the first block is dragged through the second, which stays. Ctrl+Z.
  B  ASSEMBLE > Enable All Contact; the same drag of 50 mm: the first block meets the second
     after 20 mm and takes it along, face on face; one undo step.
  C  Dragged back: the second block stays where it was pushed to. Ctrl+Z twice: as it was.
  D  Drive Joints of the first block, 45 mm: the second goes 25 mm along; Cancel puts both back.
  E  As in a big design: with no hand on the mouse the parts are read for the next drag
     (contact_ahead).
  F  As in a big design: Drive Joints of 45 mm shows a window with Cancel while it is found out what is
     in the way. Cancel: nothing moved, the box shows 0 mm; typed again: driven as in D. With Disable
     Contact nothing is read ahead any more.
"""

import FreeCAD as App

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import book_joints_steps as bj
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import joints_steps as j

V = App.Vector
S = {}


def jm():
    return bj.jm()


def setup():
    bj.new_design("PushingContact")
    wall = bj.box("Wall", (10, 60, 20), V(-60, -20, 0))
    first = bj.box("First", (20, 20, 10), V(0, 0, 0))
    second = bj.box("Second", (20, 20, 10), V(40, 0, 0))
    d = bj.doc()
    jm().ground(wall)
    body = [o for o in wall.Group if o.TypeId == "PartDesign::Body"][0]
    face = [
        "Face%d" % (i + 1)
        for i, f in enumerate(body.Shape.Faces)
        if abs(f.CenterOfMass.x + 50) < 1e-6
    ][0]
    for part in (first, second):
        pick = jm().Pick(wall, body, face)
        jm().create_as_built_joint(d, "slider", part, wall, pick, jm().snap_candidates(pick)[0])
    d.recompute()
    from fission180 import joints_ui

    joints_ui.attach_views(d)
    jm().solve(d)
    jm().save_baseline(d)
    h.view().viewTop()
    h.fit(iso=False)


def left(label):
    return jm().part_shape(bj.part(label)).BoundBox.XMin


def stand(where, first, second, tol=0.4):
    now = (left("First"), left("Second"))
    h.check(where, abs(now[0] - first) < tol and abs(now[1] - second) < tol, now)


def drag(way):
    S["undos"] = bj.doc().UndoCount
    x = left("First") + 5
    h.drag(h.screen_point(V(x, 10, 10)), h.screen_point(V(x + way, 10, 10)), 16)
    h.settle("the drag to be applied")


# -- A -------------------------------------------------------------------------------------------
def a_drag():
    stand("two blocks, 20 mm between them", 0, 40, 1e-6)
    drag(30)


def a_through():
    stand("no contact: through the second block, which stays", 30, 40)
    s.undo()


# -- B -------------------------------------------------------------------------------------------
def b_on():
    stand("Ctrl+Z", 0, 40, 1e-6)
    j.menu("Enable All Contact")


def b_drag():
    h.check("all contact is on", jm().contact_mode(bj.doc()) == "all", jm().contact_mode(bj.doc()))
    drag(50)


def b_pushed():
    stand("dragged 50 mm: the second block was pushed 30 mm along", 50, 70)
    gap = left("Second") - left("First") - 20
    h.check("face on face", -1e-3 < gap < 0.02, gap)
    h.check("one undo step", bj.doc().UndoCount == S["undos"] + 1, bj.doc().UndoCount)
    S["pushed"] = left("Second")


# -- C -------------------------------------------------------------------------------------------
def c_back():
    drag(-40)


def c_stays():
    stand("dragged back: the second block stays", 10, S["pushed"])
    s.undo()


def c_undo():
    s.undo()


# -- D -------------------------------------------------------------------------------------------
def d_open():
    stand("Ctrl+Z twice", 0, 40, 1e-6)
    j.browser_menu("Slider 1", "Drive Joints")


def d_type():
    s.type_value(j.panel().slide.widget, S.setdefault("way", "45"))


def d_driven():
    moved = left("First")
    h.check("driven 45 mm", abs(abs(moved) - 45) < 0.02, moved)
    stand("the second block was pushed 25 mm along", 45, 65, 0.02)
    j.cancel()


def d_cancelled():
    j.no_dialog("Drive Joints Cancel")
    stand("Cancel puts both back", 0, 40, 1e-6)


# -- E -------------------------------------------------------------------------------------------
def e_ahead():
    from fission180 import contact, contact_ahead

    S["many"], contact.MANY[0] = contact.MANY[0], -1  # (the parts are not even near each other)
    contact._READ.clear()
    contact_ahead._STATE["done"] = None
    parts = {(bj.doc().Name, p.Name) for p in jm().parts(bj.doc())}
    # a view that still turns (a click on the ViewCube) is not held up
    camera, waits = h.view().getCameraNode(), []
    home = camera.position.getValue().getValue()
    for n in range(1, 4):
        camera.position = home[0] + n, home[1], home[2]
        waits.append((contact_ahead._work(bj.doc()), contact_ahead._STATE["job"] is None))
    camera.position = home
    h.check("while the view turns nothing is read", waits == [(contact_ahead.WAIT_MS, True)] * 3, waits)

    def ready():
        read = {key for key, (_stamp, solid) in contact._READ.items() if solid._net is not None}
        return parts <= read and contact_ahead._STATE["done"]

    h.wait_for(ready, "the parts are read for the next drag")


def f_open():
    from fission180 import contact, contact_progress as cp

    contact._READ.clear()
    S["pace"] = cp.FIRST_S, cp.EVERY_S, cp.AFTER_MS
    cp.FIRST_S, cp.EVERY_S, cp.AFTER_MS = 0.0, 0.0, 0  # (whatever the computer)
    j.browser_menu("Slider 1", "Drive Joints")


def f_cancel():
    """The window comes in the middle of the work: a timer of the test presses its Cancel."""
    from fission180 import contact_progress as cp

    S["seen"], window = [], cp._MovingWindow
    S["window"] = window

    class Pressed(window):
        def _heard(self, what, done, whole):
            super()._heard(what, done, whole)
            if len(S["seen"]) < 3:
                S["seen"].append((self.shown.dialog.isVisible(), self.shown.dialog.labelText()))
                if len(S["seen"]) == 3:
                    from PySide6 import QtCore, QtTest, QtWidgets

                    button = self.shown.dialog.findChild(QtWidgets.QPushButton)
                    QtTest.QTest.mouseClick(button, QtCore.Qt.LeftButton)

    cp._MovingWindow = Pressed
    s.type_value(j.panel().slide.widget, S["way"])


def f_cancelled():
    from fission180 import contact_progress as cp

    seen = S["seen"]
    good = len(seen) == 3 and seen[-1][0] and seen[-1][1].startswith("Moving the parts: ")
    h.check("a window says what is worked out", good, seen)
    stand("Cancel in it: nothing moved", 0, 40, 1e-6)
    panel = j.panel()
    h.check("the box shows where the joint stands", abs(panel.slide.value()) < 1e-6, panel.slide.value())
    h.check("the dialog says so", "stay where they were" in panel.note.text(), panel.note.text())
    cp._MovingWindow = S["window"]
    s.type_value(panel.slide.widget, S["way"])


def f_driven():
    from fission180 import contact, contact_progress as cp

    stand("typed again: the second block is pushed 25 mm along", 45, 65, 0.02)
    cp.FIRST_S, cp.EVERY_S, cp.AFTER_MS = S["pace"]
    contact.MANY[0] = S["many"]
    j.cancel()


def f_off():
    stand("Cancel puts both back", 0, 40, 1e-6)
    j.menu("Disable Contact")


def f_quiet():
    from fission180 import contact_ahead

    h.wait_for(lambda: not contact_ahead._STATE["timer"].isActive(), "nothing looks for them any more")


steps = [setup, a_drag, a_through, b_on, b_drag, b_pushed, c_back, c_stays, c_undo]
steps += [d_open, d_type, d_driven, d_cancelled, e_ahead]
steps += [f_open, f_cancel, f_cancelled, f_driven, f_off, f_quiet]

h.run("pushing_contact", steps, paced_by="state")
