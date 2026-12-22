# SPDX-License-Identifier: LGPL-2.1-or-later
"""FORM > Edit Form with a hand on the mouse, on a box 40 x 40 x 40 of 24 faces.

A  Edit Form with nothing picked; a click on the point in the lid's middle: the manipulator is there.
   Its Z arrow dragged 10 mm: the point alone goes up, the smooth body follows; Ctrl+Z takes the drag
   back and the dialog stays; Ctrl+Y brings it back.
B  Numerical Inputs: Z Distance 12 typed: 32 exactly. Rotation and Scale show other handles.
C  Another point with Ctrl: two; Selection Space; a face; Alt + drag of its arrow: 4 new faces, the
   face went along. OK: one undo step.
D  Ctrl+Z: the box; Ctrl+Y. Edit Form again, a drag, Esc: as it was.
E  Soft Modification: the points round about go part of the way. Body: the whole box moves."""

from PySide import QtCore

from Fission180Tests.gui import form_steps as f
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import insert_steps as i

keep = {}


def a_ok():
    f.field("direction").setCurrentText("Symmetric")
    for side in ("length", "width", "height"):
        f.type_in(side, "40")
    h.task_button("OK")


def a_edit():
    f.session().clear()
    h.fit()
    h.ribbon("Edit Form")


def a_pick():
    h.check("open, no manipulator yet", f.panel() is not None and f.triad() is None)
    keep["top"] = f.nearest("points", 0, 0, 20)
    f.click("points", keep["top"])


def a_drag():
    h.check("the manipulator on the point", f.triad() is not None and f.picked("points") == [keep["top"]])
    h.shot("manipulator")
    f.drag_arrow(2, 10)


def a_moved():
    z = f.cage().points[keep["top"]][2]
    h.check("up about 10", 28 < z < 32, z)
    h.check("only it", f.heights()[:3] == [-20.0, 0.0, 20.0] and len(f.heights()) == 4, f.heights())
    keep["z"] = z
    h.shot("dragged")
    h.press(QtCore.Qt.Key_Z, f.CTRL)


def a_undone():
    h.check("Ctrl+Z: back, still open", f.panel() is not None and f.heights() == [-20, 0, 20], f.heights())
    h.press(QtCore.Qt.Key_Y, f.CTRL)


def b_numbers():
    h.check("Ctrl+Y: up again", f.cage().points[keep["top"]][2] == keep["z"], f.heights())
    h.press(QtCore.Qt.Key_Z, f.CTRL)


def b_type():
    f.edit_box("numbers").setChecked(True)
    from Fission180Tests.gui import mesh_steps

    mesh_steps.type_field(f.panel().boxes["move", 2], "12")


def b_modes():
    h.check("12 typed: 32", abs(f.cage().points[keep["top"]][2] - 32) < 1e-6, f.heights())
    f.choose("mode", "Rotation")
    kinds = {k for k, _i in f.triad().materials}
    h.check("Rotation: discs only", kinds == {"turn"}, kinds)
    f.choose("mode", "Scale")
    kinds = {k for k, _i in f.triad().materials}
    h.check("Scale: cubes only", kinds == {"scale"}, kinds)
    h.shot("scale")
    f.choose("mode", "All")
    f.edit_box("numbers").setChecked(False)
    f.click("points", f.nearest("points", 20, -20, 20), f.CTRL)


def c_two():
    h.check("two points", len(f.picked("points")) == 2, f.picked("points"))
    f.choose("space", "Selection Space")
    keep["face"] = f.nearest("faces", 12, -20, -12)
    f.click("faces", keep["face"])


def c_alt():
    h.check("one face, its arrow out of it", f.picked("faces") == [keep["face"]] and f.triad().axes[2].y < -0.5,
            f.triad().axes[2])  # fmt: skip
    h.shot("face")
    f.drag_arrow(2, 15, f.ALT)


def c_pulled():
    c = f.cage()
    h.check("4 new faces", len(c.faces) == 28 and not c.problems(), len(c.faces))
    y = min(c.points[p][1] for p in c.faces[keep["face"]])
    h.check("pulled out", y < -28, y)
    h.check("still picked", f.picked("faces") == [keep["face"]], f.picked("faces"))
    h.shot("pulled")
    keep["text"] = c.to_text()
    h.task_button("OK")


def c_done():
    h.check("kept", f.panel() is None and f.cage().to_text() == keep["text"])
    i.undo()


def d_undone():
    h.check("Ctrl+Z: the box again, all at once", len(f.cage().faces) == 24 and f.heights() == [-20, 0, 20],
            f.heights())  # fmt: skip
    i.redo()


def d_again():
    h.check("Ctrl+Y", f.cage().to_text() == keep["text"])
    h.ribbon("Edit Form")


def d_drag():
    f.click("points", keep["top"])
    f.drag_arrow(2, 10)


def d_esc():
    h.check("dragged", f.cage().to_text() != keep["text"])
    h.press(QtCore.Qt.Key_Escape)


def d_as_before():
    h.check("Esc: as it was", f.panel() is None and f.cage().to_text() == keep["text"])
    i.undo()


def e_soft():
    h.ribbon("Edit Form")


def e_pick():
    f.choose("space", "World Space")
    f.click("points", keep["top"])
    f.edit_box("soft").setChecked(True)
    f.edit_box("numbers").setChecked(True)
    from Fission180Tests.gui import mesh_steps

    mesh_steps.type_field(f.panel().reach, "40")
    f.choose("transition", "Linear")
    mesh_steps.type_field(f.panel().boxes["move", 2], "10")


def e_part():
    c = f.cage()
    beside = c.points[f.nearest("points", 20, 0, 25)]
    h.check("20 mm beside it: half the way", abs(f.cage().points[keep["top"]][2] - 30) < 1e-6
            and 25.0 in f.heights(), (f.heights(), beside))  # fmt: skip
    h.shot("soft")
    f.edit_box("soft").setChecked(False)
    f.choose("filter", "Body")
    f.click("faces", f.nearest("faces", 12, -20, 8))


def e_body():
    h.check("the body picked", len(f.picked("bodies")) == 1, f.picked("bodies"))
    keep["points"] = f.cage().points.copy()
    f.drag_arrow(0, 12)


def e_all():
    way = f.cage().points - keep["points"]
    h.check("all of it moved along X alike", 8 < way[0][0] < 16 and abs(way - way[0]).max() < 1e-9, way[0])
    f.choose("filter", "All")
    h.task_button("OK")


def e_end():
    f.session().clear()
    h.press(QtCore.Qt.Key_2, f.ALT)


def e_frame():
    h.check("Alt+2: Control Frame", f.session().view.mode == "Control Frame")
    h.shot("frame")
    h.press(QtCore.Qt.Key_1, f.ALT)


def e_mode():
    h.check("Alt+1: Box", f.session().view.mode == "Box")
    h.shot("box")


h.run("form_edit",
      [i.new_design("FormEdit"), lambda: h.ribbon("Create Form"), lambda: h.ribbon("Box"), f.top_plane, a_ok, a_edit,
       a_pick, a_drag, a_moved, a_undone, b_numbers, b_type, b_modes, c_two, c_alt, c_pulled, c_done,
       d_undone, d_again, d_drag, d_esc, d_as_before, e_soft, e_pick, e_part, e_body, e_all, e_end, e_frame, e_mode],
      paced_by="state")  # fmt: skip
