# SPDX-License-Identifier: LGPL-2.1-or-later
"""Sketch Chamfer with its CHAMFER panel and drag arrows (fission180/sketch_chamfer_tool.py;
Luca, 2026-11-10: "all the tools should have some sort of dialogue box that displays the
numbers of the operation. and there should be a button to finish that operation").

The sketch: a 40 x 30 rectangle (0,0)-(40,30), fully dimensioned (lines 0 bottom, 1 right,
2 top, 3 left).

A  MODIFY > Chamfer: the CHAMFER panel (Chamfer Type, Corner, Distance; OK greyed).
B  Equal distance; a click on the corner (40,0): 1 selected, the distance a fifth of the
   30 mm side (6), the chamfer (34,0)-(40,6) shows, an arrow on the bottom line at (34,0)
   pointing away from the corner; the pointer far away changes nothing.
C  The arrow dragged 4 mm further: distance 10, the chamfer (30,0)-(40,10) exactly as the
   value says, the panel follows.
D  8 typed in the panel's Distance; Two distances: Distance 1 and Distance 2 in the panel,
   two arrows; the second arrow dragged 3 mm further (along the right side); 6 typed in
   Distance 2.
E  OK: the chamfer line (32,0)-(40,6), dimensions 8 and 6 from the old corner (a
   construction point); the sketch solves; one undo step "Chamfer"; nothing left behind.
F  Ctrl+Z puts the corner back.
G  Chamfer again (Two distances remembered), Distance and angle: Distance and Angle in the
   panel; the corner (0,0); 5, Tab, 30 typed over the sketch: the chamfer 5 along the bottom
   line at 30 degrees to it; Cancel: nothing made, nothing left.
H  Chamfer, the corner (40,0), the same corner again: dropped; the corner (0,30): picked;
   Esc: nothing made, nothing left.
I  A small feature (2026-12-16): a 2 x 2 square hole (18,13)-(20,15) in the plate. Chamfer,
   its corner (20,13): the distance arrow runs along the bottom side over its other corner
   (18,13) (checked: the arrow's own hit test takes that corner's pixel). On that corner the
   corner wins (before, a click there grabbed the arrow): it lights up, the dot sits on it,
   the arrow stays unlit, and a click moves the chamfer to it. Esc: nothing made.
J  The verifier's D (2026-12-16), fully dimensioned at x 60-76: the line (60,-8) up to (60,8),
   the arc about (66,0), R10, from (60,-8) round to (60,8): the two start together and end
   together, so its two corners are of the same two curves. Chamfer, Equal distance; a click on
   its bottom corner picks the bottom one (it cut the top one: only the AI said which corner it
   meant); under the pointer it shows red (a click drops it). The top corner hovered lights up
   to be picked (not red) with the dot on it; clicked, the chamfer moves there (it dropped the
   first: the corners were compared by their curves). 2, Tab, Enter: the top corner cut exactly
   2 along the line and 2 to the arc, the bottom one still sharp, the D's Height kept, nothing
   redundant, the degrees of freedom not more, one undo step. Chamfer again, its bottom corner,
   2, Tab, Enter: both cut. Ctrl+Z takes the second back in one step.
K  A D at x 90-106 tied at its bottom corner to a blocked point there (Coincident), free to
   grow round it. Chamfer, that corner clicked, 2, Tab, Enter, in the open sketch: nothing
   redundant, the degrees of freedom as before (2 more: the tie was lost, 2026-12-16), the old
   corner point Coincident with the blocked point; the top corner dragged 3 mm up: the old
   corner stays on the blocked point, the line and the arc still run through it.
"""

import math
import re

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import dialog_input as ui
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import sketch_tools_steps as st
from Fission180Tests.gui import widget_input as wi

V = App.Vector
s = st.s
LINE = "Part::GeomLineSegment"


def panel():
    w = Gui.getMainWindow().findChild(QtWidgets.QFrame, "Fission180SketchChamferPanel")
    return w if w is not None and w.isVisible() else None


def widget(name):
    """The panel's widget `name` (its OK / Cancel float above the Tasks panel's scroll area)."""
    from fission180 import sketch_panel_buttons

    return sketch_panel_buttons.find(panel(), name)


def shown(name):
    w = widget(name)
    return w is not None and w.isVisible()


def click_widget(name):
    w = widget(name)
    if not h.check("the CHAMFER panel has %s" % name, w is not None and w.isVisible()):
        return
    wi.click(w)


def type_field(name, text):
    w = widget(name)
    if not h.check("the CHAMFER panel has %s" % name, w is not None and w.isVisible()):
        return
    wi.click(w)
    QtTest.QTest.keyClick(w, QtCore.Qt.Key_A, QtCore.Qt.ControlModifier)
    QtTest.QTest.keyClicks(w, text)
    QtWidgets.QApplication.processEvents()


