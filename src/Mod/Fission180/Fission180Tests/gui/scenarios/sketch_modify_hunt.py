# SPDX-License-Identifier: LGPL-2.1-or-later
"""The sketch MODIFY tools used as a careless beginner would, with real clicks, drags and keys
(the bug hunt of 2026-12-21; the geometry on its own: Fission180Tests/headless/
sketch_modify_hunt_check.py).

A  The Line tool draws a line from the bottom side of a rectangle to its slanted top. T, a click on
   the bottom side left of it: only that half goes (the whole side went when the line's end was
   missed as a crossing). Ctrl+Z, Ctrl+Y.
B  Five trims in a row (the upper ends of five uprights crossing a line), five times Ctrl+Z and
   the sketch is as it was, five times Ctrl+Y and all five are trimmed again.
C  Esc half way through a Trim drag, the button still down: what the drag took comes back or
   stays as one undo step, never half of a step; the next click trims as usual.
D  Extend: a click near the end of the rectangle's bottom side: it runs on to the line x = -10, the
   rectangle's other sides stay where they were.
E  Trim of a dimensioned circle's upper half: the arc left keeps the diameter.
F  Break of a conic on both sides of the line crossing it: three pieces, exactly on the conic; Ctrl+Z.
   The conic clicked and Del: nothing of it is left.
G  Fillet with a corner picked, then T instead of OK; Chamfer with a corner picked, then Esc: the
   sketch is as it was.
"""

import FreeCAD as App
from PySide import QtCore

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import sketch_tools_steps as st

V = App.Vector
s = st.s
LINE, ARC, CIRCLE = "Part::GeomLineSegment", "Part::GeomArcOfCircle", "Part::GeomCircle"
UPRIGHTS = (10, 18, 26, 34, 42)


def reference():
    import Part
    import Sketcher

    from fission180 import sketch_build

    sk = st.sketch()
    C = Sketcher.Constraint
    corners = [V(-85, 8, 0), V(-35, 8, 0), V(-35, 36, 0), V(-85, 27, 0)]
    s["side"] = side = [
        sk.addGeometry(Part.LineSegment(corners[i], corners[(i + 1) % 4])) for i in range(4)
    ]
    sk.addConstraint([C("Coincident", side[i], 2, side[(i + 1) % 4], 1) for i in range(4)])
    sk.addConstraint([C("Horizontal", side[0]), C("Vertical", side[1]), C("Vertical", side[3])])
    sk.addGeometry(Part.LineSegment(V(-10, -5, 0), V(-10, 40, 0)))
    sk.addGeometry(Part.LineSegment(V(5, 15, 0), V(47, 15, 0)))
    for x in UPRIGHTS:
        sk.addGeometry(Part.LineSegment(V(x, 5, 0), V(x, 30, 0)))
    circle = sk.addGeometry(Part.Circle(V(70, 20, 0), V(0, 0, 1), 8))
    sk.addConstraint(C("Diameter", circle, 16.0))
    sk.addGeometry(Part.LineSegment(V(58, 20, 0), V(82, 20, 0)))
    made = sketch_build.add_conic(sk, (-70, -40), (-30, -40), (-50, -6), 0.5)
    s["conic"] = sk.Geometry[made["spline"]].copy()
    sk.addGeometry(Part.LineSegment(V(-75, -33, 0), V(-25, -33, 0)))
    App.ActiveDocument.recompute()
    s["others"] = None


def shape():
    """Every curve of the sketch, rounded, in no order (what the user sees)."""
    out = []
    for g in st.sketch().Geometry:
        row = [g.TypeId]
        for name in ("StartPoint", "EndPoint", "Center"):
            p = getattr(g, name, None)
            if p is not None:
                row += [round(p.x, 5) + 0.0, round(p.y, 5) + 0.0]
        out.append(tuple(row))
    return sorted(out)


def lines():
    out = []
    for g in st.sketch().Geometry:
        if g.TypeId == LINE:
            ends = sorted([(round(p.x, 4) + 0.0, round(p.y, 4) + 0.0) for p in (g.StartPoint, g.EndPoint)])
            out.append(tuple(ends))
    return out


def undos():
    return App.ActiveDocument.UndoCount


# -- A: a line from side to side, then Trim -----------------------------------------------------
def a_line():
    h.press("l")


def a_line_start():
    st.click(V(-61.3, 8, 0), towards=V(0, 2, 0))


def a_line_end():
    st.click(V(-58.7, 27 + 9 * (85 - 58.7) / 50.0, 0), towards=V(0, -2, 0))


