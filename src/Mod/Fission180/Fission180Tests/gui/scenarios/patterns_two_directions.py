# SPDX-License-Identifier: LGPL-2.1-or-later
"""Rectangular Pattern takes its two directions as two edges in a row, like Fusion's
Directions box (known issue: "takes its second direction from the Direction 2 box only").
Only real input.

1. A 40 x 30 x 10 box with a through hole r 2 at (8, 8).
2. Rectangular Pattern; the hole's step clicked in the timeline; the Direction box; the
   box's front top edge (along X): Direction 1. The Direction 2 box is now the blue one (it
   shows the axis offered at right angles until an edge is clicked).
3. Quantity 3 typed for direction 1; the right top edge (along Y) clicked straight away:
   Direction 2, no box clicked between, and Quantity 2 goes from 1 to 3 (Direction 1's:
   Fusion's default is not documented). The Objects box takes the clicks again. Quantity 2
   typed 2, Distance 14 in direction 2, Distance 24 in direction 1: a 3 x 2 grid of holes.
4. Direction 1's box clicked again, the origin X axis clicked: Direction 1 replaced,
   Direction 2 kept (a second direction once chosen is not asked for again).
5. OK: 6 holes, one step; Ctrl+Z / Ctrl+Y.
6. With nothing picked to repeat, a direction clicked first hands the clicks back to Objects
   (the next click is what to repeat, as before).
7. The sketch Rectangular Pattern: a circle picked, Direction 1's box, a line: Direction 1;
   the next line clicked is Direction 2 (Quantity 2 takes Direction 1's 3). OK: copies along
   both lines.
8. The sketch pattern edited (Edit Pattern on a copy): its Direction 2 (a line) is kept when
   Direction 1 is picked again; Direction 2's x (back to the sketch's Y), then Direction 1's
   box and a line: the next line is Direction 2 again, as in a new pattern. OK.

Hand-derived: a through hole of radius r removes pi r^2 * 10 from the box (V = 12000).
"""
import math

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import pattern_steps as ps
from Fission180Tests.gui import plane_input as pl
from Fission180Tests.gui import sketch_tools_steps as st

V = App.Vector
s = {}
R = 2.0
HOLE = ps.hole(R)


def _dir(ref):
    from fission180 import pattern

    _p, d = pattern.direction_of(ref)
    return d


# -- 2. the first edge ----------------------------------------------------------------------------
def start():
    Gui.Selection.clearSelection()
    s["v0"] = h.solid_volume()
    h.ribbon("Rectangular Pattern")


def pick_hole():
    ps.timeline_click("Extrude 2")


def direction_box():
    ps.click_box("direction")


def first_edge():
    h.fit()
    h.click_edge(V(20, 0, 10))  # the front top edge, along X


def first_taken():
    p = ps.panel()
    if not h.check("dialog open", p is not None):
        return
    d1 = p.options["direction"]
    h.check("the front edge is Direction 1", d1 is not None and d1[1].startswith("Edge"), d1)
    if d1 is not None:
        h.check("Direction 1 runs along X", abs(abs(_dir(d1).x) - 1) < 1e-9, _dir(d1))
    h.check(
        "the Direction 2 box takes the next click (blue)",
        p.active == "direction2" and p.fields["direction2"].button.isChecked(),
        p.active,
    )
    h.check("the Objects box is not the active one", not p.fields["objects"].button.isChecked())
    d2 = p.options["direction2"]
    h.check("until then Direction 2 is the axis offered at right angles", d2 is not None, d2)
    h.check("still the one hole picked", len(p.options["objects"]) == 1, p.options["objects"])
    h.check("origin axes drawn for Direction 2 too", p.axis_picker is not None)
    h.shot("1-direction2-waits")


# -- 3. the second edge, straight away -----------------------------------------------------------------
def quantity1():
    p = ps.panel()
    h.check("Quantity 2 starts at 1", p.quantity2.value() == 1, p.quantity2.value())
    ps.type_quantity(p.quantity, 3)


def second_edge():
    p = ps.panel()
    h.check("typing Quantity left the Direction 2 box active", p.active == "direction2", p.active)
    h.click_edge(V(40, 15, 10))  # the right top edge, along Y


def second_taken():
    p = ps.panel()
    if not h.check("dialog open", p is not None):
        return
    d1, d2 = p.options["direction"], p.options["direction2"]
    h.check("Direction 1 is still the front edge", d1 is not None and d1[1].startswith("Edge"), d1)
    h.check("the second edge is Direction 2", d2 is not None and d2[1].startswith("Edge"), d2)
    if d2 is not None:
        h.check("Direction 2 runs along Y", abs(abs(_dir(d2).y) - 1) < 1e-9, _dir(d2))
    h.check("the Objects box takes the clicks again", p.active == "objects", p.active)
    h.check("nothing added to the objects", len(p.options["objects"]) == 1, p.options["objects"])
    h.check(
        "Quantity 2 takes Direction 1's quantity (3)",
        p.quantity2.value() == 3 and p.options["quantity2"] == 3,
        (p.quantity2.value(), p.options["quantity2"]),
    )
    h.check("no warning", p.message.text() == "", p.message.text())


