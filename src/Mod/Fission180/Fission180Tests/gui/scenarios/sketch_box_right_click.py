# SPDX-License-Identifier: LGPL-2.1-or-later
"""A selection box in a sketch, disturbed half way (the bug hunt of 2026-12-21). Real mouse
buttons and keys (x_input): what a menu does with a held button does not show otherwise.

An open sketch with a rectangle 40 x 30 and a circle.

  A  a right-click while a window is dragged round the rectangle: no menu opens (it took the left
     button's release: the box was lost, a pointing hand stayed on the view and the next box
     selected nothing); the box goes on and selects the rectangle
  B  a crossing box over the rectangle's right side then selects that line
  C  Esc while a box is dragged: nothing is selected, the sketch stays open; the next box works
  D  a right-click with no drag still opens the sketch's menu
  E  the same in the model, no sketch open: no menu opens, the box is given up (another button
     always did that there), and the next box selects the block's faces
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import x_input as xi

V = App.Vector
s = {}
RECTANGLE = ["Edge1", "Edge2", "Edge3", "Edge4"]


def setup():
    from fission180 import commands, sketch_ui

    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("BoxRightClick")
    body = commands.ensure_body()
    xy = (sketch_ui.origin_planes(body)["XY_Plane"], "")
    sketch = s["sketch"] = sketch_ui.create_sketch(body, xy)
    h.draw_rectangle(sketch, 0, 0, 40, 30)
    h.draw_circle(sketch, 60, 15, 8)
    App.ActiveDocument.recompute()
    sketch_ui.open_sketch(sketch)
    h.view().fitAll()


def at(x, y):
    return h.screen_point(V(x, y, 0))


def curves():
    from fission180 import sketch_select

    return sorted(n for n in sketch_select.selected_names(s["sketch"]) if n.startswith("Edge"))


def menu():
    popup = QtWidgets.QApplication.activePopupWidget()
    return popup is not None


def button(down, number=1):
    xi.button(down, number)
    xi._pump(30)  # input pace: a hand's press


def begin_window():
    xi.move_to(at(-5, 35))
    button(True)
    xi.move_to(at(10, 25))
    xi.move_to(at(20, 20))


def a_disturbed():
    begin_window()
    button(True, 3)
    button(False, 3)
    h.check("A no menu in the middle of a box", not menu())
    xi.move_to(at(45, -5))
    button(False)


def a_check():
    h.check("A the box goes on: the rectangle", curves() == RECTANGLE, curves())
    shape = h.gl_widget().cursor().shape()
    h.check("A no pointing hand stays", shape == QtCore.Qt.ArrowCursor, shape)


def crossing():
    xi.press_drag_release(at(45, 20), at(35, 10))


def b_check():
    h.check("B the next box works", curves() == ["Edge2"], curves())


def c_escape():
    h.click_empty()
    begin_window()
    xi.tap("escape")
    xi.move_to(at(45, -5))
    button(False)


def c_check():
    h.check("C Esc in the middle of a box: nothing", curves() == [], curves())
    h.check("C ...the sketch stays open", h.in_sketch() is s["sketch"])


def d_menu():
    xi.move_to(at(20, 40))
    button(True, 3)
    button(False, 3)


d_menu.done = menu
d_menu.done_what = "the sketch's right-click menu"


def d_check():
    h.check("D a plain right-click opens the menu", menu())
    h.close_menus()


def finish():
    h.ribbon("Finish Sketch")


def e_block():
    from fission180 import extrude

    extrude.make(s["sketch"].getParentGeoFeatureGroup(), s["sketch"], {"distance": 20.0})
    App.ActiveDocument.recompute()
    h.fit()
    h.click_empty()


def corners():
    """Two opposite pixels of the view round the whole block."""
    box = h.body().Shape.BoundBox
    spots = [h.screen_point(box.getPoint(i)) for i in range(8)]
    xs, ys = [p.x() for p in spots], [p.y() for p in spots]
    return QtCore.QPoint(min(xs) - 15, min(ys) - 15), QtCore.QPoint(max(xs) + 15, max(ys) + 15)


def e_disturbed():
    start, end = corners()
    xi.move_to(start)
    button(True)
    xi.move_to(QtCore.QPoint((start.x() + end.x()) // 2, (start.y() + end.y()) // 2))
    button(True, 3)
    button(False, 3)
    h.check("E no menu in the middle of a box", not menu())
    xi.move_to(end)
    button(False)


def picked():
    return [n for sel in Gui.Selection.getSelectionEx() for n in sel.SubElementNames]


def e_next():
    xi.press_drag_release(*corners())


def e_check():
    h.check("E the next box: the block's faces", any("Face" in n for n in picked()), picked())


h.run(
    "sketch_box_right_click",
    [
        setup,
        a_disturbed,
        a_check,
        crossing,
        b_check,
        c_escape,
        c_check,
        crossing,
        b_check,
        d_menu,
        d_check,
        finish,
        e_block,
        e_disturbed,
        e_next,
        e_check,
    ],
    paced_by="state",
)
