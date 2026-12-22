# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a person types in a sketch's value boxes, also the inch mark and what they paste
(the bug hunt of 2026-12-21). Two corners of two lines, at (10, 10) and (60, 10).

A  Fillet, the first corner, 1/8" typed in a millimetre design: 3.175 mm. The box did not
   take the " key: 1/8 became an eighth of a millimetre, without a word.
B  Fillet, the second corner, Ctrl+V with "4.5 mm" copied: 4.5 mm. Text that is no value
   (several lines, words) is not pasted in.
C  The dimension box of a 1234.5678 mm dimension shows all its digits (it showed 1234.57 mm:
   a person who changed one digit lost the rest).
D  An inch design's Text: its Height shows inches, 0.5 typed is half an inch (it was half a
   millimetre).
E  A 2-Point Rectangle in that inch design (FreeCAD's own boxes): 1 1/2, Tab, 3/4, Enter: 1.5 x
   0.75 in. The box dropped "1 1/2" without a word, and the height typed next became the
   width. Then "7 5" and Tab: refused with the reason, the same box stays; 2 in, Tab, 1, Enter.
   The same with a click in the view instead of Enter ("1 1/2" and a click drew 1 in): "7 5" and
   a click draws nothing.
"""

import FreeCAD as App
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import sketch_tools_steps as st
from Fission180Tests.gui import text_input as ti

V = App.Vector
s = st.s


def corners():
    import Part
    import Sketcher

    sk = st.sketch()
    for x in (10.0, 60.0):
        a = sk.addGeometry(Part.LineSegment(V(x, 10, 0), V(x + 40, 10, 0)))
        b = sk.addGeometry(Part.LineSegment(V(x, 10, 0), V(x, 40, 0)))
        sk.addConstraint(Sketcher.Constraint("Coincident", a, 1, b, 1))
    App.ActiveDocument.recompute()
    s["n"] = len(sk.Geometry)
    h.fit(iso=False)


def arcs():
    found = st.sketch().Geometry[s["n"] :]
    return [g.Radius for g in found if g.TypeId == "Part::GeomArcOfCircle"]


def fillet():
    si.menu_item("MODIFY", "Fillet")


def a_corner():
    st.click(V(10, 10, 0))


def a_size():
    st.hover(V(16, 16, 0))


def a_type():
    st.keys('1/8"')
    h.check("A the box holds what was typed", st.tool().boxes.typing == '1/8"',
            st.tool().boxes.typing)
    st.enter()


def a_made():
    got = arcs()
    h.check("A 1/8 inch", len(got) == 1 and st.near(got[0], 3.175), got)
    s["n"] = len(st.sketch().Geometry)


def b_corner():
    st.click(V(60, 10, 0))


def b_size():
    st.hover(V(66, 16, 0))


def paste(text):
    QtWidgets.QApplication.clipboard().setText(text)
    h.press("v", QtCore.Qt.ControlModifier)


def b_paste():
    for text in ("two words here", "3\n4\n5"):
        paste(text)
        h.check("B %r is not pasted in" % text, st.tool().boxes.typing is None,
                st.tool().boxes.typing)
    paste(" 4.5 mm ")
    h.check("B 4.5 mm is", st.tool().boxes.typing == "4.5 mm", st.tool().boxes.typing)
    st.enter()


def b_made():
    got = arcs()
    h.check("B 4.5 mm", len(got) == 1 and st.near(got[0], 4.5), got)


def c_open():
    import Part
    import Sketcher

    sk = st.sketch()
    line = sk.addGeometry(Part.LineSegment(V(0, -30, 0), V(1234.5678, -30, 0)))
    index = sk.addConstraint(Sketcher.Constraint("Distance", line, 1234.5678))
    st.session().edit_dimension(index)


def c_digits():
    editor = st.session().editor
    text = editor.edit.text() if editor is not None else None
    h.check("C every digit is shown", text == "1234.5678 mm", text)
    st.esc()


def d_open():
    from fission180 import design_units

    design_units.set_units(App.ActiveDocument, 3)
    ti.open_text_tool()


def d_first():
    ti.click_sketch(st.sketch(), 5, 45)


def d_second():
    ti.click_sketch(st.sketch(), 65, 65)


def d_height():
    d = ti.dialog()
    if not h.check("D the Text dialog", d is not None):
        return
    h.check("D the Height shows inches", d.height.text().endswith(" in"), d.height.text())
    shown = d.spec["height"]
    ti.type_text("Hi")
    d._collect()
    h.check("D left alone, it stays exactly as it was", d.spec["height"] == shown,
            (d.spec["height"], shown))
    ti.type_field(d.height, "0.5")
    d._collect()
    h.check("D 0.5 is half an inch", st.near(d.spec["height"], 12.7), d.spec["height"])
    ti.type_field(d.height, "10 mm")
    d._collect()
    h.check("D 10 mm is 10 mm", st.near(d.spec["height"], 10.0), d.spec["height"])
    d.reject()


def e_tool():
    st.hover(V(-60, -40, 0))
    h.ribbon("2-Point Rectangle")


def e_first():
    cam = h.view().getCameraNode()
    cam.height.setValue(300.0)
    s["y"] = s.get("y", -20) - 40  # (each one below the one before)
    st.click(V(-60, s["y"], 0))
    s["n"] = len(st.sketch().Geometry)


def e_type(texts, click=False):
    def step():
        st.hover(V(-40, s["y"] + 12, 0))
        for text in texts[:-1]:
            st.keys(text)
            si.key(QtCore.Qt.Key_Tab)
        st.keys(texts[-1])
        if click:  # (a click in the view ends it too)
            st.click(V(-25, s["y"] + 20, 0))
        else:
            si.key(QtCore.Qt.Key_Return)

    step.__name__ = "e_%s_%d" % ("click" if click else "type", len(texts))
    return step


def e_refused():
    """"7 5" and a click: nothing is drawn, the tool and the box stay; 2 in and Enter then."""
    st.hover(V(-40, s["y"] + 12, 0))
    st.keys("7 5")
    st.click(V(-25, s["y"] + 20, 0))
    h.check("E 7 5 and a click draw nothing", len(st.sketch().Geometry) == s["n"], len(st.sketch().Geometry))
    st.keys("2 in")
    si.key(QtCore.Qt.Key_Tab)
    st.keys("1")
    si.key(QtCore.Qt.Key_Return)


def e_sizes(width, height):
    def step():
        lines = st.sketch().Geometry[s["n"] :]
        got = sorted(round(g.length() / 25.4, 6) for g in lines[:4])
        if height is None:  # (only the width was typed)
            h.check("E %s in wide" % width, got.count(width) == 2, got)
        else:
            h.check("E %s x %s in" % (width, height), got == sorted([width, height] * 2), got)
        st.esc()
        st.esc()

    step.__name__ = "e_made_%s" % str(width).replace(".", "_")
    return step


h.run(
    "sketch_value_signs_paste",
    st.start_steps("ValueSigns")
    + [corners, fillet, a_corner, a_size, a_type, a_made]
    + [fillet, b_corner, b_size, b_paste, b_made]
    + [c_open, c_digits, d_open, d_first, d_second, d_height]
    + [e_tool, e_first, e_type(["1 1/2", "3/4"]), e_sizes(1.5, 0.75)]
    + [e_tool, e_first, e_type(["7 5", "2 in", "1"]), e_sizes(2.0, 1.0)]
    + [e_tool, e_first, e_type(["1 1/2"], click=True), e_sizes(1.5, None)]
    + [e_tool, e_first, e_type(["1 1/2", "3/4"], click=True), e_sizes(1.5, 0.75)]
    + [e_tool, e_first, e_refused, e_sizes(2.0, 1.0)],
    paced_by="state",
)
