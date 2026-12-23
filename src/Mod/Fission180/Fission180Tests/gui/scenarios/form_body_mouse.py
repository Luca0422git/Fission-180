# SPDX-License-Identifier: LGPL-2.1-or-later
"""A computer mouse made with clicks only (FORM), then used as any body.

A  Create Form; Box 100 x 60 x 30 on the Top plane, 4 x 2 x 2 faces.
B  Mirror - Internal between its two long halves: what is done on one side is done on the other.
C  Edit Form: the back's middle point pulled up, the front's edge pushed down.
D  Seen from below: Crease round the bottom, one half clicked, the other follows: it stands flat.
E  Finish Form; the bottom's edge filleted; a Shell; Export as STL; a slot for the wheel cut out of it;
   3D Print; the form opened again from the timeline, a face on top pulled up: the steps follow."""

import numpy as np

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import form_body_steps as fb
from Fission180Tests.gui import form_steps as f
from Fission180Tests.gui import harness as h

keep = {}


def a_open():
    h.ribbon("Create Form")


def b_mirror():
    h.check("16 + 16 + 8 faces", len(f.cage().faces) == 40, len(f.cage().faces))
    f.session().clear()
    h.fit()
    s.menu("SYMMETRY", "Mirror - Internal")


def b_first():
    f.click("faces", f.nearest("faces", 12, -15, 30))


def b_second():
    f.click("faces", f.nearest("faces", 12, 15, 30))


def b_ok():
    h.shot("mirror")
    h.task_button("OK")


def c_edit():
    h.check("mirrored", f.cage().symmetry, f.cage().symmetry)
    f.session().clear()
    h.ribbon("Edit Form")


def c_back():
    f.click("points", f.nearest("points", -25, 0, 30))


def c_up():
    f.drag_arrow(2, 12)


def c_front():
    f.click("points", f.nearest("points", 50, -30, 30))


def c_down():
    f.drag_arrow(2, -14)


def c_ok():
    c = f.cage()
    z = c.points[:, 2]
    h.check("the back is up", 38 < z.max() < 46, z.max())
    h.check("both front corners are down", sum((z > 10) & (z < 14.99) | (z > 15.01) & (z < 22)) == 2, sorted(set(z.round(1))))
    h.shot("shaped")
    h.task_button("OK")


def d_crease():
    f.session().clear()
    fb.look_from("viewBottom")
    s.menu("MODIFY", "Crease")


def d_pick():
    for at in ((-37, -30), (-12, -30), (12, -30), (37, -30), (50, -15), (-50, -15)):
        f.click("edges", f.nearest("edges", *at, 0))


def d_ok():
    h.shot("crease")
    h.task_button("OK")


def d_done():
    c = f.cage()
    h.check("12 creases: the other half too", len(c.creases) == 12, len(c.creases))
    h.check("flat below", np.allclose([c.points[p][2] for e in c.creases for p in e], 0))
    f.session().clear()
    h.fit()


def e_face():
    f.click("faces", f.nearest("faces", -12, -15, 32))


def e_pull():
    f.drag_arrow(2, 8)


h.run("form_body_mouse", [
    s.new_design("FormMouse"), a_open,
    *f.make("Box", {"length": 100.0, "width": 60.0, "height": 30.0, "length_faces": 4}),
    b_mirror, b_first, b_second, b_ok, c_edit, c_back, c_up, c_front, c_down, c_ok,
    d_crease, d_pick, d_ok, d_done,
    *fb.after("mouse", (12, -30, 0), 1.5, (22, -4, 38, 4), 60, [e_face, e_pull],
              shell=((-20, 0, 0), "below", 1)),
], paced_by="state")  # fmt: skip
