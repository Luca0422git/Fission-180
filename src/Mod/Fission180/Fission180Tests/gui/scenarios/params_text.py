# SPDX-License-Identifier: LGPL-2.1-or-later
"""Text parameters in Change Parameters (fission180/parameters_text.py) with real clicks.

A box Width x Depth x 10, Width = 60, Depth = Width / 2.

T  + User Parameter with Unit Text: Serial = Rev A (its Value shows while typing, quotes are added);
   its Expression typed over in the table; Serial * 2 for Depth is refused in red.
D  OK, one Undo: no Serial; Redo: there again.
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import timeline_input as ti
from Fission180Tests.gui import widget_input as w



def dialog():
    from fission180 import parameters_ui

    d = parameters_ui.ParametersDialog.last
    return d if d is not None and d.isVisible() else None


def press(owner, text):
    found = [b for b in owner.findChildren(QtWidgets.QPushButton) if b.text().replace("&", "") == text]
    h.check("a button %s" % text, bool(found))
    w.click(found[0])


def volume():
    return round(h.solid_volume(), 3)


def setup():
    from fission180 import parameters as p
    from Fission180Tests.golden.builder import Builder

    Gui.activateWorkbench("Fission180Workbench")
    builder = Builder(App.newDocument("ParamsText"))
    p.add_user(builder.doc, "Width", "mm", "60", "the long side")
    p.add_user(builder.doc, "Depth", "mm", "Width / 2")
    builder.run(
        {"op": "sketch", "id": "s1", "plane": "XY", "geometry": [{"rect": [0, 0, 40, 20], "name": "b"}]}
    )
    builder.run({"op": "extrude", "id": "e1", "profile": "s1", "distance": 10})
    builder.run(
        {"op": "edit", "target": "s1", "expressions": {"b.width": "Width", "b.height": "Depth"}}
    )
    h.fit()
    h.check("the box is 18000", volume() == 18000, volume())


def open_dialog():
    si.menu_item("MODIFY", "Change Parameters")


open_dialog.done = lambda: dialog() is not None
open_dialog.done_what = "Change Parameters is open"


def adder():
    a = dialog().adder if dialog() is not None else None
    return a if a is not None and a.isVisible() else None


def t_open():
    w.click(dialog().add_button)


t_open.done = lambda: adder() is not None
t_open.done_what = "Add User Parameter is open"


def t_fill():
    from Fission180Tests.gui import dialog_input as di

    a = adder()
    si.type_into(a.name, "Serial", enter=False)
    di.choose(a.unit, "Text")
    si.type_into(a.expression, "Rev A", enter=False)
    h.check("T: the value while typing", a.value.text() == "Rev A", a.value.text())
    w.click(a.buttons.button(QtWidgets.QDialogButtonBox.Ok))


t_fill.done = lambda: adder() is None
t_fill.done_what = "Add User Parameter closed"


def cell(name, column):
    table = dialog().user
    for r in range(table.rowCount()):
        if table.item(r, 0).data(QtCore.Qt.UserRole) == name:
            return table.item(r, column)


def type_over(name, text):
    from PySide6 import QtTest

    table = dialog().user
    w.double_click(table.viewport(), table.visualItemRect(cell(name, 2)).center())
    editor = [e for e in table.findChildren(QtWidgets.QLineEdit) if e.isVisible()][0]
    QtTest.QTest.keyClick(editor, QtCore.Qt.Key_A, QtCore.Qt.ControlModifier)
    QtTest.QTest.keyClicks(editor, text)
    QtTest.QTest.keyClick(editor, QtCore.Qt.Key_Return)


def t_typed():
    h.check("T: quotes added", cell("Serial", 2).text() == "'Rev A'", cell("Serial", 2).text())
    h.check("T: its unit", cell("Serial", 1).text() == "Text", cell("Serial", 1).text())
    h.shot("T-text")
    type_over("Serial", "'Rev ' + Width")


t_typed.done = lambda: cell("Serial", 3) is not None and cell("Serial", 3).text() == "Rev 60"
t_typed.done_what = "Serial reads Rev 60"


def t_refused():
    type_over("Depth", "Serial * 2")


t_refused.done = lambda: "is a text" in dialog().message.text()
t_refused.done_what = "a text is refused for a length, in red"


def ok():
    press(dialog(), "OK")


ok.done = lambda: dialog() is None
ok.done_what = "Change Parameters closed"


def d_undo():
    ti.undo()


def d_undone():
    from fission180 import parameters as p

    h.check("D: one Undo: no Serial", p.own_names(App.ActiveDocument) == ["Width", "Depth"])
    ti.redo()


def d_redone():
    from fission180 import parameters as p

    text = p.parameters_text.value(App.ActiveDocument, "Serial")
    h.check("D: Redo: there again", text == "Rev 60", text)
    h.check("D: the box as it was", volume() == 18000, volume())


h.run(
    "params_text",
    [setup, open_dialog, t_open, t_fill, t_typed, t_refused, ok, d_undo, d_undone, d_redone],
    paced_by="state",
)
