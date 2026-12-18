# SPDX-License-Identifier: LGPL-2.1-or-later
"""Extend, Fillet and Toggle Curvature Display on a fit point spline, with real input (the
sketch bug hunt, round 3, 2026-12-18). Extend took lines and arcs only ("only lines and arcs
grow"), Fillet refused a corner of a spline ("only lines, arcs and circles"), and a spline had
no curvature comb in the sketch (Fusion: right-click > Toggle Curvature Display).

A 60 x 40 rectangle (by script, dimensioned). CREATE > Fit Point Spline, clicks at (10, 20),
(25, 30), (40, 15), (50, 22), Enter: the spline ends inside the rectangle.

  A  the spline: 4 fit points shown, its control circles hidden
  B  MODIFY > Extend, a click near the spline's end at (50, 22): it grows to the rectangle's
     side and stays on it; it is the same spline, its old part unchanged, with its 4 fit points
     and hidden control circles; the sketch solves; Ctrl+Z takes it back, Ctrl+Y again
  C  a line from the spline's start down to (10, 5), joined to it; MODIFY > Fillet, a click on
     that corner, 3, Enter: an arc of R3 tangent to both, the spline still with its fit points
  D  the spline clicked, right-click on it > Toggle Curvature Display: its comb shows (30
     teeth) and the CURVATURE DISPLAY box with Density 30; Density typed 50: 50 teeth; OK
  E  a press on the spline's fit point near (25, 30) and a drag 6 mm up: while the button is
     held the comb follows the spline as FreeCAD draws it; at the release it is the comb of
     the spline as it is now
  F  right-click the spline > Toggle Curvature Display again: the comb goes
  G  CREATE > Fit Point Spline, clicks at (-40, 10), (-25, 25), (-10, 10), (-25, -5) and on
     (-40, 10) again: the spline closes, smooth all round (periodic, as Fusion's closed fit
     point spline; FreeCAD's tool left it open there with a kink), through the 4 points, its
     fit points shown and control circles hidden; one Ctrl+Z takes it back
  H  the comb on once more, then Finish Sketch: the comb is gone with the sketch, as the
     tangent handles are
"""

import math

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import sketch_tools_steps as st

V = App.Vector
s = st.s
FIT = [V(10, 20, 0), V(25, 30, 0), V(40, 15, 0), V(50, 22, 0)]


def sk():
    return s["sk"]


def helpers():
    from fission180 import sketch_draw_helpers

    return sketch_draw_helpers


def curvature():
    from fission180 import sketch_curvature_ui

    return sketch_curvature_ui


def spline():
    own = {c.First for c in sk().Constraints if c.Type == "InternalAlignment"}
    found = [
        i for i, g in enumerate(sk().Geometry) if g.TypeId == "Part::GeomBSplineCurve" and i not in own
    ]
    return found[0] if found else None


def roles():
    return {k: len(v) for k, v in helpers().aligned_to(sk(), spline()).items()}


def points_shown():
    r = helpers().aligned_to(sk(), spline())
    hidden = helpers().hidden(sk())
    knots = r.get("BSplineKnotPoint", [])
    poles = r.get("BSplineControlPoint", [])
    return knots and not set(knots) & hidden and poles and set(poles) <= hidden


def combs():
    return curvature().combs_of(st.session(), create=False)


def comb_node():
    from fission180 import sketch_mode

    root = sketch_mode.edit_root(st.session().view, {})
    node, _parent = sketch_mode.find_node(root, curvature().Combs.NAME)
    return node


def view_top():
    view = h.view()
    view.viewTop()
    cam = view.getCameraNode()
    cam.height.setValue(75.0)
    cam.position.setValue((30, 20, 100))
    h.view_still()