def field_value(name):
    w = widget(name)
    edit = w.findChild(QtWidgets.QLineEdit) if w is not None else None
    found = re.match(r"\s*(-?[0-9]+(?:[.,][0-9]*)?)", edit.text() if edit is not None else "")
    return float(found.group(1).replace(",", ".")) if found else None


def choose(label):
    combo = widget("Fission180SketchChamferType")
    if h.check("the Chamfer Type drop-down", combo is not None and combo.isVisible()):
        h.check("type %s" % label, ui.choose(combo, label))


def chamfering():
    t = st.tool()
    return t if t is not None and t.title == "Chamfer" else None


def sk():
    return s["sk"]


def arrow(name):
    t = chamfering()
    if t is None or t.arrows is None:
        return None
    a = t.arrows.items.get(name)
    return a if a is not None and a.attached else None


def preview_line():
    curves = st.preview().get("curves", [])
    return curves[0] if len(curves) == 1 else None


def line_is(poly, a, b, tol=1e-9):
    if not poly or len(poly) != 2:
        return False
    p, q = V(poly[0][0], poly[0][1], 0), V(poly[1][0], poly[1][1], 0)
    return (st.vnear(p, a, tol) and st.vnear(q, b, tol)) or (st.vnear(p, b, tol) and st.vnear(q, a, tol))


def chamfer_lines(a, b, tol=1e-9):
    out = []
    for i, g in enumerate(sk().Geometry):
        if g.TypeId == LINE and line_is([(g.StartPoint.x, g.StartPoint.y), (g.EndPoint.x, g.EndPoint.y)], a, b, tol):
            out.append(i)
    return out


def leftovers():
    graph = Gui.ActiveDocument.ActiveView.getSceneGraph()
    found = []
    for i in range(graph.getNumChildren()):
        name = graph.getChild(i).getName()
        name = str(name.getString() if hasattr(name, "getString") else name)
        if name in ("Fission180SketchTool", "Fission180SketchHandle"):
            found.append(name)
    return found


def nothing_left(where, count=None):
    h.check(
        "%s: the panel is gone and Chamfer ended" % where,
        panel() is None and chamfering() is None,
        st.tool_title(),
    )
    h.check("%s: no arrow or preview left in the view" % where, not leftovers(), leftovers())
    h.check("%s: no value box left" % where, not st.box_texts(), st.box_texts())
    if count is not None:
        h.check("%s: no curve added" % where, len(sk().Geometry) == count, (len(sk().Geometry), count))


def drag_arrow(name, mm):
    a = arrow(name)
    if not h.check("the %s arrow is there to drag" % name, a is not None):
        return
    foot, tip = a.foot, a.tip()
    start = V(foot[0] + 0.6 * (tip[0] - foot[0]), foot[1] + 0.6 * (tip[1] - foot[1]), 0)
    d = V(a.direction[0], a.direction[1], 0)
    st.press(start)
    end = st.drag_to(start + d * mm, steps=12)
    st.release(end)


# -- setup -------------------------------------------------------------------------------------
def shapes():
    import Part
    import Sketcher

    doc = App.ActiveDocument
    doc.openTransaction("Setup")
    sketch = sk()
    p = [V(0, 0, 0), V(40, 0, 0), V(40, 30, 0), V(0, 30, 0)]
    g = [sketch.addGeometry(Part.LineSegment(p[i], p[(i + 1) % 4])) for i in range(4)]
    for i in range(4):
        sketch.addConstraint(Sketcher.Constraint("Coincident", g[i], 2, g[(i + 1) % 4], 1))
    sketch.addConstraint(Sketcher.Constraint("Horizontal", g[0]))
    sketch.addConstraint(Sketcher.Constraint("Horizontal", g[2]))
    sketch.addConstraint(Sketcher.Constraint("Vertical", g[1]))
    sketch.addConstraint(Sketcher.Constraint("Vertical", g[3]))
    sketch.addConstraint(Sketcher.Constraint("DistanceX", g[0], 1, g[0], 2, 40.0))
    sketch.addConstraint(Sketcher.Constraint("DistanceY", g[1], 1, g[1], 2, 30.0))
    sketch.addConstraint(Sketcher.Constraint("Coincident", g[0], 1, -1, 1))
    sketch.solve()
    doc.commitTransaction()
    doc.recompute()
    h.fit(iso=False)
    s["count"] = len(sketch.Geometry)


# -- A -----------------------------------------------------------------------------------------
def a_open():
    st.hover(V(20, 50, 0))
    si.menu_item("MODIFY", "Chamfer")


def a_panel():
    h.wait_for(lambda: panel() is not None, "the CHAMFER panel")
    h.check("A: Chamfer runs", chamfering() is not None, st.tool_title())
    h.check("A: OK greyed before a corner is picked", not widget("Fission180SketchChamferPanelOK").isEnabled())
    h.check(
        "A: Chamfer Type, Corner and Distance in the panel",
        shown("Fission180SketchChamferType")
        and shown("Fission180SketchChamferCorner")
        and shown("Fission180SketchChamferDistance"),
    )
    h.shot("A-panel")
    choose("Equal distance")


