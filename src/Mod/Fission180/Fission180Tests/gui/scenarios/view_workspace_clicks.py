# SPDX-License-Identifier: LGPL-2.1-or-later
"""The VIEW workspace only shows the design (fission180/view_ui.py, selection_ui.py). Luca,
2026-12-14, in VR with his turntable (684 objects, 39 bodies): "Clicking on a face will freeze
the program for 3 seconds. You shouldn't be able to click faces, and when you try to, that's
when it freezes." and "on flat screen, clicking the View button does nothing".

The freeze was Fission 180's own selection still at work in View (FreeCAD's was off): a press
that moved a few pixels before its release (a VR trigger held past a click's 0.4 s, or pulled
with a jerk) was its selection box, which looks through every face, edge and corner of every
body (6,518 on the turntable: 4 s) and then selected what it found. What the selection does is
counted here, not timed: the same on every machine.

A  A design: three box bodies side by side, saved, not modified. In Design a small drag over a
   body is the selection box (counted: the counters see it).
B  View from the workspace menu (a real click). The window was asked for its border in full
   screen (titlebar_win: on Windows a full screen OpenGL window hides every menu and tooltip
   that opens over it: View's workspace menu did not show).
C  A real click on a face: nothing selected, nothing lit, none of the selection's work (no pick,
   no box search, no Select Other list, no Component Drag); while it was held: no Select Other
   waiting (its timer not running).
D  A press, a 20 px drag to the left and up and a release on a body (in Design a crossing box,
   which takes the face): no selection box, nothing selected, nothing searched.
E  The mouse moved over a face: nothing lit.
F  Navigation still works: a middle-button drag pans, the wheel zooms. A double-click on a face
   edits nothing (in Design it opens the step that made it).
G  VR (a pretend headset, vr_drive): the laser on a face, a trigger click; the trigger held while
   the hand drifts 3 cm (a drag; in Design a selection box): nothing selected or lit at any
   moment, nothing searched; the design not modified, no undo step. VR off.
H  View's own workspace button, clicked with the mouse: its menu opens; Design: View ends.
I  Back in Design: a click selects again, a drag is a selection box again (View let go).
"""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import fake_xr, vr_drive
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import vr_app_steps as a
from Fission180Tests.gui import vr_scene_steps as sc

s = {"calls": {}, "events": []}
LEFT, MIDDLE = QtCore.Qt.LeftButton, QtCore.Qt.MiddleButton
NONE = QtCore.Qt.NoModifier
TOP = App.Vector(10, 10, 20)  # Body1's top face, in its middle
SIDE = App.Vector(70, 0, 10)  # Body3's front face


def vu():
    from fission180 import view_ui

    return view_ui


def mw():
    return Gui.getMainWindow()


def doc():
    return App.getDocument("ViewClicks")


def gdoc():
    return Gui.getDocument("ViewClicks")


# -- what the selection does, counted ------------------------------------------------------------
COUNTED = (
    # (module, name): FreeCAD picks, the box's search through every element, Select Other's list,
    # Component Drag, and the selection Fission 180 makes itself
    ("selection_ui", "_info_at"),
    ("selection_ui", "_infos_at"),
    ("selection_ui", "_elements_in"),
    ("selection_ui", "_rows_under"),
    ("selection_ui", "show_select_other"),
    ("selection_ui", "_apply"),
    ("joints_drag", "start"),
)


def _count(module, name):
    import importlib

    mod = importlib.import_module("fission180." + module)
    original = getattr(mod, name)
    key = "%s.%s" % (module, name)

    def counted(*args, **kwargs):
        s["calls"][key] = s["calls"].get(key, 0) + 1
        return original(*args, **kwargs)

    setattr(mod, name, counted)


class _Events:
    """Every selection and preselection FreeCAD reports."""

    def addSelection(self, doc_name, obj, sub, pnt):
        s["events"].append(("selected", obj, sub))

    def setPreselection(self, doc_name, obj, sub):
        s["events"].append(("lit", obj, sub))


def calls():
    return {k: v for k, v in s["calls"].items() if v}


