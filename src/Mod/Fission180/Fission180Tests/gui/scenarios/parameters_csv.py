# SPDX-License-Identifier: LGPL-2.1-or-later
"""Change Parameters > Export and Import (Fusion's Export / Import Parameters), real clicks.

  A  A design with Width 40 and Half = Width / 2. Export, a file name typed in the file window:
     the file is there and the dialog says so (not in red).
  B  Import that file with Width changed to 100: the list shows both, ticked; OK makes Width_1 =
     100 and Half_1 = 50 beside them. Again with Half's tick off and "Change the one in the
     design": Width is 100, Half follows with 50. A file with one bad line: said in red.
  C  OK; one Ctrl+Z takes it all back, Ctrl+Y brings it again.
  D  Import, then Cancel of the Parameters dialog: the design as it was.
"""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtWidgets
from PySide6 import QtCore, QtTest

from Fission180Tests.gui import dialog_input as di
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import timeline_input as ti
from Fission180Tests.gui import widget_input as w

s = {"path": os.path.join(tempfile.mkdtemp(prefix="fission180_csv_"), "sizes.csv")}


def dialog():
    from fission180 import parameters_ui

    d = parameters_ui.ParametersDialog.last
    return d if d is not None and d.isVisible() else None


def importer():
    d = dialog()
    i = d.importer if d is not None else None
    try:
        return i if i is not None and i.isVisible() else None
    except RuntimeError:
        return None


def values():
    from fission180 import parameters

    return {r["name"]: round(r["value"], 6) for r in parameters.user_rows(App.ActiveDocument)}


def file_window():
    for widget in QtWidgets.QApplication.topLevelWidgets():
        try:
            if isinstance(widget, QtWidgets.QFileDialog) and widget.isVisible():
                return widget
        except RuntimeError:
            pass
    return None


def choose(path):
    """Type the file name in the file window that the next click opens, and click Save / Open.
    (The window runs its own loop: each part waits for it from inside that loop.)"""
    held = {}

    def front():
        held["window"] = file_window()  # (kept: PySide drops the box with it)
        return held["window"] is not None and QtWidgets.QApplication.activeWindow() is held["window"]

    def name():
        box = held["box"] = held["window"].findChild(QtWidgets.QLineEdit, "fileNameEdit")
        w.click(box)
        box.selectAll()
        QtTest.QTest.keyClicks(box, path)
        if box.completer() is not None:
            box.completer().popup().hide()  # (the names it offers lie over the buttons)
        h.when(lambda: named() is not None, go, "the file name in its box")

    def named():
        """Save / Open, once it can be clicked and nothing lies over the window."""
        if held["box"].text() != path or QtWidgets.QApplication.activePopupWidget() is not None:
            return None
        buttons = held["buttons"] = held["window"].findChild(QtWidgets.QDialogButtonBox, "buttonBox")
        for kind in (QtWidgets.QDialogButtonBox.Save, QtWidgets.QDialogButtonBox.Open):
            button = buttons.button(kind)
            if button is not None and button.isEnabled():
                return button
        return None

    def go():
        w.click(named())

    h.when(front, name, "the file window in front")


def setup():
    from fission180 import parameters

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("Csv")
    doc.UndoMode = 1
    parameters.add_user(doc, "Width", "mm", "40", "outside")
    parameters.add_user(doc, "Half", "mm", "Width / 2")
    doc.recompute()
    h.check("two to start with", values() == {"Width": 40, "Half": 20}, values())


def open_dialog():
    si.menu_item("MODIFY", "Change Parameters")


open_dialog.done = lambda: dialog() is not None
open_dialog.done_what = "the Parameters dialog is open"


def a_export():
    choose(s["path"])
    w.click(dialog().export_button)


a_export.done = lambda: os.path.isfile(s["path"])
a_export.done_what = "the file is written"


def a_check():
    with open(s["path"], "rb") as handle:
        s["text"] = handle.read().decode("utf-8-sig")
    lines = s["text"].splitlines()
    h.check("A header and two lines", len(lines) == 3, lines)
    h.check("A Width's line", lines[1] == "Width,mm,40 mm,40,outside,true", lines)
    d = dialog()
    h.check("A it says so", "2 parameters saved" in d.message.text(), d.message.text())
    h.check("A not in red", "ff8a80" not in d.message.styleSheet(), d.message.styleSheet())
    with open(s["path"], "w", encoding="utf-8") as handle:
        handle.write(s["text"].replace("40 mm,40", "100 mm,100"))


def ask_import():
    choose(s["path"])
    w.click(dialog().import_button)


ask_import.done = lambda: importer() is not None
ask_import.done_what = "the list of the file is open"


def ok_import():
    w.click(importer().buttons.button(QtWidgets.QDialogButtonBox.Ok))


ok_import.done = lambda: importer() is None
ok_import.done_what = "the list closed"


def b_list():
    i = importer()
    got = [i.table.item(r, 0).text() for r in range(i.table.rowCount())]
    h.check("B the list", got == ["Width", "Half"] and len(i.chosen()) == 2, got)
    h.shot("B-list")


def b_new():
    want = {"Width": 40, "Half": 20, "Width_1": 100, "Half_1": 50}
    h.check("B second ones beside them", values() == want, values())
    d = dialog()
    h.check("B it says how many", "2 parameters imported" in d.message.text(), d.message.text())
    h.check("B in the table", d.user.rowCount() == 4, d.user.rowCount())


def b_change():
    i = importer()
    rect = i.table.visualItemRect(i.table.item(1, 0))
    w.click(i.table.viewport(), QtCore.QPoint(rect.left() + 10, rect.center().y()))
    h.check("B Half's tick is off", [r["name"] for r in i.chosen()] == ["Width"], i.chosen())
    di.choose(i.existing, "Change the one in the design")


def b_changed():
    want = {"Width": 100, "Half": 50, "Width_1": 100, "Half_1": 50}
    h.check("B Width changed, Half follows", values() == want, values())
    with open(s["path"], "w", encoding="utf-8") as handle:
        handle.write("Name,Unit,Expression\nDepth,mm,7\nLost,mm,Nobody * 2\n")


def b_bad():
    d = dialog()
    h.check("B the good line came in", values().get("Depth") == 7, values())
    h.check("B the other is said", "Lost" in d.message.text(), d.message.text())
    h.check("B in red", "ff8a80" in d.message.styleSheet(), d.message.styleSheet())
    s["all"] = values()


def press(word):
    def step():
        buttons = dialog().findChildren(QtWidgets.QPushButton)
        w.click([b for b in buttons if b.text().replace("&", "") == word][0])

    step.__name__ = "press_" + word
    step.done = lambda: dialog() is None
    step.done_what = "the Parameters dialog closed"
    return step


def undo():
    ti.undo()


def undone():
    h.check("C one Undo takes it all back", values() == {"Width": 40, "Half": 20}, values())


def redo():
    ti.redo()


def redone():
    h.check("C Redo brings it again", values() == s["all"], values())


def d_check():
    h.check("D Cancel: as it was", values() == s["all"], values())


steps = [setup, open_dialog, a_export, a_check, ask_import, b_list, ok_import, b_new]
steps += [ask_import, b_change, ok_import, b_changed, ask_import, ok_import, b_bad]
steps += [press("OK"), undo, undone, redo, redone]
steps += [open_dialog, ask_import, ok_import, press("Cancel"), d_check]

h.run("parameters_csv", steps, paced_by="state")