# -- B -----------------------------------------------------------------------------------------
def b_corner():
    h.check("B: Equal distance: one value", not shown("Fission180SketchChamferDistance2") and not shown("Fission180SketchChamferAngle"))
    st.click(V(40, 0, 0), towards=V(1.0, -0.6, 0))


def b_picked():
    t = chamfering()
    h.check("B: the corner picked", t is not None and sorted(t.picks) == [0, 1], t and t.picks)
    h.check(
        "B: the panel says 1 selected",
        widget("Fission180SketchChamferCorner").text() == "1 selected",
        widget("Fission180SketchChamferCorner").text(),
    )
    d = t.now["shown"]["distance"]
    h.check("B: the distance starts at a fifth of the 30 mm side", st.near(d, 6.0), d)
    h.check("B: the panel shows 6", st.near(field_value("Fission180SketchChamferDistance") or 0, 6.0))
    h.check("B: the chamfer (34,0)-(40,6) shows", line_is(preview_line(), V(34, 0, 0), V(40, 6, 0)), preview_line())
    a = arrow("distance")
    h.check(
        "B: an arrow on the bottom line at (34,0), pointing away from the corner",
        a is not None
        and st.vnear(V(a.foot[0], a.foot[1], 0), V(34, 0, 0), 1e-9)
        and st.vnear(V(a.direction[0], a.direction[1], 0), V(-1, 0, 0), 1e-9),
        a and (a.foot, a.direction),
    )
    h.check("B: OK can be pressed", widget("Fission180SketchChamferPanelOK").isEnabled())
    h.shot("B-picked")
    st.hover(V(-30, 60, 0), towards=V(-1.0, 1.0, 0))


def b_away():
    t = chamfering()
    h.check("B: the pointer far away changes nothing", st.near(t.now["shown"]["distance"], 6.0))
    s["mm"] = si.mm_per_pixel(sk())
    drag_arrow("distance", 4.0)


# -- C -----------------------------------------------------------------------------------------
def c_dragged():
    t = chamfering()
    d = t.now["shown"]["distance"]
    tol = 4 * s["mm"] + 0.011
    h.check("C: dragged 4 mm further: distance 10", abs(d - 10.0) <= tol, (d, tol))
    h.check(
        "C: the chamfer shows exactly as the value says",
        line_is(preview_line(), V(40 - d, 0, 0), V(40, d, 0)),
        (preview_line(), d),
    )
    a = arrow("distance")
    h.check("C: the arrow follows", a is not None and st.vnear(V(a.foot[0], a.foot[1], 0), V(40 - d, 0, 0), 1e-9))
    h.check("C: the panel follows", st.near(field_value("Fission180SketchChamferDistance") or 0, d, 0.006))
    h.check("C: nothing made by dragging", len(sk().Geometry) == s["count"])
    h.shot("C-dragged")
    type_field("Fission180SketchChamferDistance", "8")


# -- D -----------------------------------------------------------------------------------------
def d_two():
    t = chamfering()
    h.check("D: 8 typed in the panel", st.near(t.now["shown"]["distance"], 8.0, 1e-12), t.now["shown"])
    choose("Two distances")


def d_fields():
    t = chamfering()
    h.check(
        "D: Two distances: Distance 1 and Distance 2",
        shown("Fission180SketchChamferDistance") and shown("Fission180SketchChamferDistance2"),
    )
    h.check("D: two arrows", arrow("distance") is not None and arrow("distance2") is not None)
    a = arrow("distance2")
    h.check(
        "D: the second on the right side, pointing up",
        a is not None and st.near(a.foot[0], 40.0, 1e-9) and st.vnear(V(a.direction[0], a.direction[1], 0), V(0, 1, 0), 1e-9),
        a and (a.foot, a.direction),
    )
    s["second"] = t.now["shown"]["distance2"]
    h.shot("D-two")
    drag_arrow("distance2", 3.0)


def d_dragged():
    t = chamfering()
    d2 = t.now["shown"]["distance2"]
    tol = 4 * s["mm"] + 0.011
    h.check("D: the second arrow dragged 3 mm further", abs(d2 - (s["second"] + 3.0)) <= tol, (d2, s["second"]))
    h.check("D: the first distance stays 8", st.near(t.now["shown"]["distance"], 8.0, 1e-12))
    type_field("Fission180SketchChamferDistance2", "6")


def d_typed():
    t = chamfering()
    h.check("D: 6 typed in Distance 2", st.near(t.now["shown"]["distance2"], 6.0, 1e-12), t.now["shown"])
    h.check("D: the chamfer (32,0)-(40,6) shows", line_is(preview_line(), V(32, 0, 0), V(40, 6, 0)), preview_line())
    s["undo"] = len(App.ActiveDocument.UndoNames)
    s["before"] = len(sk().Geometry)
    click_widget("Fission180SketchChamferPanelOK")


