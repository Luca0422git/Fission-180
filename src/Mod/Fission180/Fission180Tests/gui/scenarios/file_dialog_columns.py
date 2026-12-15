# SPDX-License-Identifier: LGPL-2.1-or-later
"""Qt's own file dialog in Fission 180's dark look (a phone-size test pass: the Open dialog's
Size, Type and Date columns were cut, "16....KiB", "Zip...ive", and its header ended in a white
strip; the same on a PC with Qt's dialog, as on Linux). Only real input.

A  The application bar's Open: Qt's file dialog in a folder with one design. In its detail
   view, Size, Type and Date Modified are as wide as what they show (Qt sized them once from
   sample words: fission180/dialog_fit.file_columns), Name takes the rest of the width, so the
   header's right end has the dark look's colour (the white strip was the header's own ground,
   Qt's light window colour, past the last column). Esc closes it: nothing opens.
"""

import os
import shutil
import tempfile

import FreeCAD as App
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import widget_input as w

# Qt keeps the file dialog's columns between runs (QtProject.conf, FileDialog/treeViewHeader, in
# the user's own folder: not the scenario's fresh profile); A starts from Qt's own widths, and
# puts back what was kept
QT_HEADER = "FileDialog/treeViewHeader"
FIXTURE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "fixtures",
                       "pattern_bodies_v1.FCStd")
s = {}


def file_dialog():
    for widget in QtWidgets.QApplication.topLevelWidgets():
        try:
            if isinstance(widget, QtWidgets.QFileDialog) and widget.isVisible():
                return widget
        except RuntimeError:
            pass
    return None


def tree(dialog):
    """Qt's detail view of the dialog. (Keep `dialog` while the view is used: PySide drops the
    view's Python side with the dialog's, "Internal C++ object already deleted".)"""
    return dialog.findChild(QtWidgets.QTreeView, "treeView") if dialog is not None else None


def _rows(dialog):
    view = tree(dialog)
    if view is None or view.model() is None:
        return []
    model, root = view.model(), view.rootIndex()
    return [[model.index(r, c, root).data() for c in range(4)] for r in range(model.rowCount(root))]


def _qt_settings():
    return QtCore.QSettings(QtCore.QSettings.UserScope, "QtProject")


def _dark(colour):
    return QtGui.QColor(colour).lightness() < 128


# -- A --------------------------------------------------------------------------------------------
def a_open():
    """The dialog runs its own loop until it closes: it is looked at and closed from inside that
    loop (h.when), so this step ends once it is gone."""
    from fission180 import exchange_ui, theme

    h.check("the dark look", theme.current() == "dark", theme.current())
    folder = tempfile.mkdtemp(prefix="fission180_filedialog_")
    shutil.copy(FIXTURE, os.path.join(folder, "Columns Check Design.FCStd"))
    s["folder"] = folder
    App.ParamGet(exchange_ui.PREFS).SetString("LastOpenFolder", folder)
    s["docs"] = sorted(App.listDocuments())
    settings = _qt_settings()
    s["qt_header"] = settings.value(QT_HEADER)
    settings.remove(QT_HEADER)
    settings.sync()
    button = w.quick_access("Open  (")
    if h.check("the application bar's Open", button is not None):
        h.when(lambda: file_dialog() is not None and _loaded(), a_look, "Qt's file dialog with the design listed")
        w.click(button)


def _loaded():
    rows = _rows(file_dialog())
    return bool(rows) and all(rows[0][1:])  # (the file's size, type and date read)


def _has_keyboard(dialog):
    window = QtGui.QGuiApplication.focusWindow()
    return window is not None and window == dialog.windowHandle()


def a_look():
    from fission180 import theme

    dialog = file_dialog()
    view = tree(dialog)
    if not view.isVisible():  # (the list view: Detail View's button)
        button = dialog.findChild(QtWidgets.QToolButton, "detailModeButton")
        if h.check("the Detail View button", button is not None):
            w.click(button)
    # dialog_fit looks at a dialog once it has the keyboard (work it posts then); then the
    # columns are laid out
    h.wait_for(lambda: view.isVisible() and _has_keyboard(dialog), "the file dialog with the keyboard")
    h.settle("the file dialog's columns laid out")
    header = view.header()
    rows = _rows(dialog)
    h.check("the design listed", any(r[0] == "Columns Check Design.FCStd" for r in rows), rows)
    widths = [header.sectionSize(c) for c in range(header.count())]
    for column, name in ((1, "Size"), (2, "Type"), (3, "Date Modified")):
        need = view.sizeHintForColumn(column)
        h.check("A %s is as wide as what it shows" % name,
                not header.isSectionHidden(column) and widths[column] >= need,
                (name, widths[column], need, [r[column] for r in rows]))
    h.check("A Name takes the rest of the width (the columns fill the header)",
            header.length() >= header.viewport().width() - 1, (widths, header.viewport().width()))
    picture = header.grab().toImage()
    right = QtGui.QColor(picture.pixel(picture.width() - 2, picture.height() // 2))
    h.check("A the header's right end has the dark look's colour (no white strip)",
            _dark(right) and _dark(theme.CHROME), (right.name(), theme.CHROME))
    h.shot("a-file-dialog")
    s["looked"] = True
    QtTest.QTest.keyClick(dialog, QtCore.Qt.Key_Escape)


a_open.done = lambda: s.get("looked") and file_dialog() is None
a_open.done_what = "the file dialog looked at and closed"


def a_closed():
    h.check("A the dialog was looked at", s.get("looked"))
    h.check("A Esc opened nothing", sorted(App.listDocuments()) == s["docs"], sorted(App.listDocuments()))
    shutil.rmtree(s.get("folder") or "", ignore_errors=True)
    settings = _qt_settings()
    if s.get("qt_header") is None:
        settings.remove(QT_HEADER)
    else:
        settings.setValue(QT_HEADER, s["qt_header"])
    settings.sync()


h.run(
    "file_dialog_columns",
    [a_open, a_closed],
    paced_by="state",
)
