# SPDX-License-Identifier: LGPL-2.1-or-later
"""A knob made with clicks only (FORM), then used as any body.

A  Create Form; Cylinder 40 across and 20 high on the Top plane, 12 x 2 faces, circular symmetry of 6:
   what is done to one part of it is done all round.
B  Fill Hole above (round) and below, as a star: four-cornered faces cannot
   be alike six times round, and the default way says so. Crease round the bottom: it stands flat.
C  Edit Form: one point of the upper rim pushed inwards: six dents for the fingers.
D  Finish Form; the bottom's edge filleted; a Shell; Export as STL; a square for the shaft cut through
   it; 3D Print; the form opened again from the timeline, a face pulled out: the steps follow."""

import numpy as np

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import form_body_steps as fb
from Fission180Tests.gui import form_steps as f
from Fission180Tests.gui import harness as h

keep = {}


def a_open():
    h.ribbon("Create Form")


def b_top():
    h.check("24 faces, all round alike", len(f.cage().faces) == 24 and f.cage().symmetry, len(f.cage().faces))
    fb.clean()
    s.menu("MODIFY", "Fill Hole")


def b_top_edge():
    f.click("edges", f.nearest("edges", 5.2, -19.3, 20))
    f.field("mode").setCurrentText("Fill Star")


def b_ok():
    h.check("filled the same all round", f.panel().message.text() == "", f.panel().message.text())
    h.shot("fill")
    h.task_button("OK")


def b_bottom():
    f.session().clear()
    fb.look_from("below")
    s.menu("MODIFY", "Fill Hole")


def b_bottom_edge():
    f.click("edges", f.nearest("edges", 5.2, -19.3, 0))
    f.field("mode").setCurrentText("Fill Star")


def b_flat():
    f.session().clear()
    s.menu("MODIFY", "Crease")


def b_rim():
    for x in (5.2, -5.2):  # (two side by side: the symmetry does the other ten)
        f.click("edges", f.nearest("edges", x, -19.3, 0))
    h.shot("crease")


def c_edit():
    h.check("12 creases round the bottom", len(f.cage().creases) == 12, len(f.cage().creases))
    h.check("still alike all round", bool(f.cage().symmetry))
    fb.clean()
    h.ribbon("Edit Form")


def c_point():
    rim = f.nearest("points", 20, 0, 20)
    keep["rim"], keep["at"] = rim, f.cage().points[rim].copy()
    f.click("points", rim)


def c_push():
    f.drag_arrow(0, -6)


def c_ok():
    c = f.cage()
    moved = keep["at"] - c.points[keep["rim"]]
    far = np.hypot(c.points[:, 0], c.points[:, 1])[c.points[:, 2] > 15]
    near = np.hypot(*c.points[keep["rim"]][:2])
    h.check("pushed in", moved[0] > 4, moved)
    h.check("six dents", (abs(far - near) < 1e-6).sum() == 6, sorted(far.round(2)))
    h.shot("dents")
    h.task_button("OK")


def d_shape():
    fb.clean()
    h.shot("knob")


def d_face():
    f.click("faces", f.nearest("faces", 0, -20, 15))


def d_pull():
    f.choose("space", "Selection Space")
    f.drag_arrow(2, 3)


h.run("form_body_knob", [
    s.new_design("FormKnob"), a_open,
    *f.make("Cylinder", {"diameter": 40.0, "height": 20.0, "diameter_faces": 12, "height_faces": 2,
                         "symmetry": "Circular", "symmetric_faces": 6}),
    b_top, b_top_edge, b_ok, b_bottom, b_bottom_edge, b_ok, b_flat, b_rim, b_ok,
    c_edit, c_point, c_push, c_ok, d_shape,
    *fb.after("knob", (5.2, -19.3, 0), 1, (-3, -3, 3, 3), 40, [d_face, d_pull], view="below",
              shell=((-10, 0, 0), "below", 0.8)),
], paced_by="state")  # fmt: skip