# -- E -----------------------------------------------------------------------------------------
def e_made():
    h.settle("the chamfer")
    found = chamfer_lines(V(32, 0, 0), V(40, 6, 0))
    h.check("E: the chamfer line (32,0)-(40,6)", len(found) == 1, sk().Geometry)
    g = sk().Geometry
    h.check("E: the bottom line ends at (32,0)", st.vnear(g[0].EndPoint, V(32, 0, 0), 1e-9), g[0].EndPoint)
    h.check("E: the right side starts at (40,6)", st.vnear(g[1].StartPoint, V(40, 6, 0), 1e-9), g[1].StartPoint)
    corner = [
        i for i, x in enumerate(g) if x.TypeId == "Part::GeomPoint" and st.vnear(V(x.X, x.Y, 0), V(40, 0, 0))
    ]
    h.check("E: the old corner a construction point", len(corner) == 1 and sk().getConstruction(corner[0]), corner)
    if corner:
        dims = sorted(round(c.Value, 9) for c in sk().Constraints if c.Type == "Distance" and c.First == corner[0])
        h.check("E: dimensions 6 and 8 from it", dims == [6.0, 8.0], dims)
    h.check("E: only the line and the point added", len(g) == s["before"] + 2, len(g) - s["before"])
    st.sketch_ok("E")
    undo = list(App.ActiveDocument.UndoNames)
    h.check("E: one undo step Chamfer", undo and undo[0] == "Chamfer" and len(undo) == s["undo"] + 1, undo[:3])
    nothing_left("E")
    h.shot("E-made")
    st.undo()


# -- F -----------------------------------------------------------------------------------------
def f_undone():
    h.settle("the undo")
    h.check("F: Ctrl+Z puts the corner back", len(sk().Geometry) == s["count"] and st.vnear(sk().Geometry[0].EndPoint, V(40, 0, 0)))
    si.menu_item("MODIFY", "Chamfer")


# -- G -----------------------------------------------------------------------------------------
def g_type():
    h.wait_for(lambda: panel() is not None, "the CHAMFER panel")
    combo = widget("Fission180SketchChamferType")
    h.check("G: Two distances is remembered", combo is not None and combo.currentText() == "Two distances", combo and combo.currentText())
    choose("Distance and angle")


def g_corner():
    h.check(
        "G: Distance and angle: Distance and Angle",
        shown("Fission180SketchChamferDistance") and shown("Fission180SketchChamferAngle")
        and not shown("Fission180SketchChamferDistance2"),
    )
    st.click(V(0, 0, 0), towards=V(-1.0, -0.6, 0))


def g_keys():
    st.hover(V(20, 15, 0))
    st.keys("5\t30")


def g_values():
    t = chamfering()
    st.keys("\t")  # (Tab takes the angle typed)
    v = t.now["shown"]
    h.check("G: distance 5", st.near(v["distance"], 5.0, 1e-12), v)
    h.check("G: angle 30", st.near(math.degrees(v["angle"]), 30.0, 1e-9), v)
    h.check(
        "G: the panel shows them",
        st.near(field_value("Fission180SketchChamferDistance") or 0, 5.0)
        and st.near(field_value("Fission180SketchChamferAngle") or 0, 30.0),
        (field_value("Fission180SketchChamferDistance"), field_value("Fission180SketchChamferAngle")),
    )
    # the bottom line is the first (geometry 0): 5 along it, 30 degrees to it
    p = t.now["p2"]
    h.check(
        "G: the chamfer 5 along the bottom line at 30 degrees to it",
        line_is(preview_line(), V(5, 0, 0), V(p[0], p[1], 0)) and st.near(p[0], 0.0, 1e-9) and st.near(p[1], 5 * math.tan(math.radians(30)), 1e-9),
        (preview_line(), p),
    )
    h.shot("G-angle")
    click_widget("Fission180SketchChamferPanelCancel")


def g_nothing():
    h.settle("Cancel")
    nothing_left("G", s["count"])
    si.menu_item("MODIFY", "Chamfer")


# -- H -----------------------------------------------------------------------------------------
def h_corner():
    h.wait_for(lambda: panel() is not None, "the CHAMFER panel")
    st.click(V(40, 0, 0), towards=V(1.0, -0.6, 0))


def h_again():
    t = chamfering()
    h.check("H: picked", t is not None and len(t.picks) == 2)
    st.click(V(40, 0, 0), towards=V(1.0, -0.6, 0))


def h_dropped():
    t = chamfering()
    h.check("H: the same corner again: dropped", t is not None and not t.picks, t and t.picks)
    h.check("H: OK greyed again", not widget("Fission180SketchChamferPanelOK").isEnabled())
    st.click(V(0, 30, 0), towards=V(-1.0, 0.6, 0))


def h_other():
    t = chamfering()
    h.check("H: another corner picked", t is not None and sorted(t.picks) == [2, 3], t and t.picks)
    st.esc()


