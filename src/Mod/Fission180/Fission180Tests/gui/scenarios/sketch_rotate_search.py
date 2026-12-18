# SPDX-License-Identifier: LGPL-2.1-or-later
"""Rotate in a sketch, found with the command search (known issue: "Sketch Rotate still snaps
with Ctrl the way FreeCAD does").

Fusion's sketch has no Rotate of its own: MODIFY > Move/Copy turns sketch curves (its Move
Type Rotate, the turn handle or the Angle typed). Fission 180's Move/Copy does that, and its
turn handle snaps like every turn handle of Fission 180 (45-degree steps by itself, Ctrl held
= free: Luca's choice; Fusion's own steps depend on the zoom). But "rotate" typed in the
command search (S) found FreeCAD's Rotate / Polar Transform, whose angle snapped only while
Ctrl was held. Now the search offers "Rotate (Move/Copy)": Move/Copy started on Rotate.

The sketch: a rectangle (10,10)-(30,20), its middle (20,15).

A  S, `rotate` typed: Rotate (Move/Copy) is offered, FreeCAD's Rotate / Polar Transform is
   not; Down to it, Enter: Move/Copy runs, its Move Type on Rotate.
B  A box round the rectangle picks its 4 lines; the turn handle shows.
C  The turn handle dragged about 44.5 degrees, no key held: it snaps to 45 (the protractor
   shows the snap); the panel's Angle says 45.
D  Dragged on about 44 degrees with Ctrl held: it turns freely (about 89, not 90).
E  Angle 30 typed, OK: the rectangle turned 30 degrees about its middle, in one undo step.
"""

import math

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import sketch_tools_steps as st
from Fission180Tests.gui import widget_input as wi

V = App.Vector
s = st.s
RECT = [V(10, 10, 0), V(30, 10, 0), V(30, 20, 0), V(10, 20, 0)]


def sk():
    return st.sketch()


def search_popup():
    from fission180 import search_ui

    popup = QtWidgets.QApplication.activePopupWidget()
    return popup if isinstance(popup, search_ui.CommandSearchDialog) else None


def panel():
    w = Gui.getMainWindow().findChild(QtWidgets.QFrame, "Fission180SketchMovePanel")
    return w if w is not None and w.isVisible() else None


def widget(name):
    from fission180 import sketch_panel_buttons

    return sketch_panel_buttons.find(panel(), name)


def moving():
    t = st.tool()
    return t if t is not None and t.title == "Move/Copy" else None


def ctrl(down):
    """Hold / let go of Ctrl (a key event on the 3D view, as the keyboard sends it)."""
    widget_ = h.gl_widget()
    if down:
        QtTest.QTest.keyPress(widget_, QtCore.Qt.Key_Control, QtCore.Qt.ControlModifier)
    else:
        QtTest.QTest.keyRelease(widget_, QtCore.Qt.Key_Control, QtCore.Qt.NoModifier)
    QtWidgets.QApplication.processEvents()


def turn_by(degrees, with_ctrl=False):
    """Press the turn handle's disc and drag it round the middle by `degrees`."""
    from fission180 import protractor

    t = moving()
    disc = t.manipulator.disc_point()
    c = t.center()
    r = math.hypot(disc[0] - c[0], disc[1] - c[1])
    a0 = math.degrees(math.atan2(disc[1] - c[1], disc[0] - c[0]))
    st.press(V(disc[0], disc[1], 0))
    if with_ctrl:
        ctrl(True)
    end_pos = None
    for f in (0.25, 0.5, 0.75, 1.0):
        a = math.radians(a0 + degrees * f)
        end_pos = st.drag_to(V(c[0] + r * math.cos(a), c[1] + r * math.sin(a), 0), steps=4)
        if f == 0.75:
            s["wheel_seen"] = bool(protractor.WHEELS)
    st.release(end_pos)
    if with_ctrl:
        ctrl(False)


def setup():
    doc = App.ActiveDocument
    doc.openTransaction("Setup")
    h.draw_rectangle(sk(), 10, 10, 30, 20)
    sk().solve()
    doc.commitTransaction()
    doc.recompute()
    h.fit(iso=False)
    s["count"] = len(sk().Geometry)


# == A: the command search ==================================================================
def a_open():
    h.press("s")


a_open.done = lambda: search_popup() is not None
a_open.done_what = "the command search"


