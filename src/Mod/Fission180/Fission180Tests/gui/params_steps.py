# SPDX-License-Identifier: LGPL-2.1-or-later
"""Steps for MODIFY > Change Parameters with real input: open it from the menu, double-click a
parameter's Expression cell, type, Enter, OK. Kept outside scenarios/ because every file there
is run as a scenario."""

from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import widget_input as w


def dialog():
    from fission180 import parameters_ui

    d = parameters_ui.ParametersDialog.last
    return d if d is not None and d.isVisible() else None


def type_expression(name, text):
    """Double-click the parameter's Expression cell, type, Enter."""
    d = dialog()
    row = -1
    for r in range(d.user.rowCount()):
        if d.user.item(r, 0).data(QtCore.Qt.UserRole) == name:
            row = r
    if not h.check("%s is in the table" % name, row >= 0):
        return
    view = d.user
    rect = view.visualItemRect(view.item(row, 2))
    view.window().activateWindow()
    view.window().raise_()
    QtWidgets.QApplication.processEvents()
    w.double_click(view.viewport(), rect.center())
    editors = [e for e in view.findChildren(QtWidgets.QLineEdit) if e.isVisible()]
    if not h.check("an editor opened in the cell", bool(editors)):
        return
    QtTest.QTest.keyClick(editors[0], QtCore.Qt.Key_A, QtCore.Qt.ControlModifier)
    QtTest.QTest.keyClicks(editors[0], text)
    QtTest.QTest.keyClick(editors[0], QtCore.Qt.Key_Return)
    QtWidgets.QApplication.processEvents()


def change(tag, *pairs):
    """Steps: Change Parameters, each (name, text) typed, OK."""

    def open_dialog():
        si.menu_item("MODIFY", "Change Parameters")

    open_dialog.done = lambda: dialog() is not None
    open_dialog.done_what = "the Parameters dialog is open"
    open_dialog.__name__ = "params_open_%s" % tag
    steps = [open_dialog]
    for i, (name, text) in enumerate(pairs):

        def typed(name=name, text=text):
            type_expression(name, text)

        typed.__name__ = "params_type_%s_%d" % (tag, i)
        steps.append(typed)

    def ok():
        d = dialog()
        h.check("%s: no complaint" % tag, d.message.text() == "", d.message.text())
        buttons = d.findChildren(QtWidgets.QPushButton)
        w.click([x for x in buttons if x.text().replace("&", "") == "OK"][0])

    ok.done = lambda: dialog() is None
    ok.done_what = "the Parameters dialog closed"
    ok.__name__ = "params_ok_%s" % tag
    steps.append(ok)
    return steps
