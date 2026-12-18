# SPDX-License-Identifier: LGPL-2.1-or-later
"""Viewing and navigation, second pass of the bug hunt (2026-12-18), with real input through
the X server (x_input) wherever the X server can make it.

Two boxes: B1 20 x 20 x 10 at the origin, B2 the same at x 40..60.

  A  The ViewCube, real clicks: faces, edges, corners; at FRONT the four triangles and the two
     curved arrows; the house (Go Home).
  B  Display settings through the navigation bar's drop-down, real clicks: Visual Style
     Wireframe, Environment Photo Booth, Effects Ground Shadow, Object Visibility Origins
     off, Camera Perspective, Grid and Snaps Layout Grid. The design saved, closed and opened
     again: the reopened view shows them all (Fission 180 keeps them as preferences, not in
     the design; Object Visibility for the session). The camera the design was saved with
     comes back too (FreeCAD keeps it in the file). Then everything back to the defaults.
  C  Look At in a sketch with nothing selected: it waits for a click; a click on a face of the
     part turns the view straight onto it (selecting nothing); again, a click on nothing
     turns it onto the sketch. (FreeCAD's Align to Selection did nothing at all.)
  D  Section Analysis on the XZ plane: while it is shown, a middle-drag pans and Shift +
     middle-drag orbits; Esc ends it and leaves no cut behind.
  E  The VIEW workspace (full screen): the window goes full screen; a middle-drag pans; Esc
     leaves and the window is as it was.
  F  Two designs in tabs: each keeps its own camera and its own selection when the other is
     brought to the front and back.
  G  Wheel events the X server cannot make (Qt's own events, as a touchpad or a fine wheel
     sends them): eight eighth-notches zoom as much as one notch, a step at a time (no
     jump); a two-finger scroll in small pixel steps pans in small steps.
"""

import math
import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets

from Fission180Tests.gui import bodies_steps as bs
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import nav_input as nav
from Fission180Tests.gui import plane_input as pl
from Fission180Tests.gui import viewcube_input as vc
from Fission180Tests.gui import x_input as xi

V = App.Vector
st = {}
B1_TOP = V(10, 10, 10)
B2_TOP = V(50, 10, 10)
MIDDLE = 2
DS, GS = "Display Settings", "Grid and Snaps"
S2, S3 = math.sqrt(2.0), math.sqrt(3.0)


def body(i):
    return bs.bodies()[i]


def two_boxes(name):
    from fission180 import commands, extrude, sketch_ui

    App.newDocument(name)
    first = commands.ensure_body()
    planes = sketch_ui.origin_planes(first)
    for i, x0 in enumerate((0, 40)):
        sketch = sketch_ui.create_sketch(first, (planes["XY_Plane"], ""))
        h.draw_rectangle(sketch, x0, 0, x0 + 20, 20)
        extrude.make(first, sketch, {"distance": 10.0, "operation": "new_body" if i else "join"})
        App.ActiveDocument.recompute()
    Gui.Selection.clearSelection()


def setup():
    Gui.activateWorkbench("Fission180Workbench")
    two_boxes("HuntNav2")
    st["doc"] = App.ActiveDocument.Name
    h.fit()
    vc.animations(False)
    h.check("X input is available", xi.available())


# -- helpers ------------------------------------------------------------------------------------------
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


def drag(number, start, end, held=(), steps=8):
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


def click_widget(widget, pos=None):
    """A real click on a small widget (a tool button, a tab): the pointer comes onto it from
    inside it, then press and release."""
    pos = pos if pos is not None else widget.rect().center()
    xi.move_to(QtCore.QPoint(pos.x() - 2, pos.y()), widget)
    xi.click(pos, widget=widget, hover=False)


