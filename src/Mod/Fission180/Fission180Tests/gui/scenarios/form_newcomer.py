# SPDX-License-Identifier: LGPL-2.1-or-later
"""One walk through Form as a person who has never seen it, real clicks and keys only.

A  Create Form in an empty design; Box, OK. A tool of the solid world (Fillet) is refused in words.
B  Edit Form: a face on top pulled up; Ctrl+Z inside the dialog, Ctrl+Y, OK.
C  Mirror - Internal; an edge at the bottom creased, its other half follows.
D  A face deleted by mistake with Del: Finish Form makes a surface then, so Fill Hole closes it first;
   it says that creases go, and with Maintain Crease Edges they stay.
E  Finish Form; Shell with the bottom taken away.
F  Ctrl+Z all the way back to the empty design, Ctrl+Y all the way on: the same body.
G  Saved while finished, closed, opened: a double click on the step opens the form with everything in it;
   a point pulled; Finish Form: the shell follows.
H  Edited once more and saved in the middle, closed, opened: the form is still open, nothing lost."""

import os

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import form_body_steps as fb
from Fission180Tests.gui import form_steps as f
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import insert_steps as i

keep = {"n": 0}
FILE = os.path.join(i.OUT, "FormNewcomer.FCStd")


def shot(name):
    keep["n"] += 1
    h.shot("%02d-%s" % (keep["n"], name))


def a_open():
    h.ribbon("Create Form")


def timeline_says():
    from PySide import QtWidgets
    from fission180 import timeline_ui

    return [w.text() for w in timeline_ui.widget().findChildren(QtWidgets.QLabel) if "begin" in w.text() or "form" in w.text()]


def a_empty():
    h.check("the empty timeline says how to go on", any("CREATE" in x for x in timeline_says()), timeline_says())
    shot("empty_form")


def a_made():
    shot("box")
    h.check("24 faces", len(f.cage().faces) == 24, len(f.cage().faces))
    h.press("f")


def a_refused():
    h.check("Fillet's key opens nothing", f.panel() is None and f.session() is not None)
    shot("fillet_key")
    f.session().clear()
    h.fit()
    h.ribbon("Edit Form")


def b_nothing_yet():
    from PySide import QtWidgets

    h.wait_for(lambda: not QtWidgets.QToolTip.isVisible(), "the old hint to go from over the dialog")
    shot("edit_form")
    f.click("faces", f.nearest("faces", -20, -15, 30))


def b_pull():
    keep["cage"] = f.cage().to_text()
    f.drag_arrow(2, 12)


def b_undo():
    shot("pulled")
    keep["pulled"] = f.cage().to_text()
    h.check("pulled", keep["pulled"] != keep["cage"])
    h.press(QtCore.Qt.Key_Z, f.CTRL)


def b_redo():
    h.check("Ctrl+Z", f.cage().to_text() == keep["cage"])
    h.press(QtCore.Qt.Key_Y, f.CTRL)


def b_ok():
    h.check("Ctrl+Y", f.cage().to_text() == keep["pulled"])
    h.task_button("OK")


def c_mirror():
    fb.clean()
    s.menu("SYMMETRY", "Mirror - Internal")


def c_one():
    shot("mirror")
    f.click("faces", f.nearest("faces", 20, -15, 30))


def c_two():
    f.click("faces", f.nearest("faces", 20, 15, 30))


def c_ok():
    shot("mirror_picked")
    h.task_button("OK")


def c_crease():
    h.check("mirrored", len(f.cage().symmetry) == 1, f.cage().symmetry)
    f.session().clear()
    fb.look_from("viewBottom")
    s.menu("MODIFY", "Crease")


def c_edges():
    for at in ((-20, -30), (20, -30), (40, -15), (-40, -15)):
        f.click("edges", f.nearest("edges", *at, 0))


def c_done():
    shot("crease")
    h.task_button("OK")


def d_delete():
    h.check("both halves", len(f.cage().creases) == 8, len(f.cage().creases))
    fb.clean()
    f.click("faces", f.nearest("faces", 40, -15, 8))
    h.press(QtCore.Qt.Key_Delete)


def d_hole():
    shot("deleted")
    h.check("a face gone on both sides", len(f.cage().faces) == 22, len(f.cage().faces))
    s.menu("MODIFY", "Fill Hole")


def d_edge():
    f.click("edges", min(f.cage().rim(), key=lambda e: (f.place("edges", e) - App.Vector(40, -15, 15)).Length))


def d_ok():
    shot("fill_hole")
    keep["said"] = f.panel().message.text()
    h.check("the creases that go are told", "Maintain Crease Edges" in keep["said"], keep["said"])
    s.toggle(f.field("creases"))


