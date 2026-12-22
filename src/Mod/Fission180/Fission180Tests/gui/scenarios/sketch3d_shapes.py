# SPDX-License-Identifier: LGPL-2.1-or-later
"""3D Sketch: the 3-Point Arc, the splines' tangent handles, moving points with the triad and
its box, and a corner between a flat and a 3D line rounded (gap G-63), real input only.

  A  CREATE > Arc > 3-Point Arc: two points about 16 apart, then the radius typed: 10
  B  Sketch Dimension on the arc: its radius; it is held already, so shown in brackets
  C  a spline picked: grey handles at its points; a drag of one's dot makes the handle: the
     curve turns there, its fit points stay; one undo step
  D  the handle's end picked and deleted: the spline runs by itself again
  E  the triad on a point: a drag of its XY square moves it level; Tab goes to X; 4, Enter
  F  a point held by a Fix does not move, and it says why
  G  Fillet on the corner of a sketch line and a 3D line: the flat one becomes a 3D line
"""

import math

import FreeCAD as App
from PySide import QtCore

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch3d_steps as t3
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import sketch_tools_steps as st

s = st.s
near = t3.near
V = App.Vector


def setup():
    t3.look(100.0, V(0, 0, 8))
    t3.three_d_on()


def a_menu():
    si.menu_item("CREATE", "3-Point Arc")


def a_from():
    h.check("A the 3D Arc runs", st.tool_title() == "3D Arc", st.tool_title())
    t3.click(-20, 0, 0)


def a_plane():
    t3.click_manipulator("ZX")


def a_to():
    t3.click(-4, 0, 0)


def a_type():
    t3.hover(t3.pixel((-12, 0, 9)))
    s["undo"] = len(t3.undo_names())
    st.keys("10\n")


def a_check():
    from fission180 import sketch3d_solve_core as solver

    p = t3.points()
    h.check("A an arc", len(getattr(t3.curves(), "Arcs", [])) == 1)
    h.check("A its ends", near(p[0], (-20, 0, 0), 0.35) and near(p[2], (-4, 0, 0), 0.35), p)
    centre = solver.circle(p[0], p[1], p[2])[0]
    r = (V(*p[0]) - V(*centre)).Length
    up = math.sqrt(100 - ((V(*p[2]) - V(*p[0])).Length / 2) ** 2)  # (16 across: 6)
    level = (V(*p[0]) + V(*p[2])) * 0.5
    h.check("A radius 10", abs(r - 10) < 1e-6, r)
    h.check(
        "A the centre on the pointer's side",
        abs(abs(centre[2] - level.z) - up) < 1e-6 and p[1][2] > 3,
        (centre, up),
    )
    h.check("A held by a Radius", t3.cons() == ["radius|a0|Radius1"], t3.cons())
    h.check("A one undo step", len(t3.undo_names()) == s["undo"] + 1, t3.undo_names()[:3])
    h.shot("A-arc")
    st.esc()


def b_d():
    h.press("d")


def b_pick():
    from fission180 import sketch3d_tools

    p = t3.points()
    t3.click(*sketch3d_tools._arc_line(p[0], p[1], p[2])[8])


def b_place():
    h.check("B the arc is picked", [i.ref for i in st.tool().items] == ["a0"], st.tool().items)
    t3.click(-24, 0, 14)


def b_check():
    h.check("B shown only", t3.cons()[-1].startswith("radius|a0||") and "driven" in t3.cons()[-1], t3.cons())
    st.undo()


def c_spline():
    from fission180 import sketch3d

    st.esc()
    App.ActiveDocument.openTransaction("spline")
    sketch3d.add_spline(s["sk"], [(4, -12, 0), (14, -12, 10), (26, -12, 2)])
    App.ActiveDocument.commitTransaction()
    t3.layer().changed()


def spline_edge():
    return [e for e in t3.curves().Shape.Edges if "BSpline" in e.Curve.TypeId][0]


def c_pick():
    e = spline_edge()
    p = e.valueAt(e.FirstParameter + 0.3 * (e.LastParameter - e.FirstParameter))
    t3.click(p.x, p.y, p.z)


def c_drag():
    dots = t3.layer().marks.dots
    h.check("C a handle could be at each point", [d[:3] for d in dots] == [(0, 0, None), (0, 1, None), (0, 2, None)], dots)
    h.shot("C-handles")
    s["undo"] = len(t3.undo_names())
    dot = [d for d in dots if d[1] == 1][0]
    a = t3.pixel(dot[3])
    h.drag(a, a + QtCore.QPoint(10, -60), steps=12)


def c_check():
    obj = t3.curves()
    p = t3.points()
    h.check("C the handle is made", len(obj.SplineHandles) == 1, list(getattr(obj, "SplineHandles", [])))
    h.check("C one undo step", len(t3.undo_names()) == s["undo"] + 1 and t3.undo_names()[0] == "Tangent Handle",
            t3.undo_names()[:3])
    fit = [i for i, q in enumerate(p) if near(q, (14, -12, 10), 1e-6)]
    h.check("C the fit point stays", len(fit) == 1, p)
    end = p[int(obj.SplineHandles[0].split(":")[2])]
    e = spline_edge()
    d = e.tangentAt(e.Curve.parameter(V(14, -12, 10)))
    h.check("C the curve runs along the handle", d.cross(V(*end) - V(14, -12, 10)).Length < 1e-6, (d, end))
    h.check("C it was turned upwards", end[2] > 14, end)


