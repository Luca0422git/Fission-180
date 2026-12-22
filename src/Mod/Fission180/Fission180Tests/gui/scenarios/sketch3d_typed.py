# SPDX-License-Identifier: LGPL-2.1-or-later
"""3D Sketch: typed length and angles, and dimensions that drive 3D lines (gap G-63), real
input only.

  A  L from the origin; 20, Tab, Tab, 90, Enter: a line 20 straight up, held by Parallel to Z and
     a Length; 15, Tab, 0, Enter: along X from its end; Enter ends. One undo step per line
  B  D on the first line, an empty spot: the typed Length sets that size already, so
     the new one only shows it, in brackets, and no box opens
  C  a double-click on the second line's dimension opens its box: 25, Enter: the end moves
  D  Ctrl+Z, Ctrl+Y
  E  `Reach = 18` typed there: the parameter is made and drives the line
  F  L from the second line's end, free; D on that line and the second one, an empty spot: the
     angle between them; 120, Enter
  G  0 and "abc" are refused with a reason; Esc leaves the value
  H  a click on a dimension's text, Delete: it is gone; Ctrl+Z
  I  Finish Sketch, open it again from the timeline: everything is there, the box opens
"""

import math

import FreeCAD as App

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch3d_steps as t3
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import sketch_tools_steps as st

s = st.s
near = t3.near


def number(prop):
    """The number of the constraint whose dimension is `prop`."""
    from fission180 import sketch3d_constrain as con

    for n, c in enumerate(con.constraints(t3.curves())):
        if c.name == prop:
            return n
    h.check("there is a dimension %s" % prop, False, t3.cons())
    return 0


def editor():
    sess = st.session()
    return sess.editor if sess is not None else None


def a_line():
    h.press("l")


def a_origin():
    h.check("A L runs the 3D Line", st.tool_title() == "3D Line", st.tool_title())
    t3.click(0, 0, 0)


def a_type():
    s["undo"] = len(t3.undo_names())
    t3.hover(t3.pixel((6, 3, 0)))
    h.check(
        "A the boxes: length, angle, rise",
        [f.name for f in st.tool().boxes.fields] == ["length", "angle", "rise"],
    )
    st.keys("20\t\t90\n")


def a_second():
    h.check("A 20 straight up", near(t3.points()[1], (0, 0, 20)), t3.points())
    h.check(
        "A held as typed",
        t3.cons() == ["parallel|l0,Z", "length|p0,p1|Length1"] and t3.value("Length1") == 20,
        t3.cons(),
    )
    h.check("A one undo step", len(t3.undo_names()) == s["undo"] + 1, t3.undo_names()[:3])
    t3.hover(t3.pixel((8, 4, 20)))
    st.keys("15\t0\n")


def a_enter():
    h.check("A 15 along X at that height", near(t3.points()[2], (15, 0, 20)), t3.points())
    h.shot("A-typed")
    st.enter()


def b_d():
    palette = st.session().palette
    palette._refresh_freedom()
    h.check("A the palette: nothing left", palette.freedom.text() == "Fully constrained",
            palette.freedom.text())
    h.check("A Enter ended the tool", st.tool() is None, st.tool_title())
    h.press("d")


def b_pick():
    h.check("B D picks in space", type(st.tool()).__name__ == "Dimension3D", st.tool())
    t3.click(0, 0, 10)


def b_place():
    items = st.tool().items
    h.check("B the 3D line is picked", [i.ref for i in items] == ["l0"], items)
    t3.click(-9, 0, 8)


def b_check():
    c = t3.cons()[-1]
    h.check("B a size set already is only shown", c.endswith("|driven"), t3.cons())
    h.check("B no box for it", editor() is None)
    st.undo()


def b_esc():
    h.check("B Ctrl+Z takes it back", len(t3.cons()) == 4, t3.cons())
    st.esc()


def c_double():
    si.double_click_widget(h.gl_widget(), t3.mark_pixel(number("Length2")))


def c_type():
    h.check("C the box shows 15 mm", editor() is not None and editor().edit.text().startswith("15"),
            editor() and editor().edit.text())
    s["undo"] = len(t3.undo_names())
    h.shot("C-box")
    st.keys("25\n")


def c_check():
    h.check("C the end moved", near(t3.points()[2], (25, 0, 20)), t3.points())
    h.check("C the rest stayed", near(t3.points()[1], (0, 0, 20)), t3.points())
    names = t3.undo_names()
    h.check("C one step", len(names) == s["undo"] + 1 and names[0] == "Edit Dimension", names[:3])
    st.undo()


def d_undone():
    h.check("D Ctrl+Z", near(t3.points()[2], (15, 0, 20)) and t3.value("Length2") == 15, t3.points())
    st.redo()