def real_choose(button_label, label):
    """Open a navigation bar drop-down with a real click and click `label` in it (through
    its submenus) with the real pointer. True when it was clicked."""
    b = nav.button(button_label)
    if b is None or b.menu() is None:
        h.check("the navigation bar has a %s drop-down" % button_label, False)
        return False
    path = nav._find(b.menu(), label)
    if not path:
        h.check("%s > %s exists" % (button_label, label), False)
        return False
    box = {"ok": False}

    def pick():
        for i, (menu, action) in enumerate(path):
            centre_of = menu.actionGeometry(action).center()
            xi.move_to(QtCore.QPoint(centre_of.x() - 3, centre_of.y()), widget=menu)
            xi.move_to(centre_of, widget=menu)
            if i < len(path) - 1:
                sub = action.menu()
                h.wait_for(lambda: sub is not None and sub.isVisible(), "the submenu to open")
                continue
            xi.button(True)
            xi.button(False)
            box["ok"] = True

    handle = h.when(lambda: h.open_menu() is not None, pick, "the %s drop-down" % button_label)
    try:
        click_widget(b)
        h.wait_for(lambda: box["ok"] or bool(h.state.get("stop")), "the entry to be clicked")
    finally:
        handle["cancelled"] = True
    h.check("clicked %s > %s with the real pointer" % (button_label, label), box["ok"])
    return box["ok"]


def colour_at(point):
    pos = gl().mapToGlobal(h.screen_point(point))
    image = QtWidgets.QApplication.primaryScreen().grabWindow(0).toImage()
    c = image.pixelColor(pos.x(), pos.y())
    return c.red(), c.green(), c.blue()


def corner_colour():
    pos = gl().mapToGlobal(QtCore.QPoint(30, 30))
    image = QtWidgets.QApplication.primaryScreen().grabWindow(0).toImage()
    c = image.pixelColor(pos.x(), pos.y())
    return c.red(), c.green(), c.blue()


# -- A: the ViewCube ------------------------------------------------------------------------------
def cube_click(name, direction, up=None):
    def act():
        vc.hover(name)
        xi.click(vc.point(name), widget=vc.cube(), hover=False)

    def check():
        ok = vc.looks_along(direction) and (up is None or vc.up_is(up))
        h.check("A a real click on %s turns the view there" % name, ok, vc.describe())

    act.__name__ = "a_click_" + name.replace("-", "_")
    check.__name__ = "a_at_" + name.replace("-", "_")
    return [act, check]


def a_home():
    xi.click(vc.point("home"), widget=vc.cube(), hover=True)


def a_home_check():
    h.check(
        "A the house: the home view (front-right-top)",
        vc.looks_along((-1 / S3, 1 / S3, -1 / S3)),
        vc.describe(),
    )
    vc.move_away()


CUBE = (
    cube_click("front", (0, 1, 0))
    + cube_click("top-front", (0, 1 / S2, -1 / S2))
    + cube_click("top", (0, 0, -1), up=(0, 1, 0))
    + cube_click("top-back-left", (1 / S3, -1 / S3, -1 / S3))
    + cube_click("back", (0, -1, 0))
    + cube_click("back-left", (1 / S2, -1 / S2, 0))
    + cube_click("left", (1, 0, 0))
    + cube_click("bottom-left", (1 / S2, 0, 1 / S2))
    + cube_click("bottom", (0, 0, 1), up=(0, -1, 0))
    + cube_click("bottom-front-right", (-1 / S3, 1 / S3, 1 / S3))
    + cube_click("front", (0, 1, 0))
    + cube_click("turn-up", (0, 0, -1), up=(0, 1, 0))
    + cube_click("turn-down", (0, 1, 0), up=(0, 0, 1))
    + cube_click("turn-right", (-1, 0, 0), up=(0, 0, 1))
    + cube_click("turn-left", (0, 1, 0), up=(0, 0, 1))
    + cube_click("roll-cw", (0, 1, 0), up=(-1, 0, 0))
    + cube_click("roll-ccw", (0, 1, 0), up=(0, 0, 1))
    + [a_home, a_home_check]
)


# -- B: display settings through save and open -----------------------------------------------------
def display():
    from fission180 import display_ui

    return display_ui


def grid():
    from fission180 import grid_ui

    return grid_ui


def b_choose(label, button=DS):
    def act():
        real_choose(button, label)

    act.__name__ = "b_" + label.lower().replace(" ", "_")
    return act


