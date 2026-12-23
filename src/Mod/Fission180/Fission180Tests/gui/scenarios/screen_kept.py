# SPDX-License-Identifier: LGPL-2.1-or-later
"""Qt's screen stays Qt's, whatever window came up (fission180/screens.py).

  A  Each kind of file window (Open, Save, a folder) and a message box, as every command of
     Fission 180 opens them: once Fission 180 has looked at the window (dialog_fit), PySide has
     not written the screen down as a part of it.
  B  Each window's Python object held in a loop of references, the window closed and Python's
     collector run: FreeCAD goes on (before 2026-12-23 it had lost its only screen here, and
     crashed at the next window: parameters_csv on GitHub).
  C  A window that a person moves half off the screen stays there: Fission 180 brings it back
     only as it comes up, not at every look.
"""

import gc

import FreeCADGui as Gui
import shiboken6
from PySide import QtGui, QtWidgets

from Fission180Tests.gui import harness as h

def open_file():
    QtWidgets.QFileDialog.getOpenFileName(Gui.getMainWindow(), "Open")


def save_file():
    QtWidgets.QFileDialog.getSaveFileName(Gui.getMainWindow(), "Save")


def folder():
    QtWidgets.QFileDialog.getExistingDirectory(Gui.getMainWindow(), "Folder")


def message():
    QtWidgets.QMessageBox.information(Gui.getMainWindow(), "Message", "Hello")


def owner():
    """What PySide believes the screen is a part of ("" when it is nobody's, as it must be)."""
    lines = shiboken6.dump(QtGui.QGuiApplication.primaryScreen()).splitlines()
    return "".join(line for line in lines if line.startswith("parent"))


def setup():
    Gui.activateWorkbench("Fission180Workbench")
    h.check("nobody's at the start", owner() == "", owner())


def shows(open_it):
    kind = open_it.__name__

    def step():
        loop = {}
        loop["loop"] = loop  # (as a closure or a kept error holds what it saw)

        def up():
            window = loop["window"] = QtWidgets.QApplication.activeModalWidget()  # (held from now)
            return window is not None

        def looked():
            from fission180 import dialog_fit

            return bool(loop["window"].property(dialog_fit.LOOKED))

        def look():
            from fission180 import dialog_fit

            h.check("A %s: the screen is no part of it" % kind, owner() == "", owner())
            window = loop["window"]
            window.move(-window.width() // 2, 50)
            dialog_fit._check()
            h.check("C %s: left where it was moved" % kind, window.x() < 0, window.x())
            window.reject()

        h.when(up, lambda: h.when(looked, look, "Fission 180's look at it"), "the window: %s" % kind)
        open_it()
        loop = up = looked = look = None  # (nothing here holds them any more: only the loop does)
        gc.collect()
        QtWidgets.QApplication.processEvents()
        area = QtGui.QGuiApplication.primaryScreen().geometry()
        h.check("B %s: the screen is there" % kind, area.width() == 1920, area)

    step.__name__ = "shows_" + kind
    return step


KINDS = (open_file, save_file, folder, message)
h.run("screen_kept", [setup] + [shows(kind) for kind in KINDS], paced_by="state")
