# SPDX-License-Identifier: LGPL-2.1-or-later
"""AutoConstrain (SKETCH > CONSTRAINTS) and Finish with AutoConstrain (FINISH SKETCH), with real
clicks and keys. Fusion: results to choose from, shown before accepting; a datum; Modify Geometry
with a tolerance.

A sketch on XY with loose curves (no constraint at all): a 40 x 20 plate from (5, 5) and a
hole, radius 3, at (15, 15). Worked out by hand: 4 joined corners and 4 level or upright sides
(8 constraints); 40, 20, the corner's 5 and 5, the hole's 15 and 15 and its diameter 6
(7 dimensions); then nothing can move.

  A  AutoConstrain: two results, both fully constrained; the first drawn (40 mm...); the sketch
     has no constraint yet. The second tile clicked: its sizes are drawn instead (45: the right
     side from the origin), still nothing in the sketch. Esc: nothing left, no undo step.
  B  Again, Enter: 15 constraints, fully constrained, the curves have not moved. One Ctrl+Z takes
     all of it, Ctrl+Y brings it back. The plate's 40 set to 60: the far side is at 65.
     AutoConstrain again says that nothing is missing and OK is greyed.
  C  The hole's centre clicked while the panel is open: it is the datum, places are measured
     from it (the plate's left side 10 from it, its right side 30). A click on empty space: the
     origin again. Line (L) pressed: the panel goes and the sketch is untouched.
  D  A plate drawn a little wrong (corners up to 0.05 apart, sides not quite level): the panel
     says so; Modify Geometry ticked: the sides are level and the corners joined, 30 x 20
     needs two sizes; OK.
  E  Finish with AutoConstrain: a spline and a line. The spline's middle stays free: the panel
     names it and offers to fix it; ticked, the result is fully constrained; unticked and OK: the
     sketch closes, the sizes are in it. On a sketch with nothing missing it
     just finishes.
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide6 import QtCore, QtTest, QtWidgets

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import sketch_tools_steps as st

V = App.Vector
s = st.s


def sk():
    return s["sk"]


def tool():
    return st.tool()


def named(name):
    for w in Gui.getMainWindow().findChildren(QtWidgets.QWidget, "Fission180AutoConstrain" + name):
        if w.isVisible():
            return w
    return None


def hint():
    w = named("Hint")
    return w.text() if w is not None else ""


def lines(points):
    import Part

    n = len(points)
    return [Part.LineSegment(V(*points[i], 0), V(*points[(i + 1) % n], 0)) for i in range(n)]


def drawing(*curves):
    """The sketch emptied and these curves put in, loose, as one undo step."""
    doc = App.ActiveDocument
    doc.openTransaction("setup")
    sketch = sk()
    if sketch.ConstraintCount:
        sketch.deleteAllConstraints()
    if sketch.GeometryCount:
        sketch.delGeometries(list(range(sketch.GeometryCount)))
    for c in curves:
        sketch.addGeometry(c, False)
    doc.commitTransaction()
    Gui.Selection.clearSelection()
    h.fit(iso=False)


def plate():
    import Part

    drawing(
        *lines([(5, 5), (45, 5), (45, 25), (5, 25)]),
        Part.Circle(V(15, 15, 0), V(0, 0, 1), 3),
    )
    s["steps"] = list(App.ActiveDocument.UndoNames)


def places():
    out = []
    for g in sk().Geometry:
        p = g.Center if hasattr(g, "Center") else g.StartPoint
        out.append((round(p.x, 6), round(p.y, 6)))
    return out


def values(kind):
    return sorted(round(c.Value, 6) for c in sk().Constraints if c.Type == kind)


def start():
    si.menu_item("CONSTRAINTS", "AutoConstrain")


start.done = lambda: named("OK") is not None
start.done_what = "the AutoConstrain panel is open"


def a_shown():
    t = tool()
    h.check("A the tool runs", st.tool_title() == "AutoConstrain", st.tool_title())
    texts = [r.text for r in t.results]
    h.check(
        "A two results, each says what it adds",
        texts == ["8 constraints, 7 dimensions. Fully constrained."] * 2,
        texts,
    )
    said = named("Results")
    h.check("A two tiles", said is not None and said.count() == 2)
    h.check("A the plate's sizes are drawn", {"40 mm", "20 mm"} <= set(t.shown), t.shown)
    h.check("A the hole's size is drawn", any("⌀ 6" in x for x in t.shown), t.shown)
    h.check("A nothing is in the sketch yet", sk().ConstraintCount == 0)
    h.check("A the panel says so", "until OK" in hint(), hint())
    h.shot("a-first-result")


def a_second():
    box = named("Results")
    rect = box.visualItemRect(box.item(1))
    h.pointer_to(box.viewport(), rect.center())
    QtTest.QTest.mouseClick(
        box.viewport(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, rect.center()
    )


def a_second_shown():
    t = tool()
    h.check("A the second result is lit", t.chosen == 1, t.chosen)
    h.check("A its sizes are drawn: 45 from the origin", "45 mm" in t.shown, t.shown)
    h.check("A 40 is not", "40 mm" not in t.shown, t.shown)
    h.check("A still nothing in the sketch", sk().ConstraintCount == 0)
    h.shot("a-second-result")
    h.gl_widget().setFocus()
    st.esc()


def a_cancelled():
    h.check("A Esc closes the panel", named("OK") is None and tool() is None)
    h.check("A nothing is in the sketch", sk().ConstraintCount == 0)
    h.check(
        "A no undo step",
        list(App.ActiveDocument.UndoNames) == s["steps"],
        App.ActiveDocument.UndoNames,
    )
    h.check("A the sketch is still open", h.in_sketch() is not None)
    s["places"] = places()


def press_enter():
    h.gl_widget().setFocus()
    st.enter()


def b_added():
    sketch = sk()
    h.check("B the panel is gone", named("OK") is None)
    h.check("B 15 constraints", sketch.ConstraintCount == 15, sketch.ConstraintCount)
    h.check("B fully constrained", sketch.solve() == 0 and sketch.DoF == 0, sketch.DoF)
    h.check("B level sizes 5, 15, 40", values("DistanceX") == [5, 15, 40], values("DistanceX"))
    h.check("B upright sizes 5, 15, 20", values("DistanceY") == [5, 15, 20], values("DistanceY"))
    h.check("B the hole's diameter 6", values("Diameter") == [6], values("Diameter"))
    h.check("B no curve moved", places() == s["places"], places())
    st.sketch_ok("B")
    h.view_still()
    wide = [c for c in sketch.Constraints if c.Type == "DistanceX" and c.Value == 40][0]
    h.check("B its text is below the drawing", wide.LabelDistance < -5, wide.LabelDistance)
    h.shot("b-added")
    st.undo()


def b_undone():
    h.check("B one Ctrl+Z takes all of it", sk().ConstraintCount == 0, sk().ConstraintCount)
    h.check("B the curves stay", sk().GeometryCount == 5)
    st.redo()


def b_redone():
    sketch = sk()
    h.check("B Ctrl+Y brings it back", sketch.ConstraintCount == 15, sketch.ConstraintCount)
    index = [i for i, c in enumerate(sketch.Constraints) if abs(c.Value - 40) < 1e-9][0]
    sketch.setDatum(index, App.Units.Quantity("60 mm"))
    sketch.solve()
    far = max(
        g.EndPoint.x
        for g in sketch.Geometry
        if hasattr(g, "EndPoint") and hasattr(g, "StartPoint") and not hasattr(g, "Center")
    )
    h.check("B 40 made 60: the far side is at 65", abs(far - 65) < 1e-6, far)


def b_nothing_missing():
    h.check("B again: it says nothing is missing", "fully constrained already" in hint(), hint())
    h.check("B OK is greyed", not named("OK").isEnabled())
    h.check("B no tiles", named("Results") is None)
    h.gl_widget().setFocus()
    st.esc()


def c_click_centre():
    st.click(V(15, 15, 0))


def c_datum():
    t = tool()
    h.check("C the hole's centre is the datum", t is not None and t.datum == (4, 3), t and t.datum)
    h.check("C the panel names its place", "15, 15" in named("Datum").text(), named("Datum").text())
    row = [i for i, r in enumerate(t.results) if r.style == "datum"]
    h.check("C a result measured from it", bool(row), [r.title for r in t.results])
    t.choose(row[0])
    h.settle()
    h.check("C left side 10, right side 30 from it", {"10 mm", "30 mm"} <= set(t.shown), t.shown)
    h.check("C and the hole's own 15", "15 mm" in t.shown, t.shown)
    h.check("C fully constrained too", t.result().left == 0, t.result().text)
    h.shot("c-datum")


def c_click_empty():
    st.click(V(30, 12, 0))


def c_origin():
    t = tool()
    h.check("C a click on nothing: the origin again", t is not None and t.datum == (-1, 1))
    h.press("l")


def c_line():
    h.check("C L: the panel goes", named("OK") is None)
    h.check("C the sketch is untouched", sk().ConstraintCount == 0, sk().ConstraintCount)
    st.esc()
    st.esc()


def rough():
    drawing(*lines([(0.02, 0.03), (30, 0.0), (30.05, 20), (0, 20.04)]))


def tick(name):
    box = named(name)
    spot = QtCore.QPoint(8, box.height() // 2)
    h.pointer_to(box, spot)
    QtTest.QTest.mouseClick(box, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, spot)


def d_says():
    t = tool()
    h.check("D the panel says lines are nearly level", "nearly level" in hint(), hint())
    h.check("D and what to do", "Modify Geometry" in hint(), hint())
    h.check("D the tolerance is hidden", named("Tolerance") is None)
    h.check("D a side is not called level", not any("level" in x for x in t.shown), t.shown)
    box = named("Modify")
    h.pointer_to(box, QtCore.QPoint(8, box.height() // 2))
    QtTest.QTest.mouseClick(
        box, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, QtCore.QPoint(8, box.height() // 2)
    )


def d_modified():
    t = tool()
    h.check("D Modify Geometry is on", t.modify)
    h.check("D the tolerance shows", named("Tolerance") is not None)
    h.check("D two sizes are enough", "2 dimensions. Fully" in t.result().text, t.result().text)
    h.check("D the panel says curves move", "move" in hint(), hint())
    h.check("D the sketch's curves have not moved yet", sk().Geometry[0].StartPoint.x == 0.02)
    h.shot("d-modify")


def d_ok():
    box = named("OK")
    h.pointer_to(box, box.rect().center())
    QtTest.QTest.mouseClick(box, QtCore.Qt.LeftButton)


def d_done():
    sketch = sk()
    h.check("D fully constrained", sketch.solve() == 0 and sketch.DoF == 0, sketch.DoF)
    a = sketch.Geometry[0]
    h.check("D the bottom starts on the origin", a.StartPoint.Length < 1e-6, a.StartPoint)
    h.check("D and is level", abs(a.StartPoint.y - a.EndPoint.y) < 1e-9)
    far = sketch.Geometry[2].StartPoint
    h.check("D about 30 x 20", abs(far.x - 30) < 0.1 and abs(far.y - 20) < 0.1, far)


def spline():
    import Part

    curve = Part.BSplineCurve()
    curve.interpolate([V(0, 0, 0), V(12, 9, 0), V(30, 0, 0)])
    drawing(curve, Part.LineSegment(V(30, 0, 0), V(0, 0, 0)))


def finish_start():
    si.menu_item("FINISH SKETCH", "Finish with AutoConstrain")


def e_shown():
    h.check("E the panel is open", named("OK") is not None)
    h.check("E it names what stays free", "Still free: Spline 1." in hint(), hint())
    h.check("E it offers to fix the spline", named("FixSplines") is not None)
    h.check("E the sketch is still open", h.in_sketch() is not None)
    h.shot("e-finish")
    tick("FixSplines")


def e_fixed():
    t = tool()
    h.check("E ticked: fully constrained", t.result().left == 0, t.result().text)
    h.check("E the spline is marked fixed", any("fixed" in x for x in t.shown), t.shown)
    h.check("E still nothing in the sketch", sk().ConstraintCount == 0)
    tick("FixSplines")


def e_free_again():
    h.check("E unticked: free again", tool().result().left > 0, tool().result().text)
    press_enter()


def e_finished():
    h.check("E OK closed the sketch", h.in_sketch() is None)
    h.check("E the length 30 is in it", values("DistanceX") == [30], values("DistanceX"))
    st.undo()


def e_open_again():
    Gui.activeDocument().setEdit(sk())


e_open_again.done = lambda: h.in_sketch() is not None


def e_whole():
    drawing(*lines([(0, 0), (30, 0), (30, 20), (0, 20)]))


def e_result():
    press_enter()


def e_finish_again():
    h.check("E fully constrained and closed", h.in_sketch() is None and sk().DoF == 0, sk().DoF)
    Gui.activeDocument().setEdit(sk())


e_finish_again.done = lambda: h.in_sketch() is not None


def e_nothing_missing():
    h.check("E with nothing missing it just finishes", h.in_sketch() is None)
    h.check("E nothing was added", sk().ConstraintCount == 11, sk().ConstraintCount)


h.run(
    "sketch_autoconstrain",
    st.start_steps("AutoConstrain")
    + [
        plate,
        start,
        a_shown,
        a_second,
        a_second_shown,
        a_cancelled,
        start,
        press_enter,
        b_added,
        b_undone,
        b_redone,
        start,
        b_nothing_missing,
        plate,
        start,
        c_click_centre,
        c_datum,
        c_click_empty,
        c_origin,
        c_line,
        rough,
        start,
        d_says,
        d_modified,
        d_ok,
        d_done,
        spline,
        finish_start,
        e_shown,
        e_fixed,
        e_free_again,
        e_finished,
        e_open_again,
        e_whole,
        finish_start,
        e_result,
        e_finish_again,
        finish_start,
        e_nothing_missing,
    ],
    paced_by="state",
)