def a_line_done():
    st.esc()


def a_line_over():
    st.esc()


def a_trim():
    s["crossing"] = [
        l for l in lines() if abs(l[0][0] + 61.3) < 1.5 and abs(l[1][0] + 58.7) < 1.5
    ]
    h.check("A a line runs from the bottom side to the top", len(s["crossing"]) == 1, lines())
    s["a"] = shape()
    h.press("t")


def a_click():
    st.click(V(-75, 8, 0), towards=V(0, -2, 0))


def bottom():
    return [l for l in lines() if l[0][1] == 8.0 and l[1][1] == 8.0]


def a_check():
    at = s["crossing"][0][0][0]
    got = bottom()
    h.check(
        "A Trim took the half left of the line, the other half stays",
        len(got) == 1 and abs(got[0][0][0] - at) < 1e-3 and got[0][1] == (-35.0, 8.0),
        (at, got),
    )
    st.sketch_ok("A")
    s["a2"] = shape()
    st.undo()


def a_undone():
    h.check("A Ctrl+Z gives the side back", shape() == s["a"], (bottom(), len(shape()), len(s["a"])))
    st.redo()


def a_redone():
    h.check("A Ctrl+Y trims it again", shape() == s["a2"], bottom())
    st.undo()


# -- B: many trims in a row ---------------------------------------------------------------------
def b_start():
    s["b"], s["undos"] = shape(), undos()
    if st.tool_title() != "Trim":
        h.press("t")


def b_click(x):
    def step():
        st.click(V(x, 24, 0), towards=V(-2, 0, 0))

    step.__name__ = "b_click_%d" % x
    return step


def uprights():
    return sorted(l for l in lines() if l[0][0] == l[1][0] and l[0][0] in UPRIGHTS)


def b_check():
    want = sorted(((float(x), 5.0), (float(x), 15.0)) for x in UPRIGHTS)
    h.check("B all five upper ends are gone", uprights() == want, uprights())
    h.check("B five undo steps", undos() - s["undos"] == 5, undos() - s["undos"])
    st.sketch_ok("B")
    s["b2"] = shape()


def b_undone():
    h.check("B five Ctrl+Z: the sketch is as it was", shape() == s["b"], uprights())


def b_redone():
    h.check("B five Ctrl+Y: all five are trimmed again", shape() == s["b2"], uprights())


# -- C: Esc half way through a drag ----------------------------------------------------------------
def c_drag():
    s["undos"] = undos()
    if st.tool_title() != "Trim":
        h.press("t")
    st.press(V(4, 24, 0))
    s["end"] = st.drag_to(V(30, 24, 0), steps=12)


def c_esc():
    st.esc()


def c_release():
    st.release(s["end"])


def c_check():
    taken = undos() - s["undos"]
    h.check("C Esc in a drag leaves at most one undo step", taken in (0, 1), taken)
    if taken == 0:
        h.check("C and with none the sketch is as it was", shape() == s["b"], uprights())
    st.sketch_ok("C")
    h.check("C no step is left open", h.open_undo_step() in (None, "", 0), h.open_undo_step())
    if taken:
        st.undo()


def c_again():
    h.check("C the sketch is as it was", shape() == s["b"], uprights())
    if st.tool_title() != "Trim":
        h.press("t")


def c_click():
    st.click(V(42, 24, 0), towards=V(-2, 0, 0))


def c_click_check():
    h.check(
        "C the next click trims as usual",
        ((42.0, 5.0), (42.0, 15.0)) in uprights() and len(uprights()) == 5,
        uprights(),
    )
    st.undo()


# -- D: Extend a side ------------------------------------------------------------------------------
def d_open():
    st.esc()
    si.menu_item("MODIFY", "Extend")


def d_click():
    s["d"] = lines()
    st.click(V(-37, 8, 0), towards=V(0, -2, 0))


def d_check():
    now = lines()
    changed = [l for l in s["d"] if l not in now]
    h.check(
        "D only the bottom side changed", changed == [((-85.0, 8.0), (-35.0, 8.0))], changed
    )
    h.check("D it runs on to x = -10", ((-85.0, 8.0), (-10.0, 8.0)) in now, bottom())
    st.sketch_ok("D")
    st.esc()
    st.undo()


def d_undone():
    h.check("D Ctrl+Z gives the side back", lines() == s["d"], bottom())


# -- E: a dimensioned circle trimmed ---------------------------------------------------------------
def e_start():
    h.press("t")


def e_click():
    st.click(V(70, 28, 0), towards=V(0, 2, 0))