def h_nothing():
    h.settle("Esc")
    nothing_left("H", s["count"])


# -- I -----------------------------------------------------------------------------------------
HOLE = [(18, 13), (20, 13), (20, 15), (18, 15)]


def i_hole():
    import Part
    import Sketcher

    doc = App.ActiveDocument
    doc.openTransaction("Hole")
    sketch = sk()
    first = len(sketch.Geometry)
    for k in range(4):
        a, b = HOLE[k], HOLE[(k + 1) % 4]
        sketch.addGeometry(Part.LineSegment(V(a[0], a[1], 0), V(b[0], b[1], 0)))
    for k in range(4):
        sketch.addConstraint(Sketcher.Constraint("Coincident", first + k, 2, first + (k + 1) % 4, 1))
    sketch.solve()
    doc.commitTransaction()
    doc.recompute()
    s["hole"] = first
    s["count"] = len(sketch.Geometry)
    si.menu_item("MODIFY", "Chamfer")


def i_corner():
    h.wait_for(lambda: panel() is not None, "the CHAMFER panel")
    st.click(V(20, 13, 0), towards=V(1.0, -0.6, 0))


def i_under_arrow():
    t = chamfering()
    first = s["hole"]
    h.check("I: the hole's corner (20,13) picked", t is not None and sorted(t.picks) == [first, first + 1], t and t.picks)
    a = arrow("distance")
    h.check(
        "I: the distance arrow runs along the bottom side over its other corner (18,13)",
        a is not None and t.arrows.at(a._screen((18, 13))) == "distance",
        a and (a.foot, a.tip(), a._screen(a.foot), a._screen(a.tip()), a._screen((18, 13))),
    )
    st.hover(V(18, 13, 0), towards=V(-1.0, -0.6, 0))


def i_corner_wins():
    t = chamfering()
    hover = t.hover if t is not None else None
    h.check(
        "I: on it, the corner wins: it is what a click takes",
        hover is not None and hover[0] == "corner" and st.vnear(V(hover[3][0], hover[3][1], 0), V(18, 13, 0)),
        hover,
    )
    h.check("I: ...its two sides light up", len(st.preview().get("marks", [])) == 2, st.preview().get("marks"))
    dot = t.preview.drawn().get("dot") if t is not None else None
    h.check("I: ...the dot sits on it", bool(dot) and st.vnear(V(dot[0][0], dot[0][1], 0), V(18, 13, 0)), dot)
    a = arrow("distance")
    h.check("I: ...and the arrow stays unlit", a is not None and not a.hot, a and a.hot)
    h.shot("I-corner-under-arrow")
    st.click(V(18, 13, 0), towards=V(-1.0, -0.6, 0))


def i_moved():
    t = chamfering()
    first = s["hole"]
    h.check(
        "I: the click moved the chamfer to (18,13) (it did not grab the arrow)",
        t is not None and sorted(t.picks) == [first, first + 3] and t._grab is None,
        t and (t.picks, t._grab),
    )
    h.check("I: the chamfer shows there", t is not None and t.now.get("ok") and st.vnear(V(*t.now["point"], 0), V(18, 13, 0)), t and t.now)
    st.esc()


def i_nothing():
    h.settle("Esc")
    nothing_left("I", s["count"])


# -- J -----------------------------------------------------------------------------------------
D_X = 60.0
D_BOTTOM, D_TOP = V(D_X, -8, 0), V(D_X, 8, 0)
D_CENTRE = V(D_X + 6, 0, 0)


def j_dee():
    import Part
    import Sketcher

    doc = App.ActiveDocument
    doc.openTransaction("D")
    sketch = sk()
    line = sketch.addGeometry(Part.LineSegment(D_BOTTOM, D_TOP))
    circle = Part.Circle(D_CENTRE, V(0, 0, 1), 10.0)
    arc = sketch.addGeometry(
        Part.ArcOfCircle(circle, math.atan2(-8, -6), math.atan2(8, -6) + 2 * math.pi)
    )
    sketch.addConstraint(
        [
            Sketcher.Constraint("Coincident", arc, 1, line, 1),
            Sketcher.Constraint("Coincident", arc, 2, line, 2),
            Sketcher.Constraint("Vertical", line),
            Sketcher.Constraint("Radius", arc, 10.0),
            Sketcher.Constraint("DistanceX", -1, 1, arc, 3, D_X + 6),
            Sketcher.Constraint("DistanceY", -1, 1, arc, 3, 0.0),
        ]
    )
    index = sketch.addConstraint(Sketcher.Constraint("DistanceY", line, 16.0))
    sketch.renameConstraint(index, "DHeight")
    sketch.solve()
    doc.commitTransaction()
    doc.recompute()
    s["d"] = (line, arc)
    s["count"] = len(sketch.Geometry)
    s["d_dof"] = sketch.DoF
    h.fit(iso=False)
    si.menu_item("MODIFY", "Chamfer")