def a_type():
    popup = search_popup()
    QtTest.QTest.keyClicks(popup._edit, "rotate")
    QtWidgets.QApplication.processEvents()
    names = [popup._list.item(k).data(QtCore.Qt.UserRole) for k in range(popup._list.count())]
    h.check("A Rotate (Move/Copy) is offered", "Fission180_SketchRotate" in names, names[:10])
    h.check(
        "A FreeCAD's Rotate / Polar Transform is not", "Sketcher_Rotate" not in names, names[:10]
    )
    if "Fission180_SketchRotate" not in names:
        QtTest.QTest.keyClick(popup._edit, QtCore.Qt.Key_Escape)
        return
    for _k in range(names.index("Fission180_SketchRotate")):
        QtTest.QTest.keyClick(popup._edit, QtCore.Qt.Key_Down)
    QtTest.QTest.keyClick(popup._edit, QtCore.Qt.Key_Return)


a_type.done = lambda: search_popup() is None and panel() is not None
a_type.done_what = "the MOVE/COPY panel"


def a_rotate():
    from fission180 import sketch_move_tool

    t = moving()
    h.check("A Move/Copy runs", t is not None, st.tool_title())
    h.check("A ...on Rotate", t is not None and t.mode == sketch_move_tool.ROTATE, t and t.mode)
    kind = widget("Fission180SketchMoveType")
    h.check(
        "A the panel's Move Type says Rotate",
        kind is not None and kind.currentText() == "Rotate",
        kind and kind.currentText(),
    )


# == B: the curves ===========================================================================
def b_box():
    from Fission180Tests.gui import selection_input as sel

    sel.box_around(RECT, margin=14)


def b_boxed():
    t = moving()
    h.check(
        "B the box took the rectangle's 4 lines",
        t is not None and sorted(t.objects) == [0, 1, 2, 3],
        t.objects if t else None,
    )
    h.check(
        "B the turn handle shows",
        t is not None and t.manipulator is not None and t.manipulator.attached,
    )


# == C: the turn handle snaps by itself =======================================================
def c_turn():
    s["wheel_seen"] = False
    turn_by(44.5)


def c_turned():
    t = moving()
    h.check("C the protractor showed while the handle was held", s["wheel_seen"])
    h.check(
        "C no key held: the turn snapped to 45", t is not None and t.angle == 45.0, t and t.angle
    )
    angle = widget("Fission180SketchMoveAngle")
    h.check(
        "C the panel's Angle says 45",
        angle is not None and abs(float(angle.property("rawValue")) - 45.0) < 1e-6,
        angle and angle.property("rawValue"),
    )


# == D: Ctrl held: free ======================================================================
def d_turn():
    turn_by(44.0, with_ctrl=True)


def d_turned():
    t = moving()
    got = t.angle if t is not None else None
    h.check(
        "D Ctrl held: it turned freely (about 89, not 90)",
        got is not None and abs(got - 89.0) < 2.0 and abs(got - 90.0) > 1e-3,
        got,
    )


# == E: typed, OK ============================================================================
def e_type():
    w = widget("Fission180SketchMoveAngle")
    if not h.check("E the panel has Angle", w is not None and w.isVisible()):
        return
    s["undo"] = len(App.ActiveDocument.UndoNames)
    wi.click(w)
    QtTest.QTest.keyClick(w, QtCore.Qt.Key_A, QtCore.Qt.ControlModifier)
    QtTest.QTest.keyClicks(w, "30")
    QtWidgets.QApplication.processEvents()


def e_ok():
    t = moving()
    h.check("E the typed angle: 30", t is not None and t.angle == 30.0, t and t.angle)
    w = widget("Fission180SketchMovePanelOK")
    if h.check("E OK is there", w is not None):
        wi.click(w)


e_ok.done = lambda: panel() is None
e_ok.done_what = "the MOVE/COPY panel closed"


def e_turned():
    h.settle("the turn")
    centre = V(20, 15, 0)
    a = math.radians(30)

    def turned(p):
        d = p - centre
        return centre + V(
            d.x * math.cos(a) - d.y * math.sin(a), d.x * math.sin(a) + d.y * math.cos(a), 0
        )

    want = [turned(p) for p in RECT]
    got = [sk().Geometry[i].StartPoint for i in range(4)]
    h.check(
        "E the rectangle turned 30 degrees about its middle",
        all(si.vnear(p, q, 1e-6) for p, q in zip(got, want)),
        (got, want),
    )
    h.check("E nothing added", len(sk().Geometry) == s["count"], len(sk().Geometry))
    undo = list(App.ActiveDocument.UndoNames)
    h.check(
        "E one undo step",
        len(undo) == s["undo"] + 1 and undo[0] == "Move/Copy",
        undo[:3],
    )
    st.sketch_ok("E")


h.run(
    "sketch_rotate_search",
    st.start_steps("SketchRotateSearch")
    + [setup, a_open, a_type, a_rotate]
    + [b_box, b_boxed]
    + [c_turn, c_turned]
    + [d_turn, d_turned]
    + [e_type, e_ok, e_turned],
    paced_by="state",
)
