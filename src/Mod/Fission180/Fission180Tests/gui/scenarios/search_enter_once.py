# SPDX-License-Identifier: LGPL-2.1-or-later
"""S, a command's name, Enter, with the X server's own keys: the Enter that chose the command must not
press OK in the dialog it opens (2026-12-23: its letting go reached the 3D view, and Code, which has a
part to show at once, was finished before anybody saw its dialog). The next Enter does press OK."""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtWidgets

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import x_input as x


def panel():
    from fission180 import taskui

    return taskui.current()


def search():
    return next((w for w in h.top_widgets() if type(w).__name__ == "SearchPopup" or w.objectName() == "Fission180Search"
                 or w.findChild(QtWidgets.QLineEdit) is not None and w is not Gui.getMainWindow()), None)


def setup():
    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("SearchEnter")
    h.fit()
    h.check("the X server takes keys", x.available())


def opened():
    Gui.runCommand("Fission180_CommandSearch")


opened.done = lambda: search() is not None


def typed():
    search().findChild(QtWidgets.QLineEdit).setText("Code")


def enter():
    x.tap("enter")


enter.done = lambda: panel() is not None
enter.done_what = "Code's dialog"


def stays():
    h.check("the dialog stays open", panel() is not None and not panel()._closed)


stays.ready = lambda: panel() is not None and panel().target is not None


def ok():
    x.move_to(h.gl_widget().rect().center(), h.gl_widget())
    h.gl_widget().setFocus()
    x.tap("enter")


ok.done = lambda: panel() is None
ok.done_what = "Enter to press OK"


def made():
    h.check("the part is there", any(o.TypeId == "PartDesign::Body" for o in App.ActiveDocument.Objects))


h.run("search_enter_once", [setup, opened, typed, enter, stays, ok, made], paced_by="state")
