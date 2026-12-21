# SPDX-License-Identifier: LGPL-2.1-or-later
"""A value box never changes the part by itself, and what it refuses changes nothing
(the bug hunt of 2026-12-21).

FreeCAD's number box reads its own rounded text again when the focus leaves it: a size nobody
typed over became the size shown (12.34567 mm: 12.35; 1/16 in: 0.06 in). And it reads the
part of a wrong text that is a number: "7 5" was refused in red and yet made it 7 mm, "45 deg"
made it 45 mm and left the box showing its millimetres in degrees.

A  Inch design, a 4 x 3 in rectangle extruded 1/16 in. The Extrude opened again from the
   timeline, its Distance clicked, Tab, OK: still 1/16 in (4 * 3 / 16 = 0.75 cubic inches).
B  Press Pull on the top, 12.34567 mm typed with its unit: exactly that, also after the box was
   clicked and left again.
C  "7 5", "45 deg", "3/4 in foo", "nope", "1/0": each refused in red, the value from before
   stays, the box shows inches, Enter keeps the dialog open.
D  2 typed, then the Up key: the box shows 3 and the part is 3 in higher (the box showed the
   stepped number, the dialog kept the typed one). The parameter w (1 in), then the Up key: a
   plain number again (the box showed the stepped number, the step stayed at w). Then 1/2 and Enter: 1/2 in higher.
E  A fillet's box (its own kind): "7 5" leaves the 0.02 in from before (each key had been
   previewed), 0.01 typed and the Up key counts from what was typed.
F  Move (M) the body: "7 5" and Enter in X Distance: refused, the dialog stays (that Enter was
   also its OK, and the dialog went with the reason). 1/2 and Enter: moved half an inch.
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si

V = App.Vector
IN = 25.4
s = {}


def panel():
    from fission180 import taskui

    return taskui.current()


def distance():
    p = panel()
    field = getattr(p, "field", None) or getattr(p, "distance", None)
    return field


def edit_of(field):
    return field.widget.findChild(QtWidgets.QLineEdit)


def enter_box(field):
    widget = field.widget
    spot = QtCore.QPoint(10, widget.height() // 2)
    QtTest.QTest.mouseClick(widget, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, spot)
    QtWidgets.QApplication.processEvents()


def press(field, key):
    QtTest.QTest.keyClick(field.widget, key)
    QtWidgets.QApplication.processEvents()


def type_in(field, text, key=QtCore.Qt.Key_Tab):
    enter_box(field)
    QtTest.QTest.keyClick(field.widget, QtCore.Qt.Key_A, QtCore.Qt.ControlModifier)
    QtTest.QTest.keyClicks(field.widget, text)
    QtWidgets.QApplication.processEvents()
    press(field, key)


def setup():
    from fission180 import commands, design_units, extrude, sketch_ui

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("ValueBoxExact")
    design_units.set_units(doc, 3)
    body = commands.ensure_body()
    sk = sketch_ui.create_sketch(body, (sketch_ui.origin_planes(body)["XY_Plane"], ""))
    h.draw_rectangle(sk, 0, 0, 4 * IN, 3 * IN)
    extrude.make(body, sk, {"distance": IN / 16})
    doc.recompute()
    h.fit()


def a_open():
    si.timeline_double_click("Extrude 1")


a_open.done = lambda: panel() is not None
a_open.done_what = "the Extrude dialog is open"


def a_through():
    field = distance()
    if not h.check("A: the Distance box is there", field is not None, vars(panel()).keys()):
        return
    h.check("A: it holds 1/16 in", abs(field.value() - IN / 16) < 1e-9, field.value())
    enter_box(field)
    press(field, QtCore.Qt.Key_Tab)
    h.check("A: left without typing: still 1/16 in", abs(field.value() - IN / 16) < 1e-9,
            (field.value(), edit_of(field).text()))
    panel().accept()


def a_same():
    v = h.solid_volume() / IN**3
    h.check("A: the part is as it was", panel() is None and abs(v - 0.75) < 1e-6, v)


def b_pick():
    h.click(V(2 * IN, 1.5 * IN, IN / 16))


def b_open():
    h.press("q")


def b_exact():
    field = distance()
    type_in(field, "12.34567 mm")
    h.check("B: 12.34567 mm is kept", abs(field.value() - 12.34567) < 1e-9, field.value())
    enter_box(field)
    press(field, QtCore.Qt.Key_Tab)
    h.check("B: also after a look at the box", abs(field.value() - 12.34567) < 1e-9, field.value())


def b_part():
    want = 12 * IN * IN * (IN / 16 + 12.34567)
    h.check("B: and in the part", abs(h.solid_volume() - want) < 1e-3, (h.solid_volume(), want))


def wrong(text):
    def step():
        p, field = panel(), distance()
        type_in(field, text, QtCore.Qt.Key_Return)
        h.check("C: %r keeps the dialog open" % text, panel() is p)
        h.check("C: %r leaves the value" % text, abs(field.value() - 12.34567) < 1e-9, field.value())
        h.check("C: %r leaves the box in inches" % text, edit_of(field).text().endswith(" in"),
                edit_of(field).text())
        h.check("C: %r is refused in red" % text, "\u26a0" in p.message.text(), p.message.text())

    step.__name__ = "c_" + "".join(c if c.isalnum() else "_" for c in text)
    return step


def d_step():
    field = distance()
    type_in(field, "2", QtCore.Qt.Key_Up)
    s["shown"] = edit_of(field).text()
    press(field, QtCore.Qt.Key_Tab)


def d_part():
    field = distance()
    shown = App.Units.Quantity(s["shown"]).Value
    h.check("D: the Up key stepped on from 2 in", shown > 2 * IN, s["shown"])
    h.check("D: the dialog has what the box showed", abs(field.value() - shown) < 1e-6,
            (field.value(), s["shown"]))
    want = 12 * IN * IN * (IN / 16 + shown)
    h.check("D: and the part", abs(h.solid_volume() - want) < 1e-2, (h.solid_volume(), want))


def d_formula():
    from fission180 import parameters

    parameters.add_user(App.ActiveDocument, "w", "in", "1")
    field = distance()
    type_in(field, "w")
    h.check("D: w is 1 in, followed", "= w" in panel().formula_label.text(),
            panel().formula_label.text())
    type_in(field, "w", QtCore.Qt.Key_Up)
    s["shown"] = edit_of(field).text()
    press(field, QtCore.Qt.Key_Tab)


def d_formula_part():
    shown = App.Units.Quantity(s["shown"]).Value
    h.check("D: the Up key stepped on from w", shown > IN, s["shown"])
    h.check("D: w is no longer followed", not panel().formula_label.text(),
            panel().formula_label.text())
    want = 12 * IN * IN * (IN / 16 + shown)
    h.check("D: the part has the stepped size", abs(h.solid_volume() - want) < 1e-2,
            (h.solid_volume(), want))


def c_right():
    type_in(distance(), "1/2", QtCore.Qt.Key_Return)


c_right.done = lambda: panel() is None
c_right.done_what = "Press Pull finished"


def c_part():
    v = h.solid_volume() / IN**3
    h.check("C: the top is 1/2 in higher", abs(v - 12 * (1 / 16 + 0.5)) < 1e-6, v)


def e_pick():
    Gui.Selection.clearSelection()
    h.click(V(2 * IN, 0, IN / 16 + IN / 2))


def e_open():
    h.press("f")


def e_wrong():
    p = panel()
    field = p.fields["radius"] if isinstance(p.fields, dict) and "radius" in p.fields else None
    if not h.check("E: the Fillet dialog with its Radius", field is not None, p):
        return
    s["radius"] = field
    type_in(field, "0.02")
    type_in(field, "7 5")
    h.check("E: '7 5' leaves 0.02 in", abs(field.value() - 0.02 * IN) < 1e-9, field.value())
    h.check("E: and says why", "\u26a0" in p.message.text(), p.message.text())
    type_in(field, "0.01", QtCore.Qt.Key_Up)
    shown = App.Units.Quantity(edit_of(field).text()).Value
    press(field, QtCore.Qt.Key_Tab)
    h.check("E: the Up key steps from what was typed", shown > 0.011 * IN, shown)
    h.check("E: the dialog has what the box showed", abs(field.value() - shown) < 0.006 * IN,
            (field.value(), shown))
    p.reject()


def f_open():
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(h.body())
    h.press("m")


def f_wrong():
    p = panel()
    if not h.check("F: the Move dialog", p is not None and hasattr(p, "distance_fields"), p):
        return
    field = p.distance_fields[0]
    type_in(field, "7 5", QtCore.Qt.Key_Return)
    h.check("F: Enter on '7 5' keeps the dialog open", panel() is p)
    h.check("F: nothing moved", abs(field.value()) < 1e-9, field.value())
    h.check("F: and the box says why", "not a value" in field.refused, field.refused)
    if panel() is p:
        type_in(field, "1/2", QtCore.Qt.Key_Return)


f_wrong.done = lambda: panel() is None
f_wrong.done_what = "Move finished"


def f_moved():
    x = h.body().Shape.optimalBoundingBox(False, False).XMin
    h.check("F: the body moved half an inch", abs(x - IN / 2) < 1e-6, x)


h.run(
    "value_box_wrong_and_exact",
    [setup, a_open, a_through, a_same, b_pick, b_open, b_exact, b_part]
    + [wrong(t) for t in ("7 5", "45 deg", "3/4 in foo", "nope", "1/0")]
    + [b_part, d_step, d_part, d_formula, d_formula_part, c_right, c_part, e_pick, e_open, e_wrong, f_open, f_wrong, f_moved],
    paced_by="state",
)
