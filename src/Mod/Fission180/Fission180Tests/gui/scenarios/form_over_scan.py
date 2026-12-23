# SPDX-License-Identifier: LGPL-2.1-or-later
"""FORM: a form drawn over a scan with Object Snap, with real clicks and typed values.

A  A ball of 60 mm as a mesh body. Create Form, Face, Object Snap on (its Offset row shows): four clicks on
   the ball: the face's corners lie on the ball under the mouse, not on the ground behind it.
B  A second face beside it: two corners of the first one and two new clicks. They hang together.
C  Subdivide both with Object Snap: every new point lies on the ball, the old ones stay; with Offset 1
   they stand 1 mm out of it. Without the box they lie on the flat faces, inside the ball.
D  The scan hidden: Subdivide says there is no other body in sight, and does nothing."""

import FreeCAD as App
import numpy as np

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import form_steps as f
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import insert_steps as i
from Fission180Tests.gui import mesh_steps as m

R, keep = 30.0, {}


def spot(right, up):
    """A place on the ball: this far to the right and up from the middle of its picture."""
    turn = h.view().getCameraOrientation()
    x, y, z = (turn.multVec(App.Vector(*v)) for v in ((1, 0, 0), (0, 1, 0), (0, 0, 1)))
    return x * right + y * up + z * (R * R - right * right - up * up) ** 0.5


def out_of_ball(first=0):
    """How far the surface at each point lies out of the ball (the mesh's flats: up to 0.1 inside)."""
    look = f.session().base.look
    return np.linalg.norm(look.points[look.verts], axis=1)[first:] - R


def a_form():
    h.fit()
    h.ribbon("Create Form")


def a_face():
    h.ribbon("Face")


def a_snap():
    offset = f.field("snap_offset")
    h.check("no Offset row yet", not offset.isVisible())
    s.toggle(f.field("object_snap"))
    h.check("Object Snap on: its Offset row", offset.isVisible() and f.panel().values["object_snap"])


def a_corners():
    for right, up in ((-12, -10), (0, -10), (0, 10), (-12, 10)):
        h.click(spot(right, up))
    h.wait_for(lambda: f.panel().result is not None, "the face over four corners")


def a_ok():
    h.shot("face_on_scan")
    h.task_button("OK")


def a_on_it():
    off = out_of_ball()
    h.check("four corners on the ball", len(off) == 4 and abs(off).max() < 0.15, off)
    look = f.session().base.look
    where = [h.screen_point(App.Vector(*map(float, p))) for p in look.points[look.verts]]
    asked = [h.screen_point(spot(*p)) for p in ((-12, -10), (0, -10), (0, 10), (-12, 10))]
    gap = max(min((a - b).manhattanLength() for a in where) for b in asked)
    h.check("under the mouse", gap <= 3, (where, asked))
    h.ribbon("Face")


def b_second():
    if not f.field("object_snap").isChecked():
        s.toggle(f.field("object_snap"))
    for right, up in ((0, -10), (12, -10), (12, 10), (0, 10)):
        h.click(spot(right, up))
    h.wait_for(lambda: f.panel().result is not None, "the second face")


def b_ok():
    h.task_button("OK")


def b_together():
    cage = f.cage()
    h.check("two faces, six points, one body",
            (len(cage.faces), len(cage.points), len(cage.bodies())) == (2, 6, 1), cage.points.tolist())
    keep["old"] = cage.points.copy()
    f.session().clear()
    h.ribbon("Subdivide")


def c_faces():
    f.click("faces", 0)
    f.click("faces", 1)
    h.wait_for(lambda: f.panel().result is not None, "both faces in four")


def c_flat():
    keep["flat"] = f.session().shown.cage.points[6:]
    h.check("without Object Snap: inside the ball", np.linalg.norm(keep["flat"], axis=1).max() < R - 0.3,
            np.linalg.norm(keep["flat"], axis=1))  # fmt: skip
    s.toggle(f.field("object_snap"))
    f.type_in("snap_offset", "1")
    h.wait_for(lambda: np.linalg.norm(f.session().shown.cage.points[6:], axis=1).min() > R, "1 mm out of the ball")


def c_offset():
    f.type_in("snap_offset", "0")
    h.wait_for(lambda: np.linalg.norm(f.session().shown.cage.points[6:], axis=1).min() < R + 0.6, "on the ball")


def c_ok():
    h.shot("subdivided_on_scan")
    h.task_button("OK")


def c_on_it():
    cage = f.cage()
    h.check("eight faces, fifteen points", (len(cage.faces), len(cage.points)) == (8, 15), len(cage.points))
    off = out_of_ball(6)
    h.check("every new point on the ball", abs(off).max() < 0.15, off)
    h.check("the old corners stay", abs(cage.points[:6] - keep["old"]).max() < 1e-9)
    m.body("ball").Visibility = False
    keep["text"] = cage.to_text()
    h.ribbon("Subdivide")


def d_pick():
    f.click("faces", 0)
    if not f.field("object_snap").isChecked():
        s.toggle(f.field("object_snap"))
    h.wait_for(lambda: "no other body in sight" in f.panel().message.text(), "the dialog says why")


def d_cancel():
    h.task_button("Cancel")


def d_end():
    h.check("nothing changed", f.panel() is None and f.cage().to_text() == keep["text"])


h.run("form_over_scan", [
    i.new_design("FormOverScan"), *m.insert_file(m.write_stl("ball.stl", m.sphere_triangles(R, 36))),
    a_form, a_face, a_snap, a_corners, a_ok, a_on_it, b_second, b_ok, b_together, c_faces, c_flat,
    c_offset, c_ok, c_on_it, d_pick, d_cancel, d_end,
], paced_by="state")  # fmt: skip
