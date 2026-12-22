# SPDX-License-Identifier: LGPL-2.1-or-later
"""3D Sketch: the constraints, Fillet and the undo steps on 3D curves (gap G-63), real input
only. A block stands beside the curves: 30 x 20 x 10 at (40, 0, 0).

  A  CONSTRAINTS > Horizontal/Vertical, a click on a skew line: it runs along Z (nearest axis)
  B  Perpendicular, the first line then the second: the second turns, its start stays
  C  Parallel, the third line and the manipulator's XY square: it lies level; Ctrl+Z
  D  Coincident, the free end and the block's top face: the end is on it; the block made
     taller (parameters): the end follows
  E  a constraint that cannot be is refused, names what is in its way, leaves no undo step
  F  MODIFY > Fillet, the first corner, 3, Enter: an arc of radius 3, tangent to both lines
  G  a double-click on R3 mm: 5; Ctrl+Z twice: no fillet
  H  Tangent signs and the rest hide with Show Constraints, the dimensions with Show Dimensions
"""

import FreeCAD as App

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch3d_steps as t3
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import sketch_tools_steps as st

s = st.s
near = t3.near
V = App.Vector


def block():
    # before the sketch: what is made after it cannot be used in it
    doc = App.ActiveDocument
    doc.openTransaction("block")
    box = doc.addObject("Part::Box", "Block")
    box.Length, box.Width, box.Height = 30, 20, 10
    box.Placement.Base = V(40, 0, 0)
    doc.commitTransaction()
    doc.recompute()
    s["box"] = box


def setup():
    t3.look(110.0, V(28, 0, 12))
    t3.three_d_on()


def curves_in():
    # up (a little skew), across, on and down
    t3.drawn([((0, 0, 0), (1, 0, 20)), ((1, 0, 20), (18, 3, 23)), ((18, 3, 23), (34, 9, 18))])


def a_menu():
    s["undo"] = len(t3.undo_names())
    si.menu_item("CONSTRAINTS", "Horizontal/Vertical")


def a_click():
    h.check("A the tool that picks in space", type(st.tool()).__name__ == "Along3D", st.tool())
    t3.click(*t3.middle(t3.points()[0], t3.points()[1]))


def a_check():
    h.check("A it runs along Z", t3.cons() == ["parallel|l0,Z"], t3.cons())
    p = t3.points()
    h.check("A straight up from the origin", near(p[1][:2], (0, 0)) and p[1][2] > 19, p)
    h.check("A one undo step", len(t3.undo_names()) == s["undo"] + 1, t3.undo_names()[:3])
    st.esc()


def b_menu():
    si.menu_item("CONSTRAINTS", "Perpendicular")


def b_first():
    t3.click(0, 0, 10)


def b_second():
    s["corner"] = t3.points()[1]
    t3.click(*t3.middle(t3.points()[1], t3.points()[2]))


def b_check():
    p = t3.points()
    h.check("B square to each other", abs(p[2][2] - p[1][2]) < 1e-6, p)
    h.check("B the corner stayed", near(p[1], s["corner"]), p)
    h.shot("B-perpendicular")
    st.esc()


def c_menu():
    si.menu_item("CONSTRAINTS", "Parallel")


def c_first():
    t3.click(*t3.middle(t3.points()[2], t3.points()[3]))


def c_plane():
    h.check("C the planes to pick show", bool(st.tool().manipulator.corners))
    t3.click_manipulator("XY")


def c_check():
    p = t3.points()
    h.check("C parallel to the XY plane", t3.cons()[-1] == "parallel|l2,XY", t3.cons())
    h.check("C it lies level", abs(p[3][2] - p[2][2]) < 1e-6, p)
    st.undo()


def c_undone():
    h.check("C Ctrl+Z", len(t3.cons()) == 2, t3.cons())
    st.esc()


def d_menu():
    si.menu_item("CONSTRAINTS", "Coincident")


def d_point():
    t3.click(*t3.points()[3])


def d_face():
    t3.click(58, 6, 10)


def d_check():
    p = t3.points()
    h.check("D the end is on the top face", abs(p[3][2] - 10) < 1e-6, (p, t3.cons()))
    h.check("D linked to the block", t3.cons()[-1] == "coincident|p3,m0", t3.cons())
    st.esc()
    s["box"].Height = 16
    App.ActiveDocument.recompute()
    h.check("D it follows the block", abs(t3.points()[3][2] - 16) < 1e-6, t3.points())
    h.shot("D-on-face")