def d_delete():
    h.check("D its end is picked", t3.layer().triad is not None)
    h.press(QtCore.Qt.Key_Delete)


def d_check():
    h.check("D no handle, the spline stays", not list(t3.curves().SplineHandles) and spline_edge() is not None)
    h.check("D its point went", len(t3.points()) == 6, t3.points())
    s["end"] = 5
    t3.click(*t3.points()[5])


def e_plane():
    tri = t3.layer().triad
    h.check("E the triad is on the end", tri is not None and tri.index == 5, tri and tri.index)
    s["before"] = t3.points()[5]
    s["undo"] = len(t3.undo_names())
    c = tri.planes.corners["XY"]
    mid = tuple(sum(q[i] for q in c) / 4.0 for i in range(3))
    h.drag(t3.pixel(mid), t3.pixel((mid[0] + 6, mid[1] - 5, mid[2])), steps=12)


def e_check():
    p, q = t3.points()[5], s["before"]
    h.check("E moved level", abs(p[2] - q[2]) < 1e-9 and abs(p[0] - q[0] - 6) < 0.4 and abs(p[1] - q[1] + 5) < 0.4, (p, q))
    h.check("E one undo step", len(t3.undo_names()) == s["undo"] + 1, t3.undo_names()[:3])
    st.keys("\t")


def e_type():
    tri = t3.layer().triad
    h.check("E Tab: X is next", tri.axis == "X", tri.axis)
    s["before"], s["start"] = t3.points()[5], tri.start
    st.keys("4\n")


def e_typed():
    p = t3.points()[5]
    want = (s["start"][0] + 4, s["start"][1], s["start"][2])
    h.check("E 4 along X from where it was picked", near(p, want), (p, want))
    h.check("E in the box", "X 4" in t3.layer().triad.box.text(), t3.layer().triad.box.text())
    st.esc()


def f_fix():
    si.menu_item("CONSTRAINTS", "Fix/Unfix")


def f_click():
    t3.click(*t3.points()[5])


def f_pick():
    h.check("F fixed", t3.cons()[-1] == "fix|p5", t3.cons())
    st.esc()
    t3.click(*t3.points()[5])


def f_type():
    s["before"] = t3.points()[5]
    s["undo"] = len(t3.undo_names())
    st.keys("7\n")


def f_check():
    from fission180 import commands

    h.check("F it stays", near(t3.points()[5], s["before"]), t3.points())
    h.check("F it says why", "hold this point" in commands._TOLD["msg"], commands._TOLD["msg"])
    h.check("F no undo step", len(t3.undo_names()) == s["undo"], t3.undo_names()[:2])
    st.esc()


def g_curves():
    h.press("l")


def g_a():
    t3.click_manipulator("XY")


def g_b():
    t3.click(0, 10, 0)


def g_c():
    t3.hover(t3.pixel((9, 10, 0)))
    st.keys("20\t0\n")


def g_d():
    h.check("G a sketch line on the plane", s["sk"].GeometryCount == 1, s["sk"].GeometryCount)
    h.check("G held as typed", [c.Type for c in s["sk"].Constraints].count("Distance") == 1,
            [c.Type for c in s["sk"].Constraints])
    t3.hover(t3.pixel((22, 12, 3)))
    st.keys("15\t\t90\n")


def g_done():
    st.enter()
    si.menu_item("MODIFY", "Fillet")


def g_corner():
    h.check("G up from its end", any(near(q, (20, 10, 15)) for q in t3.points()), t3.points())
    s["edges"] = len(t3.curves().Shape.Edges)
    t3.click(20, 10, 0)


def g_type():
    st.keys("4\n")


def g_check():
    obj = t3.curves()
    h.check("G the flat line is a 3D line now", s["sk"].GeometryCount == 0, s["sk"].GeometryCount)
    h.check("G two more curves", len(obj.Shape.Edges) == s["edges"] + 2, len(obj.Shape.Edges))
    p = t3.points()
    ends = [q for q in p if near(q, (16, 10, 0)) or near(q, (20, 10, 4))]
    h.check("G the arc touches 4 from the corner", len(ends) == 2, p)
    h.shot("G-flat-and-3d")
    st.esc()
    st.undo()


def g_undone():
    h.check("G Ctrl+Z: the sketch line is back", s["sk"].GeometryCount == 1 and len(
        t3.curves().Shape.Edges) == s["edges"], s["sk"].GeometryCount)


h.run(
    "sketch3d_shapes",
    si.watched(
        st.start_steps("Sketch3DShapes")
        + [
            setup, a_menu, a_from, a_plane, a_to, a_type, a_check, b_d, b_pick, b_place, b_check,
            c_spline, c_pick, c_drag, c_check, d_delete, d_check, e_plane, e_check, e_type, e_typed,
            f_fix, f_click, f_pick, f_type, f_check, g_curves, g_a, g_b, g_c, g_d, g_done,
            g_corner, g_type, g_check, g_undone,
        ]
    ),
    paced_by="state",
)
