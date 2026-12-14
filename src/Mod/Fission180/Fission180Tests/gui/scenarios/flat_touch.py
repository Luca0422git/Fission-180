# SPDX-License-Identifier: LGPL-2.1-or-later
"""Flat mode's touch on a phone or tablet (fission180/touch_input.py), on Linux: Fission
pretends to be on a 420 dpi touch screen (touch_input.install(dpi=420): its limits are in
millimetres, so a drag starts after about 26 pixels here) and fingers are simulated touch
points (QTest touch sequences from a touchscreen device), timed by touch_input's driven clock
(no waits: a long press is the clock moved on half a second).

1. install: the 3D view's touch filter is the phone's; FreeCAD's pick radius is 2 mm;
2. a tap on the top face selects the face (a wobble of 15 px still is a tap: a PC's 8 px
   would orbit); a one-finger drag turns the view and leaves the selection as it was;
3. two fingers pan; a spread zooms in;
4. a finger held still (the clock moved on 0.6 s) opens the marking menu;
5. a double tap on empty space fits the design in the view;
6. Extrude open: a one-finger drag on empty space still turns the view (a PC's touchscreen
   makes it a mouse drag while a command runs); a drag that starts on the Extrude arrow
   changes the distance and does not turn the view;
7. finger scrolling: the browser and a command's panel have Qt's QScroller, the 3D view has
   not; a finger drag in a long list scrolls it and a tap there still clicks a row;
8. remove(): touch_ui's own filter, the pick radius before, no finger scrolling.
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import arrow_input as arrows
from Fission180Tests.gui import harness as h

s = {"last": {}}
PREFS = "User parameter:BaseApp/Preferences/Mod/Fission180/Preferences"
VIEW = "User parameter:BaseApp/Preferences/View"
DPI = 420.0


def gl():
    return h.gl_widget()


def device():
    if "device" not in s:
        s["device"] = QtTest.QTest.createTouchDevice(QtGui.QInputDevice.DeviceType.TouchScreen)
    return s["device"]


def clock():
    from fission180 import touch_input

    return touch_input.clock()


def touch(steps, widget=None, dt=0.02):
    """steps: [{finger: (x, y) or None}] one touch event each; None lifts that finger. The
    driven clock moves on a second before the gesture (never a double tap with the last one)
    and `dt` between its events."""
    widget = widget or gl()
    clock().advance(1.0)
    down = set(s.get("down", ()))
    for step in steps:
        seq = QtTest.QTest.touchEvent(widget, device())
        for finger, pos in step.items():
            if pos is None:
                seq.release(finger, QtCore.QPoint(*[int(v) for v in s["last"][finger]]), widget)
                down.discard(finger)
            elif finger in down:
                seq.move(finger, QtCore.QPoint(int(pos[0]), int(pos[1])), widget)
                s["last"][finger] = pos
            else:
                seq.press(finger, QtCore.QPoint(int(pos[0]), int(pos[1])), widget)
                down.add(finger)
                s["last"][finger] = pos
        for finger in down:
            if finger not in step:
                seq.stationary(finger)
        seq.commit()
        clock().advance(dt)
    s["down"] = down


def drag(start, end, steps=10, finger=1):
    (x0, y0), (x1, y1) = start, end
    seq = [{finger: (x0, y0)}]
    seq += [{finger: (x0 + (x1 - x0) * i / steps, y0 + (y1 - y0) * i / steps)} for i in range(1, steps + 1)]
    touch(seq + [{finger: None}])


def centre():
    widget = gl()
    return widget.width() // 2, widget.height() // 2


def camera():
    view = Gui.ActiveDocument.ActiveView
    return view.getCameraOrientation().Q, view.getCamera()


def turned():
    return Gui.ActiveDocument.ActiveView.getCameraOrientation().Q != s["camera"][0]


def moved():
    return Gui.ActiveDocument.ActiveView.getCamera() != s["camera"][1]


def selected():
    return [(x.Object.Name, n) for x in Gui.Selection.getSelectionEx() for n in x.SubElementNames]


def at(point):
    p = h.screen_point(point)
    return p.x(), p.y()


def menu():
    from fission180 import marking_menu

    for widget in QtWidgets.QApplication.topLevelWidgets() + Gui.getMainWindow().findChildren(QtWidgets.QWidget):
        if isinstance(widget, marking_menu.MarkingMenu) and widget.isVisible():
            return widget
    return None


def flat_filter():
    from fission180 import touch_input, touch_ui

    return touch_ui._state["filter"] is not None and touch_ui._state["filter"] is touch_input._state["filter"]


def _taking_touch():
    from fission180 import touch_ui

    widget = gl()
    return widget.testAttribute(QtCore.Qt.WA_AcceptTouchEvents) and touch_ui.watching(widget)


# -- 1. install ------------------------------------------------------------------------------
def setup():
    App.ParamGet(PREFS).SetString("Touchscreen", "on")
    App.ParamGet(VIEW).SetFloat("PickRadius", 5.0)
    App.newDocument("FlatTouch")
    from fission180 import commands, extrude, sketch_ui, touch_input

    body = commands.ensure_body()
    planes = sketch_ui.origin_planes(body)
    sk = sketch_ui.create_sketch(body, (planes["XY_Plane"], ""))
    h.draw_rectangle(sk, -20, -15, 20, 15)
    extrude.make(body, sk, {"distance": 10.0})
    s["sketch2"] = sketch_ui.create_sketch(body, (planes["XY_Plane"], ""))
    h.draw_rectangle(s["sketch2"], 30, 0, 50, 20)
    App.ActiveDocument.recompute()
    Gui.Selection.clearSelection()
    device()
    s["installed"] = touch_input.install(Gui.getMainWindow(), dpi=DPI)
    clock().drive(100.0)
    h.fit()


setup.done = lambda: _taking_touch() and flat_filter()
setup.done_what = "the 3D view to take touch with the phone's filter"


def installed():
    from fission180 import touch_input, touch_input_core

    lim = touch_input.limits()
    h.check("install says on", s["installed"] is True and touch_input.installed())
    h.check(
        "a drag starts after 1.6 mm of this 420 dpi screen (26 px), not a PC's 8 px",
        abs(lim.get("drag_px", 0) - 1.6 * DPI / 25.4) < 0.01,
        lim,
    )
    radius = App.ParamGet(VIEW).GetFloat("PickRadius", 0.0)
    h.check("FreeCAD's pick radius is 2 mm (33 px)", abs(radius - touch_input_core.pick_radius(DPI)) < 0.01, radius)
    h.check(
        "the view's pick radius follows it",
        abs(Gui.ActiveDocument.ActiveView.getViewer().getPickRadius() - radius) < 0.01,
        Gui.ActiveDocument.ActiveView.getViewer().getPickRadius(),
    )


# -- 2. tap and orbit ------------------------------------------------------------------------
def tap_face():
    Gui.Selection.clearSelection()
    s["camera"] = camera()
    x, y = at(App.Vector(0, 0, 10))  # (the top face's middle)
    touch([{1: (x, y)}, {1: (x + 9, y + 6)}, {1: (x + 15, y)}, {1: None}])  # (a finger's wobble)


tap_face.done = lambda: bool(selected())
tap_face.done_what = "a tap on the top face to select it"


def tapped():
    names = selected()
    h.check("a tap selects the face under the finger", len(names) == 1 and names[0][1].startswith("Face"), names)
    h.check("a tap with a 15 px wobble does not turn the view", not turned())
    s["selection"] = names


def orbit():
    s["camera"] = camera()
    x, y = centre()
    drag((x + 150, y + 150), (x + 330, y + 150))


orbit.done = turned
orbit.done_what = "a one-finger drag to turn the view"


def orbited():
    h.check("a one-finger drag leaves the selection as it was", selected() == s["selection"], selected())


# -- 3. pan and zoom -------------------------------------------------------------------------
def pan():
    h.fit()
    s["camera"] = camera()
    x, y = centre()
    steps = [{1: (x - 60, y + 150), 2: (x + 60, y + 150)}]
    steps += [{1: (x - 60 + 9 * i, y + 150 - 7 * i), 2: (x + 60 + 9 * i, y + 150 - 7 * i)} for i in range(1, 13)]
    touch(steps + [{1: None, 2: None}])


pan.done = moved
pan.done_what = "a two-finger drag to move the view"


def panned():
    h.check("two fingers pan: the view did not turn", not turned())


def model_size():
    a = h.screen_point(App.Vector(-20, -15, 10))
    b = h.screen_point(App.Vector(20, 15, 10))
    return ((a.x() - b.x()) ** 2 + (a.y() - b.y()) ** 2) ** 0.5


def spread():
    h.fit()
    s["camera"] = camera()
    s["size"] = model_size()
    x, y = centre()
    steps = [{1: (x - 50, y), 2: (x + 50, y)}]
    steps += [{1: (x - 50 - 12 * i, y), 2: (x + 50 + 12 * i, y)} for i in range(1, 13)]
    touch(steps + [{1: None, 2: None}])


spread.done = moved
spread.done_what = "a spread to zoom"


def zoomed():
    h.check("a pinch does not turn the view", not turned())
    h.check("fingers apart zoom in: the model grows", model_size() > s["size"] * 1.3, (s["size"], model_size()))


# -- 4. long press ---------------------------------------------------------------------------
def long_press():
    h.fit()
    x, y = centre()
    touch([{1: (x + 250, y - 150)}])  # (held)
    clock().advance(0.6)  # (half a second and more, the finger still)
    from fission180 import touch_ui

    touch_ui._state["filter"].tick()


long_press.done = lambda: menu() is not None
long_press.done_what = "the marking menu after a long press"


def long_press_up():
    touch([{1: None}])
    widget = menu()
    if widget is not None:
        widget.close()


long_press_up.done = lambda: menu() is None
long_press_up.done_what = "the menu to close"


# -- 5. double tap on empty space: fit -----------------------------------------------------------
REF = App.Vector(0, 0, 10)  # (the top face's middle)


def _from_fitted():
    """How far the top face's middle is from where a fit put it (share of the view's width)."""
    x, y = at(REF)
    fx, fy = s["fitted"]
    return ((x - fx) ** 2 + (y - fy) ** 2) ** 0.5 / gl().width()


def pan_away():
    from fission180 import orbit_ui

    h.fit()
    orbit_ui.fit_view()  # (what the double tap does: where it puts the design)
    s["fitted"] = at(REF)
    x, y = centre()
    steps = [{1: (x - 40, y), 2: (x + 40, y)}]
    steps += [{1: (x - 40 + 30 * i, y + 10 * i), 2: (x + 40 + 30 * i, y + 10 * i)} for i in range(1, 15)]
    touch(steps + [{1: None, 2: None}])


pan_away.done = lambda: _from_fitted() > 0.15
pan_away.done_what = "the design panned away from where a fit puts it"


def double_tap():
    Gui.Selection.clearSelection()
    s["camera"] = camera()
    widget = gl()
    x, y = 30, widget.height() - 30  # (the bottom-left corner: nothing there)
    touch([{1: (x, y)}, {1: None}])
    clock().advance(0.1)
    s["down"] = set()
    seq = QtTest.QTest.touchEvent(widget, device())
    seq.press(1, QtCore.QPoint(x + 20, y - 15), widget)  # (a finger's second tap: 25 px off)
    seq.commit()
    clock().advance(0.05)
    seq = QtTest.QTest.touchEvent(widget, device())
    seq.release(1, QtCore.QPoint(x + 20, y - 15), widget)
    seq.commit()


double_tap.done = lambda: _from_fitted() < 0.02
double_tap.done_what = "a double tap on empty space to fit the design in the view"


def double_tapped():
    h.check("a double tap on empty space selects nothing", not selected(), selected())


# -- 6. a command open -----------------------------------------------------------------------
def panel():
    from fission180 import extrude_ui

    p = extrude_ui.ExtrudePanel.last
    return p if p is not None and not p._closed else None


def open_extrude():
    h.fit()
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(App.ActiveDocument.Name, s["sketch2"].Name)
    Gui.runCommand("Fission180_Extrude")


open_extrude.done = lambda: bool(Gui.Control.activeDialog()) and panel() is not None and panel().draggers.get("distance") is not None
open_extrude.done_what = "the Extrude dialog to open with its arrow"


def orbit_in_command():
    h.fit()
    s["camera"] = camera()
    s["distance"] = panel().draggers["distance"].distance()
    widget = gl()
    x, y = 60, widget.height() - 60  # (far from the arrow and the model)
    drag((x, y), (x + 200, y - 40))


orbit_in_command.done = turned
orbit_in_command.done_what = "a one-finger drag on empty space to turn the view with Extrude open"


def orbited_in_command():
    h.check("with Extrude open the dialog stays", bool(Gui.Control.activeDialog()))
    h.check(
        "an orbit leaves Extrude's distance alone",
        abs(panel().draggers["distance"].distance() - s["distance"]) < 1e-6,
        (panel().draggers["distance"].distance(), s["distance"]),
    )


def drag_arrow():
    h.fit()
    s["camera"] = camera()
    arrow = panel().draggers["distance"]
    s["distance"] = arrow.distance()
    foot, tip = arrows.arrow_ends(arrow)
    head = arrows.head_point(arrow)
    a, b = at(foot), at(tip)
    length = max(1.0, ((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5)
    ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
    start = at(head)
    s["arrow_start"] = start
    drag(start, (start[0] + ux * 90, start[1] + uy * 90), steps=15)


drag_arrow.done = lambda: abs(panel().draggers["distance"].distance() - s["distance"]) > 1.0
drag_arrow.done_what = "a finger drag on the Extrude arrow to change the distance"


def arrow_dragged():
    p = panel()
    h.check("dragging the arrow does not turn the view", not turned())
    h.check(
        "dragging the arrow out makes the distance bigger",
        p.draggers["distance"].distance() > s["distance"] + 1.0,
        (p.draggers["distance"].distance(), s["distance"]),
    )
    from fission180 import pointer

    h.check("the finger's button is let go after the drag", not (pointer.buttons() & QtCore.Qt.LeftButton))


def scroll_areas_in_command():
    from fission180 import touch_input

    touch_input.scan()
    found = [
        a for a in Gui.getMainWindow().findChildren(QtWidgets.QScrollArea)
        if a.isVisible() and a.property(touch_input.SCROLLED) == "yes"
    ]
    s["task_scrolls"] = len(found)


def task_panel_scrolls():
    h.check("a command's panel scrolls under a finger (QScroller)", s["task_scrolls"] > 0, s["task_scrolls"])
    h.task_button("Cancel")


task_panel_scrolls.done = lambda: not Gui.Control.activeDialog()
task_panel_scrolls.done_what = "the dialog to close"


# -- 7. finger scrolling ---------------------------------------------------------------------
def browser_and_view():
    from fission180 import touch_input

    touch_input.scan()
    trees = [
        t for t in Gui.getMainWindow().findChildren(QtWidgets.QTreeView)
        if t.isVisible() and t.property(touch_input.SCROLLED) == "yes"
    ]
    h.check("the browser scrolls under a finger (QScroller)", bool(trees), [t.objectName() for t in trees])
    h.check(
        "the 3D view never gets finger scrolling",
        not QtWidgets.QScroller.hasScroller(gl()) and gl().parentWidget().property(touch_input.SCROLLED) != "yes",
    )


def open_list():
    from fission180 import touch_input

    dialog = QtWidgets.QDialog(Gui.getMainWindow())
    dialog.setWindowTitle("Flat touch list")
    layout = QtWidgets.QVBoxLayout(dialog)
    lst = QtWidgets.QListWidget()
    for i in range(200):
        lst.addItem("Row %d" % i)
    layout.addWidget(lst)
    dialog.resize(300, 300)
    dialog.show()
    s["dialog"], s["list"] = dialog, lst
    touch_input.scan()


open_list.done = lambda: s["list"].isVisible() and s["list"].property("fission180TouchScroll") == "yes"
open_list.done_what = "a new window's list to get finger scrolling"


def flick_list():
    lst = s["list"]
    s["scroll"] = lst.verticalScrollBar().value()
    vp = lst.viewport()
    x = vp.width() // 2
    steps = [{1: (x, vp.height() - 20)}]
    steps += [{1: (x, vp.height() - 20 - 14 * i)} for i in range(1, 15)]
    touch(steps + [{1: None}], widget=vp)


flick_list.done = lambda: s["list"].verticalScrollBar().value() > s["scroll"]
flick_list.done_what = "a finger drag up the list to scroll it"


def tap_row():
    QtWidgets.QScroller.scroller(s["list"].viewport()).stop()
    lst = s["list"]
    lst.clearSelection()
    vp = lst.viewport()
    rect = lst.visualItemRect(lst.item(lst.indexAt(QtCore.QPoint(10, 10)).row() + 2))
    s["row"] = lst.indexAt(rect.center()).row()
    touch([{1: (rect.center().x(), rect.center().y())}, {1: None}], widget=vp)


tap_row.done = lambda: s["list"].currentRow() == s["row"]
tap_row.done_what = "a tap on a row to click it"


def list_closed():
    s["dialog"].close()


list_closed.done = lambda: not s["dialog"].isVisible()
list_closed.done_what = "the list window to close"


# -- 8. remove ---------------------------------------------------------------------------------
def remove():
    from fission180 import touch_input

    touch_input.remove()


remove.done = lambda: _taking_touch() and not flat_filter()
remove.done_what = "touch_ui's own filter back on the 3D view"


def removed():
    from fission180 import touch_input

    clock().release()
    h.check("remove: off", not touch_input.installed())
    h.check("remove: the pick radius before", App.ParamGet(VIEW).GetFloat("PickRadius", 0.0) == 5.0)
    left = [
        a.metaObject().className() for a in Gui.getMainWindow().findChildren(QtWidgets.QAbstractScrollArea)
        if a.property(touch_input.SCROLLED)
    ]
    h.check("remove: no finger scrolling left", not left, left)


h.run(
    "flat_touch",
    [
        setup, installed, tap_face, tapped, orbit, orbited, pan, panned, spread, zoomed,
        long_press, long_press_up, pan_away, double_tap, double_tapped,
        open_extrude, orbit_in_command, orbited_in_command, drag_arrow, arrow_dragged,
        scroll_areas_in_command, task_panel_scrolls,
        browser_and_view, open_list, flick_list, tap_row, list_closed, remove, removed,
    ],
    paced_by="state",
)  # fmt: skip