# -- the shapes ------------------------------------------------------------------------------
def rectangle():
    import Part
    import Sketcher

    view_top()
    p = [V(0, 0, 0), V(60, 0, 0), V(60, 40, 0), V(0, 40, 0)]
    g = [sk().addGeometry(Part.LineSegment(p[i], p[(i + 1) % 4])) for i in range(4)]
    for i in range(4):
        sk().addConstraint(Sketcher.Constraint("Coincident", g[i], 2, g[(i + 1) % 4], 1))
    for kind, i in (("Horizontal", 0), ("Horizontal", 2), ("Vertical", 1), ("Vertical", 3)):
        sk().addConstraint(Sketcher.Constraint(kind, g[i]))
    sk().addConstraint(Sketcher.Constraint("DistanceX", g[0], 1, g[0], 2, 60.0))
    sk().addConstraint(Sketcher.Constraint("DistanceY", g[1], 1, g[1], 2, 40.0))
    sk().addConstraint(Sketcher.Constraint("DistanceX", -1, 1, g[0], 1, 0.0))
    sk().addConstraint(Sketcher.Constraint("DistanceY", -1, 1, g[0], 1, 0.0))
    App.ActiveDocument.recompute()
    sk().solve()


def spline_tool():
    si.menu_item("CREATE", "Fit Point Spline")


def click_steps():
    steps = []
    for n, p in enumerate(FIT):

        def c(p=p):
            si.click(p)

        c.__name__ = "fit_click_%d" % (n + 1)
        steps.append(c)
    return steps


def finish_spline():
    si.key(QtCore.Qt.Key_Return)


finish_spline.done = lambda: spline() is not None
finish_spline.done_what = "the spline to be made"


def a_check():
    st.esc()
    st.esc()
    g = sk().Geometry[spline()]
    s["start"] = V(g.StartPoint)
    s["end"] = V(g.EndPoint)
    s["shape"] = g.copy()
    h.check("A the spline ends inside the rectangle", 0 < g.EndPoint.x < 60 and 0 < g.EndPoint.y < 40, g.EndPoint)
    h.check("A its 4 fit points shown, its control circles hidden", points_shown() and roles().get("BSplineKnotPoint") == 4, roles())
    st.sketch_ok("A")
    s["dof"] = sk().DoF


# -- B: Extend ---------------------------------------------------------------------------------
def b_extend():
    s["undo"] = len(App.ActiveDocument.UndoNames)
    si.menu_item("MODIFY", "Extend")


def b_click():
    g = sk().Geometry[spline()]
    p = g.value(g.FirstParameter + (g.LastParameter - g.FirstParameter) * 0.97)
    st.click(p)


def b_check():
    h.settle("the extend")
    h.shot("B-extended")
    g = sk().Geometry[spline()]
    end = g.EndPoint
    h.check("B the spline's end is on the rectangle's side now", abs(end.x - 60) < 1e-6 or abs(end.y - 40) < 1e-6, end)
    h.check("B ...its start where it was", (g.StartPoint - s["start"]).Length < 1e-9, g.StartPoint)
    old = s["shape"]
    worst = 0.0
    for k in range(21):
        q = old.value(old.FirstParameter + (old.LastParameter - old.FirstParameter) * k / 20.0)
        worst = max(worst, (g.value(g.parameter(q)) - q).Length)
    h.check("B the old part of the spline did not move (%.1e mm)" % worst, worst < 1e-7)
    on = [c for c in sk().Constraints if c.Type == "PointOnObject" and c.First == spline() and c.FirstPos == 2]
    h.check("B the end stays on the side (PointOnObject)", len(on) == 1, on)
    h.check("B still 4 fit points shown, control circles hidden", points_shown() and roles().get("BSplineKnotPoint") == 4, roles())
    st.sketch_ok("B")
    names = App.ActiveDocument.UndoNames
    h.check("B one undo step 'Extend'", len(names) == s["undo"] + 1 and names[0] == "Extend", names[:3])
    s["extended"] = V(end)
    st.esc()
    st.undo()


def b_undone():
    g = sk().Geometry[spline()]
    h.check("B Ctrl+Z: the end back inside", (g.EndPoint - s["end"]).Length < 1e-7, g.EndPoint)
    st.redo()