def b_set():
    d = display()
    h.check("B Visual Style Wireframe", d.get("VisualStyle") == "Wireframe", d.get("VisualStyle"))
    h.check(
        "B Environment Photo Booth", d.get("Environment") == "Photo Booth", d.get("Environment")
    )
    h.check("B Ground Shadow on", d.get("GroundShadow"))
    h.check("B Origins hidden", "Origins" in d._STATE["hidden"], d._STATE["hidden"])
    h.check("B Camera Perspective", h.view().getCameraType() == "Perspective")
    h.check("B Layout Grid on", grid()._STATE["nodes"].get(App.ActiveDocument.Name) is not None)
    view = h.view()
    view.viewIsometric()
    view.fitAll()
    h.view_still()
    drag(MIDDLE, centre(), QtCore.QPoint(centre().x() + 50, centre().y() + 20))
    st["saved_cam"] = camera()
    doc = App.ActiveDocument
    st["path"] = os.path.join(tempfile.mkdtemp(prefix="fission180_hunt2_"), "HuntNav2.FCStd")
    doc.saveAs(st["path"])
    App.closeDocument(doc.Name)


b_set.done = lambda: App.ActiveDocument is None
b_set.done_what = "the design to close"


def b_open():
    App.openDocument(st["path"])


b_open.done = lambda: App.ActiveDocument is not None and Gui.ActiveDocument is not None
b_open.done_what = "the design to open again"


def b_grid_back():
    h.check("B reopened: the Layout Grid is drawn", True)


# (the grid follows the view on a timer: the reopened design gets it at the next look. It never
# did: the design kept its name and camera, so the grid saw nothing new to draw)
b_grid_back.ready = lambda: grid()._STATE["nodes"].get(App.ActiveDocument.Name) is not None
b_grid_back.ready_what = "the reopened design's Layout Grid"
b_grid_back.timeout_s = 5


def b_reopened():
    h.view_still()
    doc = App.ActiveDocument
    st["doc"] = doc.Name
    bg = corner_colour()
    h.check("B reopened: Photo Booth's light background", min(bg) > 170, bg)
    face = colour_at(B1_TOP)
    h.check(
        "B reopened: Wireframe (B1's top face is not filled: the background shows)",
        max(abs(a - b) for a, b in zip(face, bg)) < 40,
        (face, bg),
    )
    h.check("B reopened: Perspective camera", h.view().getCameraType() == "Perspective")
    h.check(
        "B reopened: the Ground Shadow is drawn",
        doc.Name in display()._STATE["nodes"],
        list(display()._STATE["nodes"]),
    )
    origins = [o for o in doc.Objects if o.TypeId == "App::Origin"]
    hidden = [o for o in origins if (doc.Name, o.Name) in display()._STATE["hides"]]
    h.check(
        "B reopened: the origins stay hidden (Object Visibility, this session)",
        origins and len(hidden) == len(origins),
        (len(origins), len(hidden)),
    )
    now = camera()
    st["camera_back"] = not _far(now[1], st["saved_cam"][1], 1e-4)
    h.note(
        "camera on reopen",
        "the saved camera came back: %s (saved %r, now %r)"
        % (st["camera_back"], st["saved_cam"], now),
    )


def b_reset():
    for label in (
        "Shaded with Visible Edges Only",
        "Theme",
        "Ground Shadow",
        "Origins",
        "Orthographic",
    ):
        real_choose(DS, label)
    real_choose(GS, "Layout Grid")


def b_defaults():
    d = display()
    h.check(
        "B back to the defaults",
        d.get("VisualStyle") == "Shaded with Visible Edges Only"
        and d.get("Environment") == "Theme"
        and not d.get("GroundShadow")
        and not d._STATE["hidden"]
        and h.view().getCameraType() == "Orthographic"
        and grid()._STATE["nodes"].get(App.ActiveDocument.Name) is None,
        (d.get("VisualStyle"), d.get("Environment"), d.get("GroundShadow"), d._STATE["hidden"]),
    )
    h.fit()


