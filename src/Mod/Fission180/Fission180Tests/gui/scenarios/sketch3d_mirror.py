# SPDX-License-Identifier: LGPL-2.1-or-later
"""3D Sketch: Symmetry and Curvature on 3D curves, and an extrude up to the end of a 3D line
(gap G-63, second round), real input only.

The sketch: a 10 x 10 square at x 30..40, y -5..5; a 3D line from (-10, 0, 20) to (-14, 0, 34)
and one from (13, 4, 18) to (24, 3, 25); a 3D spline that goes on from the second one's end.

  A  CONSTRAINTS > Symmetry: the end at -10, the end at 13, the manipulator's YZ square: the
     second one is the mirror image (10, 0, 20); one undo step
  B  CONSTRAINTS > Curvature: the spline, then the line it joins: the spline starts along the
     line and straight (curvature 0 there, as the line); Ctrl+Z, Ctrl+Y
  C  Finish Sketch, E, New Body, To Object, a click on the first line's far end: To Object, "Point of ...",
     100 x 34 mm3
  D  the end lifted to 40 (a dimension in the sketch): the extrude is 4000 mm3
"""

import FreeCAD as App

from Fission180Tests.gui import dialog_input as ui
from Fission180Tests.gui import extrudeface_steps as x
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import plane_input as pl
from Fission180Tests.gui import sketch3d_steps as t3
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import sketch_tools_steps as st

s = st.s
near = t3.near
V = App.Vector
FAR = (-14, 0, 34)


def setup():
    from fission180 import sketch3d

    t3.look(110.0, V(12, 0, 14))
    h.draw_rectangle(s["sk"], 30, -5, 40, 5)
    t3.three_d_on()
    t3.drawn([((-10, 0, 20), FAR), ((13, 4, 18), (24, 3, 25))])
    doc = App.ActiveDocument
    doc.openTransaction("spline")
    end = t3.points()[3]
    sketch3d.add_spline(s["sk"], [end, (32, 8, 22), (44, 6, 34)], ["", "", ""])
    doc.commitTransaction()
    t3.layer().changed()


def a_menu():
    s["undo"] = len(t3.undo_names())
    si.menu_item("CONSTRAINTS", "Symmetry")


def a_first():
    h.check("A the tool that picks in space", type(st.tool()).__name__ == "Symmetry3D", st.tool())
    t3.click(*t3.points()[0])


def a_second():
    t3.click(*t3.points()[2])


def a_plane():
    h.check("A two points picked", len(st.tool().items) == 2, st.tool().items)
    t3.click_manipulator("YZ")


def a_check():
    p = t3.points()
    h.check("A the constraint", t3.cons() and t3.cons()[0].startswith("symmetric|"), t3.cons())
    h.check("A the first stayed", near(p[0], (-10, 0, 20)), p)
    h.check("A the second is its mirror image", near(p[2], (10, 0, 20)), p)
    h.check("A one undo step", len(t3.undo_names()) == s["undo"] + 1, t3.undo_names()[:3])
    h.shot("A-symmetry")
    st.esc()


def b_menu():
    s["undo"] = len(t3.undo_names())
    si.menu_item("CONSTRAINTS", "Curvature")


def b_spline():
    h.check("B the tool that picks in space", type(st.tool()).__name__ == "Curvature3D", st.tool())
    edge = t3.curves().Shape.Edges[-1]
    at = edge.valueAt(edge.FirstParameter + 0.6 * (edge.LastParameter - edge.FirstParameter))
    t3.click(*s["sk"].Placement.inverse().multVec(at))


def b_line():
    t3.click(*t3.middle(t3.points()[2], t3.points()[3]))


def bend():
    """(curvature of the spline at the joint, the angle there in degrees)."""
    edge = t3.curves().Shape.Edges[-1]
    p = t3.points()
    first = edge.FirstParameter
    return edge.curvatureAt(first), st.angle_deg(edge.tangentAt(first), V(*p[3]) - V(*p[2]))


def b_check():
    h.check("B the constraint", t3.cons()[-1].startswith("curvature|"), t3.cons())
    k, angle = bend()
    h.check("B on along the line, as straight as it", k < 1e-5 and angle < 1e-3, (k, angle))
    h.check("B one undo step", len(t3.undo_names()) == s["undo"] + 1, t3.undo_names()[:3])
    h.shot("B-curvature")
    st.esc()
    st.undo()


def b_undone():
    k, _angle = bend()
    h.check("B Ctrl+Z", len(t3.cons()) == 1 and k > 1e-4, (t3.cons(), k))
    st.redo()


def b_redone():
    k, angle = bend()
    h.check("B Ctrl+Y", len(t3.cons()) == 2 and k < 1e-5 and angle < 1e-3, (t3.cons(), k, angle))
    s["far"] = t3.points()[1]
    h.ribbon("Finish Sketch")


def c_extrude():
    h.press("e")


def c_square():
    p = x.panel()
    if not h.check("C Extrude open", p is not None):
        return
    if not p.profiles:
        pl.click_on_plane(V(35, 0, 0))
    h.check("C New Body", ui.choose(p.operation, "New Body"))


def c_point():
    h.check("C the square", len(x.panel().profiles) == 1, x.panel().profiles)
    h.check("C To Object", ui.choose(x.panel().extent, "To Object"))


def c_click():
    h.click(V(*s["far"]))


def c_check():
    p = x.panel()
    ref = p.options.get("extent_object")
    h.check("C To Object", p.extent.currentData() == "to_object", p.extent.currentText())
    h.check("C the line's end", ref is not None and ref[1].startswith("Vertex"), ref)
    h.shot("C-to-the-end")
    h.task_button("OK")


def c_made():
    h.check("C as high as the point", abs(x.union_volume() - 3400) < 1e-3, x.union_volume())


def d_dimension():
    from fission180 import sketch3d_constrain as con
    from fission180.sketch3d_solve_core import Constraint

    doc = App.ActiveDocument
    doc.openTransaction("height")
    obj = t3.curves()
    con.add(obj, Constraint("distance", ["p1", "XY", "+"]))
    con.set_value(obj, len(t3.cons()) - 1, "40")
    doc.commitTransaction()
    doc.recompute()


def d_check():
    h.check("D it follows", abs(x.union_volume() - 4000) < 1e-3, x.union_volume())
    h.shot("D-higher")


h.run(
    "sketch3d_mirror",
    si.watched(
        st.start_steps("Sketch3DMirror")
        + [
            setup, a_menu, a_first, a_second, a_plane, a_check, b_menu, b_spline, b_line, b_check,
            b_undone, b_redone, c_extrude, c_square, c_point, c_click, c_check, c_made, d_dimension, d_check,
        ]
    ),
    paced_by="state",
)
