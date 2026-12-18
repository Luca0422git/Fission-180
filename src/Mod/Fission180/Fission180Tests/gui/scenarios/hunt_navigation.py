# SPDX-License-Identifier: LGPL-2.1-or-later
"""Viewing and navigation with real input through the X server (x_input), the way a person's
mouse and keys arrive, and the states a press, a key or a popup can leave behind (the bug
hunt of 2026-12-18; the same kind of bug as select_other_then_project: a popup opened in the
middle of a press, a key let go while a popup had the keyboard, a drag ended outside the
window, a dialog taking the mouse in the middle of a drag).

Two boxes: B1 20 x 20 x 10 at the origin, B2 the same at x 40..60; the isometric view.

After each case the view must work as at the start (works_*): the pointer is the plain
arrow, Qt has no button and no key down, no popup is open; a middle-drag pans (the camera
moves, it does not turn); Shift + middle-drag orbits (it turns); a click on B1's top face and
then one on B2's top face leaves only B2's face selected (no key stuck down that adds).

  P  the start: a middle-drag pans, Shift + middle-drag orbits, the wheel zooms about the
     pointer (the point under it stays put), a click replaces the selection.
  C  Ctrl held for a right click: the marking menu opens; Ctrl comes up while it is open;
     Esc.
  S  Shift held for a right click on the ViewCube: its menu opens; Shift comes up while it
     is open; Esc.
  M  a middle-drag (pan) ended outside the window.
  L  a selection box (left-drag on empty space) ended outside the 3D view, over the browser.
  D  a dialog opens in the middle of a middle-drag and takes the mouse; the button comes up
     over it; the dialog closes.
     Then the mouse moves with no button down: the view must not move, and what is under
     the pointer lights up.
  E  the same in the middle of a selection box (a left-drag on empty space).
  Z  the navigation bar's Pan, then Zoom Window: a drag in which a dialog opens and takes the
     mouse. After it: Pan still on with its open hand (not the closed hand of a drag), and
     moving does not pan; Zoom Window's box is not left on the screen.
  N  Named Views: the top view kept as a named view; from the home view, Go to View brings
     the top view back; saved, closed and opened again: the named view is still there and
     still goes to the top view.
  K  Ctrl goes down, another window takes the keyboard, Ctrl comes up there, the window
     closes.
  V  a drag on the ViewCube ended outside the window; then the mouse moves over the cube
     with no button held: the view does not turn; from the home view, a click on TOP
     turns to TOP.
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import bodies_steps as bs
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import viewcube_input as vc
from Fission180Tests.gui import x_input as xi

V = App.Vector
st = {}
B1_TOP = V(10, 10, 10)
B2_TOP = V(50, 10, 10)
MIDDLE, RIGHT = 2, 3


def body(i):
    return bs.bodies()[i]


def setup():
    from fission180 import commands, extrude, sketch_ui

    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("HuntNavigation")
    first = commands.ensure_body()
    planes = sketch_ui.origin_planes(first)
    for i, x0 in enumerate((0, 40)):
        sketch = sketch_ui.create_sketch(first, (planes["XY_Plane"], ""))
        h.draw_rectangle(sketch, x0, 0, x0 + 20, 20)
        extrude.make(first, sketch, {"distance": 10.0, "operation": "new_body" if i else "join"})
        App.ActiveDocument.recompute()
    Gui.Selection.clearSelection()
    home()
    h.check("two boxes", len(bs.bodies()) == 2, len(bs.bodies()))
    h.check("X input is available", xi.available())


def home():
    h.fit()


# -- what the view is doing ---------------------------------------------------------------------
def camera():
    node = h.view().getCameraNode()
    return (
        tuple(node.position.getValue().getValue()),
        tuple(node.orientation.getValue().getValue()),
    )


def _far(a, b, tol):
    return max(abs(x - y) for x, y in zip(a, b)) > tol


def gl():
    return h.gl_widget()


def centre():
    return QtCore.QPoint(gl().width() // 2, gl().height() // 2)


def empty_spot():
    """A pixel of the 3D view with nothing of the model under it (lower left, clear of the
    navigation bar and the ViewCube)."""
    return QtCore.QPoint(gl().width() // 5, gl().height() * 3 // 4)


def leftovers():
    """What a press, a key or a popup left behind, as text ("" when nothing)."""
    out = []
    shape = gl().cursor().shape()
    if shape != QtCore.Qt.ArrowCursor:
        out.append("the 3D view's pointer is %s" % shape)
    buttons = QtWidgets.QApplication.mouseButtons()
    if buttons != QtCore.Qt.NoButton:
        out.append("Qt has buttons down %s" % buttons)
    mods = QtWidgets.QApplication.queryKeyboardModifiers()
    if mods != QtCore.Qt.NoModifier:
        out.append("keys down %s" % mods)
    popup = QtWidgets.QApplication.activePopupWidget()
    if popup is not None:
        out.append("a popup is open: %s" % h.describe(popup))
    modal = QtWidgets.QApplication.activeModalWidget()
    if modal is not None:
        out.append("a dialog is open: %s" % h.describe(modal))
    return "; ".join(out)


def drag(number, start, end, held=(), steps=8):
    """A real drag with mouse button `number` from widget pixel `start` to `end`."""
    for k in held:
        xi.key(k, True)
    xi.move_to(start)
    xi.button(True, number)
    for i in range(1, steps + 1):
        x = start.x() + (end.x() - start.x()) * i / float(steps)
        y = start.y() + (end.y() - start.y()) * i / float(steps)
        xi.move_to(QtCore.QPoint(int(round(x)), int(round(y))))
    xi.button(False, number)
    for k in reversed(held):
        xi.key(k, False)


def selected():
    out = []
    for sel in Gui.Selection.getSelectionEx("", 0):
        for sub in sel.SubElementNames:
            out.append((sel.ObjectName, sub))
    return out


# -- the view works as at the start ---------------------------------------------------------------
def works(tag):
    """The steps that check the view after case `tag`."""

    def nothing_left():
        h.check(
            "%s nothing is left behind (pointer, buttons, keys, popups)" % tag,
            not leftovers(),
            leftovers(),
        )
        st["cam"] = camera()
        start = centre()
        drag(MIDDLE, start, QtCore.QPoint(start.x() + 60, start.y() + 20))

    def pans():
        before, now = st["cam"], camera()
        h.check(
            "%s a middle-drag pans (the camera moves, it does not turn)" % tag,
            _far(before[0], now[0], 1e-3) and not _far(before[1], now[1], 1e-6),
            (before, now),
        )
        st["cam"] = camera()
        start = centre()
        drag(MIDDLE, start, QtCore.QPoint(start.x() - 50, start.y()), held=("shift",))

    def orbits():
        before, now = st["cam"], camera()
        h.check(
            "%s Shift + middle-drag orbits (the camera turns)" % tag,
            _far(before[1], now[1], 1e-4),
            (before, now),
        )
        home()
        Gui.Selection.clearSelection()
        xi.click(h.screen_point(B1_TOP))

    def first_pick():
        st["first"] = selected()
        xi.click(h.screen_point(B2_TOP))

    def replaces():
        now = selected()
        h.check(
            "%s a click on B1's face, then one on B2's: only B2's face is selected" % tag,
            len(st["first"]) == 1 and len(now) == 1 and now[0][0] != st["first"][0][0],
            (st["first"], now),
        )
        Gui.Selection.clearSelection()
        home()

    steps = [nothing_left, pans, orbits, first_pick, replaces]
    for fn in steps:
        fn.__name__ = "%s_%s" % (tag.lower(), fn.__name__)
    return steps


# -- P: the start ----------------------------------------------------------------------------------
def p_wheel():
    home()
    st["spot"] = h.screen_point(B2_TOP)
    st["at"] = B2_TOP
    xi.wheel(3, st["spot"])


def p_wheel_check():
    now = h.screen_point(st["at"])
    off = abs(now.x() - st["spot"].x()) + abs(now.y() - st["spot"].y())
    h.check(
        "P the wheel zooms about the pointer: B2's corner stays under it (%d px)" % off,
        off <= 3,
        (st["spot"], now),
    )
    home()


# -- C: Ctrl held for the marking menu -------------------------------------------------------------
def marking_menu():
    from fission180 import marking_menu as mm

    widget = mm._last_menu.get("widget")
    try:
        return widget if widget is not None and widget.isVisible() else None
    except RuntimeError:
        return None


def c_open():
    xi.key("ctrl", True)
    xi.move_to(empty_spot())
    xi.button(True, RIGHT)
    xi.button(False, RIGHT)


c_open.done = lambda: marking_menu() is not None
c_open.done_what = "the marking menu to open"


def c_close():
    xi.key("ctrl", False)
    xi.tap("escape")


c_close.done = lambda: marking_menu() is None
c_close.done_what = "the marking menu to close"


# -- S: Shift held for the ViewCube's menu ---------------------------------------------------------
def s_open():
    cube = vc.cube()
    pos = vc.point("front")
    st["s_menu"] = None

    def while_open():
        # (the cube's menu runs its own loop: what a person does while it is open comes
        # from here) Shift comes up while the menu has the keyboard, then Esc
        st["s_menu"] = h.open_menu() is not None
        xi.key("shift", False)
        xi.tap("escape")

    h.when(lambda: h.open_menu() is not None, while_open, "the ViewCube's menu")
    xi.key("shift", True)
    xi.move_to(pos, widget=cube)
    xi.button(True, RIGHT)
    xi.button(False, RIGHT)


s_open.done = lambda: QtWidgets.QApplication.activePopupWidget() is None
s_open.done_what = "the ViewCube's menu to close"


def s_close():
    h.check("S the ViewCube's menu opened", bool(st.get("s_menu")))
    vc.move_away()


# -- M: a pan ended outside the window -------------------------------------------------------------
def outside():
    """A screen pixel outside the main window (the window does not fill the screen)."""
    main = Gui.getMainWindow()
    frame = main.frameGeometry()
    return QtCore.QPoint(max(frame.left() - 30, 2), max(frame.top() - 30, 2))


def m_drag():
    start = centre()
    xi.move_to(start)
    xi.button(True, MIDDLE)
    for dx in (10, 25, 40):
        xi.move_to(QtCore.QPoint(start.x() + dx, start.y()))
    xi.move_global(outside())
    xi.button(False, MIDDLE)
    xi.move_to(centre())


# -- L: a selection box ended over the browser -----------------------------------------------------
def l_drag():
    start = empty_spot()
    xi.move_to(start)
    xi.button(True, 1)
    for dx in (10, 30, 60):
        xi.move_to(QtCore.QPoint(start.x() + dx, start.y() - dx // 2))
    left = gl().mapToGlobal(QtCore.QPoint(0, start.y()))
    xi.move_global(QtCore.QPoint(left.x() - 60, left.y()))
    xi.button(False, 1)
    xi.move_to(centre())


# -- D: a dialog takes the mouse in the middle of a drag -------------------------------------------
def d_drag():
    start = centre()
    xi.move_to(start)
    xi.button(True, MIDDLE)
    xi.move_to(QtCore.QPoint(start.x() + 20, start.y()))
    box = QtWidgets.QMessageBox(Gui.getMainWindow())
    box.setText("A dialog in the middle of a drag")
    box.setModal(True)
    st["box"] = box
    box.open()
    QtWidgets.QApplication.processEvents()
    xi.move_to(QtCore.QPoint(start.x() + 40, start.y()))
    xi.button(False, MIDDLE)


d_drag.done = lambda: st.get("box") is not None and st["box"].isVisible()
d_drag.done_what = "the dialog to show"
d_drag.native_dialogs = True  # (the test's own dialog or window)


def d_close():
    st["box"].done(0)
    xi.move_to(centre())


d_close.done = lambda: QtWidgets.QApplication.activeModalWidget() is None
d_close.done_what = "the dialog to close"
d_close.native_dialogs = True  # (the test's own dialog or window)


def hover_steps(tag):
    """After the case: the mouse moves over the view with no button down: the view does not
    move, and what is under the pointer lights up (the view gets its moves again)."""

    def moves():
        st["cam"] = camera()
        Gui.Selection.clearPreselection()
        start = centre()
        for dx in (-40, -20, 0):
            xi.move_to(QtCore.QPoint(start.x() + dx, start.y() + 30))
        pos = h.screen_point(B1_TOP)
        xi.glide_to(QtCore.QPoint(pos.x() + 6, pos.y() + 4), steps=3)
        xi.move_to(pos)
        h.view_drawn()

    def still_and_lit():
        h.check(
            "%s moving the mouse with no button down does not move the view" % tag,
            not _far(st["cam"][0], camera()[0], 1e-6) and not _far(st["cam"][1], camera()[1], 1e-9),
            (st["cam"], camera()),
        )
        pre = Gui.Selection.getPreselection()
        h.check(
            "%s ...and B1's face under the pointer lights up (the view gets the moves)" % tag,
            bool(pre.ObjectName),
            (pre.ObjectName, list(pre.SubElementNames)),
        )
        h.check("%s ...nothing left behind" % tag, not leftovers(), leftovers())
        xi.move_to(empty_spot())

    moves.__name__ = "%s_moves" % tag.lower()
    still_and_lit.__name__ = "%s_still_and_lit" % tag.lower()
    return [moves, still_and_lit]


# -- E: a dialog takes the mouse in the middle of a selection box ----------------------------------
def e_drag():
    start = empty_spot()
    xi.move_to(start)
    xi.button(True, 1)
    for dx in (10, 30, 60):
        xi.move_to(QtCore.QPoint(start.x() + dx, start.y() - dx // 2))
    box = QtWidgets.QMessageBox(Gui.getMainWindow())
    box.setText("A dialog in the middle of a selection box")
    box.setModal(True)
    st["box"] = box
    box.open()
    QtWidgets.QApplication.processEvents()
    xi.move_to(QtCore.QPoint(start.x() + 80, start.y() - 40))
    xi.button(False, 1)


e_drag.done = lambda: st.get("box") is not None and st["box"].isVisible()
e_drag.done_what = "the dialog to show"
e_drag.native_dialogs = True  # (the test's own dialog or window)


def e_close():
    st["box"].done(0)
    xi.move_to(centre())


e_close.done = lambda: QtWidgets.QApplication.activeModalWidget() is None
e_close.done_what = "the dialog to close"
e_close.native_dialogs = True  # (the test's own dialog or window)


def e_box_gone():
    from fission180 import selection_ui

    band = selection_ui.band_of(gl())
    shown = band is not None and band.isVisible()
    h.check("E the selection box is not drawn any more", not shown)


# -- Z: the navigation bar's Pan and Zoom Window, a dialog in the middle of a drag -----------------
def nav_tool():
    from fission180 import navigate_ui

    return navigate_ui.mode()


def _dialog_mid_drag(text):
    start = centre()
    xi.move_to(start)
    xi.button(True, 1)
    for dx in (10, 25, 40):
        xi.move_to(QtCore.QPoint(start.x() + dx, start.y() + dx // 2))
    box = QtWidgets.QMessageBox(Gui.getMainWindow())
    box.setText(text)
    box.setModal(True)
    st["box"] = box
    box.open()
    QtWidgets.QApplication.processEvents()
    xi.move_to(QtCore.QPoint(start.x() + 60, start.y() + 30))
    xi.button(False, 1)


def z_pan():
    from Fission180Tests.gui import nav_input as nav

    home()
    nav.click("Pan")


z_pan.done = lambda: nav_tool() == "pan"
z_pan.done_what = "Pan to be on"


def z_drag():
    _dialog_mid_drag("A dialog in the middle of a Pan drag")


z_drag.done = lambda: st.get("box") is not None and st["box"].isVisible()
z_drag.done_what = "the dialog to show"
z_drag.native_dialogs = True  # (the test's own dialog)


def z_close():
    st["box"].done(0)


z_close.done = lambda: QtWidgets.QApplication.activeModalWidget() is None
z_close.done_what = "the dialog to close"
z_close.native_dialogs = True


def z_moves():
    st["cam"] = camera()
    start = centre()
    for dx in (-30, -10, 10):
        xi.move_to(QtCore.QPoint(start.x() + dx, start.y() - 20))


def z_pan_after():
    h.check("Z Pan is still on", nav_tool() == "pan", nav_tool())
    h.check(
        "Z ...with its open hand (the drag is over)",
        gl().cursor().shape() == QtCore.Qt.OpenHandCursor,
        gl().cursor().shape(),
    )
    h.check(
        "Z ...and moving with no button down does not pan",
        not _far(st["cam"][0], camera()[0], 1e-6),
        (st["cam"], camera()),
    )
    xi.tap("escape")


def z_window():
    from Fission180Tests.gui import nav_input as nav

    nav.choose("Zoom", "Zoom Window")


z_window.done = lambda: nav_tool() == "window"
z_window.done_what = "Zoom Window to be on"


def z_window_drag():
    _dialog_mid_drag("A dialog in the middle of a Zoom Window box")


z_window_drag.done = lambda: st.get("box") is not None and st["box"].isVisible()
z_window_drag.done_what = "the dialog to show"
z_window_drag.native_dialogs = True


def z_window_after():
    start = centre()
    for dx in (-30, -10, 10):  # (the mouse moves on, as a hand does)
        xi.move_to(QtCore.QPoint(start.x() + dx, start.y() - 20))
    band = gl().findChild(QtWidgets.QRubberBand, "Fission180ZoomWindowBand")
    h.check(
        "Z Zoom Window's box is not left on the screen",
        band is None or not band.isVisible(),
    )
    xi.tap("escape")


z_window_after.done = lambda: nav_tool() is None
z_window_after.done_what = "Esc to end Zoom Window"


def z_done():
    h.check(
        "Z Esc ended the tool: the plain arrow",
        gl().cursor().shape() == QtCore.Qt.ArrowCursor,
        gl().cursor().shape(),
    )
    home()


# -- K: Ctrl let go in another window --------------------------------------------------------------
def k_other():
    xi.move_to(centre())
    xi.key("ctrl", True)
    other = QtWidgets.QDialog(Gui.getMainWindow())
    other.setWindowTitle("Another window")
    other.resize(240, 120)
    st["other"] = other
    other.show()
    other.activateWindow()
    other.raise_()


k_other.done = lambda: QtWidgets.QApplication.activeWindow() is st.get("other")
k_other.done_what = "the other window to take the keyboard"
k_other.native_dialogs = True  # (the test's own dialog or window)


def k_back():
    xi.key("ctrl", False)
    st["other"].close()
    Gui.getMainWindow().activateWindow()
    xi.move_to(centre())


k_back.done = lambda: QtWidgets.QApplication.activeWindow() is Gui.getMainWindow()
k_back.done_what = "the main window to be active again"
k_back.native_dialogs = True  # (the test's own dialog or window)


# -- V: a ViewCube drag ended outside the window ---------------------------------------------------
def v_drag():
    cube = vc.cube()
    pos = vc.point("front")
    xi.move_to(pos, widget=cube)
    xi.button(True, 1)
    for dx in (6, 14, 24):
        xi.move_to(QtCore.QPoint(pos.x() - dx, pos.y()), widget=cube)
    xi.move_global(outside())
    xi.button(False, 1)


def v_hover():
    st["cam"] = camera()
    cube = vc.cube()
    pos = vc.point("top")
    for dx in (20, 10, 0):
        xi.move_to(QtCore.QPoint(pos.x() + dx, pos.y()), widget=cube)


def v_still():
    h.check(
        "V moving over the cube with no button held does not turn the view",
        not _far(st["cam"][1], camera()[1], 1e-6),
        (st["cam"], camera()),
    )
    vc.animations(False)
    home()  # (the drag turned the view far: TOP is seen edge-on, its click lands on an edge)
    xi.click(vc.point("top"), widget=vc.cube(), hover=False)


def v_front():
    h.check("V a click on TOP turns the view to TOP", vc.looks_along(V(0, 0, -1)), vc.describe())
    vc.move_away()
    home()


# -- N: named views ---------------------------------------------------------------------------------
def tree():
    from fission180 import browser_ui

    return browser_ui.widget()  # (the browser's tree: Named Views' menu entries are its own)


def n_new():
    view = h.view()
    view.viewTop()
    view.fitAll()
    h.view_still()
    st["n_cam"] = camera()
    st["n_name"] = tree().new_named_view()
    home()


def n_go():
    from fission180 import browser_ui

    h.check(
        "N the named view is listed",
        st["n_name"] in browser_ui.saved_views(App.ActiveDocument),
        browser_ui.saved_views(App.ActiveDocument),
    )
    tree()._go_to_view(st["n_name"])


def n_back():
    now = camera()
    h.check(
        "N Go to View brings the top view back",
        not _far(now[1], st["n_cam"][1], 1e-5) and not _far(now[0], st["n_cam"][0], 1e-3),
        (st["n_cam"], now),
    )
    import os
    import tempfile

    doc = App.ActiveDocument
    st["n_path"] = os.path.join(tempfile.mkdtemp(prefix="fission180_hunt_"), "Hunt.FCStd")
    doc.saveAs(st["n_path"])
    App.closeDocument(doc.Name)


n_back.done = lambda: App.ActiveDocument is None or "Hunt" not in App.ActiveDocument.Name
n_back.done_what = "the design to close"


def n_reopen():
    App.openDocument(st["n_path"])


n_reopen.done = lambda: App.ActiveDocument is not None and h.gl_widget() is not None
n_reopen.done_what = "the design to open again"


def n_again():
    from fission180 import browser_ui

    h.check(
        "N after save and open the named view is still listed",
        st["n_name"] in browser_ui.saved_views(App.ActiveDocument),
        browser_ui.saved_views(App.ActiveDocument),
    )
    home()
    tree()._go_to_view(st["n_name"])


def n_again_back():
    now = camera()
    h.check(
        "N ...and still goes to the top view",
        not _far(now[1], st["n_cam"][1], 1e-5),
        (st["n_cam"], now),
    )


h.run(
    "hunt_navigation",
    [setup, p_wheel, p_wheel_check]
    + works("P")
    + [c_open, c_close]
    + works("C")
    + [s_open, s_close]
    + works("S")
    + [m_drag]
    + works("M")
    + [l_drag]
    + works("L")
    + [d_drag, d_close]
    + hover_steps("D")
    + works("D")
    + [e_drag, e_close, e_box_gone]
    + hover_steps("E")
    + works("E")
    + [z_pan, z_drag, z_close, z_moves, z_pan_after]
    + [z_window, z_window_drag, z_close, z_window_after, z_done]
    + works("Z")
    + [k_other, k_back]
    + works("K")
    + [v_drag, v_hover, v_still, v_front]
    + works("V")
    + [n_new, n_go, n_back, n_reopen, n_again, n_again_back],
    paced_by="state",
)