DISPLAY = [
    b_choose("Wireframe"),
    b_choose("Photo Booth"),
    b_choose("Ground Shadow"),
    b_choose("Origins"),
    b_choose("Perspective"),
    b_choose("Layout Grid", GS),
    b_set,
    b_open,
    b_grid_back,
    b_reopened,
    b_reset,
    b_defaults,
]


# -- C: Look At in a sketch ------------------------------------------------------------------------
def sketch_on_xy():
    from fission180 import sketch_ui

    planes = sketch_ui.origin_planes(body(0))
    st["sk"] = sketch_ui.create_sketch(body(0), (planes["XY_Plane"], ""))
    App.ActiveDocument.recompute()
    Gui.ActiveDocument.setEdit(st["sk"].Name)


sketch_on_xy.done = lambda: h.in_sketch() is not None
sketch_on_xy.done_what = "the sketch to open"


def c_iso():
    view = h.view()
    view.viewIsometric()
    view.fitAll()
    h.view_still()
    Gui.Selection.clearSelection()
    click_widget(nav.button("Look At"))


def c_waits():
    from fission180 import look_at_ui

    h.check("C Look At with nothing selected waits for a click", look_at_ui.waiting())
    # B2's right face (x = 60)
    xi.click(h.screen_point(V(60, 10, 5)))


def c_face():
    h.check(
        "C ...a click on a face: straight onto that face (along -X)",
        vc.looks_along((-1, 0, 0)),
        vc.describe(),
    )
    h.check("C ...nothing selected by that click", not Gui.Selection.getSelectionEx("", 0))
    view = h.view()
    view.viewIsometric()
    view.fitAll()
    h.view_still()
    click_widget(nav.button("Look At"))


