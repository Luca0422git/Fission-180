# SPDX-License-Identifier: LGPL-2.1-or-later
"""A NEW parameter typed into the value boxes of FreeCAD's own Line, Rectangle and Circle
(known issue: "In the Line, Circle and Rectangle tools, a new parameter cannot be made in the
value box ("Width=5mm"; a name there must start with "=")"). Only real typing: every key goes
to the widget that has the keyboard, as a keyboard sends it.

Fusion: `Name=value` typed into a drawing tool's value box makes the user parameter and the
dimension uses it (Autodesk's lesson "Create parameter based sketches": L1=20 typed into the
rectangle's box). Fission 180's own tools (slots, polygons, arcs, 2-Point Circle) took it; the
boxes of FreeCAD's tools opened the text box for a name only on a letter that starts an
EXISTING parameter, so in a design without parameters the letters ran as tool keys.

A new design (no parameters), a sketch on XY.

  A  Line (L): a click, the pointer moved to the right; `L` typed: no parameter starts with
     L, yet the text box for a name opens over FreeCAD's length box (the Line tool still
     runs); `en=30mm` + Enter: a line 30 long, level (the inference still holds it), whose
     length dimension follows the new parameter Len (30 mm). Ctrl+Z takes the line with its
     dimension, a second Ctrl+Z the parameter; Ctrl+Y twice brings both back.
  B  2-Point Rectangle (R): a click on the line's end, `Wid=20` + Tab, `Hgt=Wid/2` + Enter:
     20 x 10, both dimensions follow the new parameters; Hgt keeps the formula Wid / 2; the
     corner clicked stays joined to the line's end (the parameter is made in an undo step of
     its own in the middle of the shape).
  C  Center Rectangle: a click, `Cw=16` + Tab, `Ch=8` + Enter: 16 x 8 about the click.
  D  Center Diameter Circle (C): a click, `Dia=12` + Enter: 12 across, following Dia; the
     next circle `=Dia + 3`: 15 across, following that formula.
  E  3-Point Rectangle (Fission 180's own tool): two clicks, `Deep=7` + Enter: 7 deep,
     following Deep.
  R  A value the box refuses makes no parameter (the parameter and its value are one step;
     `Len=0mm` left Len behind): Line, `Zero=0mm` + Enter: the text box stays, marked, says
     why; no parameter Zero; Esc, Esc. 2-Point Rectangle, `Rw=12` + Tab, `Rh=0` + Enter:
     refused, no Rh (Rw stays); `Rh=Rw/3` typed over it + Enter: 12 x 4, both dimensions
     follow Rw and Rh. Fission 180's own 2-Point Circle, `Zc=0` + Enter: refused, no Zc.
  F  Finish Sketch; MODIFY > Change Parameters lists Len, Wid, Hgt, Cw, Ch, Dia, Deep, Rw and Rh;
     Len typed 44 there: the line is 44 long; OK.
  G  Saved, closed and opened again: the parameters are there, the dimensions still follow
     them (Wid set to 26: the rectangle is 26 x 13).
"""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide6 import QtCore, QtTest, QtWidgets

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import sketch_tools_steps as st
from Fission180Tests.gui import widget_input as w

V = App.Vector
s = st.s
LENGTHS = ("Distance", "DistanceX", "DistanceY", "Radius", "Diameter")


def doc():
    return App.ActiveDocument


def sk():
    return st.sketch()


def names():
    return st.session().names


def params():
    """{name: (value in mm, unit, formula)} of the design's user parameters."""
    from fission180 import parameters

    return {
        r["name"]: (round(r["value"], 6), r["unit"], r["expression"])
        for r in parameters.user_rows(doc())
    }


def formulas(sketch=None):
    from fission180 import sketch_named_dimensions

    return sketch_named_dimensions.formulas(sketch or sk())


def bound_since():
    return sorted(f for i, f in formulas().items() if i >= s["cons"])


def type_chars(text):
    """One key after the other to whatever has the keyboard then (the text box that opens
    on the first letter takes the rest)."""
    for ch in text:
        target = QtWidgets.QApplication.focusWidget() or h.gl_widget()
        if ch == "\n":
            QtTest.QTest.keyClick(target, QtCore.Qt.Key_Return)
        elif ch == "\t":
            QtTest.QTest.keyClick(target, QtCore.Qt.Key_Tab)
        else:
            QtTest.QTest.keyClicks(target, ch)
        QtWidgets.QApplication.processEvents()
    h.settle()


