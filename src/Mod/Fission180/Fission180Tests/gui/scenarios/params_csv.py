# SPDX-License-Identifier: LGPL-2.1-or-later
"""Change Parameters > Export... and Import... (fission180/parameters_csv.py) with real clicks.

A box Width x Depth x 10, Width = 40, Depth = Width / 2 (volume 8000).

A  Export...: the file has Fusion's columns and both parameters.
B  The file changed as in a spreadsheet (Width 60, a new Gr\u00f6\u00dfe, a row with an unknown name in its
   formula): Import... lists the four rows, the bad one greyed with its reason; the new one unticked;
   OK: Width 60, the box 60 x 30 x 10 = 18000, no Gr\u00f6\u00dfe.
C  A file that is no table: said in red in Change Parameters, no list opens.
T  + User Parameter with Unit Text: Serial = Rev A (its Value shows while typing, quotes are added);
   its Expression typed over in the table; Serial * 2 for Depth is refused in red.
D  OK, one Undo: 8000 again; Redo: 18000. Import and Cancel of the whole dialog: nothing changed.
"""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import timeline_input as ti
from Fission180Tests.gui import widget_input as w

s = {"folder": tempfile.mkdtemp(prefix="fission180_csv_")}
FILE = os.path.join(s["folder"], "sizes.csv")


def dialog():
    from fission180 import parameters_ui

    d = parameters_ui.ParametersDialog.last
    return d if d is not None and d.isVisible() else None


def importer():
    d = dialog()
    i = getattr(d, "importer", None)
    return i if i is not None and i.isVisible() else None


def press(owner, text):
    found = [b for b in owner.findChildren(QtWidgets.QPushButton) if b.text().replace("&", "") == text]
    h.check("a button %s" % text, bool(found))
    w.click(found[0])


def volume():
    return round(h.solid_volume(), 3)


def write(text):
    with open(FILE, "w", encoding="utf-8") as handle:
        handle.write(text)


def setup():
    from fission180 import export_ui, parameters as p, parameters_ui
    from Fission180Tests.golden.builder import Builder

    Gui.activateWorkbench("Fission180Workbench")
    builder = Builder(App.newDocument("ParamsCsv"))
    p.add_user(builder.doc, "Width", "mm", "40", "the long side")
    p.add_user(builder.doc, "Depth", "mm", "Width / 2")
    builder.run(
        {"op": "sketch", "id": "s1", "plane": "XY", "geometry": [{"rect": [0, 0, 40, 20], "name": "b"}]}
    )
    builder.run({"op": "extrude", "id": "e1", "profile": "s1", "distance": 10})
    builder.run(
        {"op": "edit", "target": "s1", "expressions": {"b.width": "Width", "b.height": "Depth"}}
    )
    h.fit()
    export_ui.SAVE_DIALOG = lambda *_args: FILE
    parameters_ui.OPEN_DIALOG = lambda *_args: FILE
    h.check("the box is 8000", volume() == 8000, volume())


def open_dialog():
    si.menu_item("MODIFY", "Change Parameters")


open_dialog.done = lambda: dialog() is not None
open_dialog.done_what = "Change Parameters is open"


def a_export():
    press(dialog(), "Export...")
    with open(FILE, encoding="utf-8-sig") as handle:
        lines = handle.read().splitlines()
    h.check("A: the columns", lines[0] == "Name,Unit,Expression,Value,Comments,Favorite", lines)
    h.check("A: both parameters", [x.split(",")[0] for x in lines[1:]] == ["Width", "Depth"], lines)


def b_import():
    write(
        "Name,Unit,Expression,Value,Comments,Favorite\n"
        "Width,mm,60,60,the long side,true\n"
        "Depth,mm,Width / 2,30,,true\n"
        "Gr\u00f6\u00dfe,mm,5,5,,true\n"
        "Lost,mm,Nowhere * 2,1,,true\n"
    )
    press(dialog(), "Import...")


b_import.done = lambda: importer() is not None
b_import.done_what = "the list of the file's parameters is open"


def b_list():
    box = importer()
    table = box.table
    h.check("B: four rows", table.rowCount() == 4, table.rowCount())
    said = [table.item(r, 5).text() for r in range(4)]
    h.check("B: what each does", said[:3] == ["Changes", "As it is", "New"], said)
    h.check("B: the bad one names what is missing", "Nowhere" in said[3], said)
    ticks = [table.item(r, 0).checkState() == QtCore.Qt.Checked for r in range(4)]
    h.check("B: ticked: the changed and the new one", ticks == [True, False, True, False], ticks)
    h.shot("B-import")
    rect = table.visualItemRect(table.item(2, 0))
    w.click(table.viewport(), QtCore.QPoint(rect.left() + 10, rect.center().y()))
    h.check("B: unticked by a click", table.item(2, 0).checkState() == QtCore.Qt.Unchecked)
    w.click(box.buttons.button(QtWidgets.QDialogButtonBox.Ok))


b_list.done = lambda: importer() is None
b_list.done_what = "the list closed"


def b_check():
    from fission180 import parameters as p

    h.check("B: the box follows: 18000", volume() == 18000, volume())
    h.check("B: only the ticked one", p.user_names(App.ActiveDocument) == ["Width", "Depth"])


def c_no_table():
    write("hello\n")
    press(dialog(), "Import...")
    h.check("C: no list", importer() is None)
    h.check("C: said", "No columns" in dialog().message.text(), dialog().message.text())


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
    h.check("D: one Undo: 8000", volume() == 8000, volume())
    ti.redo()


def d_redone():
    h.check("D: Redo: 18000", volume() == 18000, volume())


def d_import():
    write("Name,Unit,Expression\nWidth,mm,20\nExtra,mm,3\n")
    press(dialog(), "Import...")


d_import.done = lambda: importer() is not None
d_import.done_what = "the list is open"


def d_take():
    w.click(importer().buttons.button(QtWidgets.QDialogButtonBox.Ok))


d_take.done = lambda: importer() is None
d_take.done_what = "the list closed"


def d_cancel():
    h.check("D: 20 x 10 x 10 while open", volume() == 2000, volume())
    press(dialog(), "Cancel")


d_cancel.done = lambda: dialog() is None
d_cancel.done_what = "Change Parameters closed"


def d_check():
    from fission180 import parameters as p

    h.check("D: Cancel: 18000", volume() == 18000, volume())
    h.check("D: ... and no Extra", p.own_names(App.ActiveDocument)[:3] == ["Width", "Depth", "Serial"])
    h.check("D: ... as many as before", len(p.own_names(App.ActiveDocument)) == 3)


h.run(
    "params_csv",
    [
        setup, open_dialog, a_export, b_import, b_list, b_check, c_no_table, t_open, t_fill, t_typed, t_refused, ok, d_undo, d_undone,
        d_redone, open_dialog, d_import, d_take, d_cancel, d_check,
    ],
    paced_by="state",
)  # fmt: skip