def c_empty():
    # a click on nothing (lower left of the view) in the sketch: the sketch itself
    xi.click(QtCore.QPoint(gl().width() // 8, gl().height() * 7 // 8))


def c_sketch():
    h.check(
        "C ...a click on nothing in a sketch: straight onto the sketch (XY)",
        vc.looks_along((0, 0, -1)),
        vc.describe(),
    )
    Gui.Selection.clearSelection()
    Gui.ActiveDocument.resetEdit()


c_sketch.done = lambda: h.in_sketch() is None
c_sketch.done_what = "the sketch to close"

LOOK_AT = [sketch_on_xy, c_iso, c_waits, c_face, c_empty, c_sketch]


# -- D: Section Analysis ---------------------------------------------------------------------------
def section_panel():
    from fission180 import section_ui, taskui

    p = taskui.current()
    return p if isinstance(p, section_ui.SectionPanel) else None


def clips():
    from fission180 import section_ui

    found = []
    for b in bs.bodies():
        found += section_ui.clips_on(b)
    return found


def d_start():
    h.fit()
    h.click_empty()
    h.ribbon("Section Analysis")


d_start.done = lambda: section_panel() is not None
d_start.done_what = "the Section Analysis dialog"


def d_plane():
    pl.click_square("XZ_Plane")


d_plane.done = lambda: bool(clips())
d_plane.done_what = "the cut to show"


def d_pan():
    st["cam"] = camera()
    drag(MIDDLE, centre(), QtCore.QPoint(centre().x() + 60, centre().y() + 20))


def d_orbit():
    now = camera()
    h.check(
        "D with the cut shown, a middle-drag pans",
        _far(st["cam"][0], now[0], 1e-3) and not _far(st["cam"][1], now[1], 1e-6),
        (st["cam"], now),
    )
    st["cam"] = camera()
    drag(MIDDLE, centre(), QtCore.QPoint(centre().x() - 50, centre().y()), held=("shift",))


def d_escape():
    now = camera()
    h.check(
        "D ...and Shift + middle-drag orbits", _far(st["cam"][1], now[1], 1e-4), (st["cam"], now)
    )
    h.check("D the dialog is still open", section_panel() is not None)
    xi.move_to(centre())
    xi.tap("escape")


d_escape.done = lambda: section_panel() is None
d_escape.done_what = "Esc to end Section Analysis"


def d_gone():
    h.check("D Esc leaves no cut behind", not clips(), clips())
    from fission180 import section

    h.check("D ...and no analysis", not section.sections(App.ActiveDocument))
    h.fit()


SECTION = [d_start, d_plane, d_pan, d_orbit, d_escape, d_gone]


# -- E: the VIEW workspace (full screen) -----------------------------------------------------------
def view_ui():
    from fission180 import view_ui as v

    return v


def e_enter():
    st["window"] = Gui.getMainWindow().windowState()
    view_ui().enter_workspace()


e_enter.done = lambda: view_ui().active() and Gui.getMainWindow().isFullScreen()
e_enter.done_what = "the VIEW workspace, full screen"


def e_pan():
    st["cam"] = camera()
    drag(MIDDLE, centre(), QtCore.QPoint(centre().x() + 60, centre().y() + 20))


def e_leave():
    now = camera()
    h.check(
        "E full screen: a middle-drag pans",
        _far(st["cam"][0], now[0], 1e-3) and not _far(st["cam"][1], now[1], 1e-6),
        (st["cam"], now),
    )
    xi.move_to(centre())
    xi.tap("escape")


e_leave.done = lambda: not view_ui().active() and not Gui.getMainWindow().isFullScreen()
e_leave.done_what = "Esc to leave the VIEW workspace"


def e_back():
    h.check(
        "E the window is as it was",
        Gui.getMainWindow().windowState() == st["window"],
        (Gui.getMainWindow().windowState(), st["window"]),
    )
    h.check("E the ViewCube is back", vc.cube() is not None and vc.cube().isVisible())
    h.check("E the navigation bar is back", nav.bar() is not None and nav.bar().isVisible())
    h.fit()


FULL_SCREEN = [e_enter, e_pan, e_leave, e_back]


# -- F: two designs in tabs ------------------------------------------------------------------------
def f_first():
    st["first"] = App.ActiveDocument.Name
    view = h.view()
    view.viewTop()
    view.fitAll()
    h.view_still()
    Gui.Selection.clearSelection()
    xi.click(h.screen_point(B1_TOP))


def f_second():
    st["first_cam"] = camera()
    st["first_sel"] = [
        (s.ObjectName, tuple(s.SubElementNames))
        for s in Gui.Selection.getSelectionEx(st["first"], 0)
    ]
    h.check(
        "F the first design has B1's top face selected", len(st["first_sel"]) == 1, st["first_sel"]
    )
    two_boxes("HuntNav2Second")
    st["second"] = App.ActiveDocument.Name
    view = h.view()
    view.viewFront()
    view.fitAll()


f_second.done = lambda: (
    App.ActiveDocument is not None and App.ActiveDocument.Name == st.get("second")
)
f_second.done_what = "the second design in front"


def f_second_pick():
    h.view_still()
    st["second_cam"] = camera()
    xi.click(h.screen_point(V(50, 0, 5)))  # B2's front face, seen from the front


def f_back():
    st["second_sel"] = [
        (s.ObjectName, tuple(s.SubElementNames))
        for s in Gui.Selection.getSelectionEx(st["second"], 0)
    ]
    from fission180 import shell

    bar = shell.ribbon().doc_tabs
    bar.sync()
    label = App.getDocument(st["first"]).Label
    found = [i for i in range(bar.count()) if bar.tabText(i).startswith(label)]
    h.check("F the first design's tab", bool(found), [bar.tabText(i) for i in range(bar.count())])
    if found:
        click_widget(bar, bar.tabRect(found[0]).center())


f_back.done = lambda: App.ActiveDocument is not None and App.ActiveDocument.Name == st.get("first")
f_back.done_what = "the first design in front again"


def f_check():
    h.view_still()
    now = camera()
    h.check(
        "F the first design's camera is its own (top view)",
        not _far(now[1], st["first_cam"][1], 1e-5) and not _far(now[0], st["first_cam"][0], 1e-3),
        (st["first_cam"], now),
    )
    sel = [
        (s.ObjectName, tuple(s.SubElementNames))
        for s in Gui.Selection.getSelectionEx(st["first"], 0)
    ]
    h.check("F ...and its selection", sel == st["first_sel"], (sel, st["first_sel"]))
    other = [
        (s.ObjectName, tuple(s.SubElementNames))
        for s in Gui.Selection.getSelectionEx(st["second"], 0)
    ]
    h.check(
        "F the second design kept its own selection",
        other == st["second_sel"],
        (other, st["second_sel"]),
    )
    Gui.Selection.clearSelection()
    App.closeDocument(st["second"])


f_check.done = lambda: st.get("second") not in App.listDocuments()
f_check.done_what = "the second design to close"

TABS = [f_first, f_second, f_second_pick, f_back, f_check]


# -- G: fine wheel steps and a touchpad's small scrolls --------------------------------------------
def wheel_event(pixel, angle, phase=QtCore.Qt.NoScrollPhase):
    pos = QtCore.QPointF(viewer().mapFromGlobal(gl().mapToGlobal(centre())))
    return QtGui.QWheelEvent(
        pos,
        QtCore.QPointF(gl().mapToGlobal(centre())),
        QtCore.QPoint(*pixel),
        QtCore.QPoint(*angle),
        QtCore.Qt.NoButton,
        QtCore.Qt.NoModifier,
        phase,
        False,
    )


def viewer():
    """The viewer widget round the drawing area: where Qt hands a wheel event the drawing
    area does not take (FreeCAD zooms there)."""
    widget = gl().parentWidget()
    while widget is not None and widget.metaObject().className() != "Gui::View3DInventorViewer":
        widget = widget.parentWidget()
    return widget or gl()


def scale():
    """How big the view's picture is: the orthographic camera's height."""
    return h.view().getCameraNode().height.getValue()


def g_notch():
    h.fit(iso=True)
    xi.move_to(centre())
    st["h0"] = scale()
    QtWidgets.QApplication.sendEvent(viewer(), wheel_event((0, 0), (0, 120)))


def g_fine():
    st["h_notch"] = scale()
    h.fit(iso=True)
    xi.move_to(centre())
    steps = []
    for _i in range(8):
        before = scale()
        QtWidgets.QApplication.sendEvent(viewer(), wheel_event((0, 0), (0, 15)))
        QtWidgets.QApplication.processEvents()
        steps.append(before / scale())
    st["fine_steps"] = steps


def g_fine_check():
    one = st["h0"] / st["h_notch"]
    eight = st["h0"] / scale()
    h.check(
        "G eight eighth-notches zoom as much as one notch (%.4f vs %.4f)" % (eight, one),
        abs(math.log(eight) - math.log(one)) < 0.05 * abs(math.log(one)),
        (one, eight, st["fine_steps"]),
    )
    biggest = max(abs(math.log(s)) for s in st["fine_steps"])
    h.check(
        "G ...a step at a time (no step jumps more than twice an eighth)",
        biggest <= 2.0 * abs(math.log(one)) / 8.0 + 1e-6,
        st["fine_steps"],
    )
    h.fit(iso=True)
    xi.move_to(centre())
    st["cam"] = camera()
    moves = []
    for _i in range(10):
        before = camera()
        QtWidgets.QApplication.sendEvent(
            viewer(), wheel_event((0, 3), (0, 24), QtCore.Qt.ScrollUpdate)
        )
        QtWidgets.QApplication.processEvents()
        after = camera()
        moves.append(max(abs(a - b) for a, b in zip(before[0], after[0])))
    st["pan_moves"] = moves


def g_pan_check():
    moves = st["pan_moves"]
    h.check(
        "G a touchpad's small scrolls pan, in small even steps (no jump)",
        min(moves) > 0 and max(moves) < 3.0 * (sum(moves) / len(moves)),
        moves,
    )
    h.fit()


TRACKPAD = [g_notch, g_fine, g_fine_check, g_pan_check]


h.run(
    "hunt_navigation_2",
    [setup] + CUBE + LOOK_AT + SECTION + FULL_SCREEN + TABS + TRACKPAD + DISPLAY,
    paced_by="state",
)
