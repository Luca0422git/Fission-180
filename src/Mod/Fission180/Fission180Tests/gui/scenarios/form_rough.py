# SPDX-License-Identifier: LGPL-2.1-or-later
"""A form handled roughly, with real clicks and keys.

A  Create Form, Box. Edit Form: Esc in the middle of a drag: the dialog is gone, the form as before.
B  Two moves, Ctrl+Z twice inside the dialog, Cancel: as before.
C  A move, then Simulation from the workspace menu, Animation, a new drawing: each is refused in one
   sentence, the move is kept, the form stays in sight (before, it came back unseen).
D  A second design in front and back again: the form is there. Finish Form: a sound solid without dots of
   its hidden lines on its skin.
E  The form again, a face deleted, Finish Form: it says that the body is open now. Ctrl+Z: a solid again."""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import form_body_steps as fb
from Fission180Tests.gui import form_steps as f
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import simres_steps as sr

keep = {}
NO = QtCore.Qt.NoModifier
LEFT = QtCore.Qt.LeftButton


def text():
    return f.cage().to_text()


def drag_with_key(index, mm, key):
    """The manipulator's arrow dragged half the way, a key, and the rest of the way."""
    t, widget = f.triad(), h.gl_widget()
    grab = t.center + t.axes[index] * (t.size * 0.8)
    h.uncover(grab)
    a, b = h.screen_point(grab), h.screen_point(grab + t.axes[index] * mm)
    h.press_pace()
    h.move(a)
    QtTest.QTest.mousePress(widget, LEFT, NO, a)

    def to(part):
        at = QtCore.QPointF(a.x() + (b.x() - a.x()) * part, a.y() + (b.y() - a.y()) * part)
        QtWidgets.QApplication.sendEvent(widget, QtGui.QMouseEvent(
            QtCore.QEvent.MouseMove, at, QtCore.QPointF(widget.mapToGlobal(at.toPoint())), QtCore.Qt.NoButton,
            LEFT, NO))  # fmt: skip
        QtWidgets.QApplication.processEvents()

    for part in (0.2, 0.4, 0.6):
        to(part)
    keep["dragged"] = f.session().view.look is not None and f.panel().values["move", index] > 1
    h.press(key)
    for part in (0.8, 1.0):
        to(part)
    QtTest.QTest.mouseRelease(widget, LEFT, NO, b)
    QtWidgets.QApplication.processEvents()


def a_open():
    h.ribbon("Create Form")


def edit():
    keep.setdefault("box", text())
    f.session().clear()
    h.ribbon("Edit Form")


def face():
    f.click("faces", f.nearest("faces", 10, -10, 20))


def a_esc():
    drag_with_key(2, 15, QtCore.Qt.Key_Escape)


def a_as_before():
    h.check("the drag was under way", keep["dragged"])
    h.check("Esc: no dialog, the form as before", f.panel() is None and text() == keep["box"])


def move():
    f.drag_arrow(2, 10)


def b_undo():
    h.check("moved", text() != keep["box"])
    h.press(QtCore.Qt.Key_Z, f.CTRL)


def b_cancel():
    h.check("both taken back", text() == keep["box"])
    h.task_button("Cancel")


def b_cancelled():
    h.check("Cancel: as before", f.panel() is None and text() == keep["box"])


def c_simulation():
    keep["moved"] = text()
    h.check("moved once", keep["moved"] != keep["box"])
    sr.workspace("Simulation")


def still_here(what):
    said = QtWidgets.QToolTip.text()
    h.check(what + ": refused in words", QtWidgets.QToolTip.isVisible() and "Finish Form first" in said, said)
    h.check(what + ": still in the form, nothing lost", f.tab() == ("form", ["form"]) and text() == keep["moved"],
            f.tab())  # fmt: skip


def c_animation():
    still_here("Simulation")
    sr.workspace("Animation")


def c_drawing():
    still_here("Animation")
    Gui.runCommand("Fission180_NewDrawing")


def d_second():
    still_here("New Drawing")
    h.shot("refused")
    keep["doc"] = App.ActiveDocument.Name
    s.new_design("Second")()


def d_back():
    h.check("the second design has no form open", f.session() is None and f.tab()[0] == "solid", f.tab())
    App.setActiveDocument(keep["doc"])
    Gui.ActiveDocument = Gui.getDocument(keep["doc"])
    Gui.getMainWindow().setActiveWindow(Gui.ActiveDocument.ActiveView)


def d_there():
    h.check("the form is there again", f.session() is not None and text() == keep["moved"])
    h.shot("back")
    h.ribbon("Finish Form")


def dots():
    """The places the hidden lines are shrunk to."""
    from pivy import coin

    from fission180 import seam_edges, seam_view

    body = fb.solid()
    search = coin.SoSearchAction()
    search.setType(coin.SoCoordinate3.getClassTypeId())
    search.setInterest(coin.SoSearchAction.ALL)
    search.setSearchingAll(True)
    search.apply(body.ViewObject.RootNode)
    paths = [search.getPaths()[i] for i in range(search.getPaths().getLength())]
    places = min(paths, key=lambda p: p.getLength()).getTail()
    lines = seam_edges.polylines(list(seam_view.line_set(body.ViewObject).coordIndex.getValues()))
    return [App.Vector(*places.point[line[0]].getValue()) for line in lines if seam_edges.shrunk(line)]


def d_solid():
    import Part

    shape = fb.solid().Shape
    h.check("a sound solid", shape.isValid() and len(shape.Solids) == 1 and not fb.wrong_steps(), fb.wrong_steps())
    skin, found = Part.Compound(shape.Faces), dots()
    deep = min((skin.distToShape(Part.Vertex(p))[0] for p in found), default=0.0)
    h.check("its hidden lines are deep inside, no dots on the skin", len(found) > 3 and deep > 5, (len(found), deep))
    h.shot("solid")


def e_again():
    s.timeline_double_click(f.steps_made()[0])


def e_face():
    f.session().clear()
    h.fit()
    f.click("faces", f.nearest("faces", 10, -10, 20))
    h.press(QtCore.Qt.Key_Delete)


def e_finish():
    h.check("a face less", len(f.cage().faces) == 23, len(f.cage().faces))
    h.ribbon("Finish Form")


def e_told():
    said = QtWidgets.QToolTip.text()
    h.check("told that it is open", QtWidgets.QToolTip.isVisible() and "surface body" in said, said)
    h.check("a surface body", not fb.solid().Shape.Solids and len(fb.solid().Shape.Faces) > 0)
    h.shot("open")
    h.press(QtCore.Qt.Key_Z, f.CTRL)


def e_undone():
    h.check("Ctrl+Z: back in the form", f.session() is not None and len(f.cage().faces) == 23)
    h.press(QtCore.Qt.Key_Z, f.CTRL)


def e_whole():
    h.check("the face is back", len(f.cage().faces) == 24, len(f.cage().faces))
    h.ribbon("Finish Form")


def e_solid():
    h.check("a solid again", len(fb.solid().Shape.Solids) == 1 and not fb.wrong_steps(), fb.wrong_steps())


h.run("form_rough", [
    s.new_design("Rough"), a_open, *f.make("Box", {"length": 40.0, "width": 40.0}),
    edit, face, a_esc, a_as_before,
    edit, face, move, move, b_undo, b_undo, b_cancel, b_cancelled,
    edit, face, move, c_simulation, c_animation, c_drawing, d_second, d_back, d_there, d_solid,
    e_again, e_face, e_finish, e_told, e_undone, e_whole, e_solid,
], paced_by="state")  # fmt: skip
