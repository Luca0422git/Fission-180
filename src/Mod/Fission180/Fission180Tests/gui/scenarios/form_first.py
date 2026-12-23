# SPDX-License-Identifier: LGPL-2.1-or-later
"""The FORM workspace from the ribbon to the timeline, with real clicks only.

A  Create Form: FORM is the only tab. Box 40 x 40 x 40 with 2 faces along each side: 24 faces.
B  A click on a face, an edge, a point; Ctrl adds; a click beside clears; a double click on an edge
   takes its loop (8 edges round the box); a box over everything takes the faces in sight.
C  Crease with 4 edges round the lid clicked in the dialog, Cancel, again, OK: one undo step; Ctrl+Z,
   Ctrl+Y.
D  Extrude's key E is refused while the form is open. Finish Form: one body, one step in the
   timeline, the volume of the surface; the design's tabs are back.
E  Ctrl+Z comes back into the form, Ctrl+Y finishes it again. A double click on the step opens it
   with its crease; UnCrease; Finish Form: another volume, still one step. Edited again and
   cancelled: nothing changed.
F  Cancelled by mistake: Ctrl+Z brings the form back with the work in it, Ctrl+Y cancels it again."""

import FreeCAD as App
from PySide import QtCore

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import form_steps as f
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import insert_steps as i

keep = {}


def volume():
    return f.steps_made()[0].Shape.Volume


def surface_volume(cage):
    from fission180 import form_subdiv

    return form_subdiv.Refined(cage, 5).volume()


def a_headset():
    """In the headset Create Form only says where forms are made (VR is pretended for this one call)."""
    from fission180 import commands, form_ui, vr_view

    said, kept = [], (vr_view.running, commands.tell)
    vr_view.running, commands.tell = (lambda: True), said.append
    try:
        form_ui.create_form()
    finally:
        vr_view.running, commands.tell = kept
    h.check("in the headset: no form, and a word why", not form_ui.is_open() and "on a computer" in " ".join(said), said)


def a_open():
    h.ribbon("Create Form")


def a_tab():
    h.check("the form is open", f.session() is not None)
    h.check("FORM alone", f.tab() == ("form", ["form"]), f.tab())
    h.shot("empty")


def a_shown():
    h.check("the box is there", len(f.cage().faces) == 24, len(f.cage().faces))
    h.shot("box")


def b_face():
    c = f.cage()
    h.check("24 faces, named", len(c.faces) == 24 and f.session().visit.bodies[0].name == "Body1",
            f.session().visit.bodies[0].name)
    f.session().clear()
    h.fit()


def b_click():
    keep["face"] = f.nearest("faces", 10, -10, 20)
    f.click("faces", keep["face"])
    h.check("a face picked", f.picked("faces") == [keep["face"]], f.picked("faces"))
    e = f.nearest("edges", 10, 0, 20)
    f.click("edges", e, f.CTRL)
    h.check("Ctrl: an edge too", f.picked("edges") == [e] and len(f.picked("faces")) == 1, f.picked("edges"))
    p = f.nearest("points", 0, 0, 20)
    f.click("points", p)
    h.check("a point alone", f.picked("points") == [p] and not f.picked("faces"), f.picked("points"))
    h.shot("picked_point")
    h.click_empty()
    h.check("beside: nothing", not any(f.session().picks.values()), f.session().picks)


def b_loop():
    e = f.nearest("edges", 10, 0, 20)
    h.double_click(f.place("edges", e))
    h.check("the loop of 8", len(f.picked("edges")) == 8, f.picked("edges"))
    h.shot("loop")
    gl = h.gl_widget()
    h.drag(QtCore.QPoint(30, 60), QtCore.QPoint(gl.width() - 200, gl.height() - 60))
    n = len(f.picked("faces"))
    h.check("a box round it: the faces in sight", n >= 12, n)
    f.session().clear()


def c_crease():
    s.menu("MODIFY", "Crease")


def c_pick():
    keep["edges"] = [f.nearest("edges", *at) for at in ((0, -20, 20), (20, 0, 20))]
    c = f.cage().copy(f.cage().points.round(6))
    keep["rim"] = [e for e in c.edges() if all(c.points[p][2] == 20 for p in e)
                   and any(all(abs(c.points[p][k]) == 20 and c.points[p][k] == c.points[e[0]][k]
                               for p in e) for k in (0, 1))]  # fmt: skip
    h.check("8 edges round the lid", len(keep["rim"]) == 8, keep["rim"])
    seen = [e for e in keep["rim"] if all(c.points[p][0] == 20 for p in e) or all(c.points[p][1] == -20 for p in e)]
    keep["seen"] = seen
    f.click("edges", seen[0])


