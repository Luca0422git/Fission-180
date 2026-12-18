# SPDX-License-Identifier: LGPL-2.1-or-later
"""A Select Other list opened and closed leaves nothing behind: the sketch tools started after
it work (found by seam_lines, 2026-12-18: after a long press and Esc, Project (P) in a sketch
did nothing; the same on develop before the seam work).

Two boxes: B1 20 x 20 x 10 at the origin, B2 the same at x 40..60 (another body).

  A  Qt's test events: a long press on B1's top face opens Select Other; the button comes
     up; Esc closes the list. The view's pointer is FreeCAD's plain arrow again (not the
     pointing hand of a held button). A sketch on the XY plane of B1, P: Project runs (the
     sketch sees FreeCAD's tool) and a click on B2's top face projects its four edges.
  B  The same with real input through the X server (x_input: the pointer, the button held
     for the long press, the button up while the list is open, Esc, P, the click), the way
     a person's mouse and keys arrive.
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore
from PySide6 import QtTest

from Fission180Tests.gui import bodies_steps as bs
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import selection_input as si
from Fission180Tests.gui import x_input as xi

V = App.Vector
st = {}
B1_TOP = V(10, 10, 10)
B2_TOP = V(50, 10, 10)


def body(i):
    return bs.bodies()[i]


def setup():
    from fission180 import commands, extrude, sketch_ui

    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("SelectOtherProject")
    first = commands.ensure_body()
    planes = sketch_ui.origin_planes(first)
    for i, x0 in enumerate((0, 40)):
        sketch = sketch_ui.create_sketch(first, (planes["XY_Plane"], ""))
        h.draw_rectangle(sketch, x0, 0, x0 + 20, 20)
        extrude.make(first, sketch, {"distance": 10.0, "operation": "new_body" if i else "join"})
        App.ActiveDocument.recompute()
    Gui.Selection.clearSelection()
    h.fit()
    h.check("two boxes", len(bs.bodies()) == 2, len(bs.bodies()))
    h.check("X input is available", xi.available())


def cursor():
    return h.gl_widget().cursor().shape()


def session():
    from fission180 import sketch_mode

    return sketch_mode.current()


def externals():
    return len(list(st["sk"].ExternalGeo)) - 2


# -- the sketch part, the same for A and B ----------------------------------------------------------
def sketch_steps(tag, real):
    def open_sketch():
        from fission180 import sketch_ui

        planes = sketch_ui.origin_planes(body(0))
        st["sk"] = sketch_ui.create_sketch(body(0), (planes["XY_Plane"], ""))
        App.ActiveDocument.recompute()
        Gui.ActiveDocument.setEdit(st["sk"].Name)

    open_sketch.done = lambda: h.in_sketch() is not None
    open_sketch.done_what = "the sketch to open"

    def press_p():
        st["ext"] = externals()
        view = h.view()
        view.viewTop()
        view.fitAll()
        h.view_still()
        if real:
            xi.move_to(QtCore.QPoint(20, h.gl_widget().height() // 2))
            xi.tap("p")
        else:
            h.press("p")

    def running():
        from fission180 import sketch_project_across

        s = session()
        h.check(
            "%s P: the sketch sees FreeCAD's Project tool running" % tag,
            s is not None and s.tool_running(),
            (cursor(), getattr(s, "_drawing_cursor", None)),
        )
        h.check(
            "%s ...and watches its clicks on other bodies" % tag,
            sketch_project_across.current() is not None,
        )
        pos = h.screen_point(B2_TOP)
        if real:
            xi.click(pos)
        else:
            h.move(pos)
            h.view_drawn()
            QtTest.QTest.mouseClick(h.gl_widget(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, pos)

    def projected():
        h.check(
            "%s a click on B2's top face projects its four edges" % tag,
            externals() - st["ext"] == 4,
            externals() - st["ext"],
        )
        if real:
            xi.tap("escape")
            xi.tap("escape")
        else:
            h.press(QtCore.Qt.Key_Escape)
            h.press(QtCore.Qt.Key_Escape)

    def close():
        Gui.ActiveDocument.resetEdit()
        Gui.Selection.clearSelection()

    close.done = lambda: h.in_sketch() is None
    close.done_what = "the sketch to close"
    for fn in (open_sketch, press_p, running, projected, close):
        fn.__name__ = "%s_%s" % (tag.lower(), fn.__name__)
    return [open_sketch, press_p, running, projected, close]


# -- A: Qt's test events ----------------------------------------------------------------------------
def a_hold():
    h.fit()
    h.click_empty()
    st["pos"] = si.hold(B1_TOP)


def a_list():
    menu = si.select_other_menu()
    h.check("A the Select Other list opens", menu is not None)
    si.let_go(st["pos"])
    if menu is not None:
        QtTest.QTest.keyClick(menu, QtCore.Qt.Key_Escape)


def a_closed():
    h.check("A Esc closed the list", si.select_other_menu() is None)
    h.check(
        "A the view's pointer is the plain arrow again (no button held)",
        cursor() == QtCore.Qt.ArrowCursor,
        cursor(),
    )


# -- B: real input ----------------------------------------------------------------------------------
def b_hold():
    h.fit()
    h.click_empty()
    pos = h.screen_point(B1_TOP)
    xi.glide_to(QtCore.QPoint(pos.x() + 9, pos.y() + 6), steps=3)
    xi.move_to(pos)
    h.view_drawn()
    xi.button(True)


b_hold.done = lambda: si.select_other_menu() is not None
b_hold.done_what = "the Select Other list to open (the button held)"


def b_release():
    xi.button(False)  # (the list is open: a person lets go of the button)


def b_escape():
    h.check("B the list stays open after the button comes up", si.select_other_menu() is not None)
    xi.tap("escape")


b_escape.done = lambda: si.select_other_menu() is None
b_escape.done_what = "Esc to close the list"


def b_closed():
    h.check(
        "B the view's pointer is the plain arrow again (no button held)",
        cursor() == QtCore.Qt.ArrowCursor,
        cursor(),
    )


h.run(
    "select_other_then_project",
    [setup, a_hold, a_list, a_closed]
    + sketch_steps("A", False)
    + [b_hold, b_release, b_escape, b_closed]
    + sketch_steps("B", True),
    paced_by="state",
)