def j_type():
    h.wait_for(lambda: panel() is not None, "the CHAMFER panel")
    choose("Equal distance")


def j_hover_bottom():
    st.hover(D_BOTTOM, towards=V(-1.0, -0.6, 0))


def j_click_bottom():
    t = chamfering()
    hover = t.hover if t is not None else None
    h.check(
        "J: the D's bottom corner lights up as a corner",
        hover is not None and hover[0] == "corner" and st.vnear(V(hover[3][0], hover[3][1], 0), D_BOTTOM),
        hover,
    )
    st.click(D_BOTTOM, towards=V(-1.0, -0.6, 0))


def j_bottom_picked():
    t = chamfering()
    point = t.now.get("point") if t is not None else None
    h.check(
        "J: a click on the bottom corner picks the bottom one (not the top one)",
        point is not None and st.vnear(V(point[0], point[1], 0), D_BOTTOM),
        point,
    )
    drawn = st.preview()
    h.check(
        "J: ...under the pointer it shows red (a click there drops it)",
        len(drawn.get("remove", [])) == 2 and not drawn.get("marks"),
        (len(drawn.get("remove", [])), len(drawn.get("marks", []))),
    )
    st.hover(D_TOP, towards=V(-1.0, 0.6, 0))


def j_top_hovered():
    t = chamfering()
    hover = t.hover if t is not None else None
    h.check(
        "J: the top corner lights up as a corner",
        hover is not None and hover[0] == "corner" and st.vnear(V(hover[3][0], hover[3][1], 0), D_TOP),
        hover,
    )
    drawn = st.preview()
    h.check(
        "J: ...to be picked, not red (a click moves the chamfer there, it does not drop it)",
        len(drawn.get("marks", [])) == 2 and not drawn.get("remove"),
        (len(drawn.get("marks", [])), len(drawn.get("remove", []))),
    )
    dot = t.preview.drawn().get("dot") if t is not None else None
    h.check("J: ...the dot sits on it", bool(dot) and st.vnear(V(dot[0][0], dot[0][1], 0), D_TOP), dot)
    h.shot("J-D-top-corner-hovered")
    st.click(D_TOP, towards=V(-1.0, 0.6, 0))


def j_moved():
    t = chamfering()
    point = t.now.get("point") if t is not None else None
    h.check(
        "J: the click moved the chamfer to the top corner (not dropped)",
        t is not None and sorted(t.picks) == sorted(s["d"]) and point is not None
        and st.vnear(V(point[0], point[1], 0), D_TOP),
        t and (t.picks, point),
    )
    h.check(
        "J: the panel still says 1 selected",
        widget("Fission180SketchChamferCorner").text() == "1 selected",
        widget("Fission180SketchChamferCorner").text(),
    )
    line = preview_line()
    d = t.now.get("shown", {}).get("distance") if t is not None else None  # (E's 8, remembered)
    ends = [V(x, y, 0) for x, y in line] if line else []
    h.check(
        "J: the chamfer shows at the top: %s down the line, %s to the arc" % (d, d),
        bool(d)
        and len(ends) == 2
        and any(st.vnear(p, D_TOP - V(0, d, 0), 1e-9) for p in ends)
        and any(
            abs((p - D_TOP).Length - d) < 1e-9 and abs((p - D_CENTRE).Length - 10.0) < 1e-9
            for p in ends
        ),
        (line, d),
    )
    st.hover(V(D_X + 4, 0, 0))  # (inside the D, off its curves)
    st.keys("2\t")


def j_enter():
    t = chamfering()
    d = t.now.get("shown", {}).get("distance") if t is not None else None
    h.check("J, K: 2 typed (the box by the arrow, Tab)", d == 2.0, d)
    s["undo"] = len(App.ActiveDocument.UndoNames)
    st.enter()


def d_chamfer_at(corner):
    """(P1 on the D's line, P2 on its arc) of the chamfer line at `corner`, or None."""
    line, arc = s["d"]
    sketch = sk()
    lg, ag = sketch.Geometry[line], sketch.Geometry[arc]
    found = []
    for i, g in enumerate(sketch.Geometry):
        if i in (line, arc) or g.TypeId != LINE or sketch.getConstruction(i):
            continue
        for p, q in ((g.StartPoint, g.EndPoint), (g.EndPoint, g.StartPoint)):
            if (
                min((p - lg.StartPoint).Length, (p - lg.EndPoint).Length) < 1e-9
                and min((q - ag.StartPoint).Length, (q - ag.EndPoint).Length) < 1e-9
                and (p - corner).Length < 6
            ):
                found.append((p, q))
    return found[0] if len(found) == 1 else None


