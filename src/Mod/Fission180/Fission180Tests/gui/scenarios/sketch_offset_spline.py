# SPDX-License-Identifier: LGPL-2.1-or-later
"""Sketch > Offset takes an ellipse and a chain with a spline in it (it refused them), with real
clicks and keys.

An ellipse 60 x 30 about (-50, 0) and a loop of three lines and a spline ((10, -20) to (60, 10))
are in the sketch.
A  O, a click on the ellipse, 3, Enter: one curve 3 mm out; the panel said that it stays as it is
   made. One Ctrl+Z takes it back, Ctrl+Y brings it again.
B  O, the ellipse, a click inside it, -20, Enter: held at 7.49 mm: its ends bend with a radius of
   7.5 (15 x 15 / 30).
C  O, a click on the spline takes the loop; 2, Enter: a loop 2 mm out, its corners joined. Finish
   Sketch: the areas are there.
"""

import FreeCAD as App
import Part

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import sketch_tools_steps as st

V = App.Vector
s = st.s
SPLINE = "Part::GeomBSplineCurve"


def reference():
    import Sketcher

    sk = st.sketch()
    s["ellipse"] = sk.addGeometry(Part.Ellipse(V(-20, 0, 0), V(-50, 15, 0), V(-50, 0, 0)))
    side = Part.BSplineCurve()
    side.interpolate([V(60, 10, 0), V(45, 18, 0), V(25, 6, 0), V(10, 10, 0)])
    curves = [Part.LineSegment(V(10, 10, 0), V(10, -20, 0)),
              Part.LineSegment(V(10, -20, 0), V(60, -20, 0)),
              Part.LineSegment(V(60, -20, 0), V(60, 10, 0)), side]  # fmt: skip
    s["loop"] = [sk.addGeometry(c) for c in curves]
    n = len(s["loop"])
    sk.addConstraint([Sketcher.Constraint("Coincident", s["loop"][i], 2, s["loop"][(i + 1) % n], 1)
                      for i in range(n)])  # fmt: skip
    App.ActiveDocument.recompute()
    s["count"] = len(sk.Geometry)


def new():
    return st.sketch().Geometry[s["count"]:]


def box():
    b = Part.Compound([g.toShape() for g in new()]).optimalBoundingBox(False, False)
    return b.XMin, b.YMin, b.XMax, b.YMax


def is_box(what, want, tol=0.01):
    got = box() if new() else ()
    h.check(what, len(got) == 4 and all(abs(a - b) <= tol for a, b in zip(got, want)), (got, want))


def tool():
    from fission180 import sketch_offset_tool

    t = st.tool()
    return t if isinstance(t, sketch_offset_tool.SketchOffset) else None


def start():
    st.hover(V(0, 25, 0))
    h.press("o")


def pick_ellipse():
    h.check("O runs Offset", tool() is not None, st.tool_title())
    st.click(V(-50, 15, 0), towards=V(0, 1, 0))


# == A
def a_type():
    t = tool()
    h.check("A the ellipse is picked", t is not None and t.curves == [s["ellipse"]], t and t.curves)
    said = t.panel.message if t is not None and t.panel is not None else None
    h.check("A the panel says that it stays as made",
            said is not None and said.isVisible() and "does not follow" in said.text(),
            said and said.text())  # fmt: skip
    h.check("A the preview shows it", len(st.preview().get("curves", [])) == 1)
    s["undo"] = len(App.ActiveDocument.UndoNames)
    h.shot("A1-picked")
    st.keys("3\n")


def a_made():
    h.check("A one curve", [g.TypeId for g in new()] == [SPLINE], new())
    is_box("A 3 mm out all round", (-83, -18, -17, 18))
    st.sketch_ok("A")
    h.check("A one undo step", len(App.ActiveDocument.UndoNames) == s["undo"] + 1)
    h.shot("A2-made")
    st.undo()


def a_undone():
    h.check("A Ctrl+Z takes it back", new() == [], new())
    st.redo()


def a_redone():
    is_box("A Ctrl+Y brings it again", (-83, -18, -17, 18))
    st.undo()


# == B
def b_inside():
    st.click(V(-50, 9, 0), towards=V(1, 0, 0))


def b_type():
    st.keys("-20\n")


def b_made():
    is_box("B held at 7.49 mm in", (-72.51, -7.51, -27.49, 7.51))
    from fission180 import sketch_offset_tool

    note = sketch_offset_tool._last.get("note", "")
    h.check("B ... and said so", "-20 mm does not fit: limited to -7.49 mm" in note, note)
    st.sketch_ok("B")
    st.undo()


# == C
def c_pick():
    st.click(V(45, 18, 0), towards=V(0, 1, 0))


def c_type():
    t = tool()
    h.check("C one click takes the loop", t is not None and sorted(t.curves) == s["loop"],
            t and t.curves)  # fmt: skip
    st.keys("2\n")


def c_made():
    kinds = sorted(g.TypeId for g in new())
    h.check("C three lines and a spline", len(kinds) == 4 and kinds.count(SPLINE) == 1, kinds)
    got = box() if new() else (0, 0, 0, 0)
    h.check("C 2 mm out", max(abs(got[0] - 8), abs(got[1] + 22), abs(got[2] - 62)) < 1e-6, got)
    chains = Part.sortEdges([g.toShape() for g in new()])
    h.check("C one closed loop", len(chains) == 1 and Part.Wire(chains[0]).isClosed(), chains)
    st.sketch_ok("C")
    h.check("no pop-up", not h.popups(), h.popups())
    h.shot("C-made")
    h.ribbon("Finish Sketch")


def finished():
    h.check("the sketch closes", h.in_sketch() is None)
    sk = s["sk"]
    faces = sorted(round(f.Area) for f in sk.InternalShape.Faces)
    h.check("its areas: the ellipse, the loop and the ring round it", len(faces) == 3, faces)


h.run(
    "sketch_offset_spline",
    si.watched(
        st.start_steps("SketchOffsetSpline")
        + [reference, start, pick_ellipse, a_type, a_made, a_undone, a_redone,
           start, pick_ellipse, b_inside, b_type, b_made,
           start, c_pick, c_type, c_made, finished]
    ),
    paced_by="state",
)  # fmt: skip
