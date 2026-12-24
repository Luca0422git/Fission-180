# SPDX-License-Identifier: LGPL-2.1-or-later
"""Sizes typed while drawing on a sheet, the sheet's right-click menu, and a sketch that lies
round a view (its inside belongs to the view).

The plate's Top view (drawing2_steps), 80 x 50, its corner at (-40, -25).
A  A line from the corner: 30, Tab, 90, Enter: 30 mm straight up. A rectangle 20 x 10 typed. A
   circle round hole 1: 24 typed, 12 mm radius. A box shows the size while the mouse moves.
B  A frame round the whole view. A click inside it, off its lines, selects the view; on its line
   the sketch.
C  Right click on the frame: Edit Sketch opens it; in a running command the menu has OK and
   Cancel. Right click, Delete takes the sketch away.
D  Right click on the view: Edit View first in the list, Arrange Dimensions in it."""

import FreeCADGui as Gui
from Fission180Tests.gui import drawing2_steps as w
from Fission180Tests.gui import drawing_input as d
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import widget_input as wi
from PySide import QtCore, QtWidgets

state = {}


def panel():
    return d.panel_of("SketchPanel")


def shapes():
    return panel().shapes


def near(a, b, tol=1e-6):
    return len(a) == len(b) and all(abs(p - q) <= tol for p, q in zip(a, b))


def selected():
    return [s.Object.Name for s in Gui.Selection.getSelectionEx("", 0)]


def menu():
    from fission180 import marking_menu

    widget = marking_menu._last_menu["widget"]
    try:
        return widget if widget is not None and widget.isVisible() else None
    except RuntimeError:
        return None


def right_click(u, v):
    view = d.gv()
    pos = d.widget_point(*w.at(u, v))
    wi.right_press_release(view.viewport(), pos)


def entries():
    listing = menu().findChild(QtWidgets.QListWidget, "Fission180MarkingList")
    return [listing.item(i).text().split("    ")[0] for i in range(listing.count())]


def choose(label):
    """Click a list row or a button of the ring."""
    listing = menu().findChild(QtWidgets.QListWidget, "Fission180MarkingList")
    for i in range(listing.count()):
        if listing.item(i).text().split("    ")[0] == label:
            wi.click(listing.viewport(), listing.visualItemRect(listing.item(i)).center())
            return True
    for button in menu().findChildren(QtWidgets.QToolButton):
        if button.text() == label:
            wi.click(button)
            return True
    return h.check("%s in the menu" % label, False, entries())


# -- A ------------------------------------------------------------------------------------------
def a_command():
    w.menu("CREATE", "Create Sketch")


def a_line():
    from fission180 import drawing_ui

    w.click(5.0, 3.0)
    w.click(-40.0, -25.0)
    w.move(-30.0, 0.0)
    boxes = panel().boxes.widgets
    h.check("two boxes show the line's size", sorted(boxes) == ["angle", "length"], list(boxes))
    h.check("shown on the sheet", all(b.isVisible() for b in boxes.values()))
    shown = boxes["length"].text()
    # (the pointer stands on a whole pixel: how near that is to 26.93 depends on the zoom)
    pixel = drawing_ui.mm_per_pixel(d.gv(), d.page()) / w.base().Scale
    parts = shown.split()
    h.check("L with the length", parts[0] == "L" and abs(float(parts[1]) - 26.926) <= pixel, shown)
    d.key("30")
    d.key(QtCore.Qt.Key_Tab)
    d.key("90")
    h.shot("drawing_sketch_sizes")
    d.key(QtCore.Qt.Key_Return)


def a_rect():
    if h.check("a line", len(shapes()) == 1, shapes()):
        got = shapes()[0]["line"]
        h.check("30 mm straight up", near(got, (-40.0, -25.0, -40.0, 5.0)), got)
    h.check("the line goes on", panel().start is not None)
    d.key(QtCore.Qt.Key_Escape)
    wi.click(panel().buttons["rect"])
    w.click(50.0, -20.0)
    state["at"] = panel().start
    w.move(57.0, -10.0)
    d.key("20")
    d.key(QtCore.Qt.Key_Tab)
    d.key("10")
    w.click(57.0, -10.0)