def quantity2():
    ps.type_quantity(ps.panel().quantity2, 2)


def distance2():
    p = ps.panel()
    ps.type_value(p.distance2_field.widget, "14" if _dir(p.options["direction2"]).y > 0 else "-14")


def distance1():
    p = ps.panel()
    ps.type_value(p.distance_field.widget, "24" if _dir(p.options["direction"]).x > 0 else "-24")


GRID = [(x, y) for x in (8, 20, 32) for y in (8, 22)]


def grid():
    v = h.solid_volume()
    h.check("3 x 2 grid: 6 holes", ps.close(v, ps.BOX - 6 * HOLE), v)
    centres = ps.circle_centres(h.body().Shape, R, z=10)
    h.check("holes at x 8/20/32, y 8/22", centres == GRID, centres)
    h.shot("2-grid")


# -- 4. Direction 1 replaced -----------------------------------------------------------------------
def direction_box_again():
    ps.click_box("direction")


def x_axis():
    h.fit()
    pl.click_on_plane(V(-12, 0, 0))


def replaced():
    p = ps.panel()
    if not h.check("dialog open", p is not None):
        return
    d1, d2 = p.options["direction"], p.options["direction2"]
    h.check("Direction 1 replaced by the X axis", d1 is not None and getattr(d1[0], "Role", "") == "X_Axis", d1)
    h.check("Direction 2 kept (the edge)", d2 is not None and d2[1].startswith("Edge"), d2)
    h.check("Objects takes the clicks (Direction 2 was chosen)", p.active == "objects", p.active)


def distance1_again():
    ps.type_value(ps.panel().distance_field.widget, "24")


def grid_again():
    centres = ps.circle_centres(h.body().Shape, R, z=10)
    h.check("still x 8/20/32, y 8/22", centres == GRID, centres)


def ok():
    p = ps.panel()
    h.check("no error before OK", p and p.message.text() == "", p and p.message.text())
    h.task_button("OK")


def after_ok():
    h.check("dialog closed", ps.panel() is None and not Gui.Control.activeDialog())
    shape = h.body().Shape
    h.check("6 holes", ps.close(shape.Volume, ps.BOX - 6 * HOLE), shape.Volume)
    h.check("one pattern step", len(ps.patterns()) == 1, ps.patterns())
    h.check("valid solid", shape.isValid())
    s["v"] = shape.Volume


def undo():
    h.press(QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)


def after_undo():
    h.check("Ctrl+Z: one hole again", ps.close(h.solid_volume(), ps.BOX - HOLE) and not ps.patterns())


def redo():
    h.press(QtCore.Qt.Key_Y, QtCore.Qt.ControlModifier)


def after_redo():
    h.check("Ctrl+Y: 6 holes", ps.close(h.solid_volume(), s["v"]) and len(ps.patterns()) == 1)


# -- 6. a direction before the objects -----------------------------------------------------------------
def start_empty():
    Gui.Selection.clearSelection()
    h.ribbon("Rectangular Pattern")


def direction_box_first():
    ps.click_box("direction")


def edge_first():
    h.fit()
    h.click_edge(V(20, 0, 10))


def objects_next():
    p = ps.panel()
    if not h.check("dialog open", p is not None):
        return
    h.check("the edge is Direction 1", p.options["direction"] is not None, p.options["direction"])
    h.check(
        "nothing to repeat yet: the Objects box takes the next click",
        p.active == "objects" and p.fields["objects"].button.isChecked(),
        p.active,
    )
    h.task_button("Cancel")


def cancelled():
    h.check("Cancel: nothing changed", ps.close(h.solid_volume(), s["v"]) and len(ps.patterns()) == 1)


# -- 7. the sketch Rectangular Pattern -------------------------------------------------------------------
def sketch_panel_widget(name):
    from fission180 import sketch_panel_buttons

    w = Gui.getMainWindow().findChild(QtWidgets.QFrame, "Fission180SketchPatternPanel")
    if w is None or not w.isVisible():
        return None
    return sketch_panel_buttons.find(w, name)


def click_panel(name):
    w = sketch_panel_widget(name)
    if not h.check("the pattern panel has %s" % name, w is not None and w.isVisible()):
        return
    h.pointer_to(w, w.rect().center())
    QtTest.QTest.mouseClick(w, QtCore.Qt.LeftButton)
    QtWidgets.QApplication.processEvents()


