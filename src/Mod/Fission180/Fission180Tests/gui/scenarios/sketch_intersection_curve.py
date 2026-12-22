# SPDX-License-Identifier: LGPL-2.1-or-later
"""CREATE > Project / Include > Intersection Curve (Fusion), with real clicks and keys.

A side view (a line on XZ from the origin to x 20, z 10) and a top view (a line on XY from the
origin to x 20, y 20) of one straight wire. A third sketch is opened on YZ and the view turned to
the corner.

  A  The command; a click on the side view's line; Enter; a click on it again is refused (one
     sketch for both); a click on the top view's line: the curve is drawn, 1 in the panel.
     Esc: nothing left, no undo step.
  B  The same with OK clicked: the sketch keeps "Intersection Curves": from the origin to
     (20, 20, 10), 30 long. Ctrl+Z takes it, Ctrl+Y brings it back.
  C  Finish Sketch; the top view's line pulled to y 40: the curve ends at (20, 40, 10).
  D  Double-clicked in the browser: the sketch opens and the panel has 1 and 1 picked. The top
     view's line clicked (out), its second line (y 5) clicked: OK: it is changed, one object still.
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide6 import QtCore, QtTest, QtWidgets

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import plane_input as pl
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import sketch_tools_steps as st

V = App.Vector
s = st.s


def doc():
    return App.ActiveDocument


def panel(name):
    for w in Gui.getMainWindow().findChildren(QtWidgets.QWidget, "Fission180Intersection" + name):
        if w.isVisible():
            return w
    return None


def kept():
    from fission180 import sketch_intersection

    return [o for o in doc().Objects if sketch_intersection.is_intersection(o)]


def ends(obj):
    return sorted(tuple(round(c, 6) for c in v.Point) for e in obj.Shape.Edges for v in e.Vertexes)


def setup():
    import Part

    from fission180 import commands, sketch_ui

    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("IntersectionCurve")
    body = commands.ensure_body()
    planes = sketch_ui.origin_planes(body)
    side = sketch_ui.create_sketch(body, (planes["XZ_Plane"], ""))
    top = sketch_ui.create_sketch(body, (planes["XY_Plane"], ""))
    side.addGeometry(Part.LineSegment(V(0, 0, 0), V(20, 10, 0)), False)
    top.addGeometry(Part.LineSegment(V(0, 0, 0), V(20, 20, 0)), False)
    top.addGeometry(Part.LineSegment(V(0, 5, 0), V(20, 5, 0)), False)
    doc().recompute()
    commands.leave_edit()
    s["side"], s["top"] = side, top
    for sk in (side, top):
        sk.ViewObject.Visibility = True
    h.fit()


def create_sketch():
    h.ribbon("Create Sketch")


def pick_plane():
    pl.click_square("YZ_Plane")


pick_plane.done = lambda: h.in_sketch() is not None


def turn_view():
    s["sk"] = h.in_sketch()
    h.check("a sketch on YZ is open", s["sk"] is not None)
    for sk in (s["side"], s["top"]):
        h.check("%s still shows" % sk.Label, sk.ViewObject.Visibility)
    Gui.ActiveDocument.ActiveView.viewIsometric()
    h.fit()
    s["steps"] = list(doc().UndoNames)


def start():
    si.menu_item("CREATE", "Intersection Curve")


start.done = lambda: panel("OK") is not None
start.done_what = "the Intersection Curve panel is open"


def click_side():
    h.click_edge(V(12, 0, 6))


def click_top():
    h.click_edge(V(12, 12, 0))


def next_step():
    h.check(
        "the side view's line is picked",
        panel("First").text().endswith("1 selected"),
        panel("First").text(),
    )
    h.check("OK waits", not panel("OK").isEnabled())
    h.gl_widget().setFocus()
    st.enter()


def a_refused():
    h.check(
        "A one sketch for both is refused",
        "another sketch" in st.tool().hint_text(),
        st.tool().hint_text(),
    )
    h.check(
        "A nothing was taken", panel("Second").text().endswith("Select"), panel("Second").text()
    )


def a_shown():
    h.check("A the curve is drawn", st.tool().preview_count == 1, st.tool().preview_count)
    h.check("A the panel says so", "1 curve" in panel("Hint").text(), panel("Hint").text())
    h.check("A nothing is in the design yet", not kept())
    h.shot("a-preview")
    h.gl_widget().setFocus()
    st.esc()


def a_cancelled():
    h.check("A Esc closes it", panel("OK") is None)
    h.check("A nothing left", not kept())
    h.check("A no undo step", list(doc().UndoNames) == s["steps"], doc().UndoNames)


def ok():
    box = panel("OK")
    h.check("OK can be clicked", box is not None and box.isEnabled())
    h.pointer_to(box, box.rect().center())
    QtTest.QTest.mouseClick(box, QtCore.Qt.LeftButton)


def b_kept():
    found = kept()
    h.check("B kept in the sketch", len(found) == 1, found)
    if found:
        s["name"] = found[0].Name
        h.check(
            "B from the origin to (20, 20, 10)",
            ends(found[0]) == [(0, 0, 0), (20, 20, 10)],
            ends(found[0]),
        )
        h.check("B it belongs to the open sketch", found[0].Fission180Sketch is s["sk"])
    h.check("B the panel is gone", panel("OK") is None)
    h.shot("b-kept")
    st.undo()


def b_undone():
    h.check("B Ctrl+Z takes it", not kept())
    st.redo()


def b_redone():
    h.check("B Ctrl+Y brings it back", len(kept()) == 1)
    h.ribbon("Finish Sketch")


b_redone.done = lambda: h.in_sketch() is None


def c_change():
    s["top"].moveGeometry(0, 2, V(20, 40, 0), False)
    doc().recompute()
    h.check(
        "C it follows the top view", ends(kept()[0]) == [(0, 0, 0), (20, 40, 10)], ends(kept()[0])
    )
    s["top"].moveGeometry(0, 2, V(20, 20, 0), False)
    doc().recompute()
    h.fit()


def d_open():
    si.browser_double_click("Intersection Curves")


d_open.done = lambda: panel("OK") is not None
d_open.done_what = "the sketch and the Intersection Curve panel are open"


def d_values():
    h.check("D its sketch is open", h.in_sketch() is s["sk"])
    h.check(
        "D 1 and 1 picked",
        panel("First").text().endswith("1 selected")
        and panel("Second").text().endswith("1 selected"),
        (panel("First").text(), panel("Second").text()),
    )
    h.check("D its curve is drawn", st.tool().preview_count == 1)
    Gui.ActiveDocument.ActiveView.viewIsometric()
    h.fit()


def d_other_line():
    h.check(
        "D the first line is out", panel("Second").text().endswith("Select"), panel("Second").text()
    )
    h.click_edge(V(12, 5, 0))


def d_changed():
    found = kept()
    h.check("D still one object", len(found) == 1 and found[0].Name == s["name"], found)
    h.check(
        "D its curve is the other one", ends(found[0]) == [(0, 5, 0), (20, 5, 10)], ends(found[0])
    )
    h.ribbon("Finish Sketch")


d_changed.done = lambda: h.in_sketch() is None

h.run(
    "sketch_intersection_curve",
    [
        setup,
        create_sketch,
        pick_plane,
        turn_view,
        start,
        click_side,
        next_step,
        click_side,
        a_refused,
        click_top,
        a_shown,
        a_cancelled,
        start,
        click_side,
        next_step,
        click_top,
        ok,
        b_kept,
        b_undone,
        b_redone,
        c_change,
        d_open,
        d_values,
        click_top,
        d_other_line,
        ok,
        d_changed,
    ],
    paced_by="state",
)
