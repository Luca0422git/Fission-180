# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's tangent handles on a fit point spline (sketch_spline_handle.py, the design in
docs/fission180/parity/sketch.md, "Spline tangent handles"). Real input for everything tested.

A sketch on XY; CREATE > Fit Point Spline, clicks at (-30, 0), (-10, 15), (10, 0), (30, 10),
Enter.

  A  the spline as made: its knots are all simple (nothing changed for handles until one is
     used); no handle shows
  B  a click on the spline (selected): a handle shows at each of its 4 fit points (the
     overlay), none is a sketch line yet
  C  a press on the right dot of the handle at (-10, 15) and a drag 30 degrees round it: the
     handle is a construction line now, joined to two poles; the spline's tangent there runs
     along it; the fit points have not moved; one undo step "Tangent Handle", no constraint
     left over from the drag
  D  Ctrl+Z: no handle line, the knots simple again, the tangent as it was; Ctrl+Y: back
  E  the fit point (10, 0) clicked (selected), right-click > Tangent Handle: a handle line at
     that fit point; an Angle of 0 on it (by script: dimensioning a line is the subject of
     other scenarios): the spline runs level through (10, 0); Horizontal works the same way
  G  the end fit point (-30, 0), right-click > Tangent Handle: the handle is centred on the
     fit point (Fusion; it ran from the end along the first pole leg), the tangent along it
  H  the other end (30, 10) clicked, then the command itself (no right-click): a handle there.
     Several sketch points lie on that spot, and the click selects another one than the fit point
  F  save, close, reopen: the four handles and the angle are there, the sketch solves
