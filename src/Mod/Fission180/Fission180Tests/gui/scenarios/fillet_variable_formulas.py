# SPDX-License-Identifier: LGPL-2.1-or-later
"""A Variable fillet's start radius, radius point and its position take parameters (gap G-25), only
real input. A box 40 x 30 x 20 with r = 3 mm and place = 0.5: Fillet, Variable, the top front edge,
Start Radius r / 2, a point: radius r + 1 at place. OK; the parameter changes: the round follows. The
step opens again with the formulas; a second point before the first keeps them on their point; the
point taken away takes its formula along; an unknown name is explained and OK waits; Cancel."""

import FreeCAD as App
from PySide import QtCore
from PySide6 import QtTest

from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import extrudeface_steps as x
from Fission180Tests.gui import fillet2_steps as f2
from Fission180Tests.gui import harness as h

V = App.Vector
s = {}


def across(at):
    """The radius of the round on the top front edge at x."""
    shape = h.body().Shape
    cut = shape.slice(V(1, 0, 0), at)
    return 20 - max(v.Point.z for w in cut for v in w.Vertexes if abs(v.Point.y) < 1e-6)


def near(a, c, tol=1e-3):
    return abs(a - c) < tol


def names():
    from fission180 import parameters

    parameters.add_user(App.ActiveDocument, "r", "mm", "3", "")
    parameters.add_user(App.ActiveDocument, "place", "", "0.5", "")


def start():
    h.click_empty()
    h.fit()
    h.press("f")


def variable():
    h.click(V(20, 0, 20))


def points():
    p = b.blend_panel()
    if not h.check("Fillet with the edge", p is not None and len(p.refs) == 1, p and p.refs):
        return
    b.choose(p.radius_type, "Variable")
    p._add_point()
    p._points_changed()


def type_formulas():
    p = b.blend_panel()
    h.check("a radius point", len(p.point_rows) == 1, len(p.point_rows))
    b.type_into(p.fields["start"].widget, "r / 2")
    spin, field, _button = p.point_rows[0]
    b.type_into(field.widget, "r + 1")
    QtTest.QTest.keyClick(field.widget, QtCore.Qt.Key_Tab)


def type_place(text="place"):
    spin = b.blend_panel().point_rows[0][0]
    QtTest.QTest.mouseClick(spin, QtCore.Qt.LeftButton)
    QtTest.QTest.keyClick(spin, QtCore.Qt.Key_A, QtCore.Qt.ControlModifier)
    QtTest.QTest.keyClicks(spin, text)
    QtTest.QTest.keyClick(spin, QtCore.Qt.Key_Tab)


def place():
    type_place()


def previewed():
    p = b.blend_panel()
    h.check("the point is r + 1 = 4 in the middle", near(across(20), 4.0), across(20))
    said = p.formulas.text()
    for words in ("Start Radius = r / 2", "Point 1 Radius = r + 1", "Point 1 Position = place"):
        h.check("the dialog says %s" % words, words in said, said)
    h.shot("1-formulas")
    h.task_button("OK")


def change():
    from fission180 import parameters

    h.check("OK closed it", b.blend_panel() is None)
    parameters.set_user(App.ActiveDocument, "r", "2")
    parameters.set_user(App.ActiveDocument, "place", "0.25")
    App.ActiveDocument.recompute()


def followed():
    quarter = (across(10), across(30))
    h.check("r 2 and place 0.25: the point is 3 there", any(near(q, 3.0) for q in quarter), quarter)
    title = [t for t in b.timeline_titles() if "illet" in t]
    b.timeline_double_click(title[0], click_first=True)


def reopened():
    p = b.blend_panel()
    if not h.check("the step opens again", p is not None and len(p.point_rows) == 1):
        return
    said = p.formulas.text()
    h.check("with its formulas", "Point 1 Radius = r + 1" in said and "place" in said, said)
    p._add_point(0.1)
    p._points_changed()


def second_point():
    p = b.blend_panel()
    said = p.formulas.text()
    h.check("a point before it: the formula stays on its point", "Point 2 Radius = r + 1" in said, said)
    h.check("the new point has none", "Point 1" not in said, said)
    p.point_rows[1][2].click()


def taken_away():
    p = b.blend_panel()
    said = p.formulas.text()
    h.check("the point taken away took its formulas", "Point" not in said, said)
    h.check("the start radius keeps its own", "Start Radius = r / 2" in said, said)
    type_place("nothing")


def unknown():
    p = b.blend_panel()
    h.check("an unknown name is explained", "nothing" in p.message.text(), p.message.text())
    h.task_button("Cancel")


def cancelled():
    quarter = (across(10), across(30))
    h.check("Cancel keeps the step", b.blend_panel() is None and any(near(q, 3.0) for q in quarter))
    h.press("z", QtCore.Qt.ControlModifier)


h.run(
    "fillet_variable_formulas",
    [
        x.new_design("VariableFormulas"),
        *x.xy_block("box", (0, 0, 40, 30), 20, 24000.0),
        names,
        start,
        variable,
        points,
        type_formulas,
        place,
        previewed,
        change,
        followed,
        reopened,
        second_point,
        taken_away,
        unknown,
        cancelled,
    ],
    paced_by="state",
)