def d_check(where, cut):
    """After a chamfer of the D: the corners `cut` cut exactly 2 along the line and 2 to the arc,
    the others sharp; its Height kept; the sketch clean; not more degrees of freedom; one undo
    step Chamfer; nothing left."""
    h.settle("the chamfer")
    line, arc = s["d"]
    sketch = sk()
    ends = [p for i in (line, arc) for p in (sketch.Geometry[i].StartPoint, sketch.Geometry[i].EndPoint)]
    for name, corner in (("top", D_TOP), ("bottom", D_BOTTOM)):
        sharp = any(st.vnear(p, corner, 1e-9) for p in ends)
        h.check(
            "%s: the %s corner %s" % (where, name, "cut" if name in cut else "still sharp"),
            sharp == (name not in cut),
            ends,
        )
        if name not in cut:
            continue
        found = d_chamfer_at(corner)
        h.check(
            "%s: the %s chamfer exactly 2 along the line and 2 to the arc" % (where, name),
            found is not None
            and abs((found[0] - corner).Length - 2.0) < 1e-9
            and abs((found[1] - corner).Length - 2.0) < 1e-9
            and abs((found[1] - D_CENTRE).Length - 10.0) < 1e-9,
            found and ((found[0] - corner).Length, (found[1] - corner).Length),
        )
    height = [c for c in sketch.Constraints if c.Name == "DHeight"]
    measured = None
    if len(height) == 1 and height[0].Second != -2000:
        c = height[0]
        measured = (sketch.getPoint(c.Second, int(c.SecondPos)) - sketch.getPoint(c.First, int(c.FirstPos))).y
    h.check(
        "%s: the D's Height kept, driving, measuring 16" % where,
        measured is not None and abs(measured - 16.0) < 1e-9 and height[0].Driving,
        measured,
    )
    st.sketch_ok(where)
    sketch.solve()
    h.check("%s: degrees of freedom not more" % where, sketch.DoF <= s["d_dof"], (s["d_dof"], sketch.DoF))
    undo = list(App.ActiveDocument.UndoNames)
    h.check(
        "%s: one undo step Chamfer" % where,
        undo and undo[0] == "Chamfer" and len(undo) == s["undo"] + 1,
        undo[:3],
    )
    nothing_left(where)


def j_made_top():
    d_check("J (top)", {"top"})
    h.shot("J-D-top-chamfered")
    si.menu_item("MODIFY", "Chamfer")


def j_bottom_again():
    h.wait_for(lambda: panel() is not None, "the CHAMFER panel")
    st.click(D_BOTTOM, towards=V(-1.0, -0.6, 0))


def j_bottom_type():
    t = chamfering()
    point = t.now.get("point") if t is not None else None
    h.check(
        "J: the bottom corner picked (Equal distance remembered)",
        point is not None and st.vnear(V(point[0], point[1], 0), D_BOTTOM)
        and widget("Fission180SketchChamferType").currentText() == "Equal distance",
        (point, widget("Fission180SketchChamferType").currentText()),
    )
    st.hover(V(D_X + 4, 0, 0))
    st.keys("2\t")


def j_made_both():
    d_check("J (both)", {"top", "bottom"})
    h.shot("J-D-both-chamfered")
    s["both"] = len(sk().Geometry)
    st.undo()


def j_undone():
    h.settle("the undo")
    line, arc = s["d"]
    sketch = sk()
    ends = [p for i in (line, arc) for p in (sketch.Geometry[i].StartPoint, sketch.Geometry[i].EndPoint)]
    h.check(
        "J: Ctrl+Z takes the second chamfer back in one step: the bottom corner sharp again, the "
        "top one still cut",
        sum(1 for p in ends if st.vnear(p, D_BOTTOM, 1e-9)) == 2
        and not any(st.vnear(p, D_TOP, 1e-9) for p in ends)
        and d_chamfer_at(D_TOP) is not None,
        ends,
    )
    st.sketch_ok("J (undone)")


# -- K -----------------------------------------------------------------------------------------
K_X = 90.0
K_BOTTOM, K_TOP = V(K_X, -8, 0), V(K_X, 8, 0)


def k_dee():
    import Part
    import Sketcher

    doc = App.ActiveDocument
    doc.openTransaction("Pinned D")
    sketch = sk()
    anchor = sketch.addGeometry(Part.Point(K_BOTTOM), True)
    sketch.addConstraint(Sketcher.Constraint("Block", anchor))
    line = sketch.addGeometry(Part.LineSegment(K_BOTTOM, K_TOP))
    circle = Part.Circle(V(K_X + 6, 0, 0), V(0, 0, 1), 10.0)
    arc = sketch.addGeometry(
        Part.ArcOfCircle(circle, math.atan2(-8, -6), math.atan2(8, -6) + 2 * math.pi)
    )
    sketch.addConstraint(
        [
            Sketcher.Constraint("Coincident", arc, 1, line, 1),
            Sketcher.Constraint("Coincident", arc, 2, line, 2),
            Sketcher.Constraint("Vertical", line),
            Sketcher.Constraint("Radius", arc, 10.0),
            Sketcher.Constraint("Coincident", line, 1, anchor, 1),
        ]
    )
    sketch.solve()
    doc.commitTransaction()
    doc.recompute()
    s["k"] = (line, arc, anchor)
    s["k_dof"] = sketch.DoF
    h.fit(iso=False)
    si.menu_item("MODIFY", "Chamfer")