def new_geo(kind):
    return [
        i
        for i, g in enumerate(sk().Geometry)
        if i >= s["geo"] and g.TypeId == kind and not sk().getConstruction(i)
    ]


def mark():
    s["geo"] = len(sk().Geometry)
    s["cons"] = len(sk().Constraints)


def end_tool():
    st.esc()
    st.esc()
    Gui.Selection.clearSelection()


def extent(indices):
    xs, ys = [], []
    for i in indices:
        g = sk().Geometry[i]
        xs += [g.StartPoint.x, g.EndPoint.x]
        ys += [g.StartPoint.y, g.EndPoint.y]
    if not xs:
        return None
    return (round(max(xs) - min(xs), 6), round(max(ys) - min(ys), 6))


def setup():
    h.check("a new design has no parameters", params() == {}, params())
    h.fit(iso=False)


# == A: Line ================================================================================
def a_line():
    mark()
    s["undo0"] = len(doc().UndoNames)
    h.press("l")


def a_first():
    st.click(V(-60, 30, 0))


def a_move():
    st.move(V(-25, 30.4, 0))
    h.settle()


def a_letter():
    focus = QtWidgets.QApplication.focusWidget()
    h.check(
        "A FreeCAD's length box has the keyboard",
        isinstance(focus, QtWidgets.QAbstractSpinBox),
        type(focus).__name__,
    )
    type_chars("L")


def a_box():
    from fission180 import recent

    box = names().box
    h.check(
        "A L (no parameter starts with it) opened the text box for a name",
        box is not None and box.isVisible(),
    )
    h.check(
        "A ...holding the letter typed", box is not None and box.text() == "L", box and box.text()
    )
    h.check("A ...and the Line tool still runs", si.drawing(), recent.running_tool())
    type_chars("en=30mm\n")


def a_drawn():
    h.check("A the text box closed", names().box is None)
    h.check(
        "A the parameter Len was made: 30 mm", params().get("Len") == (30.0, "mm", ""), params()
    )
    lines = new_geo("Part::GeomLineSegment")
    h.check("A one line was drawn", len(lines) == 1, lines)
    if lines:
        g = sk().Geometry[lines[0]]
        h.check("A ...30 long", abs(g.length() - 30) < 1e-6, g.length())
        h.check(
            "A ...from the point clicked",
            si.vnear(g.StartPoint, V(-60, 30, 0), 0.5) or si.vnear(g.EndPoint, V(-60, 30, 0), 0.5),
            (g.StartPoint, g.EndPoint),
        )
        h.check(
            "A ...level (the sketch's inference still holds it)",
            abs(g.StartPoint.y - g.EndPoint.y) < 1e-6,
            (g.StartPoint, g.EndPoint),
        )
        s["line"] = lines[0]
    h.check("A its length dimension follows Len", bound_since() == ["Len"], bound_since())
    end_tool()
    st.undo()


def a_undone():
    h.check("A Ctrl+Z took the line back", len(sk().Geometry) == s["geo"], len(sk().Geometry))
    h.check("A ...with its dimension", len(sk().Constraints) == s["cons"], len(sk().Constraints))
    h.check("A ...and kept the parameter", "Len" in params(), params())
    st.undo()


def a_undone2():
    h.check("A a second Ctrl+Z took the parameter", "Len" not in params(), params())
    h.check("A ...and the sketch is still open", h.in_sketch() is sk())
    st.redo()


def a_redone1():
    h.check("A Ctrl+Y brought the parameter back", "Len" in params(), params())
    st.redo()


def a_redone():
    lines = new_geo("Part::GeomLineSegment")
    h.check("A a second Ctrl+Y brought the line back", len(lines) == 1, lines)
    h.check("A ...still following Len", bound_since() == ["Len"], bound_since())


# == B: 2-Point Rectangle ==================================================================
def b_rect():
    mark()
    h.press("r")


def b_first():
    st.click(V(-30, 30, 0))  # the end of A's line


def b_move():
    st.move(V(-2, 12, 0))
    h.settle()


def b_wide():
    type_chars("Wid=20\t")


def b_high():
    h.check("B Tab took Wid=20 (no text box left)", names().box is None)
    h.check("B ...Wid was made: 20 mm", params().get("Wid") == (20.0, "mm", ""), params())
    type_chars("Hgt=Wid/2\n")