def e_check():
    sk = st.sketch()
    arcs = [g for g in sk.Geometry if g.TypeId == ARC]
    sizes = [c.Value for c in sk.Constraints if c.Type == "Diameter"]
    h.check("E the lower half is left", len(arcs) == 1 and abs(arcs[0].Radius - 8) < 1e-9, len(arcs))
    h.check("E it keeps the diameter 16", sizes == [16.0], sizes)
    st.sketch_ok("E")
    st.esc()
    st.undo()


# -- F: a conic broken, then deleted -----------------------------------------------------------
def f_open():
    h.check("E Ctrl+Z gives the circle back", any(g.TypeId == CIRCLE and not st.sketch().getConstruction(i) for i, g in enumerate(st.sketch().Geometry)))
    s["f"] = shape()
    si.menu_item("MODIFY", "Break")


def top():
    g = s["conic"]
    return g.value((g.FirstParameter + g.LastParameter) / 2)


def f_click():
    st.click(top(), towards=V(0, 2, 0))


def splines():
    return [g for g in st.sketch().Geometry if g.TypeId == "Part::GeomBSplineCurve"]


def f_check():
    import Part

    whole = s["conic"].toShape()
    off = 0.0
    for g in splines():
        for k in range(11):
            p = g.value(g.FirstParameter + (g.LastParameter - g.FirstParameter) * k / 10.0)
            off = max(off, whole.distToShape(Part.Vertex(p))[0])
    h.check("F the conic is three pieces", len(splines()) == 3, len(splines()))
    h.check("F they lie exactly on it", off < 1e-5, off)
    st.sketch_ok("F")
    h.shot("F-broken")
    st.esc()
    st.undo()


def f_undone():
    h.check("F Ctrl+Z gives the conic back", shape() == s["f"], len(shape()))
    st.click(top(), towards=V(0, 2, 0))


def f_delete():
    si.key(QtCore.Qt.Key_Delete)


def f_deleted():
    left = [
        r for r in shape() if len(r) > 2 and r not in s["f_line"] and -75 < r[1] < -25 and r[2] < -4
    ]
    h.check("F Del leaves nothing of the conic", not splines() and not left, left)
    st.undo()


def f_line():
    s["f_line"] = [r for r in shape() if r[0] == LINE and r[2] == -33.0]


# -- G: a tool given up half way -----------------------------------------------------------------
def g_fillet():
    h.check("F Ctrl+Z brings it back", shape() == s["f"], len(shape()))
    s["undos"] = undos()
    si.menu_item("MODIFY", "Fillet")


def g_corner():
    st.click(V(-35, 8, 0), towards=V(-2, 2, 0))


def g_trim():
    st.esc()
    h.press("t")


def g_after_fillet():
    h.check("G a fillet given up changes nothing", shape() == s["f"] and undos() == s["undos"],
            undos() - s["undos"])
    st.esc()
    si.menu_item("MODIFY", "Chamfer")


def g_chamfer_esc():
    st.esc()


def g_after_chamfer():
    h.check("G a chamfer given up changes nothing", shape() == s["f"] and undos() == s["undos"],
            undos() - s["undos"])
    st.sketch_ok("G")
    st.esc()


def finish():
    h.expect_no_errors("the MODIFY tools used carelessly")
    h.ribbon("Finish Sketch")


def times(step, n, name):
    out = []
    for i in range(n):
        def one(step=step):
            step()

        one.__name__ = "%s_%d" % (name, i + 1)
        out.append(one)
    return out


h.run(
    "sketch_modify_hunt",
    si.watched(
        st.start_steps("SketchModifyHunt")
        + [reference, a_line, a_line_start, a_line_end, a_line_done, a_line_over, a_trim, a_click]
        + [a_check, a_undone, a_redone, b_start]
        + [b_click(x) for x in UPRIGHTS]
        + [b_check]
        + times(st.undo, 5, "b_undo")
        + [b_undone]
        + times(st.redo, 5, "b_redo")
        + [b_redone]
        + times(st.undo, 5, "b_undo_again")
        + [c_drag, c_esc, c_release, c_check, c_again, c_click, c_click_check]
        + [d_open, d_click, d_check, d_undone]
        + [e_start, e_click, e_check]
        + [f_open, f_line, f_click, f_check, f_undone, f_delete, f_deleted]
        + [g_fillet, g_corner, g_trim, g_after_fillet, g_corner, g_chamfer_esc, g_after_chamfer]
        + [finish]
    ),
    paced_by="state",
)
