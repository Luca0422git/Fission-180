# SPDX-License-Identifier: LGPL-2.1-or-later
"""A ball with one sharp line that fades out into its smooth side, made hollow (with clicks only): FreeCAD's
own shell never makes that wall, form_shell does.

A  Create Form; Sphere, 60 across; one edge at its top creased; Finish Form.
B  Shell, the body picked in the browser, 2 mm: hollow, its inside 2 mm under the outside.
C  40 mm typed instead: said in the dialog, the hollow body stays; 3 mm: that one is made. Undo, redo.
D  The form opened again, a side pulled out: the wall follows."""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import form_body_steps as fb
from Fission180Tests.gui import form_steps as f
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import shell_draft_steps as sd

keep = {}


def wall():
    """How far the inside is from the outside, at the middle of each inner face."""
    import Part

    shape = fb.solid().Shape
    if len(shape.Shells) != 2:
        return []
    out, inside = sorted(shape.Shells, key=lambda one: -abs(one.BoundBox.DiagonalLength))
    skin = Part.Compound(out.Faces)
    places = [face.valueAt(*[sum(face.ParameterRange[k : k + 2]) / 2 for k in (0, 2)]) for face in inside.Faces]
    return [skin.distToShape(Part.Vertex(p))[0] for p in places]


def a_open():
    h.ribbon("Create Form")


def a_crease():
    fb.clean()
    s.menu("MODIFY", "Crease")


def a_edge():
    f.click("edges", f.nearest("edges", 2, 0, 30))


def a_ok():
    h.shot("crease")
    h.task_button("OK")


def a_finish():
    h.check("one sharp line", len(f.cage().creases) == 1, len(f.cage().creases))
    h.ribbon("Finish Form")


def b_body():
    keep["ball"] = fb.solid().Shape.Volume
    h.check("one solid", len(fb.solid().Shape.Solids) == 1)
    Gui.Selection.clearSelection()
    sd.click_browser_row(fb.solid().Label)


def b_shell():
    h.ribbon("Shell")


def b_type():
    b.type_into(b.task_spinboxes()[0], "2")


def b_made():
    panel = b.active_panel()
    h.caught_up(panel)
    h.check("no message", panel.message.text() == "", panel.message.text())
    seen = wall()
    h.check("2 mm all over", seen and max(abs(x - 2) for x in seen) < 0.05, seen and (min(seen), max(seen)))
    b.type_into(b.task_spinboxes()[0], "40")


def c_too_thick():
    panel = b.active_panel()
    h.caught_up(panel)
    text = panel.message.text()
    h.shot("too_thick")
    h.check("too thick: said, with the thickest", "does not go here" in text or "Largest" in panel.limit_label.text(),
            (text, panel.limit_label.text()))  # fmt: skip
    b.type_into(b.task_spinboxes()[0], "3")


def c_ok():
    h.caught_up(b.active_panel())
    h.task_button("OK")


def c_made():
    seen = wall()
    h.check("3 mm all over", seen and max(abs(x - 3) for x in seen) < 0.06, seen and (min(seen), max(seen)))
    h.check("nothing wrong after the shell", not fb.wrong_steps(), fb.wrong_steps())
    keep["hollow"] = fb.solid().Shape.Volume
    h.fit()
    h.shot("hollow")
    h.press(QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)


def c_undone():
    h.check("undone: the whole ball", abs(fb.solid().Shape.Volume / keep["ball"] - 1) < 1e-9)
    h.press(QtCore.Qt.Key_Y, QtCore.Qt.ControlModifier)


def c_redone():
    h.check("redone: hollow", abs(fb.solid().Shape.Volume / keep["hollow"] - 1) < 1e-9)
    s.timeline_double_click(f.steps_made()[0])


def d_edit():
    f.session().clear()
    h.fit()
    h.ribbon("Edit Form")


def d_face():
    f.click("faces", f.nearest("faces", 10, -28, 5))


def d_pull():
    f.choose("space", "Selection Space")
    f.drag_arrow(2, 8)


def d_ok():
    h.task_button("OK")


def d_finish():
    h.ribbon("Finish Form")


def d_followed():
    seen = wall()
    h.check("the wall followed", seen and max(abs(x - 3) for x in seen) < 0.06, seen and (min(seen), max(seen)))
    h.check("nothing wrong", not fb.wrong_steps() and fb.solid().Shape.isValid(), fb.wrong_steps())
    h.check("the ball is another one", f.steps_made()[0].Shape.Volume > keep["ball"] + 1)
    h.fit()
    h.shot("followed")
    b.no_popups("form_body_ball")
    h.check("no errors", App.ActiveDocument is not None and not sd.report_errors(), sd.report_errors())


h.run("form_body_ball", [
    s.new_design("FormBall"), a_open, *f.make("Sphere", {"diameter": 60.0}), a_crease, a_edge, a_ok, a_finish,
    b_body, b_shell, b_type, b_made, c_too_thick, c_ok, c_made, c_undone, c_redone,
    d_edit, d_face, d_pull, d_ok, d_finish, d_followed,
], paced_by="state")  # fmt: skip
