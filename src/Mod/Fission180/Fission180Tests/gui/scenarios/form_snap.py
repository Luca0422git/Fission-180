# SPDX-License-Identifier: LGPL-2.1-or-later
"""Edit Form's Object Snap with real clicks: a point of the form set down on another body.

A  A block 60 x 60 x 10; Create Form; a box of 30 mm standing on its middle. Edit Form, the middle point
   of its lid, Object Snap: Snap Direction and Offset show.
B  Dragged down 5: it lies on the block's top (10). Ctrl+Z: where it was. Offset 2: 12.
C  View Space: it goes straight along the view onto the block. Object Snap off: it stays where it is put.
D  The block hidden: the dialog says there is nothing to snap to, and the move is kept. OK."""

import FreeCAD as App
import numpy as np
import Part
from PySide import QtCore

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import form_steps as f
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import mesh_steps

keep = {}


def there():
    """Where the picked point's surface is."""
    look = f.session().view.look
    return look.points[look.verts[keep["top"]]].copy()


def rows():
    return [f.edit_box(n).isVisible() for n in ("snap_way", "snap_off")]


def a_form():
    keep["block"] = s.bodies()[0]
    h.ribbon("Create Form")


def a_edit():
    f.session().clear()
    h.fit()
    h.ribbon("Edit Form")


def a_pick():
    keep["top"] = f.nearest("points", 30, 30, 40)
    f.click("points", keep["top"])
    h.check("no snap rows yet", rows() == [False, False], rows())
    s.toggle(f.edit_box("snap"))
    h.check("Snap Direction and Offset", rows() == [True, True], rows())


def b_drag():
    keep["before"] = f.cage().to_text()
    f.drag_arrow(2, -5)


def b_on():
    h.check("on the block's top", abs(there()[2] - 10) < 1e-4, there())
    h.check("still picked", f.picked("points") == [keep["top"]] and f.triad() is not None)
    h.shot("snapped")
    h.press(QtCore.Qt.Key_Z, f.CTRL)


def b_undone():
    h.check("Ctrl+Z: where it was", f.cage().to_text() == keep["before"])
    mesh_steps.type_field(f.panel().snap_off, "2")
    f.drag_arrow(2, -5)


def b_offset():
    h.check("2 mm above it", abs(there()[2] - 12) < 1e-4, there())
    h.press(QtCore.Qt.Key_Z, f.CTRL)


def c_view():
    mesh_steps.type_field(f.panel().snap_off, "0")
    f.choose("snap_way", "View Space")
    keep["at"] = there()
    f.drag_arrow(2, -5)


def c_seen():
    now = there()
    on = keep["block"].Shape.distToShape(Part.Vertex(*[float(x) for x in now]))[0]
    h.check("on the block", on < 1e-4 and np.linalg.norm(now - keep["at"]) > 1, (on, now))
    way, eye = now - keep["at"], np.array(h.view().getViewDirection())
    # (the drag moved it straight down before: what is left runs along the view)
    left = way - eye * (way @ eye)
    h.check("straight along the view", np.linalg.norm(left[:2] - (left[2] * -eye[:2] * eye[2] / (1 - eye[2] ** 2))) < 0.05,
            (way, left))  # fmt: skip
    h.press(QtCore.Qt.Key_Z, f.CTRL)


def c_off():
    s.toggle(f.edit_box("snap"))
    f.drag_arrow(2, 6)


def c_stays():
    h.check("off: left where it is put", f.cage().points[keep["top"]][2] > 44, f.cage().points[keep["top"]])
    h.task_button("OK")


def d_hide():
    keep["block"].Visibility = False
    h.ribbon("Edit Form")


def d_pick():
    f.click("points", keep["top"])
    if not f.edit_box("snap").isChecked():
        s.toggle(f.edit_box("snap"))
    keep["z"] = f.cage().points[keep["top"]][2]
    f.drag_arrow(2, 6)


def d_said():
    h.check("it says so", "no other body in sight" in f.panel().message.text(), f.panel().message.text())
    h.check("the move is kept", f.cage().points[keep["top"]][2] > keep["z"] + 4)
    h.task_button("OK")


def d_end():
    h.check("closed", f.panel() is None and App.ActiveDocument is not None)


h.run("form_snap", [
    s.new_design("FormSnap"), *s.box_steps("Block", (0, 0, 60, 60), 10, None),
    a_form, *f.make("Box", {"length": 30.0, "width": 30.0, "height": 30.0}),
    a_edit, a_pick, b_drag, b_on, b_undone, b_offset, c_view, c_seen, c_off, c_stays,
    d_hide, d_pick, d_said, d_end,
], paced_by="state")  # fmt: skip