def c_more():
    h.check("one picked, one crease shown", len(f.session().shown.cage.creases) == 1,
            f.session().shown.cage.creases)  # fmt: skip
    f.click("edges", keep["seen"][1])


def c_cancel():
    h.check("two creases shown", len(f.session().shown.cage.creases) == 2)
    h.shot("crease_dialog")
    h.press(QtCore.Qt.Key_Escape)


def c_again():
    h.check("Esc: no crease", not f.cage().creases and f.panel() is None)
    for n, e in enumerate(keep["seen"]):
        f.click("edges", e, f.CTRL if n else QtCore.Qt.NoModifier)
    h.check("four picked before the command", len(f.picked("edges")) == 4, f.picked("edges"))
    s.menu("MODIFY", "Crease")


def c_ok():
    h.check("taken over by the dialog", len(f.session().shown.cage.creases) == 4)
    h.task_button("OK")


def c_undo():
    h.check("four creases", f.cage().creases == set(keep["seen"]))
    h.shot("creased")
    i.undo()


def c_redo():
    h.check("Ctrl+Z: none", not f.cage().creases and f.session() is not None)
    i.redo()


def d_key():
    h.check("Ctrl+Y: four", len(f.cage().creases) == 4)
    h.press("e")


def d_finish():
    h.check("E is refused", not App.ActiveDocument.HasPendingTransaction and f.session() is not None)
    keep["volume"] = surface_volume(f.cage())
    h.ribbon("Finish Form")


def d_done():
    h.check("the form is closed", f.session() is None)
    h.check("the design's tabs", f.tab()[0] == "solid" and "form" not in f.tab()[1], f.tab())
    h.check("one solid", len(f.steps_made()) == 1 and f.steps_made()[0].Shape.isValid())
    h.check("its volume", abs(volume() / keep["volume"] - 1) < 1e-3, (volume(), keep["volume"]))
    h.check("one step in the timeline", len(i.timeline_titles()) == 1, i.timeline_titles())
    h.shot("finished")
    i.undo()


def e_back():
    h.check("Ctrl+Z: in the form again", f.session() is not None and len(f.cage().creases) == 4)
    h.check("no solid", not f.steps_made())
    i.redo()


def e_edit():
    h.check("Ctrl+Y: finished again", f.session() is None and len(f.steps_made()) == 1)
    keep["body"] = f.steps_made()[0].getParentGeoFeatureGroup().Name
    s.timeline_double_click(f.steps_made()[0])


def e_uncrease():
    h.check("opened with its creases", f.session() is not None and len(f.cage().creases) == 4)
    h.check("the solid is out of sight", not s.shown(h.App.ActiveDocument.getObject(keep["body"])))
    h.shot("edited")
    f.click("edges", keep["seen"][0])
    s.menu("MODIFY", "UnCrease")


def e_ok():
    h.task_button("OK")


def e_finish():
    h.check("three left", len(f.cage().creases) == 3, f.cage().creases)
    keep["volume"] = volume()
    h.ribbon("Finish Form")


def e_changed():
    h.check("another volume, one step", volume() < keep["volume"] - 1 and len(f.steps_made()) == 1,
            (volume(), keep["volume"]))  # fmt: skip
    s.timeline_double_click(f.steps_made()[0])


def e_cancel():
    keep["volume"] = volume()
    keep["faces"] = len(f.cage().faces)
    f.click("edges", keep["seen"][0])
    h.press(QtCore.Qt.Key_Delete)
    s.menu("FINISH FORM", "Cancel Form")


def e_end():
    h.check("cancelled: as it was", f.session() is None and abs(volume() - keep["volume"]) < 1e-6)
    i.undo()


def f_back():
    h.check("Ctrl+Z after Cancel: the form again, its edge still deleted",
            f.session() is not None and len(f.cage().faces) < keep["faces"],
            f.session() and (len(f.cage().faces), keep["faces"]))  # fmt: skip
    i.redo()


def f_end():
    h.check("Ctrl+Y: cancelled again", f.session() is None and abs(volume() - keep["volume"]) < 1e-6)
    h.shot("end")


h.run("form_first",
      [i.new_design("FormFirst"), a_headset, a_open, a_tab, *f.make("Box", f.CUBE), a_shown, b_face, b_click, b_loop, c_crease,
       c_pick, c_more, c_cancel, c_again, c_ok, c_undo, c_redo, d_key, d_finish, d_done, e_back, e_edit,
       e_uncrease, e_ok, e_finish, e_changed, e_cancel, e_end,
       f_back, f_end], paced_by="state")  # fmt: skip
