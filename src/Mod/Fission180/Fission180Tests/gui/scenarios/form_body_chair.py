# SPDX-License-Identifier: LGPL-2.1-or-later
"""A chair's shell made with clicks only (FORM), then used as any body.

A  Create Form; Plane 100 x 100 on the Top plane, 4 x 4 faces.
B  Edit Form: the four edges of the far side pulled up and back: the back rest;
   the middle pushed down: the seat.
C  Thicken 4 mm, sharp: a closed body with a rim.
D  Finish Form; the rim's edge filleted; a Shell; Export as STL; a hole for the hand cut out of it; 3D
   Print; the form opened again from the timeline, a face of the seat pulled: the steps follow."""

from PySide import QtCore

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import form_body_steps as fb
from Fission180Tests.gui import form_steps as f
from Fission180Tests.gui import harness as h

keep = {}


def a_open():
    h.ribbon("Create Form")


def b_edit():
    h.check("16 faces", len(f.cage().faces) == 16, len(f.cage().faces))
    fb.clean()
    h.ribbon("Edit Form")


def b_line():
    for n, y in enumerate((-37, -12, 12, 37)):
        f.click("edges", f.nearest("edges", -50, y, 0), f.CTRL if n else QtCore.Qt.NoModifier)


def b_up():
    h.check("the far line, 4 edges", len(f.picked("edges")) == 4, f.picked("edges"))
    f.drag_arrow(2, 60)


def b_seat():
    f.click("points", f.nearest("points", 25, 0, 0))


def b_down():
    f.drag_arrow(2, -14)


def b_ok():
    z = f.cage().points[:, 2]
    h.check("a back and a seat", 55 < z.max() < 65 and -17 < z.min() < -11, (z.min(), z.max()))
    h.shot("shaped")
    h.task_button("OK")


def c_thicken():
    fb.clean()
    s.menu("MODIFY", "Thicken")


def c_body():
    f.click("faces", f.nearest("faces", 12, -12, 0))


def c_type():
    f.type_in("thickness", "4")


def c_ok():
    h.shot("thicken")
    h.task_button("OK")


def d_shape():
    c = f.cage()
    h.check("closed, creased rim", len(c.faces) == 48 and len(c.creases) >= 32, (len(c.faces), len(c.creases)))
    fb.clean()
    h.shot("chair")


def d_face():
    f.click("faces", f.nearest("faces", 12, -37, 0))


def d_pull():
    f.drag_arrow(2, 10)


h.run("form_body_chair", [
    s.new_design("FormChair"), a_open,
    *f.make("Plane", {"length": 100.0, "width": 100.0, "length_faces": 4, "width_faces": 4}),
    b_edit, b_line, b_up, b_seat, b_down, b_ok, c_thicken, c_body, c_type, c_ok, d_shape,
    *fb.after("chair", (50, 0, 4), 1, (34, -34, 46, -22), 40, [d_face, d_pull],
              shell=((50, 25, 2), "viewIsometric", 0.8)),
], paced_by="state")  # fmt: skip
