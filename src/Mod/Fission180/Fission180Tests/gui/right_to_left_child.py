# SPDX-License-Identifier: LGPL-2.1-or-later
"""The other start of scenario right_to_left (not a scenario of its own): everything with the mouse, in a window that runs
from right to left. A plate 40 x 30 x 10 and a
sketch of its half, 20 x 30.

A  The ribbon's first tab is at the right, the browser at the right of the 3D view, the ViewCube where it always is.
B  A click on the SURFACE tab opens it, one on SOLID goes back.
C  CREATE's drop-down opens under its name, right edge under right edge; Extrude in it opens the dialog, which stands at
   the left of the 3D view.
D  OK in the dialog makes the step (it cuts the half away); what a list shows is still English to the program.
E  The timeline: the newest step is the leftmost. The marker dragged to the right of the newest step rolls it back, to
   the left end brings it back; the button for one step back points to the right.
F  The eye at the right end of a browser row hides the sketch."""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import look_compare as lc
from Fission180Tests.gui import widget_input as w

s = {}


def left(widget):
    return widget.mapToGlobal(QtCore.QPoint(0, 0)).x()


def right(widget):
    return left(widget) + widget.width()


def ribbon():
    from fission180 import shell

    return shell.ribbon()


def tl():
    from fission180 import timeline_ui

    widget = timeline_ui.widget()
    widget.refresh()
    QtWidgets.QApplication.processEvents()
    return widget


def volume():
    shape = s["body"].Shape
    return 0.0 if shape.isNull() else shape.Volume


def setup():
    from fission180 import commands, extrude, sketch_ui

    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("Mirror")
    s["body"] = body = commands.ensure_body()
    xy = sketch_ui.origin_planes(body)["XY_Plane"]
    one = sketch_ui.create_sketch(body, (xy, ""))
    h.draw_rectangle(one, 0, 0, 40, 30)
    extrude.make(body, one, {"distance": 10.0})
    s["two"] = two = sketch_ui.create_sketch(body, (xy, ""))
    h.draw_rectangle(two, 20, 0, 40, 30)
    App.ActiveDocument.recompute()
    Gui.Selection.clearSelection()
    h.fit()


setup.done = lambda: ribbon() is not None and ribbon().isVisible()
setup.done_what = "the ribbon"