def d_redone():
    h.check("D Ctrl+Y", near(t3.points()[2], (25, 0, 20)) and t3.value("Length2") == 25, t3.points())
    si.double_click_widget(h.gl_widget(), t3.mark_pixel(number("Length2")))


def e_type():
    st.keys("Reach = 18\n")


def e_check():
    from fission180 import parameters

    doc = App.ActiveDocument
    h.check("E Reach was made", "Reach" in parameters.user_names(doc), parameters.user_names(doc))
    h.check("E and drives the line", near(t3.points()[2], (18, 0, 20)), t3.points())
    parameters.set_user(doc, "Reach", "15")
    doc.recompute()
    h.check("E it follows Reach", near(t3.points()[2], (15, 0, 20)), t3.points())
    h.press("l")


def f_from():
    t3.click(15, 0, 20)


def f_to():
    t3.click(22, -9, 20)


def f_enter():
    h.check("F a third line", len(t3.curves().Lines) == 6, list(t3.curves().Lines))
    h.check("F nothing typed: nothing holds it", len(t3.cons()) == 4, t3.cons())
    palette = st.session().palette
    palette._refresh_freedom()
    h.check("F the palette: its end is free", palette.freedom.text() == "3 left to define",
            palette.freedom.text())
    st.enter()


def f_d():
    h.press("d")


def f_one():
    t3.click(*t3.middle(t3.points()[2], t3.points()[3]))


def f_two():
    t3.click(7, 0, 20)


def f_place():
    h.check("F two lines picked", [i.ref for i in st.tool().items] == ["l2", "l1"], st.tool().items)
    t3.click(14, -8, 20)


def f_type():
    h.check("F its box is open", editor() is not None)
    st.keys("120\n")


def f_check():
    p = t3.points()
    a, b = (App.Vector(*p[i]) - App.Vector(*p[2]) for i in (1, 3))
    h.check("F 120 deg between them", abs(math.degrees(a.getAngle(b)) - 120) < 1e-6, p)
    h.check("F the held lines did not move", near(p[2], (15, 0, 20)), p)
    h.shot("F-angle")
    st.esc()


def g_open():
    h.check("F Esc ends D", st.tool() is None, st.tool_title())
    si.double_click_widget(h.gl_widget(), t3.mark_pixel(number("Angle1")))


def g_zero():
    st.keys("0\n")


def g_words():
    h.check("G 0 is refused, saying why", "more than 0" in editor().reason(), editor().reason())
    editor().edit.selectAll()
    st.keys("abc\n")


def g_esc():
    h.check("G abc is refused", bool(editor().reason()) and "abc" in editor().reason(), editor().reason())
    st.esc()


def g_check():
    h.check("G the value stays", editor() is None and abs(t3.value("Angle1") - 120) < 1e-9)
    t3.click_pos(t3.mark_pixel(number("Angle1")))


def h_delete():
    h.check("H the dimension is picked", layer_pick() == number("Angle1"), layer_pick())
    s["count"] = len(t3.cons())
    h.press(h.QtCore.Qt.Key_Delete)


def layer_pick():
    return t3.layer().marks.picked


def h_gone():
    h.check("H it is gone", len(t3.cons()) == s["count"] - 1, t3.cons())
    h.check("H its value too", t3.value("Angle1") is None)
    h.check("H the curves stay", len(t3.curves().Lines) == 6)
    st.undo()


def h_back():
    h.check("H Ctrl+Z brings it back", len(t3.cons()) == s["count"] and t3.value("Angle1") == 120)
    h.ribbon("Finish Sketch")


def i_open():
    h.check("I finished", h.in_sketch() is None)
    si.timeline_double_click("Sketch 1")


def i_double():
    h.check("I open again, 3D Sketch on", t3.layer() is not None and t3.layer().on)
    h.check("I the dimensions are drawn", len(t3.layer().marks.spots) == len(t3.cons()),
            t3.layer().marks.spots)
    si.double_click_widget(h.gl_widget(), t3.mark_pixel(number("Length1")))


def i_type():
    st.keys("30\n")


def i_check():
    h.check("I still driven", near(t3.points()[1], (0, 0, 30)), t3.points())
    h.check("I the next line went up with it", near(t3.points()[2], (15, 0, 30)), t3.points())


h.run(
    "sketch3d_typed",
    si.watched(
        st.start_steps("Sketch3DTyped")
        + [
            t3.look, t3.three_d_on, a_line, a_origin, a_type, a_second, a_enter,
            b_d, b_pick, b_place, b_check, b_esc, c_double, c_type, c_check, d_undone, d_redone,
            e_type, e_check, f_from, f_to, f_enter, f_d, f_one, f_two, f_place, f_type, f_check,
            g_open, g_zero, g_words, g_esc, g_check, h_delete, h_gone, h_back,
            i_open, i_double, i_type, i_check,
        ]
    ),
    paced_by="state",
)
