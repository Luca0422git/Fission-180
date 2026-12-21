# SPDX-License-Identifier: LGPL-2.1-or-later
"""Drags in a sketch that end some other way than by letting go over the 3D view: nothing is
left half done and no undo step is left open (hunt 2026-12-21).

  T  a fit point spline and its tangent handles (sketch_spline_handle_ui):
     T1  the handle cannot be made (sketch_spline_handle.activate raises after its first
         change, as FreeCAD's solver can): the press leaves the sketch as it was, no undo step
     T2  a drag whose release the view never gets (a dialog took the mouse): the next move
         with no button down ends it: one step "Tangent Handle", no Block constraint left (they
         hold the fit points during the drag), and moves are not swallowed any more
  M  the fit point (30, 10) right-clicked, its menu closed again, the fit point (10, 0)
     clicked: Tangent Handle (the command) makes the handle at the one selected now
  P  a 3D line and its point's arrows (sketch3d_ui):
     P1  Esc in the middle of a drag takes the drag back: the point where it was, no undo step
     P2  the same drag let go normally moves the point, one step "Move 3D Point"
"""

import math

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import sketch_tools_steps as st

V = App.Vector
s = st.s
FIT = [V(-30, 0, 0), V(-10, 15, 0), V(10, 0, 0), V(30, 10, 0)]


def sk():
    return s["sk"]


def overlay():
    from fission180 import sketch_spline_handle_ui

    return sketch_spline_handle_ui.handles(st.session(), create=False)


def undo_names():
    return list(App.ActiveDocument.UndoNames)


def nothing_open(where):
    doc = App.ActiveDocument
    h.check(
        "%s: no undo step is left open" % where,
        not doc.HasPendingTransaction and App.getActiveTransaction() is None,
        (doc.HasPendingTransaction, App.getActiveTransaction()),
    )


def blocks():
    return [c for c in sk().Constraints if c.Type == "Block"]


def free_move(point):
    """A move with no button down (what the view gets once the mouse is back over it).
    True when the app keeps it from FreeCAD."""
    widget = h.gl_widget()
    pos = QtCore.QPointF(h.screen_point(st.g(point)))
    event = QtGui.QMouseEvent(
        QtCore.QEvent.MouseMove,
        pos,
        QtCore.QPointF(widget.mapToGlobal(pos.toPoint())),
        QtCore.Qt.NoButton,
        QtCore.Qt.NoButton,
        QtCore.Qt.NoModifier,
    )
    QtWidgets.QApplication.sendEvent(widget, event)
    QtWidgets.QApplication.processEvents()


# -- T: the tangent handle ----------------------------------------------------------------------
def start():
    view = h.view()
    view.viewTop()
    cam = view.getCameraNode()
    cam.height.setValue(90.0)
    cam.position.setValue((0, 5, 100))
    h.view_still()
    si.menu_item("CREATE", "Fit Point Spline")


def click_steps():
    steps = []
    for n, p in enumerate(FIT):
        def c(p=p):
            si.click(p)

        c.__name__ = "click_%d" % (n + 1)
        steps.append(c)
    return steps


def spline():
    found = [i for i, g in enumerate(sk().Geometry) if g.TypeId == "Part::GeomBSplineCurve"]
    return found[0] if found else None


def finish_spline():
    si.key(QtCore.Qt.Key_Return)


finish_spline.done = lambda: spline() is not None
finish_spline.done_what = "the spline to be made"


def select_spline():
    st.esc()
    Gui.Selection.clearSelection()
    g = sk().Geometry[spline()]
    st.click(g.value(g.FirstParameter + (g.LastParameter - g.FirstParameter) * 0.38))


def shown():
    h.wait_for(lambda: overlay() is not None and len(overlay().shown) == 4, "the 4 handles to show")


def right_dot():
    _sp, p, ends, _l = min(
        overlay().shown, key=lambda i: math.hypot(i[1][0] + 10, i[1][1] - 15)
    )
    end = max(ends, key=lambda e: e[0])
    return V(p[0], p[1], 0), V(end[0], end[1], 0)


def t1_cannot():
    from fission180 import sketch_spline_handle as model

    s["undo"], s["geos"], s["cons"] = undo_names(), len(sk().Geometry), len(sk().Constraints)
    real = model.activate

    def broken(sketch, _spline, _point):
        import Part

        sketch.addGeometry(Part.Point(V(1, 1, 0)))
        raise ValueError("this handle cannot be made (the check's)")

    model.activate = broken
    try:
        _p, dot = right_dot()
        pos = st.press(dot)
        st.release(pos)
    finally:
        model.activate = real
    told = h.new_errors()
    h.check("T1 the reason is in the Report view",
            len(told) == 1 and "cannot be made" in told[0], told)
    nothing_open("T1 a handle that cannot be made")
    h.check("T1 ...the sketch is as it was",
            (len(sk().Geometry), len(sk().Constraints)) == (s["geos"], s["cons"]),
            (len(sk().Geometry), len(sk().Constraints)))
    h.check("T1 ...no step in the undo list", undo_names() == s["undo"], undo_names()[:3])