def k_corner():
    h.wait_for(lambda: panel() is not None, "the CHAMFER panel")
    st.click(K_BOTTOM, towards=V(-1.0, -0.6, 0))


def k_type():
    t = chamfering()
    point = t.now.get("point") if t is not None else None
    h.check(
        "K: the pinned bottom corner picked",
        point is not None and st.vnear(V(point[0], point[1], 0), K_BOTTOM),
        point,
    )
    st.hover(V(K_X + 4, 0, 0))
    st.keys("2\t")


def k_corner_point():
    line, arc, anchor = s["k"]
    sketch = sk()
    found = [
        i
        for i, g in enumerate(sketch.Geometry)
        if g.TypeId == "Part::GeomPoint"
        and i != anchor
        and sketch.getConstruction(i)
        and st.vnear(V(g.X, g.Y, 0), K_BOTTOM, 1e-7)
    ]
    return found[0] if len(found) == 1 else None


def k_made():
    h.settle("the chamfer")
    line, arc, anchor = s["k"]
    sketch = sk()
    ends = [p for i in (line, arc) for p in (sketch.Geometry[i].StartPoint, sketch.Geometry[i].EndPoint)]
    h.check(
        "K: the pinned corner cut, the other still sharp",
        not any(st.vnear(p, K_BOTTOM, 1e-9) for p in ends)
        and sum(1 for p in ends if st.vnear(p, K_TOP, 1e-9)) == 2,
        ends,
    )
    st.sketch_ok("K")
    sketch.solve()
    h.check(
        "K: degrees of freedom as before (the tie kept)",
        sketch.DoF == s["k_dof"],
        (s["k_dof"], sketch.DoF),
    )
    point = k_corner_point()
    ties = [
        c
        for c in sketch.Constraints
        if c.Type == "Coincident" and point is not None and {c.First, c.Second} == {point, anchor}
    ]
    on = [c.Second for c in sketch.Constraints if c.Type == "PointOnObject" and c.First == point]
    h.check(
        "K: the old corner point is on the line and the arc, Coincident with the blocked point",
        point is not None and len(ties) == 1 and line in on and arc in on,
        (point, ties, on),
    )
    nothing_left("K")
    h.shot("K-pinned-D-chamfered")
    p = sketch.getPoint(line, 2)
    s["k_top"] = p
    doc = App.ActiveDocument
    doc.openTransaction("Drag")
    sketch.moveGeometry(line, 2, V(p.x, p.y + 3.0, 0), False)  # (the solver's move)
    sketch.solve()
    doc.commitTransaction()


def k_dragged():
    line, arc, anchor = s["k"]
    sketch = sk()
    moved = (sketch.getPoint(line, 2) - s["k_top"]).Length
    point = k_corner_point()
    off = None
    if point is not None:
        q = sketch.Geometry[point]
        q = V(q.X, q.Y, 0)
        lg, ag = sketch.Geometry[line], sketch.Geometry[arc]
        d = lg.EndPoint - lg.StartPoint
        w = q - lg.StartPoint
        off = max(abs(d.x * w.y - d.y * w.x) / d.Length, abs((q - ag.Center).Length - ag.Radius))
    h.check(
        "K: dragged, the D grew round its pinned corner: the old corner point stays on the "
        "blocked point, the line and the arc still run through it",
        moved > 1.0 and point is not None and off is not None and off < 1e-9,
        (moved, point, off),
    )
    st.sketch_ok("K (dragged)")


def finish():
    h.ribbon("Finish Sketch")


def end():
    h.check("the sketch is closed", h.in_sketch() is None)
    h.expect_no_errors("the CHAMFER panel")


STEPS = st.start_steps("ChamferPanel") + [
    shapes,
    a_open,
    a_panel,
    b_corner,
    b_picked,
    b_away,
    c_dragged,
    d_two,
    d_fields,
    d_dragged,
    d_typed,
    e_made,
    f_undone,
    g_type,
    g_corner,
    g_keys,
    g_values,
    g_nothing,
    h_corner,
    h_again,
    h_dropped,
    h_other,
    h_nothing,
    i_hole,
    i_corner,
    i_under_arrow,
    i_corner_wins,
    i_moved,
    i_nothing,
    j_dee,
    j_type,
    j_hover_bottom,
    j_click_bottom,
    j_bottom_picked,
    j_top_hovered,
    j_moved,
    j_enter,
    j_made_top,
    j_bottom_again,
    j_bottom_type,
    j_enter,
    j_made_both,
    j_undone,
    k_dee,
    k_corner,
    k_type,
    j_enter,
    k_made,
    k_dragged,
    finish,
    end,
]

h.run("sketch_chamfer_panel", si.watched(STEPS), paced_by="state")