A = (V(10, 5, 0), V(20, 5, 0))  # Direction 1: along the sketch's X (off its X axis)
B = (V(-10, 10, 0), V(-16, 18, 0))  # Direction 2: slanted (-0.6, 0.8)
C = (V(0, -10, 0), V(8, -16, 0))  # Direction 1 again, slanted (0.8, -0.6)


def sketch_curves():
    import Part

    sk = st.s["sk"]
    if not h.check("sketch open", sk is not None):
        return
    doc = App.ActiveDocument
    doc.openTransaction("Setup")
    sk.addGeometry(Part.Circle(V(0, 0, 0), V(0, 0, 1), 1.0), False)  # 0
    for a, b_ in (A, B, C):
        sk.addGeometry(Part.LineSegment(a, b_), False)  # 1, 2, 3
    doc.commitTransaction()
    doc.recompute()
    view = h.view()
    view.viewTop()
    view.fitAll()


def sketch_framed():
    h.view_still()


def sketch_pattern():
    from Fission180Tests.gui import sketch_input as si

    s["count"] = len(st.s["sk"].Geometry)
    si.menu_item("CREATE", "Rectangular Pattern")


def pick_circle():
    h.wait_for(lambda: sketch_panel_widget("Fission180PatternObjects") is not None, "the pattern panel")
    st.click(V(1, 0, 0), towards=V(1, 0, 0))


def circle_taken():
    t = st.tool()
    h.check("the circle is the object", t is not None and t.objects == [0], t and t.objects)


def direction1_box():
    click_panel("Fission180PatternDirection1")


def line_a():
    st.click((A[0] + A[1]) * 0.5, towards=V(0, 1, 0))


def sketch_direction2_waits():
    t = st.tool()
    if not h.check("tool running", t is not None):
        return
    h.check("line A is Direction 1", t.directions.get("direction") == 1, t.directions)
    h.check("the Direction 2 box takes the next line", t.field == "direction2", t.field)


def line_b():
    st.click((B[0] + B[1]) * 0.5, towards=V(1, 0, 0))


def sketch_direction2_taken():
    t = st.tool()
    if not h.check("tool running", t is not None):
        return
    h.check("line A stays Direction 1", t.directions.get("direction") == 1, t.directions)
    h.check("line B is Direction 2", t.directions.get("direction2") == 2, t.directions)
    h.check("the Objects take the clicks again", t.field == "objects", t.field)
    h.check("the circle still the only object", t.objects == [0], t.objects)
    h.check(
        "the panel says Direction 2 is a line",
        sketch_panel_widget("Fission180PatternDirection2").text() == "1 selected",
        sketch_panel_widget("Fission180PatternDirection2").text(),
    )
    q2 = sketch_panel_widget("Fission180PatternQuantity2")
    h.check(
        "Quantity 2 takes Direction 1's quantity (3)",
        t.values["quantity2"] == 3 and q2 is not None and q2.value() == 3,
        (t.values["quantity2"], q2 and q2.value()),
    )


def sketch_quantity2():
    w = sketch_panel_widget("Fission180PatternQuantity2")
    if h.check("the pattern panel has Quantity 2", w is not None):
        w.setFocus()
        QtTest.QTest.mouseClick(w, QtCore.Qt.LeftButton)
        QtTest.QTest.keyClick(w, QtCore.Qt.Key_A, QtCore.Qt.ControlModifier)
        QtTest.QTest.keyClicks(w, "2")
        QtTest.QTest.keyClick(w, QtCore.Qt.Key_Return)
        QtWidgets.QApplication.processEvents()


def direction1_box_again():
    click_panel("Fission180PatternDirection1")


def line_c():
    st.click((C[0] + C[1]) * 0.5, towards=V(0, 1, 0))


def sketch_direction1_replaced():
    t = st.tool()
    if not h.check("tool running", t is not None):
        return
    h.check("line C replaced Direction 1", t.directions.get("direction") == 3, t.directions)
    h.check("line B kept as Direction 2", t.directions.get("direction2") == 2, t.directions)
    h.check("the Objects take the clicks (Direction 2 was chosen)", t.field == "objects", t.field)


def sketch_ok():
    click_panel("Fission180PatternOK")


def sketch_made():
    sk = st.s["sk"]
    circles = [g for g in sk.Geometry if g.TypeId == "Part::GeomCircle"]
    h.check("3 x 2 circles", len(circles) == 6, len(circles))
    u1 = V(0.8, -0.6, 0)
    u2 = V(-0.6, 0.8, 0)
    along1 = along2 = False
    for c in circles:
        p = c.Center
        if p.Length < 1e-6:
            continue
        q = V(p).normalize()
        along1 = along1 or abs(q.dot(u1) - 1) < 1e-6
        along2 = along2 or abs(abs(q.dot(u2)) - 1) < 1e-6
    h.check("copies along line C (Direction 1)", along1, [c.Center for c in circles])
    h.check("copies along line B (Direction 2)", along2, [c.Center for c in circles])
    h.shot("3-sketch")