def reset():
    s["calls"].clear()
    del s["events"][:]
    Gui.Selection.clearSelection()


def lit():
    pre = Gui.Selection.getPreselection()
    return pre.ObjectName if pre is not None else ""


def selected():
    return [(x.ObjectName, x.SubElementNames) for x in Gui.Selection.getSelectionEx()]


def press_at(pos, button=LEFT):
    QtTest.QTest.mousePress(h.gl_widget(), button, NONE, pos)
    QtWidgets.QApplication.processEvents()


def release_at(pos, button=LEFT):
    QtTest.QTest.mouseRelease(h.gl_widget(), button, NONE, pos)
    QtWidgets.QApplication.processEvents()


def drag(start, dx, dy, button=LEFT):
    """A press, a move in steps, a release: no real time between them (the app's own long press
    runs on real time: lessons, "A test click must not let real time pass")."""
    gl = h.gl_widget()
    h.press_pace()
    h.move(start)
    press_at(start, button)
    steps = 10
    for k in range(1, steps + 1):
        to = QtCore.QPoint(start.x() + dx * k // steps, start.y() + dy * k // steps)
        QtTest.QTest.mouseMove(gl, to)
        QtWidgets.QApplication.processEvents()
    release_at(QtCore.QPoint(start.x() + dx, start.y() + dy), button)


def camera():
    return h.view().getCamera()


def modified_check(tag):
    h.check("%s the design is not marked modified" % tag, not gdoc().Modified)
    h.check("%s no undo step" % tag, list(doc().UndoNames) == s["undo"], doc().UndoNames[:3])


# -- A ---------------------------------------------------------------------------------------
def a_design():
    from fission180 import bodies

    d = App.newDocument("ViewClicks")
    for i in range(3):
        body = bodies.new_body(d, "Body%d" % (i + 1))
        box = body.newObject("PartDesign::AdditiveBox", "Box%d" % (i + 1))
        box.Length, box.Width, box.Height = 20, 20, 20
        box.Placement.Base = App.Vector(30 * i, 0, 0)
    d.recompute()
    s["path"] = os.path.join(tempfile.mkdtemp(prefix="fission180-viewclicks-"), "ViewClicks.FCStd")
    d.saveAs(s["path"])
    h.fit()
    for module, name in COUNTED:
        _count(module, name)
    s["observer"] = _Events()
    Gui.Selection.addObserver(s["observer"])


a_design.done = lambda: h.gl_widget() is not None and h.gl_widget().isVisible()
a_design.done_what = "the saved design in its 3D view"


def a_saved():
    gdoc().Modified = False


a_saved.done = lambda: not gdoc().Modified
a_saved.done_what = "the design not marked modified"


def a_box_in_design():
    s["undo"] = list(doc().UndoNames)
    reset()
    drag(h.screen_point(TOP), 20, 20)


a_box_in_design.done = lambda: calls().get("selection_ui._elements_in", 0) > 0
a_box_in_design.done_what = "Design's selection box to look into the design"


def a_counted():
    h.check("A in Design a small drag is the selection box (the counters see its search)",
            calls().get("selection_ui._elements_in") == 1, calls())
    reset()


# -- B ---------------------------------------------------------------------------------------
def b_enter():
    from fission180 import shell, titlebar_win

    original = getattr(titlebar_win, "full_screen_border", None)
    s["borders"] = []

    def recorded(window):
        s["borders"].append(bool(window is mw() and window.windowState() & QtCore.Qt.WindowFullScreen))
        return original(window)

    if original is not None:
        titlebar_win.full_screen_border = recorded
    button = shell.ribbon().workspace
    h.pointer_to(button, button.rect().center())
    h.choose_from(button.click, ["View"], "the workspace menu")


b_enter.done = lambda: vu().active()
b_enter.done_what = "the VIEW workspace"


def b_in_view():
    h.check("B the window was asked for its border in full screen (Windows: menus over it show)",
            s["borders"] == [True], s["borders"])
    reset()
    h.press_pace()
    pos = h.screen_point(TOP)
    h.move(pos)
    s["under"] = h.under_mouse(TOP)
    press_at(pos)
    s["timer_after_press"] = _long_press_waiting()
    release_at(pos)


def _long_press_waiting():
    from fission180 import selection_ui

    filt = selection_ui._state["filter"]
    return bool(filt is not None and (filt.press is not None or filt.timer.isActive()))


# -- C ---------------------------------------------------------------------------------------
def c_clicked():
    h.check("C the click was on Body1's top face", bool(s["under"]) and s["under"][1].startswith("Face"), s["under"])
    h.check("C a click on a face selects nothing", not selected(), selected())
    h.check("C ... and lights nothing", not lit() and not [e for e in s["events"] if e[0] == "lit"], (lit(), s["events"]))
    h.check("C ... no Select Other waiting while it was held", not s["timer_after_press"])
    h.check("C ... none of the selection's work (no pick, no box search, no list, no drag)", not calls(), calls())
    reset()
    drag(h.screen_point(TOP), -20, -20)  # (right to left: Design's crossing box, it takes the face)


# -- D ---------------------------------------------------------------------------------------
def d_dragged():
    from fission180 import selection_ui

    h.check("D a drag over a body selects nothing", not selected(), selected())
    h.check("D ... no selection box searched the design", not calls(), calls())
    band = h.gl_widget().findChild(QtWidgets.QWidget, selection_ui.BAND_NAME)
    h.check("D ... no selection box drawn", band is None or not band.isVisible())
    h.check("D ... nothing selected or lit meanwhile", not s["events"], s["events"])
    modified_check("D")
    reset()
    # the mouse over Body3's front face, no button
    gl = h.gl_widget()
    pos = h.screen_point(SIDE)
    h.move(pos)
    for k in range(4):
        QtTest.QTest.mouseMove(gl, QtCore.QPoint(pos.x() + k, pos.y()))
        QtWidgets.QApplication.processEvents()
    h.view_drawn()


# -- E ---------------------------------------------------------------------------------------
def e_hover():
    h.check("E the mouse over a face lights nothing", not lit() and not s["events"], (lit(), s["events"]))
    h.check("E ... no pick for it", not calls(), calls())
    s["camera"] = camera()
    gl = h.gl_widget()
    start = QtCore.QPoint(gl.width() // 2, gl.height() // 2)
    drag(start, 60, 40, button=MIDDLE)


# -- F ---------------------------------------------------------------------------------------
def f_panned():
    h.check("F a middle-button drag pans the view in View", camera() != s["camera"])
    s["camera"] = camera()
    gl = h.gl_widget()
    centre = QtCore.QPoint(gl.width() // 2, gl.height() // 2)
    turn = QtGui.QWheelEvent(
        QtCore.QPointF(centre), QtCore.QPointF(gl.mapToGlobal(centre)), QtCore.QPoint(0, 0),
        QtCore.QPoint(0, 120), QtCore.Qt.NoButton, NONE, QtCore.Qt.NoScrollPhase, False,
    )
    QtWidgets.QApplication.sendEvent(h.view().graphicsView(), turn)


f_panned.done = lambda: camera() != s["camera"]
f_panned.done_what = "the wheel to zoom"


def f_zoomed():
    h.check("F the wheel zooms the view in View", True)
    h.check("F nothing selected by navigating", not selected() and not calls(), (selected(), calls()))
    modified_check("F")


def f_double():
    reset()
    pos = h.screen_point(SIDE)
    for event in (QtTest.QTest.mouseClick, QtTest.QTest.mouseDClick):
        event(h.gl_widget(), LEFT, NONE, pos)


def f_doubled():
    h.check("F a double-click on a face opens nothing", gdoc().getInEdit() is None and not selected(),
            (gdoc().getInEdit(), selected()))
    modified_check("F double-click:")


# -- G ---------------------------------------------------------------------------------------
def g_vr():
    from fission180 import vr_input, vr_settings, vr_view

    vr_view.XR_MODULE = fake_xr.FakeXR()
    a.S["hands"] = vr_drive.Hands()
    vr_input.TEST = a.S["hands"]
    vr_settings.set_smoothing("off")
    Gui.runCommand("Fission180_VR")


g_vr.done = lambda: a.vv().running() and a.frames() >= 30 and a.ctx() is not None and a.ctx().room.placed
g_vr.done_what = "VR running"


def g_aim():
    h.check("G View still shows with VR", vu().active())
    reset()
    sc.place((TOP.x, TOP.y, TOP.z), dist=0.3, tilt=40.0, turn=0.0, laser=True)
    a.mark()


g_aim.done = lambda: a.frames_since(10)()
g_aim.done_what = "the laser on Body1's top face"


def g_click():
    s["hit"] = a.ctx().laser.distance
    reset()
    a.hands().then(4, right=dict(trigger=1.0))
    a.hands().then(6, right=dict(trigger=0.0))


g_click.done = lambda: a.hands().done()
g_click.done_what = "a trigger click"


def g_clicked():
    h.check("G the laser was on the design (it hits it)", s["hit"] is not None and s["hit"] < 1.0, s["hit"])
    h.check("G a trigger click on a face selects nothing", not selected(), selected())
    h.check("G ... lights nothing", not lit() and not s["events"], (lit(), s["events"]))
    h.check("G ... none of the selection's work", not calls(), calls())
    reset()
    # the trigger held while the hand drifts 3 cm to the left over 0.4 s (a drag for the pointer:
    # past a click's 0.4 s and its jerk), as a hand that is never quite still
    base = a.hands().state[1]["at"]
    a.hands().then(2, right=dict(trigger=1.0))
    for k in range(1, 31):
        a.hands().then(1, right=dict(at=(base[0] - 0.001 * k, base[1] + 0.0005 * k, base[2])))
    a.hands().then(6, right=dict(trigger=0.0))


g_clicked.done = lambda: a.hands().done()
g_clicked.done_what = "the trigger held while the hand drifts"


def g_dragged():
    h.check("G the trigger held while the hand drifts selects nothing", not selected(), selected())
    h.check("G ... lights nothing at any moment", not lit() and not s["events"], (lit(), s["events"]))
    h.check("G ... no selection box searched the design (the freeze), no Select Other, no drag",
            not calls(), calls())
    modified_check("G")
    Gui.runCommand("Fission180_VR")


g_dragged.done = lambda: not a.vv().running()
g_dragged.done_what = "VR off"


# -- H ---------------------------------------------------------------------------------------
def h_button():
    h.check("H View still shows after VR", vu().active())
    button = mw().findChild(QtWidgets.QAbstractButton, vu().WORKSPACE_BUTTON)
    h.pointer_to(button, button.rect().center())

    def click():
        QtTest.QTest.mouseClick(button, LEFT, NONE, button.rect().center())

    s["menu"] = h.choose_from(click, ["Design"], "View's workspace menu (a mouse click on its button)")


h_button.done = lambda: not vu().active()
h_button.done_what = "Design again"


def h_left():
    h.check("H View's workspace button opens its menu with a mouse click; Design picked", s["menu"])
    reset()
    h.click(TOP)


h_left.done = lambda: bool(selected())
h_left.done_what = "the click in Design to select"


# -- I ---------------------------------------------------------------------------------------
def i_design():
    h.check("I back in Design a click selects again", bool(selected()), selected())
    reset()
    drag(h.screen_point(TOP), 20, 20)


i_design.done = lambda: calls().get("selection_ui._elements_in", 0) > 0
i_design.done_what = "Design's selection box again"


def i_checked():
    h.check("I ... and a drag is the selection box again", True)
    Gui.Selection.removeObserver(s["observer"])
    Gui.Selection.clearSelection()


h.run(
    "view_workspace_clicks",
    [
        a_design, a_saved, a_box_in_design, a_counted, b_enter, b_in_view, c_clicked, d_dragged,
        e_hover, f_panned, f_zoomed, f_double, f_doubled, g_vr, g_aim, g_click, g_clicked, g_dragged, h_button, h_left,
        i_design, i_checked,
    ],
    paced_by="state",
)  # fmt: skip