def b_drawn():
    lines = new_geo("Part::GeomLineSegment")
    h.check("B a rectangle was drawn", len(lines) == 4, lines)
    h.check("B ...20 wide and 10 high", extent(lines) == (20.0, 10.0), extent(lines))
    h.check(
        "B Hgt was made with its formula Wid / 2",
        params().get("Hgt") == (10.0, "mm", "Wid / 2"),
        params(),
    )
    h.check(
        "B both dimensions follow the new parameters",
        bound_since() == ["Hgt", "Wid"],
        bound_since(),
    )
    joined = [
        c
        for c in sk().Constraints[s["cons"] :]
        if c.Type == "Coincident"
        and {c.First, c.Second} & {s.get("line")}
        and {c.First, c.Second} & set(lines)
    ]
    h.check("B the corner clicked on the line's end is joined to it", len(joined) == 1, joined)
    s["rect"] = lines
    end_tool()


# == C: Center Rectangle ===================================================================
def c_rect():
    mark()
    si.menu_item("CREATE", "Center Rectangle")


def c_centre():
    st.click(V(30, -20, 0))


def c_move():
    st.move(V(40, -25, 0))
    h.settle()


def c_wide():
    type_chars("Cw=16\t")


def c_high():
    h.check("C Tab took Cw=16", names().box is None)
    type_chars("Ch=8\n")


def c_drawn():
    lines = new_geo("Part::GeomLineSegment")
    h.check("C a rectangle was drawn", len(lines) == 4, lines)
    h.check("C ...16 x 8", extent(lines) == (16.0, 8.0), extent(lines))
    got = params()
    h.check(
        "C Cw and Ch were made",
        got.get("Cw") == (16.0, "mm", "") and got.get("Ch") == (8.0, "mm", ""),
        got,
    )
    bound = bound_since()
    h.check(
        "C its dimensions follow them",
        len(bound) == 2 and any("Cw" in f for f in bound) and any("Ch" in f for f in bound),
        bound,
    )
    end_tool()


# == D: Center Diameter Circle =============================================================
def d_circle():
    mark()
    h.press("c")


def d_centre():
    st.click(V(30, 20, 0))


def d_move():
    st.move(V(41, 23, 0))
    h.settle()


def d_dia():
    type_chars("Dia=12\n")


def d_drawn():
    circles = new_geo("Part::GeomCircle")
    h.check("D one circle was drawn", len(circles) == 1, circles)
    if circles:
        r = sk().Geometry[circles[0]].Radius
        h.check("D ...12 across", abs(2 * r - 12) < 1e-6, 2 * r)
    h.check("D Dia was made: 12 mm", params().get("Dia") == (12.0, "mm", ""), params())
    bound = bound_since()
    h.check("D its dimension follows Dia", len(bound) == 1 and "Dia" in bound[0], bound)
    from fission180 import sketch_mode

    # (a new box can be made at the deleted one's address: kept, it counted as typed into)
    h.check("D the drawn circle's value box is forgotten", sketch_mode.current()._typed is None)
    mark()  # (the circle tool goes on: the next circle)


def d_centre2():
    st.click(V(60, 20, 0))


def d_move2():
    st.move(V(70, 24, 0))
    h.settle()


def d_formula():
    from fission180 import sketch_mode

    # What happened by chance (1 run in 5 passed, the hunt of 2026-12-21): this circle's value
    # box stands at the address of the first one's, deleted since, and Fission 180 took it for
    # the box "Dia=12" was typed into: the formula was dropped. Here it always does.
    session = sketch_mode.current()
    if session._typed is None:
        session._typed = QtWidgets.QApplication.focusWidget()
    # the mouse is nudged in the middle of the formula, and just before Enter: FreeCAD gives the
    # keyboard to its own box at every move, and the formula was thrown away
    type_chars("=Di")
    st.move(V(71, 25, 0))
    type_chars("a + 3")
    st.move(V(70, 24, 0))
    type_chars("\n")


def d_drawn2():
    circles = new_geo("Part::GeomCircle")
    h.check("D the next circle was drawn", len(circles) == 1, circles)
    if circles:
        r = sk().Geometry[circles[0]].Radius
        h.check("D ...15 across (=Dia + 3)", abs(2 * r - 15) < 1e-6, 2 * r)
    bound = bound_since()
    h.check("D ...and follows the formula", len(bound) == 1 and "Dia" in bound[0], bound)
    h.check("D no parameter was made by =Dia + 3", len(params()) == 6, sorted(params()))
    end_tool()


# == E: 3-Point Rectangle (Fission 180's own tool) =========================================
def e_tool():
    mark()
    si.menu_item("CREATE", "3-Point Rectangle")


