# SPDX-License-Identifier: LGPL-2.1-or-later
"""Change Parameters, a wrong value and OK (the bug hunt of 2026-12-21), with real input.

A 40 x 30 rectangle extruded by the parameter w (20 mm).

A  "nope" typed for w and OK clicked at once, without Enter: the dialog stays and says why (the
   click ended the cell, the value was refused, and the same click closed the dialog with the
   reason). OK again closes it. 0 the same: the Extrude would break.
B  Nothing was changed, so there is nothing to undo: Ctrl+Z takes back the step before (w was
   made), not an empty "Change Parameters". Nor does anything wait to be computed: the next change
   built the part twice.
C  30 typed and OK clicked at once: 30 mm, one undo step.
D  A comment typed, then Cancel: the comment is as it was.
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import params_steps as ps
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import widget_input as w

s = {}


def doc():
    return App.ActiveDocument


def row():
    from fission180 import parameters

    return parameters.user_rows(doc())[0]


def button(text):
    found = ps.dialog().findChildren(QtWidgets.QPushButton)
    return [b for b in found if b.text().replace("&", "") == text][0]


def type_cell(column, text):
    """Double-click the first parameter's cell and type; the editor stays open."""
    view = ps.dialog().user
    view.window().activateWindow()
    QtWidgets.QApplication.processEvents()
    w.double_click(view.viewport(), view.visualItemRect(view.item(0, column)).center())
    editors = [e for e in view.findChildren(QtWidgets.QLineEdit) if e.isVisible()]
    if h.check("an editor opened in the cell", bool(editors)):
        QtTest.QTest.keyClick(editors[0], QtCore.Qt.Key_A, QtCore.Qt.ControlModifier)
        QtTest.QTest.keyClicks(editors[0], text)


def setup():
    from fission180 import commands, extrude, parameters, sketch_ui

    Gui.activateWorkbench("Fission180Workbench")
    d = App.newDocument("ParamsOk")
    body = commands.ensure_body()
    sk = sketch_ui.create_sketch(body, (sketch_ui.origin_planes(body)["XY_Plane"], ""))
    h.draw_rectangle(sk, 0, 0, 40, 30)
    extrude.make(body, sk, {"distance": 10.0})
    d.recompute()
    d.openTransaction("Add w")
    parameters.add_user(d, "w", "mm", "20", "how wide")
    size = [r for r in parameters.model_parameters(d) if r["label"] == "Distance"][0]
    parameters.set_model(d, size, "w")
    d.recompute()
    d.commitTransaction()
    s["undo"] = list(d.UndoNames)
    h.fit()


def open_dialog():
    si.menu_item("MODIFY", "Change Parameters")


open_dialog.done = lambda: ps.dialog() is not None
open_dialog.done_what = "the Parameters dialog is open"


def wrong(text, words):
    def step():
        type_cell(2, text)
        w.click(button("OK"))

    def stays():
        d = ps.dialog()
        if h.check("A: OK on %r keeps the dialog open" % text, d is not None):
            h.check("A: and it says why", words in d.message.text(), d.message.text())
        h.check("A: w is as it was", row()["shown"] == "20 mm", row())

    step.__name__ = "a_type_%s" % text
    stays.__name__ = "a_stays_%s" % text
    return [step, stays]


def ok():
    if ps.dialog() is not None:
        w.click(button("OK"))


ok.done = lambda: ps.dialog() is None
ok.done_what = "the Parameters dialog closed"


def b_undo_list():
    from fission180 import edit_marker

    h.check("B: no empty undo step", list(doc().UndoNames) == s["undo"], doc().UndoNames)
    waits = [o.Name for o in edit_marker._to_compute(doc())]
    h.check("B: nothing is left for the next change to compute", not waits, waits)
    h.check("B: the part is whole", abs(h.solid_volume() - 24000) < 1e-3, h.solid_volume())


def c_type():
    type_cell(2, "30")
    w.click(button("OK"))


c_type.done = lambda: ps.dialog() is None
c_type.done_what = "the Parameters dialog closed"


def c_made():
    h.check("C: w is 30 mm", row()["shown"] == "30 mm", row())
    h.check("C: the part followed", abs(h.solid_volume() - 36000) < 1e-3, h.solid_volume())
    h.check("C: one undo step", len(doc().UndoNames) == len(s["undo"]) + 1, doc().UndoNames)
    h.press("z", QtCore.Qt.ControlModifier)


def c_undone():
    h.check("C: Ctrl+Z takes it back", row()["shown"] == "20 mm", row())


def d_comment():
    type_cell(4, "something else")
    QtTest.QTest.keyClick(QtWidgets.QApplication.focusWidget(), QtCore.Qt.Key_Return)


def d_cancel():
    h.check("D: the comment is changed", row()["comment"] == "something else", row())
    w.click(button("Cancel"))


d_cancel.done = lambda: ps.dialog() is None
d_cancel.done_what = "the Parameters dialog closed"


def d_same():
    h.check("D: Cancel puts the comment back", row()["comment"] == "how wide", row())


h.run(
    "params_ok_refused",
    [setup, open_dialog]
    + wrong("nope", "no parameter named 'nope'")
    + wrong("0", "would break")
    + [ok, b_undo_list, open_dialog, c_type, c_made, c_undone]
    + [open_dialog, d_comment, d_cancel, d_same],
    paced_by="state",
)