def t2_lost():
    s["undo"] = undo_names()
    p, dot = right_dot()
    st.press(dot)
    st.drag_to(p + V(0, (dot - p).Length, 0), steps=4)
    h.check("T2 the drag is on", overlay().drag is not None)
    h.check("T2 ...the fit points are held", len(blocks()) == 4, len(blocks()))
    # the button comes up over another window: the view is told of no release
    QtTest.QTest.mouseRelease(Gui.getMainWindow().statusBar(), QtCore.Qt.LeftButton)
    free_move(V(0, -20, 0))
    h.check("T2 a move with no button down ends the drag", overlay().drag is None)
    h.check("T2 ...no Block constraint is left", blocks() == [], len(blocks()))
    nothing_open("T2 a release that never came")
    names = undo_names()
    h.check("T2 ...one step 'Tangent Handle'",
            names[:1] == ["Tangent Handle"] and len(names) == len(s["undo"]) + 1, names[:3])


# -- M: the one right-clicked before is not meant any more -------------------------------------
def handle_points():
    from fission180 import sketch_spline_handle as model

    sp = spline()
    return [p for _g, p in model.fit_points(sk(), sp) if model.handle_of(sk(), sp, p) is not None]


def m_right_click():
    st.esc()
    Gui.Selection.clearSelection()
    st.hover(FIT[3])
    pos = h.screen_point(st.g(FIT[3]))
    QtTest.QTest.mouseClick(h.gl_widget(), QtCore.Qt.RightButton, QtCore.Qt.NoModifier, pos)


m_right_click.done = lambda: si.marking_menu() is not None
m_right_click.done_what = "the sketch's right-click menu is open"


def m_close():
    QtTest.QTest.keyClick(si.marking_menu(), QtCore.Qt.Key_Escape)


m_close.done = lambda: si.marking_menu() is None
m_close.done_what = "the menu to close"


def m_click():
    s["had"] = handle_points()
    st.click(FIT[2])


def m_command():
    Gui.runCommand("Fission180_SketchTangentHandle")


def m_check():
    new = [p for p in handle_points() if p not in s["had"]]
    h.check("M the handle is at the fit point selected now",
            len(new) == 1 and math.hypot(new[0][0] - 10, new[0][1]) < 1.0, new)


# -- P: a 3D point's arrows ------------------------------------------------------------------------
def layer():
    from fission180 import sketch3d_ui

    return sketch3d_ui.layer(st.session(), create=False)


def points():
    from fission180 import sketch3d

    obj = sketch3d.curves_of(sk())
    return sketch3d.resolved_points(obj, sk()) if obj is not None else []


def p_3d():
    st.esc()
    Gui.Selection.clearSelection()
    si.palette_click("Fission180Palette_sketch3d")


p_3d.done = lambda: layer() is not None and layer().on
p_3d.done_what = "3D Sketch to be on"


def p_line():
    """A 3D line by script (drawing one is sketch3d_delete's): its point's drag is the subject."""
    from fission180 import sketch3d

    doc = App.ActiveDocument
    doc.openTransaction("3D Line")
    sketch3d.add_line(sk(), (-20, -20, 5), (10, -20, 5))
    doc.commitTransaction()
    doc.recompute()


def p_pick():
    st.esc()
    Gui.Selection.clearSelection()
    st.click(V(*points()[1]))


p_pick.done = lambda: layer().triad is not None
p_pick.done_what = "the point's arrows"


def drag_x():
    """Press the X arrow and drag it 12 mm. Returns where the pointer is."""
    from fission180 import sketch3d_ui

    triad = layer().triad
    a, b = triad.arrows(sketch3d_ui.View3D(st.session()))["X"]
    grip = (V(*a) + V(*b)) * 0.5
    st.press(grip)
    st.drag_to(grip + V(12, 0, 0), steps=4)
    return h.screen_point(st.g(grip + V(12, 0, 0)))


def p1_esc():
    s["undo"], s["at"] = undo_names(), points()[1]
    s["pos"] = drag_x()
    h.check("P1 the point follows the drag", points()[1][0] > s["at"][0] + 5, points()[1])
    st.esc()


p1_esc.done = lambda: layer().triad is None
p1_esc.done_what = "the arrows to go"


def p1_check():
    st.release(s["pos"])
    nothing_open("P1 Esc in the middle of a drag")
    h.check("P1 ...the point is where it was", abs(points()[1][0] - s["at"][0]) < 1e-9, points()[1])
    h.check("P1 ...no step in the undo list", undo_names() == s["undo"], undo_names()[:3])


def p2_drag():
    st.release(drag_x())
    h.check("P2 let go: the point moved", points()[1][0] > s["at"][0] + 5, points()[1])
    nothing_open("P2 let go")
    h.check("P2 ...one step 'Move 3D Point'",
            undo_names()[:1] == ["Move 3D Point"] and len(undo_names()) == len(s["undo"]) + 1,
            undo_names()[:3])


h.run(
    "sketch_drags_let_go",
    st.start_steps("SketchDrags")
    + [start] + click_steps() + [finish_spline, select_spline, shown, t1_cannot]
    + [select_spline, shown, t2_lost]
    + [m_right_click, m_close, m_click, m_command, m_check]
    + [p_3d, p_line, p_pick, p1_esc, p1_check, p_pick, p2_drag],
    paced_by="state",
)