def e_first():
    h.check("E 3-Point Rectangle runs", st.tool_title() == "3-Point Rectangle", st.tool_title())
    st.click(V(-60, -60, 0))


def e_second():
    st.click(V(-40, -60, 0))


def e_move():
    st.hover(V(-50, -66, 0))


def e_deep():
    type_chars("Deep=7\n")


def e_drawn():
    lines = new_geo("Part::GeomLineSegment")
    h.check("E a rectangle was drawn", len(lines) == 4, lines)
    h.check("E ...20 x 7", extent(lines) == (20.0, 7.0), extent(lines))
    h.check("E Deep was made: 7 mm", params().get("Deep") == (7.0, "mm", ""), params())
    bound = bound_since()
    h.check("E its depth follows Deep", any("Deep" in f for f in bound), bound)
    end_tool()
    st.sketch_ok("E")


# == R: a refused value makes no parameter ==================================================
def r_line():
    mark()
    h.press("l")


def r_first():
    st.click(V(0, -40, 0))


def r_move():
    st.move(V(20, -39.6, 0))
    h.settle()


def r_zero():
    type_chars("Zero=0mm\n")


def r_refused():
    box = names().box
    h.check("R Zero=0mm: the text box stays open", box is not None and box.isVisible())
    h.check("R ...marked", box is not None and bool(box.property("bad")))
    said = si.tooltip()
    h.check("R ...and says why", "more than 0" in said, said)
    h.check("R no parameter Zero was left behind", "Zero" not in params(), sorted(params()))
    h.check("R nothing was drawn", len(sk().Geometry) == s["geo"], len(sk().Geometry))
    if box is not None:
        QtTest.QTest.keyClick(box, QtCore.Qt.Key_Escape)
    h.settle()
    end_tool()


def r_rect():
    mark()
    h.press("r")


def r_rect_first():
    st.click(V(0, -50, 0))


def r_rect_move():
    st.move(V(15, -56, 0))
    h.settle()


def r_rect_wide():
    type_chars("Rw=12\t")


def r_rect_zero():
    h.check("R Rw=12 was taken", params().get("Rw") == (12.0, "mm", ""), params())
    type_chars("Rh=0\n")


def r_rect_refused():
    box = names().box
    h.check("R Rh=0: refused, the text box stays", box is not None and bool(box.property("bad")))
    h.check("R ...no parameter Rh", "Rh" not in params(), sorted(params()))
    h.check("R ...Rw stays", "Rw" in params(), sorted(params()))
    if box is not None:
        QtTest.QTest.keyClick(box, QtCore.Qt.Key_A, QtCore.Qt.ControlModifier)
    type_chars("Rh=Rw/3\n")


def r_rect_drawn():
    lines = new_geo("Part::GeomLineSegment")
    h.check("R the rectangle was drawn", len(lines) == 4, lines)
    h.check("R ...12 x 4", extent(lines) == (12.0, 4.0), extent(lines))
    h.check("R Rh was made with its formula", params().get("Rh") == (4.0, "mm", "Rw / 3"), params())
    h.check(
        "R both dimensions follow Rw and Rh (the refusal kept Rw's)",
        bound_since() == ["Rh", "Rw"],
        bound_since(),
    )
    end_tool()


def r_circle():
    mark()
    si.menu_item("CREATE", "2-Point Circle")


def r_circle_first():
    h.check("R 2-Point Circle runs", st.tool_title() == "2-Point Circle", st.tool_title())
    st.click(V(45, -50, 0))


def r_circle_move():
    st.hover(V(55, -50, 0))


def r_circle_zero():
    type_chars("Zc=0\n")


def r_circle_refused():
    tool = st.tool()
    h.check(
        "R Fission 180's own box keeps Zc=0 (refused)",
        tool is not None and tool.boxes.typing == "Zc=0",
        tool and tool.boxes.typing,
    )
    h.check("R ...no parameter Zc", "Zc" not in params(), sorted(params()))
    h.check("R ...nothing was drawn", len(sk().Geometry) == s["geo"], len(sk().Geometry))
    end_tool()
    st.sketch_ok("R")


# == F: the Parameters dialog ===============================================================
def dialog():
    from fission180 import parameters_ui

    d = parameters_ui.ParametersDialog.last
    return d if d is not None and d.isVisible() else None


def f_finish():
    s["sketch"] = sk()
    h.ribbon("Finish Sketch")


def f_open():
    si.menu_item("MODIFY", "Change Parameters")


f_open.done = lambda: dialog() is not None
f_open.done_what = "the Parameters dialog is open"