def b_redone():
    g = sk().Geometry[spline()]
    h.check("B Ctrl+Y: extended again", (g.EndPoint - s["extended"]).Length < 1e-7, g.EndPoint)


# -- C: Fillet ---------------------------------------------------------------------------------
def c_line():
    import Part
    import Sketcher

    doc = App.ActiveDocument
    doc.openTransaction("a line")
    line = sk().addGeometry(Part.LineSegment(V(10, 5, 0), V(10, 20, 0)))
    sk().addConstraint(Sketcher.Constraint("Coincident", line, 2, spline(), 1))
    sk().addConstraint(Sketcher.Constraint("Vertical", line))
    doc.commitTransaction()
    doc.recompute()
    s["line"] = line


def c_fillet():
    si.menu_item("MODIFY", "Fillet")


def c_corner():
    st.click(V(10, 20, 0), towards=V(-1.0, 0.6, 0))


def c_type():
    t = st.tool()
    h.check("C the corner of the line and the spline is picked", t is not None and len(t.corners) == 1, t and t.corners)
    st.keys("3\n")


def c_check():
    h.settle("the fillet")
    h.shot("C-fillet")
    arcs = [(i, g) for i, g in enumerate(sk().Geometry) if g.TypeId == "Part::GeomArcOfCircle"]
    h.check("C one arc", len(arcs) == 1, arcs)
    if not arcs:
        return
    _i, arc = arcs[0]
    h.check("C of radius 3", abs(arc.Radius - 3) < 1e-9, arc.Radius)
    g = sk().Geometry[spline()]
    ta = arc.tangent(arc.parameter(g.StartPoint))[0]
    ts = g.tangent(g.FirstParameter)[0]
    h.check("C tangent to the spline where it starts now", (arc.value(arc.parameter(g.StartPoint)) - g.StartPoint).Length < 1e-7 and ta.cross(ts).Length < 1e-7, (ta, ts))
    line = sk().Geometry[s["line"]]
    h.check("C ...and to the line", abs(arc.tangent(arc.parameter(line.EndPoint))[0].x) < 1e-7, line.EndPoint)
    h.check("C the spline still has its 4 fit points", roles().get("BSplineKnotPoint") == 4 and points_shown(), roles())
    st.sketch_ok("C")


# -- D: the curvature comb -----------------------------------------------------------------------
def d_select():
    st.esc()
    st.esc()
    Gui.Selection.clearSelection()
    g = sk().Geometry[spline()]
    s["pick"] = g.value(g.FirstParameter + (g.LastParameter - g.FirstParameter) * 0.62)
    st.click(s["pick"])


def d_menu():
    sel = [n for o in Gui.Selection.getSelectionEx() for n in o.SubElementNames]
    h.check("D the spline is selected", any(n.startswith("Edge%d" % (spline() + 1)) for n in sel), sel)
    pos = h.screen_point(st.g(s["pick"]))
    QtTest.QTest.mouseClick(h.gl_widget(), QtCore.Qt.RightButton, QtCore.Qt.NoModifier, pos)


d_menu.done = lambda: si.marking_menu() is not None
d_menu.done_what = "the sketch's right-click menu is open"