def a_circle():
    if h.check("a rectangle", len(shapes()) == 2, shapes()):
        x, y = state["at"]
        got = shapes()[1]["rect"]
        h.check("20 x 10", near(got, (x, y, x + 20.0, y + 10.0)), (got, state["at"]))
    wi.click(panel().buttons["circle"])
    w.click(*w.HOLE1)
    w.move(-10.0, -10.0)
    d.key("0")
    d.key(QtCore.Qt.Key_Return)
    h.check("0 is refused with why", "more than 0" in panel().message.text(), panel().message.text())
    d.key("24")
    d.key(QtCore.Qt.Key_Return)


def a_made():
    if h.check("a circle", len(shapes()) == 3, shapes()):
        got = shapes()[2]["circle"]
        h.check("24 mm across, round the hole", near(got, w.HOLE1 + (12.0,)), got)
    h.check("no box is left", not panel().boxes.widgets)
    w.ok()


a_made.done = lambda: d.panel() is None
a_made.done_what = "the dialog is closed"


# -- B ------------------------------------------------------------------------------------------
def b_frame():
    w.menu("CREATE", "Create Sketch")


def b_draw():
    w.click(5.0, 3.0)
    wi.click(panel().buttons["rect"])
    w.click(-50.0, -40.0)
    w.click(80.0, 40.0)
    w.ok()


b_draw.done = lambda: d.panel() is None
b_draw.done_what = "the dialog is closed"


def b_click_view():
    found = w.annotations("sketch")
    h.check("two sketches", len(found) == 2, found)
    state["frame"] = found[-1].Name
    Gui.Selection.clearSelection()
    w.click(35.0, -10.0)


def b_view():
    h.check("inside the frame: the view", selected() == [w.base().Name], selected())
    Gui.Selection.clearSelection()
    w.click(15.0, -40.0)


def b_sketch():
    h.check("on its line: the sketch", selected() == [state["frame"]], selected())
    right_click(15.0, -40.0)


b_sketch.done = lambda: menu() is not None
b_sketch.done_what = "the right-click menu is open"


# -- C ------------------------------------------------------------------------------------------
def c_menu():
    h.check("Edit Sketch comes first", entries()[0] == "Edit Sketch", entries())
    choose("Edit Sketch")


c_menu.done = lambda: panel() is not None
c_menu.done_what = "the sketch's dialog is open"


def c_dialog():
    h.check("the frame's one rectangle", len(shapes()) == 1 and "rect" in shapes()[0], shapes())
    right_click(35.0, -10.0)


c_dialog.done = lambda: menu() is not None
c_dialog.done_what = "the menu is open over the command"


def c_cancel():
    h.check("no Edit while a command runs", not entries()[0].startswith("Edit"), entries())
    choose("Cancel")


c_cancel.done = lambda: d.panel() is None
c_cancel.done_what = "Cancel in the ring closes the dialog"


def c_again():
    right_click(15.0, -40.0)


c_again.done = lambda: menu() is not None
c_again.done_what = "the menu is open"


def c_delete():
    choose("Delete")


c_delete.done = lambda: len(w.annotations("sketch")) == 1
c_delete.done_what = "the frame is gone"


# -- D ------------------------------------------------------------------------------------------
def d_view():
    h.check("the other sketch stays", w.annotations("sketch")[0].Name != state["frame"])
    right_click(35.0, -10.0)


d_view.done = lambda: menu() is not None
d_view.done_what = "the menu is open"


def d_menu():
    h.check("Edit View comes first", entries()[0] == "Edit View", entries())
    h.check("the view is selected", selected() == [w.base().Name], selected())
    h.shot("drawing_right_click")
    choose("Arrange Dimensions")


d_menu.done = lambda: d.panel_of("ArrangePanel") is not None
d_menu.done_what = "Arrange Dimensions is open"


def d_end():
    w.cancel()


h.run(
    "drawing_sketch_sizes",
    [w.new_design("SketchSizes")]
    + w.sheet_steps()
    + [d.wait_geometry(1500), a_command, a_line, a_rect, a_circle, a_made, b_frame, b_draw]
    + [b_click_view, b_view, b_sketch, c_menu, c_dialog, c_cancel, c_again, c_delete]
    + [d_view, d_menu, d_end],
    paced_by="state",
)