def f_type():
    d = dialog()
    listed = [d.user.item(r, 0).data(QtCore.Qt.UserRole) for r in range(d.user.rowCount())]
    h.check(
        "F the dialog lists the parameters typed in the value boxes",
        listed == ["Len", "Wid", "Hgt", "Cw", "Ch", "Dia", "Deep", "Rw", "Rh"],
        listed,
    )
    row = [r for r, name in enumerate(listed) if name == "Len"]
    if not row:
        return
    rect = d.user.visualItemRect(d.user.item(row[0], 2))
    d.window().activateWindow()
    w.double_click(d.user.viewport(), rect.center())
    editors = [e for e in d.user.findChildren(QtWidgets.QLineEdit) if e.isVisible()]
    h.check("F an editor opened for Len", bool(editors))
    if editors:
        QtTest.QTest.keyClick(editors[0], QtCore.Qt.Key_A, QtCore.Qt.ControlModifier)
        QtTest.QTest.keyClicks(editors[0], "44")
        QtTest.QTest.keyClick(editors[0], QtCore.Qt.Key_Return)


def f_check():
    d = dialog()
    h.check("F no complaint", d is not None and d.message.text() == "", d and d.message.text())
    g = s["sketch"].Geometry[s["line"]]
    h.check("F Len typed 44: the line is 44 long", abs(g.length() - 44) < 1e-6, g.length())
    w.click(
        [x for x in d.findChildren(QtWidgets.QPushButton) if x.text().replace("&", "") == "OK"][0]
    )


f_check.done = lambda: dialog() is None
f_check.done_what = "the Parameters dialog closed"


# == G: saved and opened again ==============================================================
def g_save():
    d = doc()
    s["path"] = os.path.join(tempfile.mkdtemp(prefix="fission180-value-params-"), "params.FCStd")
    d.saveAs(s["path"])
    App.closeDocument(d.Name)


def g_open():
    App.openDocument(s["path"])
    h.fit()


def g_opened():
    from fission180 import parameters

    d = doc()
    got = params()
    h.check(
        "G opened: the parameters are there",
        sorted(got) == sorted(["Len", "Wid", "Hgt", "Cw", "Ch", "Dia", "Deep", "Rw", "Rh"])
        and got["Len"][0] == 44.0
        and got["Hgt"][2] == "Wid / 2",
        got,
    )
    sketch = [o for o in d.Objects if o.TypeId == "Sketcher::SketchObject"][0]
    held = sorted(formulas(sketch).values())
    h.check(
        "G ...and the sketch's dimensions still follow them",
        all(any(n in f for f in held) for n in ("Len", "Wid", "Hgt", "Cw", "Ch", "Dia", "Deep")),
        held,
    )
    d.openTransaction("Change Parameters")
    parameters.set_user(d, "Wid", "26")
    d.commitTransaction()
    d.recompute()
    s["reopened"] = sketch


def g_follows():
    sketch = s["reopened"]
    xs, ys = [], []
    for i in s["rect"]:
        g = sketch.Geometry[i]
        xs += [g.StartPoint.x, g.EndPoint.x]
        ys += [g.StartPoint.y, g.EndPoint.y]
    size = (round(max(xs) - min(xs), 6), round(max(ys) - min(ys), 6))
    h.check("G Wid set to 26: the rectangle is 26 x 13 (Hgt = Wid / 2)", size == (26.0, 13.0), size)
    h.check("G the sketch is fine", "Invalid" not in sketch.State, sketch.State)


h.run(
    "sketch_value_new_params",
    st.start_steps("SketchValueNewParams")
    + [setup]
    + [a_line, a_first, a_move, a_letter, a_box, a_drawn, a_undone, a_undone2, a_redone1]
    + [a_redone]
    + [b_rect, b_first, b_move, b_wide, b_high, b_drawn]
    + [c_rect, c_centre, c_move, c_wide, c_high, c_drawn]
    + [d_circle, d_centre, d_move, d_dia, d_drawn, d_centre2, d_move2, d_formula, d_drawn2]
    + [e_tool, e_first, e_second, e_move, e_deep, e_drawn]
    + [r_line, r_first, r_move, r_zero, r_refused]
    + [r_rect, r_rect_first, r_rect_move, r_rect_wide, r_rect_zero, r_rect_refused, r_rect_drawn]
    + [r_circle, r_circle_first, r_circle_move, r_circle_zero, r_circle_refused]
    + [f_finish, f_open, f_type, f_check]
    + [g_save, g_open, g_opened, g_follows],
    paced_by="state",
)