def choose(label):
    menu = si.marking_menu()
    listing = menu.findChild(QtWidgets.QListWidget, "Fission180MarkingList")
    rows = [listing.item(i).text() for i in range(listing.count())]
    h.check("the right-click menu on the spline has %s" % label, any(label in r for r in rows), rows)
    for i in range(listing.count()):
        if label in listing.item(i).text():
            rect = listing.visualItemRect(listing.item(i))
            h.pointer_to(listing.viewport(), rect.center())
            QtTest.QTest.mouseClick(listing.viewport(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, rect.center())
            break


def d_choose():
    choose("Toggle Curvature Display")


def setup_box():
    return Gui.getMainWindow().findChild(QtWidgets.QDialog, "Fission180CurvatureSetup")


d_choose.done = lambda: setup_box() is not None and setup_box().isVisible()
d_choose.done_what = "the CURVATURE DISPLAY box"


def d_shown():
    c = combs()
    h.check("D the comb shows for the spline", c is not None and spline() in c.drawn, c and list(c.drawn))
    if c is None or spline() not in c.drawn:
        return
    h.check("D 30 teeth", len(c.drawn[spline()]["teeth"]) == 30, len(c.drawn[spline()]["teeth"]))
    h.check("D ...drawn in the sketch", comb_node() is not None)
    density = setup_box().findChild(QtWidgets.QSpinBox, "Fission180CurvatureDensity")
    h.check("D the box shows Density 30", density is not None and density.value() == 30, density and density.value())
    h.shot("D-comb")
    density.setFocus()
    density.selectAll()
    QtTest.QTest.keyClicks(density, "50")
    QtTest.QTest.keyClick(density, QtCore.Qt.Key_Tab)


def d_density():
    c = combs()
    h.check("D Density 50: 50 teeth", len(c.drawn[spline()]["teeth"]) == 50, len(c.drawn[spline()]["teeth"]))
    ok = setup_box().findChild(QtWidgets.QPushButton, "Fission180CurvatureOK")
    h.pointer_to(ok, ok.rect().center())
    QtTest.QTest.mouseClick(ok, QtCore.Qt.LeftButton)


d_density.done = lambda: setup_box() is None or not setup_box().isVisible()
d_density.done_what = "the box closed by OK"


# -- E: dragging a fit point ---------------------------------------------------------------------
def e_press():
    Gui.Selection.clearSelection()
    from fission180 import sketch_spline_handle as model

    fits = [p for _g, p in model.fit_points(sk(), spline())]
    s["fit"] = min(fits, key=lambda p: math.hypot(p[0] - 25, p[1] - 30))
    s["tips0"] = list(combs().drawn[spline()]["tips"])
    s["pos"] = st.press(V(s["fit"][0], s["fit"][1], 0))


def e_drag():
    for k in range(1, 7):
        st.drag_to(V(s["fit"][0], s["fit"][1] + k, 0), steps=2)


e_drag.done = lambda: combs().live
e_drag.done_what = "the comb to follow the drag"


def e_during():
    c = combs()
    tips = c.drawn[spline()]["tips"]
    moved = max(math.hypot(a[0] - b[0], a[1] - b[1]) for a, b in zip(tips, s["tips0"]))
    h.check("E while the button is held the comb follows (it moved %.2f mm)" % moved, c.live and moved > 0.1)
    h.shot("E-dragging")
    st.release(h.screen_point(st.g(V(s["fit"][0], s["fit"][1] + 6, 0))))


def e_after():
    h.settle("the drag's end")
    c = combs()
    from fission180 import sketch_curvature

    want = sketch_curvature.comb(sk().Geometry[spline()], c.density, c.scale)["tips"]
    got = c.drawn[spline()]["tips"]
    off = max(math.hypot(a[0] - b[0], a[1] - b[1]) for a, b in zip(want, got))
    h.check("E after the release it is the comb of the spline as it is (%.1e mm)" % off, not c.live and off < 1e-6)
    st.sketch_ok("E")


# -- F: off, and gone with the sketch --------------------------------------------------------------
def f_menu():
    Gui.Selection.clearSelection()
    g = sk().Geometry[spline()]
    s["pick"] = g.value(g.FirstParameter + (g.LastParameter - g.FirstParameter) * 0.62)
    pos = h.screen_point(st.g(s["pick"]))
    h.pointer_to(h.gl_widget(), pos)
    QtTest.QTest.mouseClick(h.gl_widget(), QtCore.Qt.RightButton, QtCore.Qt.NoModifier, pos)


f_menu.done = lambda: si.marking_menu() is not None
f_menu.done_what = "the sketch's right-click menu is open"


def f_choose():
    choose("Toggle Curvature Display")


f_choose.done = lambda: combs() is not None and not combs().drawn
f_choose.done_what = "the comb to go"


def f_off():
    h.check("F the comb is hidden again", comb_node() is None and not combs().on)


def f_on_again():
    choose("Toggle Curvature Display")


f_on_again.done = lambda: combs() is not None and spline() in combs().drawn
f_on_again.done_what = "the comb to show"


# -- G: a closed fit point spline -----------------------------------------------------------------
LOOP = [V(-40, 10, 0), V(-25, 25, 0), V(-10, 10, 0), V(-25, -5, 0)]


def closed():
    found = [i for i in range(len(sk().Geometry)) if i in all_splines() and sk().Geometry[i].isClosed()]
    return found[0] if found else None


def all_splines():
    own = {c.First for c in sk().Constraints if c.Type == "InternalAlignment"}
    return [i for i, g in enumerate(sk().Geometry) if g.TypeId == "Part::GeomBSplineCurve" and i not in own]


def g_tool():
    st.esc()
    Gui.Selection.clearSelection()
    s["undo_g"] = len(App.ActiveDocument.UndoNames)
    s["geo_g"] = len(sk().Geometry)
    si.menu_item("CREATE", "Fit Point Spline")


def g_clicks():
    for p in LOOP + [LOOP[0]]:
        si.click(p)


g_clicks.done = lambda: closed() is not None and sk().Geometry[closed()].isPeriodic()
g_clicks.done_what = "the closed spline, smooth all round"


def g_check():
    st.esc()
    i = closed()
    g = sk().Geometry[i]
    h.check("G the closed spline is periodic (smooth all round)", g.isPeriodic())
    off = max(min((g.value(g.parameter(p)) - p).Length, 99) for p in LOOP)
    h.check("G ...through its 4 points (%.1e mm)" % off, off < 0.5)
    r = helpers().aligned_to(sk(), i)
    hidden = helpers().hidden(sk())
    h.check(
        "G its fit points shown, its control circles hidden",
        len(r.get("BSplineKnotPoint", [])) >= 4
        and not set(r.get("BSplineKnotPoint", [])) & hidden
        and set(r.get("BSplineControlPoint", [])) <= hidden,
        (r, sorted(hidden)),
    )
    st.sketch_ok("G")
    h.shot("G-closed")
    st.undo()


def g_undone():
    h.check("G one Ctrl+Z takes the closed spline back", closed() is None and len(sk().Geometry) == s["geo_g"], len(sk().Geometry))


def h_menu():
    f_menu()


h_menu.done = f_menu.done
h_menu.done_what = f_menu.done_what


def f_finish():
    box = setup_box()
    if box is not None:
        box.close()
    s["combs"] = combs()
    h.ribbon("Finish Sketch")


f_finish.done = lambda: h.in_sketch() is None
f_finish.done_what = "the sketch to close"


def f_gone():
    c = s["combs"]
    h.check("F Finish Sketch: no comb is kept", not c.on and not c.drawn and not c.placed, (c.on, list(c.drawn)))
    h.check("F ...and the CURVATURE DISPLAY box is gone", setup_box() is None or not setup_box().isVisible())
    h.expect_no_errors("Extend, Fillet and the curvature comb on a spline")


h.run(
    "sketch_spline_tools",
    st.start_steps("SplineTools")
    + [rectangle, spline_tool]
    + click_steps()
    + [finish_spline, a_check]
    + [b_extend, b_click, b_check, b_undone, b_redone]
    + [c_line, c_fillet, c_corner, c_type, c_check]
    + [d_select, d_menu, d_choose, d_shown, d_density]
    + [e_press, e_drag, e_during, e_after]
    + [f_menu, f_choose, f_off]
    + [g_tool, g_clicks, g_check, g_undone]
    + [h_menu, f_on_again, f_finish, f_gone],
    paced_by="state",
)