def a_places():
    from fission180 import browser_ui, mirror, viewcube_ui

    h.check("A the window runs from right to left", mirror.on() and Gui.getMainWindow().isRightToLeft())
    tabs = ribbon().tab_buttons
    h.check("A SOLID is right of SURFACE", left(tabs["solid"]) > left(tabs["surface"]), (left(tabs["solid"]), left(tabs["surface"])))
    gl, dock = h.gl_widget(), browser_ui._state["dock"]
    h.check("A the browser is right of the 3D view", left(dock) >= right(gl) - 2, (left(dock), right(gl)))
    cubes = [c for c in Gui.getMainWindow().findChildren(viewcube_ui.ViewCube) if c.isVisible()]
    h.check("A the ViewCube is at the 3D view's right", cubes and left(cubes[0]) > left(gl) + gl.width() // 2, len(cubes))


def b_surface():
    w.click(ribbon().tab_buttons["surface"])


b_surface.done = lambda: ribbon().current_tab() == "surface"
b_surface.done_what = "the SURFACE tab"


def b_solid():
    h.check("B a click opens SURFACE", ribbon().current_tab() == "surface", ribbon().current_tab())
    w.click(ribbon().tab_buttons["solid"])


b_solid.done = lambda: ribbon().current_tab() == "solid"
b_solid.done_what = "the SOLID tab"


def c_menu():
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(App.ActiveDocument.Name, s["two"].Name)
    label = lc.group_label("create")

    def read(menu):
        s["menu"] = (right(menu), right(label), menu.mapToGlobal(QtCore.QPoint(0, 0)).y(), label.mapToGlobal(QtCore.QPoint(0, label.height())).y())

    ok = h.choose_from(lambda: w.click(label), ["Extrude"], "CREATE's drop-down", read=read)
    h.check("C CREATE > Extrude", ok)
    edges = s.get("menu", (0, 99, 0, 99))
    h.check("C the menu hangs from the name's right edge", abs(edges[0] - edges[1]) <= 3 and abs(edges[2] - edges[3]) <= 3, edges)


c_menu.done = lc.task_open
c_menu.done_what = "Extrude's dialog"


def d_ok():
    from fission180 import taskui

    form, gl = taskui.current().form, h.gl_widget()
    middle = left(form) + form.width() // 2
    h.check("C the dialog stands at the left of the 3D view", middle < left(gl) + gl.width() // 2, (middle, left(gl), gl.width()))
    h.caught_up()
    h.shot("right_to_left_dialog")
    texts = [c.currentText() for c in form.findChildren(QtWidgets.QComboBox) if c.isVisible()]
    h.check("D the lists are English to the program", "Distance" in texts and "Cut" in texts, texts)
    numbers = [b.text() for b in form.findChildren(QtWidgets.QAbstractSpinBox) if b.isVisible()]
    h.check("D ... and the numbers are as typed", "0.00 mm" in numbers, numbers)
    from Fission180Tests.gui import arrow_input as arrows

    arrows.type_distance("10")
    h.task_button("OK")


d_ok.done = lambda: not lc.task_open()
d_ok.done_what = "the dialog to close"


def e_timeline():
    h.check("D OK made the step: half the plate is gone", abs(volume() - 6000) < 1e-3, volume())
    buttons = tl()._buttons
    places = [left(b) for b in buttons]
    h.check("E the newest step is the leftmost", len(places) == 4 and places == sorted(places, reverse=True), places)
    newest, marker = buttons[-1], tl().marker()
    h.check("E the marker is left of it", right(marker) <= left(newest) + 4, (right(marker), left(newest)))
    w.drag(marker, QtCore.QPoint(4, 4), newest.mapToGlobal(QtCore.QPoint(newest.width() + 1, 4)))


e_timeline.done = lambda: abs(volume() - 12000) < 1e-3
e_timeline.done_what = "the newest step to roll back"


def e_end():
    h.check("E the marker right of the newest step: it is undone", abs(volume() - 12000) < 1e-3, volume())
    h.shot("right_to_left_rolled")
    first = tl()._buttons[-1]
    w.drag(tl().marker(), QtCore.QPoint(4, 4), first.mapToGlobal(QtCore.QPoint(-12, 4)))


e_end.done = lambda: abs(volume() - 6000) < 1e-3
e_end.done_what = "the newest step to come back"


def f_eye():
    from fission180 import browser_ui

    h.check("E the marker at the left end: it is back", abs(volume() - 6000) < 1e-3, volume())
    tree = browser_ui._state["widget"]
    tree.expandAll()
    QtWidgets.QApplication.processEvents()
    s["was"] = s["two"].ViewObject.Visibility
    for item in tree.findItems("", QtCore.Qt.MatchContains | QtCore.Qt.MatchRecursive, 1):
        node = item.data(1, browser_ui.ROLE_NODE)
        if node and node["object"] in (s["two"], s["two"].Name) and node["visible"] is not None:
            tree.scrollToItem(item)
            row = tree.visualRect(tree.indexFromItem(item, 1))
            eye = tree.delegate.eye_rect(row)
            h.check("F the eye is at the row's right end", eye.right() >= row.right() - 2, (eye.right(), row.right()))
            w.click(tree.viewport(), eye.center())
            return
    h.check("F the sketch has a row", False)
    s["was"] = None


f_eye.done = lambda: s.get("was") is None or s["two"].ViewObject.Visibility != s["was"]
f_eye.done_what = "the sketch's eye to change"


def finish():
    h.check("F the eye shows or hides the sketch", s["was"] is not None and s["two"].ViewObject.Visibility != s["was"])


h.run("right_to_left_child", [setup, a_places, b_surface, b_solid, c_menu, d_ok, e_timeline, e_end, f_eye, finish], paced_by="state")