# -- 8. the sketch pattern edited --------------------------------------------------------------------
def edit_pattern():
    sk = st.s["sk"]
    copies = [
        i for i, g in enumerate(sk.Geometry)
        if g.TypeId == "Part::GeomCircle" and g.Center.Length > 1e-6
    ]
    if not h.check("a copy to edit", bool(copies), copies):
        return
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(sk.Document.Name, sk.Name, "Edge%d" % (copies[0] + 1))
    Gui.runCommand("Fission180_SketchEditPattern")


edit_pattern.done = lambda: st.tool() is not None and getattr(st.tool(), "edit", None) is not None
edit_pattern.done_what = "the pattern opened for editing"


def edit_open():
    t = st.tool()
    if not h.check("editing the pattern", t is not None and t.edit is not None):
        return
    h.check("its directions: line C and line B", t.directions == {"direction": 3, "direction2": 2}, t.directions)
    h.check("its Quantity 2 (2)", t.values["quantity2"] == 2, t.values)
    click_panel("Fission180PatternDirection1")


def edit_line_a():
    st.click((A[0] + A[1]) * 0.5, towards=V(0, 1, 0))


def edit_direction1_replaced():
    t = st.tool()
    if not h.check("tool running", t is not None):
        return
    h.check("line A is Direction 1 now", t.directions.get("direction") == 1, t.directions)
    h.check("the pattern's Direction 2 (line B) is kept", t.directions.get("direction2") == 2, t.directions)
    h.check("the Objects take the next click (Direction 2 is in use)", t.field == "objects", t.field)
    click_panel("Fission180PatternDirection2Clear")


def edit_direction2_dropped():
    t = st.tool()
    h.check("Direction 2 back to the sketch's Y", t.directions.get("direction2") == -2, t.directions)
    click_panel("Fission180PatternDirection1")


def edit_line_c():
    st.click((C[0] + C[1]) * 0.5, towards=V(0, 1, 0))


def edit_direction2_waits():
    t = st.tool()
    h.check("line C is Direction 1", t.directions.get("direction") == 3, t.directions)
    h.check("the Direction 2 box takes the next line again", t.field == "direction2", t.field)


def edit_line_b():
    st.click((B[0] + B[1]) * 0.5, towards=V(1, 0, 0))


def edit_direction2_taken():
    t = st.tool()
    h.check("line B is Direction 2 again", t.directions.get("direction2") == 2, t.directions)
    h.check("the Objects take the clicks again", t.field == "objects", t.field)
    h.check("the edited Quantity 2 stays (2)", t.values["quantity2"] == 2, t.values)
    click_panel("Fission180PatternOK")


def edit_made():
    sk = st.s["sk"]
    circles = [g for g in sk.Geometry if g.TypeId == "Part::GeomCircle"]
    h.check("still 3 x 2 circles after the edit", len(circles) == 6, len(circles))
    h.check("the tool closed", st.tool() is None or getattr(st.tool(), "edit", None) is None)


h.run(
    "patterns_two_directions",
    b.box_steps("PatternTwoDirections")
    + ps.make_cut("hole", (8, 8), R)
    + [
        start,
        pick_hole,
        direction_box,
        first_edge,
        first_taken,
        quantity1,
        second_edge,
        second_taken,
        quantity2,
        distance2,
        distance1,
        grid,
        direction_box_again,
        x_axis,
        replaced,
        distance1_again,
        grid_again,
        ok,
        after_ok,
        undo,
        after_undo,
        redo,
        after_redo,
        start_empty,
        direction_box_first,
        edge_first,
        objects_next,
        cancelled,
    ]
    + st.start_steps("PatternTwoDirectionsSketch")
    + [
        sketch_curves,
        sketch_framed,
        sketch_pattern,
        pick_circle,
        circle_taken,
        direction1_box,
        line_a,
        sketch_direction2_waits,
        line_b,
        sketch_direction2_taken,
        sketch_quantity2,
        direction1_box_again,
        line_c,
        sketch_direction1_replaced,
        sketch_ok,
        sketch_made,
        edit_pattern,
        edit_open,
        edit_line_a,
        edit_direction1_replaced,
        edit_direction2_dropped,
        edit_line_c,
        edit_direction2_waits,
        edit_line_b,
        edit_direction2_taken,
        edit_made,
    ],
    paced_by="state",
)