def d_kept():
    h.check("kept: nothing to tell", f.panel().message.text() == "", f.panel().message.text())
    h.task_button("OK")


def d_filled():
    h.check("closed again", f.panel() is None and f.cage().is_closed(), keep["said"])
    h.ribbon("Finish Form")


def e_shell():
    shot("finished")
    fb.look_from("below")
    Gui.Selection.clearSelection()
    h.ribbon("Shell")


def e_face():
    h.click(App.Vector(-10, 0, 0))


def e_chain():
    """The first click with Tangent Chain on takes the bottom alone here: a crease goes all round it."""
    p = b.active_panel()
    h.check("the bottom alone", p is not None and len(p.names()) == 1, p and p.names())


def e_type():
    b.type_into(b.task_spinboxes()[0], "2")


def e_ok():
    h.caught_up(b.active_panel())
    shot("shell")
    h.task_button("OK")


def e_done():
    now = fb.solid().Shape
    keep["volume"], keep["steps"] = now.Volume, 0
    h.check("hollow", now.isValid() and now.Volume < 0.6 * f.steps_made()[0].Shape.Volume, now.Volume)
    h.fit()


def f_back():
    """Ctrl+Z until nothing is left to undo."""
    if App.ActiveDocument.UndoCount and keep["steps"] < 40:
        keep["steps"] += 1
        i.undo()
        h.settle("the app to settle after Ctrl+Z")
        f_back()


def f_empty():
    h.check("the timeline's own words again", any("sketch" in x for x in timeline_says()), timeline_says())
    h.check("back to an empty design", not s.bodies() or all(b_.Shape.isNull() for b_ in s.bodies()),
            (keep["steps"], [o.Name for o in App.ActiveDocument.Objects]))  # fmt: skip
    h.check("the design's tabs", f.session() is None and f.tab()[0] == "solid", f.tab())
    shot("undone")
    for _ in range(keep["steps"]):
        i.redo()
        h.settle("the app to settle after Ctrl+Y")


def f_again():
    h.check("the same body again", f.session() is None and abs(fb.solid().Shape.Volume - keep["volume"]) < 1e-6,
            keep["volume"])  # fmt: skip
    shot("redone")


def save():
    os.makedirs(i.OUT, exist_ok=True)
    App.ActiveDocument.saveAs(FILE)


def reopen():
    App.closeDocument(App.ActiveDocument.Name)
    App.openDocument(FILE)
    Gui.ActiveDocument = Gui.getDocument(App.ActiveDocument.Name)


def g_step():
    h.fit()
    s.timeline_double_click(f.steps_made()[0])


def g_open():
    c = f.cage()
    h.check("everything is there", len(c.symmetry) == 1 and len(c.creases) == 8 and c.is_closed(),
            (len(c.symmetry), len(c.creases)))  # fmt: skip
    f.session().clear()
    h.fit()
    shot("opened_again")
    h.ribbon("Edit Form")


def g_point():
    f.click("points", f.nearest("points", 0, 0, 30))


def g_up():
    f.drag_arrow(2, 10)


def g_ok():
    h.task_button("OK")


def g_finish():
    h.ribbon("Finish Form")


def g_followed():
    now = fb.solid().Shape
    h.check("the shell followed", now.isValid() and abs(now.Volume - keep["volume"]) > 5 and not fb.wrong_steps(),
            (now.Volume, keep["volume"], fb.wrong_steps()))  # fmt: skip
    h.fit()
    shot("followed")
    s.timeline_double_click(f.steps_made()[0])


def h_middle():
    keep["cage"] = f.cage().to_text()
    save()


def h_there():
    h.check("the form is open as it was", f.session() is not None and f.cage().to_text() == keep["cage"])
    h.check("FORM alone", f.tab() == ("form", ["form"]), f.tab())
    h.ribbon("Finish Form")


def h_end():
    h.check("and finishes", f.session() is None and fb.solid().Shape.isValid() and not fb.wrong_steps(), fb.wrong_steps())
    b.no_popups("the walk")


h.run("form_newcomer", [
    s.new_design("FormNewcomer"), a_open, a_empty,
    *f.make("Box", {"length": 80.0, "width": 60.0, "height": 30.0}), a_made, a_refused,
    b_nothing_yet, b_pull, b_undo, b_redo, b_ok, c_mirror, c_one, c_two, c_ok, c_crease, c_edges, c_done,
    d_delete, d_hole, d_edge, d_ok, d_kept, d_filled, e_shell, e_face, e_chain, e_type, e_ok, e_done, f_back, f_empty, f_again,
    save, reopen, g_step, g_open, g_point, g_up, g_ok, g_finish, g_followed, h_middle, reopen, h_there, h_end,
], paced_by="state")  # fmt: skip