def e_menu():
    s["undo"] = len(t3.undo_names())
    s["cons"] = t3.cons()
    si.menu_item("CONSTRAINTS", "Parallel")


def e_first():
    t3.click(0, 0, 10)


def e_second():
    t3.click(*t3.middle(t3.points()[1], t3.points()[2]))


def e_check():
    said = st.tool().hint_text()
    h.check("E refused, and says why", "not added" in said and "Perpendicular" in said, said)
    h.check("E what is in the way is lit", 1 in t3.layer().marks.lit, t3.layer().marks.lit)
    h.check("E nothing left behind", t3.cons() == s["cons"] and len(t3.undo_names()) == s["undo"],
            (t3.cons(), t3.undo_names()[:2]))
    st.esc()


def f_menu():
    si.menu_item("MODIFY", "Fillet")


def f_corner():
    h.check("F the Fillet that picks in space", type(st.tool()).__name__ == "Fillet3D", st.tool())
    t3.click(*t3.points()[1])


def f_type():
    h.check("F the corner is taken", st.tool().corner is not None)
    s["undo"] = len(t3.undo_names())
    st.keys("3\n")


def f_check():
    obj = t3.curves()
    p = t3.points()
    arcs = list(getattr(obj, "Arcs", []))
    h.check("F an arc", len(arcs) == 1 and len(obj.Shape.Edges) == 4, arcs)
    if not arcs:
        return
    a, m, b = (p[int(i)] for i in arcs[0].split(","))
    h.check("F it starts 3 below the corner", near(a, (0, 0, s["corner"][2] - 3)), (a, s["corner"]))
    h.check("F it ends 3 along the other line", abs((V(*b) - V(*s["corner"])).Length - 3) < 1e-6, b)
    h.check("F Radius1 = 3", t3.value("Radius1") == 3, t3.cons())
    h.check("F one undo step", len(t3.undo_names()) == s["undo"] + 1, t3.undo_names()[:3])
    h.shot("F-fillet")
    st.esc()


def radius_number():
    return [n for n, c in enumerate(t3.cons()) if c.startswith("radius")][0]


def g_open():
    si.double_click_widget(h.gl_widget(), t3.mark_pixel(radius_number()))


def g_type():
    st.keys("5\n")


def g_check():
    p = t3.points()
    a = p[int(t3.curves().Arcs[0].split(",")[0])]
    h.check("G 5 typed: it starts 5 below the corner", near(a, (0, 0, s["corner"][2] - 5)), a)
    s["signs"] = len(t3.layer().marks.spots)


def h_hide():
    si.palette_click("Fission180Palette_constraints")


def h_hidden():
    t3.layer().marks.update()
    kinds = {kind for _n, kind, _p, _w in t3.layer().marks.spots}
    h.check("H only the dimension is left", kinds == {"text"}, t3.layer().marks.spots)
    si.palette_click("Fission180Palette_dimensions")


def h_none():
    t3.layer().marks.update()
    h.check("H nothing", not t3.layer().marks.spots, t3.layer().marks.spots)
    si.palette_click("Fission180Palette_dimensions")
    si.palette_click("Fission180Palette_constraints")


def h_back():
    t3.layer().marks.update()
    h.check("H shown again", len(t3.layer().marks.spots) == s["signs"], t3.layer().marks.spots)
    st.undo()


def g_undo():
    st.undo()


def g_undone():
    h.check("G two Ctrl+Z: no fillet", len(t3.curves().Shape.Edges) == 3 and t3.cons() == s["cons"],
            t3.cons())


h.run(
    "sketch3d_constraints",
    si.watched(
        st.start_steps("Sketch3DConstraints")[:1]
        + [block]
        + st.start_steps("Sketch3DConstraints")[1:]
        + [
            setup, curves_in, a_menu, a_click, a_check, b_menu, b_first, b_second, b_check,
            c_menu, c_first, c_plane, c_check, c_undone, d_menu, d_point, d_face, d_check,
            e_menu, e_first, e_second, e_check, f_menu, f_corner, f_type, f_check,
            g_open, g_type, g_check, h_hide, h_hidden, h_none, h_back, g_undo, g_undone,
        ]
    ),
    paced_by="state",
)
