# SPDX-License-Identifier: LGPL-2.1-or-later
"""S, a command's name, Enter, with the X server's own keys: the Enter that chose the command must not
press OK in the dialog it opens (2026-12-23: its letting go reached the 3D view, and Code, which has a
part to show at once, was finished before anybody saw its dialog). The next Enter does press OK.
The key is held until the dialog is there, as on a busy computer, where it opens seconds later (2027-01-01)."""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtWidgets

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import x_input as x
from fission180 import preview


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
    x.key("enter", True)


enter.done = lambda: panel() is not None
enter.done_what = "Code's dialog"


def let_go():
    h.check("the dialog stays open while Enter is held", panel() is not None and not panel()._closed)
    x.key("enter", False)


let_go.ready = lambda: panel() is None or panel().target is not None
let_go.done = lambda: preview._ENTER["to_come"] is None
let_go.done_what = "the letting go of Enter"


def stays():
    h.check("the dialog stays open", panel() is not None and not panel()._closed)


def ok():
    x.move_to(h.gl_widget().rect().center(), h.gl_widget())
    h.gl_widget().setFocus()
    x.tap("enter")


ok.done = lambda: panel() is None
ok.done_what = "Enter to press OK"


def made():
    h.check("the part is there", any(o.TypeId == "PartDesign::Body" for o in App.ActiveDocument.Objects))


h.run("search_enter_once", [setup, opened, typed, enter, let_go, stays, ok, made], paced_by="state")