"""

import math
import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import sketch_tools_steps as st

V = App.Vector
s = st.s
FIT = [V(-30, 0, 0), V(-10, 15, 0), V(10, 0, 0), V(30, 10, 0)]


def sk():
    return s["sk"]


def model():
    from fission180 import sketch_spline_handle

    return sketch_spline_handle


def ui():
    from fission180 import sketch_spline_handle_ui

    return sketch_spline_handle_ui


def spline():
    found = [i for i, g in enumerate(sk().Geometry) if g.TypeId == "Part::GeomBSplineCurve"]
    return found[0] if found else None


def fits():
    return [p for _g, p in model().fit_points(sk(), spline())]


def near(a, b, tol=1e-6):
    return math.hypot(a[0] - b[0], a[1] - b[1]) <= tol


def handle_lines():
    sp = spline()
    out = []
    for p in fits():
        line = model().handle_of(sk(), sp, p)
        if line is not None:
            out.append((p, line))
    return out


def overlay():
    return ui().handles(st.session(), create=False)


def view_top():
    view = h.view()
    view.viewTop()
    cam = view.getCameraNode()
    cam.height.setValue(90.0)
    cam.position.setValue((0, 5, 100))
    h.view_still()


# -- the spline ---------------------------------------------------------------------------
def start():
    view_top()
    si.menu_item("CREATE", "Fit Point Spline")


def click_steps():
    steps = []
    for n, p in enumerate(FIT):
        def c(p=p):
            si.click(p)

        c.__name__ = "click_%d" % (n + 1)
        steps.append(c)
    return steps


def finish_spline():
    si.key(QtCore.Qt.Key_Return)


finish_spline.done = lambda: spline() is not None
finish_spline.done_what = "the spline to be made"


def a_check():
    st.esc()
    sp = spline()
    g = sk().Geometry[sp]
    s["mults"] = list(g.getMultiplicities())
    h.check("A the spline's inner knots are simple", s["mults"][1:-1] == [1, 1], s["mults"])
    h.check("A 4 fit points where clicked", len(fits()) == 4 and all(
        any(near(p, (q.x, q.y), 0.35) for p in fits()) for q in FIT), fits())
    h.check("A no handle line", handle_lines() == [], handle_lines())
    s["fits"] = fits()
    s["mid"] = min(s["fits"], key=lambda p: math.hypot(p[0] + 10, p[1] - 15))
    s["tangent0"] = model().tangent_degrees(sk(), sp, s["mid"])


# -- B ------------------------------------------------------------------------------------
def b_select():
    Gui.Selection.clearSelection()
    g = sk().Geometry[spline()]
    u = (g.FirstParameter + g.LastParameter) * 0.38
    st.click(g.value(u))


def b_shown():
    h.wait_for(lambda: overlay() is not None and len(overlay().shown) == 4, "the 4 handles to show")
    h.check("B 4 handles show on the selected spline", len(overlay().shown) == 4)
    h.check("B ...none is a sketch line yet", all(l is None for *_x, l in overlay().shown))
    h.shot("B-handles")


# -- C ------------------------------------------------------------------------------------
def c_drag():
    k = [i for i, (_sp, p, _e, _l) in enumerate(overlay().shown) if near(p, s["mid"], 1e-6)][0]
    _sp, p, ends, _l = overlay().shown[k]
    right = max(ends, key=lambda e: e[0])
    s["undo"] = len(App.ActiveDocument.UndoNames)
    s["cons"] = len(sk().Constraints)
    radius = math.hypot(right[0] - p[0], right[1] - p[1])
    a0 = math.atan2(right[1] - p[1], right[0] - p[0])
    s["want"] = math.degrees(a0) + 30.0
    pos = st.press(V(right[0], right[1], 0))
    for step in range(1, 7):
        a = a0 + math.radians(30.0) * step / 6
        st.drag_to(V(p[0] + radius * math.cos(a), p[1] + radius * math.sin(a), 0), steps=2)
    st.release(h.screen_point(st.g(V(p[0] + radius * math.cos(a), p[1] + radius * math.sin(a), 0))))
    del pos


def c_check():
    lines = handle_lines()
    h.check("C the handle is a construction line now", len(lines) == 1, lines)
    if not lines:
        return
    p, line = lines[0]
    g = sk().Geometry[line]
    d = g.EndPoint - g.StartPoint
    handle_deg = math.degrees(math.atan2(d.y, d.x))
    tangent = model().tangent_degrees(sk(), spline(), p)
    diff = (handle_deg - tangent + 90) % 180 - 90
    h.check("C the spline's tangent runs along the handle", abs(diff) < 1e-6, (handle_deg, tangent))
    turned = (tangent - s["tangent0"] + 90) % 180 - 90
    h.check("C ...turned by the drag (about 30 degrees)", 20 < abs(turned) < 40, (s["tangent0"], tangent))
    h.check("C the fit points have not moved", all(
        near(a, b, 1e-6) for a, b in zip(sorted(fits()), sorted(s["fits"]))), (fits(), s["fits"]))
    names = App.ActiveDocument.UndoNames
    h.check("C one undo step 'Tangent Handle'",
            len(names) == s["undo"] + 1 and names[0] == "Tangent Handle", names[:3])
    blocks = [c for c in sk().Constraints if c.Type == "Block"]
    h.check("C no Block left from the drag", blocks == [], len(blocks))
    st.sketch_ok("C after the drag")
    s["dragged_tangent"] = tangent


# -- D ------------------------------------------------------------------------------------
def d_undo():
    st.undo()


def d_undone():
    h.check("D Ctrl+Z: no handle line", handle_lines() == [], handle_lines())
    g = sk().Geometry[spline()]
    h.check("D ...the knots simple again", list(g.getMultiplicities()) == s["mults"],
            g.getMultiplicities())
    t = model().tangent_degrees(sk(), spline(), s["mid"])
    h.check("D ...the tangent as it was", abs(t - s["tangent0"]) < 1e-6, (t, s["tangent0"]))
    st.redo()


def d_redone():
    lines = handle_lines()
    h.check("D Ctrl+Y: the handle is back", len(lines) == 1, lines)
    t = model().tangent_degrees(sk(), spline(), s["mid"])
    h.check("D ...and the turned tangent", abs(t - s["dragged_tangent"]) < 1e-6, (t, s["dragged_tangent"]))


# -- E ------------------------------------------------------------------------------------
def e_pick():
    st.esc()
    Gui.Selection.clearSelection()
    s["third"] = min(fits(), key=lambda p: math.hypot(p[0] - 10, p[1]))
    st.click(V(s["third"][0], s["third"][1], 0))


def e_menu():
    sel = [n for o in Gui.Selection.getSelectionEx() for n in o.SubElementNames]
    h.check("E the fit point is selected", any(n.startswith("Vertex") for n in sel), sel)
    pos = h.screen_point(st.g(V(s["third"][0], s["third"][1], 0)))
    QtTest.QTest.mouseClick(h.gl_widget(), QtCore.Qt.RightButton, QtCore.Qt.NoModifier, pos)


e_menu.done = lambda: si.marking_menu() is not None
e_menu.done_what = "the sketch's right-click menu is open"


def e_choose():
    menu = si.marking_menu()
    listing = menu.findChild(QtWidgets.QListWidget, "Fission180MarkingList")
    rows = [listing.item(i).text() for i in range(listing.count())]
    h.check("E the right-click menu on a fit point has Tangent Handle",
            any("Tangent Handle" in r for r in rows), rows)
    for i in range(listing.count()):
        if "Tangent Handle" in listing.item(i).text():
            rect = listing.visualItemRect(listing.item(i))
            h.pointer_to(listing.viewport(), rect.center())
            QtTest.QTest.mouseClick(listing.viewport(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier,
                                    rect.center())
            break
    QtWidgets.QApplication.processEvents()


def e_made():
    h.wait_for(lambda: len(handle_lines()) == 2, "the second handle")
    line = [l for p, l in handle_lines() if near(p, s["third"], 1e-6)]
    h.check("E Tangent Handle made the handle at that fit point", len(line) == 1, handle_lines())
    if not line:
        return
    import Sketcher

    App.ActiveDocument.openTransaction("Angle")
    sk().addConstraint(Sketcher.Constraint("Angle", line[0], 0.0))
    App.ActiveDocument.commitTransaction()
    sk().solve()
    p = [q for q, l in handle_lines() if l == line[0]][0]
    t = model().tangent_degrees(sk(), spline(), p)
    h.check("E an Angle of 0 on the handle: the spline runs level there",
            abs((t + 90) % 180 - 90) < 1e-6, t)
    st.sketch_ok("E with the angle")


# -- G ------------------------------------------------------------------------------------
def g_pick():
    st.esc()
    Gui.Selection.clearSelection()
    s["end"] = min(fits(), key=lambda p: math.hypot(p[0] + 30, p[1]))
    st.click(V(s["end"][0], s["end"][1], 0), towards=V(-1.0, 0.6, 0))


def g_menu():
    pos = h.screen_point(st.g(V(s["end"][0], s["end"][1], 0)))
    QtTest.QTest.mouseClick(h.gl_widget(), QtCore.Qt.RightButton, QtCore.Qt.NoModifier, pos)


g_menu.done = lambda: si.marking_menu() is not None
g_menu.done_what = "the sketch's right-click menu is open"


def g_made():
    h.wait_for(lambda: len(handle_lines()) == 3, "the end handle")
    found = [(p, l) for p, l in handle_lines() if near(p, s["end"], 1e-6)]
    h.check("G a handle at the end fit point", len(found) == 1, handle_lines())
    if not found:
        return
    p, line = found[0]
    g = sk().Geometry[line]
    mid = (g.StartPoint + g.EndPoint) * 0.5
    h.check("G ...centred on the fit point", near((mid.x, mid.y), p, 1e-6), (mid, p))
    d = g.EndPoint - g.StartPoint
    handle_deg = math.degrees(math.atan2(d.y, d.x))
    tangent = model().tangent_degrees(sk(), spline(), p)
    h.check("G ...the tangent along it", abs((handle_deg - tangent + 90) % 180 - 90) < 1e-6,
            (handle_deg, tangent))
    st.sketch_ok("G with the end handle")


# -- H ------------------------------------------------------------------------------------
def h_pick():
    st.esc()
    Gui.Selection.clearSelection()
    s["other"] = min(fits(), key=lambda p: math.hypot(p[0] - 30, p[1] - 10))
    st.click(V(s["other"][0], s["other"][1], 0))


def h_command():
    sel = [n for o in Gui.Selection.getSelectionEx() for n in o.SubElementNames]
    h.check("H a point is selected", any(n.startswith("Vertex") for n in sel), sel)
    Gui.runCommand("Fission180_SketchTangentHandle")


def h_made():
    found = [l for p, l in handle_lines() if near(p, s["other"], 1e-6)]
    h.check("H the command made a handle at the spline's end", len(found) == 1, handle_lines())
    st.sketch_ok("H with a handle at each end")


# -- F ------------------------------------------------------------------------------------
def f_finish():
    st.esc()
    h.ribbon("Finish Sketch")


def f_reopen():
    doc = App.ActiveDocument
    path = os.path.join(tempfile.mkdtemp(), "handles.FCStd")
    s["name"] = sk().Name
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    App.openDocument(path)
    App.ActiveDocument.recompute()
    s["sk"] = App.ActiveDocument.getObject(s["name"])


def f_check():
    h.check("F the four handles are there after reopening", len(handle_lines()) == 4, handle_lines())
    h.check("F the angle is there", any(c.Type == "Angle" for c in sk().Constraints))
    h.check("F the sketch solves", sk().solve() == 0, sk().solve())


h.run(
    "sketch_spline_handles",
    st.start_steps("SplineHandles")
    + [start] + click_steps() + [finish_spline, a_check, b_select, b_shown, c_drag, c_check]
    + [d_undo, d_undone, d_redone, e_pick, e_menu, e_choose, e_made, g_pick, g_menu, e_choose, g_made]
    + [h_pick, h_command, h_made, f_finish, f_reopen, f_check],
    paced_by="state",
)
